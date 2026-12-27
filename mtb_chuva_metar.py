"""Confirmação de chuva por METAR (observação real de aeroporto) para o pipeline completo.

Por que existe (27/12/2026): o detector de lag tratava o day_summary do OWM como chuva medida.
Não é: o "ontem" do OWM repete a previsão do dia, mesmo quando a chuva não veio. No Mobai Bike
Park (SJC), o OWM deu 17.7 mm para 26/12 na previsão e 16.1 mm no "ontem" do dia seguinte, e o
aeroporto de SJC (SBSJ, a 9 km) não registrou chuva em nenhum boletim. O app mostrou "choveu
19.5mm", BAIXA ADERÊNCIA e MELHOR ESPERAR sob céu limpo. Na mesma rodada, 25 trilhas tiveram
"lag": 5 reais (Joinville e Florianópolis, confirmados por METAR) e as demais com o Open-Meteo
em 0.0 mm.

METAR é o boletim horário dos aeroportos: é observação, não modelo. Fonte: Data API da NOAA
(aviationweather.gov), gratuita e sem chave. Uma consulta lista as estações do Brasil, e os
boletins vêm em lotes (a API corta em 400 boletins por resposta).

Só biblioteca padrão. Funções puras testadas em tests/test_chuva_metar.py.
"""

from __future__ import annotations

import json
import math
import re
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://aviationweather.gov/api/data"
BBOX_BRASIL = "-34,-74,6,-34"          # lat0,lon0,lat1,lon1
USER_AGENT = "mtb-forecaster/1.0"

RAIO_CONFIRMA_KM = 30.0   # chuva no aeroporto até esta distância confirma chuva na trilha
RAIO_VETO_KM = 20.0       # "sem chuva" só vale com o aeroporto até esta distância
COBERTURA_MIN = 0.75      # fração das horas da janela com boletim, para valer o "sem chuva"
ESTACOES_POR_LOTE = 8     # ~45 boletins por estação em 40h; 8 × 45 < 400 (corte da API)

# Precipitação NO aeroporto, agora ou recente: RA, DZ, GR, GS, PL, SN, UP, com ou sem
# intensidade (-/+) e descritor (SH, TS, FZ). RERA/RESHRA/RETSRA = chuva desde o último boletim.
_PRECIP = re.compile(r"^(?:RE|[-+])?(?:SH|TS|FZ)?(?:RA|DZ|GR|GS|PL|SN|UP)+$")
# Convecção perto, sem chuva no aeroporto: trovoada (TS, RETS, VCTS), pancada nas vizinhanças
# (VCSH) ou nuvem de tempestade (CB). Não confirma chuva, mas impede o "sem chuva": a pancada
# pode ter caído na trilha.
_CONVECCAO = re.compile(r"^(?:RE|VC)?TS$|^VCSH$|CB$")


def distancia_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _tokens(raw: str) -> list[str]:
    """Grupos do METAR, sem o RMK e sem a previsão de pouso (TEMPO/BECMG/NOSIG)."""
    corpo = re.split(r"\s(?:RMK|TEMPO|BECMG|NOSIG)\b", raw or "", maxsplit=1)[0]
    return corpo.replace("=", " ").split()


def classificar_boletim(raw: str) -> str:
    """'chuva' (choveu no aeroporto), 'conveccao' (trovoada/pancada/CB perto) ou 'seco'."""
    toks = _tokens(raw)
    if any(_PRECIP.match(t) for t in toks):
        return "chuva"
    if any(_CONVECCAO.search(t) for t in toks):
        return "conveccao"
    return "seco"


def estacoes_proximas(estacoes: list[dict], lat: float, lon: float,
                      raio_km: float = RAIO_CONFIRMA_KM) -> list[tuple[float, str]]:
    """(distância, ICAO) das estações até raio_km, da mais perto para a mais longe."""
    perto = []
    for e in estacoes:
        try:
            d = distancia_km(lat, lon, float(e["lat"]), float(e["lon"]))
        except (KeyError, TypeError, ValueError):
            continue
        if d <= raio_km and e.get("icaoId"):
            perto.append((round(d, 1), e["icaoId"]))
    return sorted(perto)


def _hora_utc(b: dict) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(b["obsTime"]), tz=timezone.utc)
    except (KeyError, TypeError, ValueError):
        return None


def resumo_estacao(boletins: list[dict], inicio: datetime, agora: datetime) -> dict:
    """Resume os boletins de uma estação na janela [inicio, agora].

    cobertura: fração das horas da janela com pelo menos um boletim (NIL não conta).
    ultima_chuva_h: horas desde o último boletim com chuva no aeroporto.
    """
    horas_janela = max(1, math.ceil((agora - inicio).total_seconds() / 3600))
    horas_com_boletim: set[int] = set()
    chuva = conveccao = False
    ultima_chuva: datetime | None = None
    for b in boletins:
        t = _hora_utc(b)
        if t is None or t < inicio or t > agora:
            continue
        raw = b.get("rawOb") or ""
        if " NIL" in raw:
            continue
        horas_com_boletim.add(int((t - inicio).total_seconds() // 3600))
        tipo = classificar_boletim(raw)
        if tipo == "chuva":
            chuva = True
            if ultima_chuva is None or t > ultima_chuva:
                ultima_chuva = t
        elif tipo == "conveccao":
            conveccao = True
    return {
        "cobertura": round(min(1.0, len(horas_com_boletim) / horas_janela), 2),
        "chuva": chuva,
        "conveccao": conveccao,
        "ultima_chuva_h": (round((agora - ultima_chuva).total_seconds() / 3600, 1)
                           if ultima_chuva else None),
    }


def avaliar(lat: float, lon: float, estacoes: list[dict], boletins_por_icao: dict,
            inicio: datetime, agora: datetime) -> dict:
    """O que os aeroportos em volta da trilha viram na janela [inicio, agora].

    estado:
      'chuva'     — choveu em algum aeroporto até RAIO_CONFIRMA_KM (confirma chuva);
      'sem_chuva' — o aeroporto mais perto, até RAIO_VETO_KM, tem boletim em pelo menos
                    COBERTURA_MIN das horas e nenhum sinal de chuva ou convecção;
      'incerto'   — há aeroporto perto, mas com convecção, poucos boletins ou longe demais;
      'sem_dado'  — nenhum aeroporto com boletim até RAIO_CONFIRMA_KM.
    """
    perto = [(d, icao) for d, icao in estacoes_proximas(estacoes, lat, lon)
             if boletins_por_icao.get(icao)]
    if not perto:
        return {"estado": "sem_dado"}
    resumos = {icao: resumo_estacao(boletins_por_icao[icao], inicio, agora) for _, icao in perto}

    com_chuva = [(d, icao) for d, icao in perto if resumos[icao]["chuva"]]
    if com_chuva:
        d, icao = com_chuva[0]
        return {"estado": "chuva", "estacao": icao, "dist_km": d, **resumos[icao]}

    d, icao = perto[0]
    r = resumos[icao]
    if d <= RAIO_VETO_KM and r["cobertura"] >= COBERTURA_MIN and not r["conveccao"]:
        return {"estado": "sem_chuva", "estacao": icao, "dist_km": d, **r}
    return {"estado": "incerto", "estacao": icao, "dist_km": d, **r}


def _fim_da_hora(t: datetime) -> datetime:
    """Hora do modelo que contém o boletim. A chuva do modelo em T é a soma de T-1h → T; um
    boletim das 14h30 ou das 15h00 (que traz o tempo presente e o recente, RE) cai em T = 15h."""
    base = t.replace(minute=0, second=0, microsecond=0)
    return base if base == t else base + timedelta(hours=1)


def horas_secas(lat: float, lon: float, estacoes: list[dict], boletins_por_icao: dict,
                inicio: datetime, agora: datetime) -> set[datetime]:
    """Horas (UTC, fim da hora, como o modelo) em que o aeroporto mais perto, até RAIO_VETO_KM,
    tem boletim e nenhum sinal de chuva ou convecção, e nenhum aeroporto até RAIO_CONFIRMA_KM viu
    chuva ou convecção. Serve para descartar garoa de modelo sob céu limpo (27/12/2026, Mobai:
    0.4mm ao meio-dia no Open-Meteo e no ICON, com CAVOK em SJC a 8 km)."""
    perto = [(d, icao) for d, icao in estacoes_proximas(estacoes, lat, lon)
             if boletins_por_icao.get(icao)]
    if not perto or perto[0][0] > RAIO_VETO_KM:
        return set()
    secas: set[datetime] = set()
    molhadas: set[datetime] = set()
    for i, (_, icao) in enumerate(perto):
        for b in boletins_por_icao[icao]:
            t = _hora_utc(b)
            raw = b.get("rawOb") or ""
            if t is None or t < inicio or t > agora or " NIL" in raw:
                continue
            h = _fim_da_hora(t)
            if classificar_boletim(raw) != "seco":
                molhadas.add(h)
            elif i == 0:
                secas.add(h)
    return secas - molhadas


# ── Rede ─────────────────────────────────────────────────────────────────────

def _get_json(url: str, timeout: int = 30):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        corpo = r.read()
    return json.loads(corpo) if corpo.strip() else []


def buscar_estacoes() -> list[dict]:
    dados = _get_json(f"{API}/stationinfo?bbox={BBOX_BRASIL}&format=json")
    return [e for e in dados if "METAR" in (e.get("siteType") or [])]


def buscar_boletins(icaos: list[str], horas: int) -> tuple[dict, int, int]:
    """{ICAO: [boletins]} em lotes de ESTACOES_POR_LOTE. Lote que falha é pulado.

    Devolve (boletins, lotes_ok, lotes_com_falha)."""
    por_icao: dict[str, list] = {}
    ok = falhas = 0
    for i in range(0, len(icaos), ESTACOES_POR_LOTE):
        lote = icaos[i:i + ESTACOES_POR_LOTE]
        url = f"{API}/metar?ids={','.join(lote)}&hours={horas}&format=json"
        try:
            for b in _get_json(url):
                if b.get("icaoId"):
                    por_icao.setdefault(b["icaoId"], []).append(b)
            ok += 1
        except Exception as exc:
            falhas += 1
            print(f"  [METAR] lote {','.join(lote)} falhou: {exc}")
    return por_icao, ok, falhas
