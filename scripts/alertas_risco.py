#!/usr/bin/env python3
"""
Alertas de calor extremo e de fogo perto das trilhas monitoradas (com favorito).

Roda DEPOIS do pipeline completo (mtb-forecast-workflow.yml) e do Hourly
(mtb-forecast-hourly.yml), como passo separado: não lê nem altera nada do modelo de solo,
do veredicto ou de `condicoes`. Grava só na tabela `alertas_trilha` (1 linha ativa por
trilha e tipo) e cria eventos `alerta_calor` / `alerta_incendio` no `feed_eventos`.
O app, o e-mail e o Story do Instagram leem a mesma linha: o que aparece no card é o que
aparece em todo lugar (campos `chip`, `titulo` e `texto`).

Desligar: /admin/funcionalidades (alertas_risco). Os alertas já gravados somem sozinhos
quando passa o `valido_ate`.

Fontes:
- Calor: Open-Meteo (sem chave), sensação térmica e temperatura por hora de hoje, amanhã e
  depois, das 6h às 20h (quando se pedala). Uma chamada em lote para todos os pontos. Se o
  Open-Meteo falhar (429 por IP no runner), WeatherAPI (`WEATHERAPI_KEY`), 1 chamada por ponto.
- Fogo: focos de satélite do INPE Queimadas (CSV diário do Brasil, atualizado ao longo do
  dia com ~1h30 de atraso). A API do Sisfogo/Ibama (gov.br) NÃO serve: só publica
  ocorrências finalizadas, dias depois do fogo apagado. No primeiro erro do INPE, os focos
  vêm do NASA FIRMS (`FIRMS_MAP_KEY`, satélites VIIRS, sem risco de fogo nem dias sem chuva);
  `dados.fonte` diz qual veio.

Só biblioteca padrão (o Hourly não instala dependências). Testes:
tests/test_alertas_risco.py (sem rede e sem banco).
"""

import csv
import io
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import funcionalidades as ff  # noqa: E402 — interruptores em /admin/funcionalidades
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import mtb_grupo_clima as grupo_clima  # noqa: E402 — mesmo agrupamento do pipeline
from datetime import datetime, timedelta, timezone

# Console do Windows (cp1252) não imprime emoji nem "⚠"/"→": o print levantava
# UnicodeEncodeError. Força UTF-8 na saída quando ela permite (no Actions já é).
for _fluxo in (sys.stdout, sys.stderr):
    if hasattr(_fluxo, "reconfigure"):
        try:
            _fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass

BRT = timezone(timedelta(hours=-3))

SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://eydlkvrjopffyqpdstzh.supabase.co").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")

# ── Limiares ──────────────────────────────────────────────────────────────────
# Sensação térmica, porque pedalando o corpo esquenta mais que parado.
CALOR_EXTREMO_SENS = 40.0
CALOR_EXTREMO_MAX = 37.0
# 35°C disparava em 33 de 56 trilhas em 26/12/2026 (chip quase todo dia no verão); subiu para 37°C.
CALOR_FORTE_SENS = 37.0
CALOR_FORTE_MAX = 34.0
HORA_INI, HORA_FIM = 6, 20          # janela de pedal (inclusive)
SENS_FRESCA = 30.0                  # sugestão de horário: sensação abaixo disso
DIAS_CALOR = 3                      # hoje, amanhã e depois

FOGO_PERTO_KM = 5.0
FOGO_REGIAO_KM = 7.0             # era 15 km até 29/12/2026 (pedido do usuário)
FOCOS_JANELA_H = 24
AGRUPAR_KM = 1.0                    # focos a menos de 1 km entre si contam como um

# O script roda a cada 4h (Hourly). Alerta não renovado some depois disso: se o job parar
# ou for desligado, nada fica preso na tela.
VALIDADE_H = 9
FEED_DEDUPE_H = 20                  # 1 evento por trilha e tipo a cada 20h (como a tempestade)

OM_LOTE = 100
INPE_URL = "https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/diario/Brasil/focos_diario_br_{data}.csv"

# Reserva do INPE: NASA FIRMS (focos ativos VIIRS, quase tempo real), no primeiro erro do INPE.
# Chave gratuita (MAP_KEY) em https://firms.modaps.eosdis.nasa.gov/api/map_key/ → FIRMS_MAP_KEY.
FIRMS_MAP_KEY = os.environ.get("FIRMS_MAP_KEY", "")
FIRMS_URL = "https://firms.modaps.eosdis.nasa.gov/api/area/csv/{chave}/{fonte}/{area}/{dias}"
FIRMS_FONTES = ("VIIRS_SNPP_NRT", "VIIRS_NOAA20_NRT", "VIIRS_NOAA21_NRT")
FIRMS_AREA_BR = "-74,-34,-34,6"   # oeste,sul,leste,norte: o Brasil inteiro (as trilhas filtram pela distância)

NIVEL_ORDEM = {"forte": 1, "extremo": 2, "regiao": 1, "perto": 2}
TITULO = {
    ("calor", "extremo"): "Calor extremo",
    ("calor", "forte"): "Calor forte",
    ("incendio", "perto"): "Fogo perto da trilha",
    ("incendio", "regiao"): "Focos de fogo na região",
}

_DIAS_SEMANA = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
_DIAS_CURTO = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
_DIRECOES = ["ao norte", "a nordeste", "a leste", "a sudeste", "ao sul", "a sudoeste", "a oeste", "a noroeste"]


# ── Geografia ─────────────────────────────────────────────────────────────────

def distancia_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def rumo_graus(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Rumo da trilha (1) até o foco (2), 0 = norte, sentido horário."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def direcao_texto(graus: float) -> str:
    return _DIRECOES[int(((graus + 22.5) % 360) // 45)]


# ── Fogo (INPE) ───────────────────────────────────────────────────────────────

def _num(v):
    try:
        x = float(str(v).strip())
    except (TypeError, ValueError):
        return None
    return None if x <= -999 else x


def ler_focos_csv(texto: str) -> list:
    """CSV diário do INPE → [{lat, lon, hora (UTC), risco, dias_sem_chuva}]."""
    focos = []
    for linha in csv.DictReader(io.StringIO(texto)):
        lat, lon = _num(linha.get("lat")), _num(linha.get("lon"))
        hora_txt = (linha.get("data_hora_gmt") or "").strip()
        if lat is None or lon is None or not hora_txt:
            continue
        try:
            hora = datetime.strptime(hora_txt, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        focos.append({
            "lat": lat, "lon": lon, "hora": hora,
            "risco": _num(linha.get("risco_fogo")),
            "dias_sem_chuva": _num(linha.get("numero_dias_sem_chuva")),
        })
    return focos


def ler_focos_firms(texto: str) -> list:
    """CSV de área do FIRMS (VIIRS) → mesmo formato do INPE. Sem risco de fogo nem dias sem
    chuva (o FIRMS não tem). Detecção de confiança baixa ('l') fica de fora: no VIIRS ela
    junta reflexo do sol e superfícies quentes que não são fogo."""
    linhas = texto.lstrip("\ufeff").splitlines()
    if not linhas or "latitude" not in linhas[0]:
        # Erro do FIRMS vem com HTTP 200 e uma frase ("Invalid MAP_KEY.", limite excedido)
        raise RuntimeError(f"resposta do FIRMS não é CSV: {texto[:120].strip()!r}")
    focos = []
    for linha in csv.DictReader(io.StringIO("\n".join(linhas))):
        lat, lon = _num(linha.get("latitude")), _num(linha.get("longitude"))
        data_txt = (linha.get("acq_date") or "").strip()
        hora_txt = (linha.get("acq_time") or "").strip().zfill(4)
        if lat is None or lon is None or not data_txt or (linha.get("confidence") or "").strip().lower() in ("l", "low"):
            continue
        try:
            hora = datetime.strptime(f"{data_txt} {hora_txt}", "%Y-%m-%d %H%M").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        focos.append({"lat": lat, "lon": lon, "hora": hora, "risco": None, "dias_sem_chuva": None})
    return focos


def agrupar_focos(focos: list, km: float = AGRUPAR_KM) -> list:
    """Focos a menos de `km` entre si viram um (o satélite repete o mesmo fogo a cada
    passagem). Mantém a detecção mais recente e o maior risco do grupo."""
    grupos = []
    for f in sorted(focos, key=lambda x: x["hora"], reverse=True):
        for g in grupos:
            if distancia_km(g["lat"], g["lon"], f["lat"], f["lon"]) < km:
                g["deteccoes"] += 1
                if f["risco"] is not None and (g["risco"] is None or f["risco"] > g["risco"]):
                    g["risco"] = f["risco"]
                if g["dias_sem_chuva"] is None and f["dias_sem_chuva"] is not None:
                    g["dias_sem_chuva"] = f["dias_sem_chuva"]
                break
        else:
            grupos.append({**f, "deteccoes": 1})
    return grupos


def _risco_label(r):
    # Classes do INPE para o risco de fogo (0 a 1)
    if r is None:
        return None
    if r > 0.95:
        return "crítico"
    if r >= 0.7:
        return "alto"
    if r >= 0.4:
        return "médio"
    if r >= 0.15:
        return "baixo"
    return "mínimo"


def _ha_quanto(horas: float) -> str:
    if horas < 1:
        return "há menos de 1h"
    return f"há {int(round(horas))}h"


def _faixa_km(kms: list) -> str:
    lo, hi = round(min(kms)), round(max(kms))
    if hi < 1:
        return "menos de 1 km"
    lo = max(lo, 1)
    return f"{lo} km" if lo == hi else f"{lo}–{hi} km"


def _plural(n: int, um: str, varios: str) -> str:
    return f"{n} {um if n == 1 else varios}"


def avaliar_incendio(lat: float, lon: float, grupos: list, agora: datetime,
                     fonte: str = "INPE Queimadas") -> dict | None:
    """Alerta de fogo para uma trilha, a partir dos focos já agrupados (últimas 24h)."""
    perto = []
    for g in grupos:
        d = distancia_km(lat, lon, g["lat"], g["lon"])
        if d <= FOGO_REGIAO_KM:
            perto.append({**g, "km": d, "rumo": rumo_graus(lat, lon, g["lat"], g["lon"]),
                          "horas": max(0.0, (agora - g["hora"]).total_seconds() / 3600)})
    if not perto:
        return None
    perto.sort(key=lambda x: x["km"])
    mais_perto = perto[0]
    nivel = "perto" if mais_perto["km"] <= FOGO_PERTO_KM else "regiao"
    foco_nivel = [p for p in perto if p["km"] <= FOGO_PERTO_KM] if nivel == "perto" else perto
    resto = len(perto) - len(foco_nivel)
    recente = min(p["horas"] for p in foco_nivel)
    km_txt = "menos de 1 km" if mais_perto["km"] < 1 else f"{round(mais_perto['km'])} km"
    direcao = direcao_texto(mais_perto["rumo"])
    n = len(foco_nivel)

    if nivel == "perto":
        chip = f"Fogo a {km_txt} · {_ha_quanto(recente)}"
        texto = (f"{_plural(n, 'foco', 'focos')} de fogo a {_faixa_km([p['km'] for p in foco_nivel])} "
                 f"{direcao}, {'visto' if n == 1 else 'vistos'} por satélite {_ha_quanto(recente)}. "
                 "Pode ter fumaça e acesso fechado. Confirme com quem está no local antes de sair.")
        if resto:
            texto += f" Mais {_plural(resto, 'foco', 'focos')} a até {int(FOGO_REGIAO_KM)} km."
    else:
        chip = f"Focos a {km_txt}"
        texto = (f"{_plural(n, 'foco', 'focos')} de fogo a {_faixa_km([p['km'] for p in foco_nivel])} "
                 f"{direcao} nas últimas {FOCOS_JANELA_H}h. Pode ter fumaça na trilha.")

    riscos = [p["risco"] for p in perto if p["risco"] is not None]
    dias = [p["dias_sem_chuva"] for p in perto if p["dias_sem_chuva"] is not None]
    return {
        "tipo": "incendio",
        "nivel": nivel,
        "titulo": TITULO[("incendio", nivel)],
        "chip": chip,
        "texto": texto,
        "dados": {
            "focos": [{"lat": round(p["lat"], 4), "lon": round(p["lon"], 4), "km": round(p["km"], 1),
                       "rumo": round(p["rumo"]), "horas": round(p["horas"], 1)} for p in perto[:12]],
            "km_mais_perto": round(mais_perto["km"], 1),
            "risco": _risco_label(max(riscos)) if riscos else None,
            "dias_sem_chuva": int(max(dias)) if dias else None,
            "fonte": fonte,
        },
    }


# ── Calor (Open-Meteo; WeatherAPI de fallback) ──────────────────────────────
# O Open-Meteo dá 429 por IP no runner do GitHub (IP compartilhado, sem consumo nosso:
# rodada de 26/12/2026 12h). No primeiro erro dele o calor vem da WeatherAPI, sem esperar.
WEATHERAPI_KEY = os.environ.get("WEATHERAPI_KEY", "")

def _arred(v):
    """Arredonda como o texto e o gráfico mostram (meio para cima, não o round do Python)."""
    return None if v is None else int(math.floor(v + 0.5))


def _nivel_calor(sens, temp) -> str | None:
    if (sens is not None and sens >= CALOR_EXTREMO_SENS) or (temp is not None and temp >= CALOR_EXTREMO_MAX):
        return "extremo"
    if (sens is not None and sens >= CALOR_FORTE_SENS) or (temp is not None and temp >= CALOR_FORTE_MAX):
        return "forte"
    return None


def _rotulos_dia(data, hoje) -> tuple[str, str]:
    """(rótulo curto do chip, início de frase do texto)."""
    delta = (data - hoje).days
    if delta == 0:
        return "hoje", "Hoje"
    if delta == 1:
        return "amanhã", "Amanhã"
    nome = _DIAS_SEMANA[data.weekday()]
    return _DIAS_CURTO[data.weekday()], f"{'No' if data.weekday() >= 5 else 'Na'} {nome} ({data:%d/%m})"


def _janela_fresca(horas: list) -> str:
    """Sugestão de horário a partir das horas (6h–20h) do dia: manhã e/ou fim de tarde
    com sensação abaixo de SENS_FRESCA."""
    manha_ate = None
    for h in horas:
        if h["h"] > 11 or h["sens"] is None or h["sens"] >= SENS_FRESCA:
            break
        manha_ate = h["h"] + 1
    tarde_de = None
    for h in reversed(horas):
        if h["h"] < 16 or h["sens"] is None or h["sens"] >= SENS_FRESCA:
            break
        tarde_de = h["h"]
    if manha_ate and tarde_de:
        return f"Melhor pedalar até as {manha_ate}h ou a partir das {tarde_de}h."
    if manha_ate:
        return f"Melhor pedalar até as {manha_ate}h."
    if tarde_de:
        return f"Melhor pedalar a partir das {tarde_de}h."
    return "Não tem horário fresco entre 6h e 20h: se for, vá devagar e pare na sombra."


def avaliar_calor(hourly: dict, agora: datetime, fonte: str = "Open-Meteo") -> dict | None:
    """Alerta de calor para um ponto, a partir do `hourly` do Open-Meteo (horários em BRT
    sem fuso). Olha só das 6h às 20h e, hoje, só das próximas horas."""
    times = hourly.get("time") or []
    sens = hourly.get("apparent_temperature") or []
    temp = hourly.get("temperature_2m") or []
    uv = hourly.get("uv_index") or []
    hoje = agora.astimezone(BRT).date()
    hora_atual = agora.astimezone(BRT).replace(minute=0, second=0, microsecond=0, tzinfo=None)

    dias: dict = {}
    for i, t in enumerate(times):
        try:
            dt = datetime.strptime(t, "%Y-%m-%dT%H:%M")
        except ValueError:
            continue
        if not (HORA_INI <= dt.hour <= HORA_FIM) or dt < hora_atual:
            continue
        if (dt.date() - hoje).days >= DIAS_CALOR:
            continue
        s = sens[i] if i < len(sens) else None
        tt = temp[i] if i < len(temp) else None
        u = uv[i] if i < len(uv) else None
        dias.setdefault(dt.date(), []).append({"h": dt.hour, "sens": s, "temp": tt, "uv": u})

    melhor = None
    for data in sorted(dias):
        horas = dias[data]
        s_max = max((h["sens"] for h in horas if h["sens"] is not None), default=None)
        t_max = max((h["temp"] for h in horas if h["temp"] is not None), default=None)
        # Classifica pelo valor arredondado, o mesmo que o texto mostra: 36.6°C virava
        # "máxima de 37°C" num alerta "forte", e máxima de 37°C já é extremo.
        nivel = _nivel_calor(_arred(s_max), _arred(t_max))
        if not nivel:
            continue
        if melhor is None or NIVEL_ORDEM[nivel] > NIVEL_ORDEM[melhor["nivel"]]:
            melhor = {"data": data, "horas": horas, "nivel": nivel, "s_max": s_max, "t_max": t_max}
    if not melhor:
        return None

    horas = melhor["horas"]
    nivel = melhor["nivel"]
    pico = max((h for h in horas if h["sens"] is not None), key=lambda h: h["sens"], default=horas[0])
    s_max = _arred(melhor["s_max"])
    t_max = _arred(melhor["t_max"])
    quentes = [h["h"] for h in horas if h["sens"] is not None and _arred(h["sens"]) >= CALOR_FORTE_SENS]
    curto, frase = _rotulos_dia(melhor["data"], hoje)
    uv_max = max((h["uv"] for h in horas if h["uv"] is not None), default=None)

    # O número do chip diz o que é e é o que deu o nível: sensação quando ela sozinha chega ao
    # nível do alerta, senão a máxima do ar (o Story mostra a máxima do dia ao lado, e "36°C"
    # solto parecia temperatura do ar). Antes, máxima de 37°C (extremo) com sensação de 38°C
    # (forte) virava "Calor extremo · sensação 38°C". "hoje" fica implícito para caber no card.
    limiar_sens = CALOR_EXTREMO_SENS if nivel == "extremo" else CALOR_FORTE_SENS
    if s_max is not None and s_max >= limiar_sens:
        medida = f"sensação {s_max}°C"
    else:
        medida = f"máxima {t_max}°C"
    chip = f"Calor {nivel} · {medida}" + ("" if curto == "hoje" else f" {curto}")
    if quentes and len(quentes) > 1:
        faixa = f"entre {quentes[0]}h e {quentes[-1]}h"
    else:
        faixa = f"às {pico['h']}h"
    if s_max is not None and s_max >= CALOR_FORTE_SENS:
        texto = f"{frase} a sensação térmica chega a {s_max}°C {faixa}"
        texto += f", com máxima de {t_max}°C. " if t_max is not None else ". "
    else:
        texto = f"{frase} a máxima chega a {t_max}°C às {pico['h']}h. "
    texto += _janela_fresca(horas)
    if uv_max is not None and uv_max >= 11:
        texto += " Índice UV extremo: protetor solar e manga longa."
    texto += " Leve água a mais."

    return {
        "tipo": "calor",
        "nivel": nivel,
        "titulo": TITULO[("calor", nivel)],
        "chip": chip,
        "texto": texto,
        "dados": {
            "data": melhor["data"].isoformat(),
            "dia": curto,
            "sens_max": s_max,
            "temp_max": t_max,
            "uv_max": round(uv_max) if uv_max is not None else None,
            "horas": [{"h": h["h"], "sens": _arred(h["sens"])} for h in horas],
            "fonte": fonte,
        },
    }


# ── Rede ──────────────────────────────────────────────────────────────────────

def _http(url: str, metodo: str = "GET", corpo=None, headers=None, timeout: int = 40, tentativas: int = 3) -> bytes:
    """Até 3 tentativas para timeout e 5xx; 4xx (inclusive 429) não é repetido."""
    dados = json.dumps(corpo).encode() if corpo is not None else None
    ultimo = None
    for i in range(tentativas):
        req = urllib.request.Request(url, data=dados, method=metodo, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code < 500:
                raise
            ultimo = e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            ultimo = e
        time.sleep(2 * (i + 1))
    raise ultimo


def _sb_headers(extra=None) -> dict:
    h = {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}", "Content-Type": "application/json"}
    h.update(extra or {})
    return h


def _sb_get(path: str) -> list:
    return json.loads(_http(f"{SUPABASE_URL}/rest/v1/{path}", headers=_sb_headers()))


def _em_lotes(seq: list, n: int):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def carregar_trilhas_monitoradas() -> list:
    favs = _sb_get("favoritos?select=trilha_id")
    ids = sorted({f["trilha_id"] for f in favs if f.get("trilha_id")})
    trilhas = []
    for lote in _em_lotes(ids, 100):
        trilhas += _sb_get(f"trilhas?select=id,name,lat,lon&id=in.({','.join(lote)})")
    return [t for t in trilhas if t.get("lat") is not None and t.get("lon") is not None]


def buscar_focos(agora: datetime) -> list:
    """Focos das últimas FOCOS_JANELA_H horas (arquivos de hoje e de ontem, data em UTC).
    Uma tentativa só: no primeiro erro entra o FIRMS (buscar_focos_com_fallback)."""
    focos, ok = [], 0
    for delta in (1, 0):
        data = (agora.astimezone(timezone.utc) - timedelta(days=delta)).strftime("%Y%m%d")
        try:
            texto = _http(INPE_URL.format(data=data), timeout=60, tentativas=1).decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            if e.code == 404 and delta == 0:
                continue  # arquivo de hoje ainda não saiu (logo após 00h UTC)
            raise
        focos += ler_focos_csv(texto)
        ok += 1
    if not ok:
        raise RuntimeError("nenhum arquivo do INPE disponível")
    corte = agora - timedelta(hours=FOCOS_JANELA_H)
    return [f for f in focos if f["hora"] >= corte]


def buscar_focos_firms(agora: datetime) -> list:
    """Focos do NASA FIRMS (3 satélites VIIRS, últimos 2 dias) nas últimas FOCOS_JANELA_H horas.
    Última fonte da cadeia: _http repete timeout e 5xx. Satélite que falhar é pulado; só é
    erro se os três falharem."""
    if not FIRMS_MAP_KEY:
        raise RuntimeError("FIRMS_MAP_KEY ausente")
    focos, erros = [], []
    for fonte in FIRMS_FONTES:
        url = FIRMS_URL.format(chave=FIRMS_MAP_KEY, fonte=fonte, area=FIRMS_AREA_BR, dias=2)
        try:
            focos += ler_focos_firms(_http(url, timeout=90).decode("utf-8", errors="replace"))
        except Exception as exc:  # noqa: BLE001
            erros.append(f"{fonte}: {str(exc).replace(FIRMS_MAP_KEY, '***')}")
    if len(erros) == len(FIRMS_FONTES):
        raise RuntimeError("; ".join(erros))
    for e in erros:
        print(f"[Alertas] [aviso] FIRMS {e}")
    corte = agora - timedelta(hours=FOCOS_JANELA_H)
    return [f for f in focos if f["hora"] >= corte]


def buscar_focos_com_fallback(agora: datetime) -> tuple[list, str]:
    """INPE e, no primeiro erro dele, NASA FIRMS. Devolve (focos, nome da fonte).
    Levanta só se as duas falharem."""
    try:
        return buscar_focos(agora), "INPE Queimadas"
    except Exception as exc_inpe:  # noqa: BLE001
        print(f"[Alertas] [aviso] INPE falhou ({exc_inpe}) — focos do NASA FIRMS")
        try:
            return buscar_focos_firms(agora), "NASA FIRMS"
        except Exception as exc_firms:  # noqa: BLE001
            raise RuntimeError(f"INPE: {exc_inpe} | FIRMS: {exc_firms}") from exc_firms


def pontos_de_calor(trilhas: list, todas: list | None = None) -> dict:
    """trilha_id → (lat, lon) do ponto de previsão de calor: o centro do grupo de clima
    (`mtb_grupo_clima`, ligação de 2 km), o mesmo do pipeline. Trilhas do mesmo grupo dividem
    o ponto e, por isso, o mesmo alerta.

    Antes cada trilha usava a coordenada arredondada em 2 casas, e duas trilhas lado a lado
    podiam cair em lados opostos: as linhas 1 e 2 da DH42 (Mairiporã), a 34 m uma da outra,
    viraram -46.59 e -46.58, e só uma recebeu "Calor forte · sensação 37°C" (27/12/2026).

    `todas`: trilhas aprovadas (id, lat, lon) para agrupar igual ao pipeline; sem elas, agrupa
    só as monitoradas.
    """
    copia = [{"id": t["id"], "lat": t["lat"], "lon": t["lon"]} for t in trilhas]
    grupo_clima.aplicar(copia, todas)
    return {t["id"]: (round(t["clima_lat"], 3), round(t["clima_lon"], 3)) for t in copia if t.get("local_key")}


def url_open_meteo(lats: list, lons: list) -> str:
    return ("https://api.open-meteo.com/v1/forecast"
            f"?latitude={','.join(str(x) for x in lats)}&longitude={','.join(str(x) for x in lons)}"
            "&hourly=temperature_2m,apparent_temperature,uv_index"
            f"&forecast_days={DIAS_CALOR}&timezone=America%2FSao_Paulo")


def buscar_calor(pontos: list) -> dict:
    """pontos = [(lat, lon)] arredondados → {(lat, lon): hourly}."""
    res = {}
    for lote in _em_lotes(pontos, OM_LOTE):
        corpo = json.loads(_http(url_open_meteo([p[0] for p in lote], [p[1] for p in lote])))
        itens = corpo if isinstance(corpo, list) else [corpo]  # 1 coordenada → objeto
        for p, item in zip(lote, itens):
            res[p] = item.get("hourly") or {}
    return res


def weatherapi_para_hourly(corpo: dict) -> dict:
    """forecast.json da WeatherAPI → mesmo formato do `hourly` do Open-Meteo (horário BRT
    sem fuso), para `avaliar_calor` não mudar. O horário vem do `time_epoch`: o `time` da
    WeatherAPI é no fuso do local, e trilha fora de Brasília sairia deslocada.
    `feelslike_c` é o índice de calor (temperatura + umidade); o `apparent_temperature` do
    Open-Meteo também conta vento e sol. Os limiares são os mesmos; `dados.fonte` diz qual veio."""
    h = {"time": [], "temperature_2m": [], "apparent_temperature": [], "uv_index": []}
    for dia in (corpo.get("forecast") or {}).get("forecastday") or []:
        for hora in dia.get("hour") or []:
            if hora.get("time_epoch") is None:
                continue
            dt = datetime.fromtimestamp(hora["time_epoch"], BRT)
            h["time"].append(dt.strftime("%Y-%m-%dT%H:%M"))
            h["temperature_2m"].append(hora.get("temp_c"))
            h["apparent_temperature"].append(hora.get("feelslike_c"))
            h["uv_index"].append(hora.get("uv"))
    return h


def buscar_calor_weatherapi(pontos: list) -> dict:
    """1 chamada por ponto (a WeatherAPI não aceita várias coordenadas). Ponto que falha fica
    de fora: o alerta dele não é apagado nesta rodada. Se todos falharem, levanta."""
    if not WEATHERAPI_KEY:
        raise RuntimeError("WEATHERAPI_KEY ausente")
    res, ultimo = {}, None
    for lat, lon in pontos:
        url = ("https://api.weatherapi.com/v1/forecast.json"
               f"?key={WEATHERAPI_KEY}&q={lat},{lon}&days={DIAS_CALOR}&aqi=no&alerts=no")
        try:
            res[(lat, lon)] = weatherapi_para_hourly(json.loads(_http(url, timeout=20)))
        except Exception as exc:
            ultimo = exc
    if not res:
        raise RuntimeError(f"nenhum ponto respondeu ({ultimo})")
    if ultimo:
        print(f"[Alertas] WeatherAPI: {len(pontos) - len(res)} ponto(s) sem resposta ({ultimo})")
    return res


def buscar_calor_com_fallback(pontos: list) -> tuple[dict, str, list]:
    """(clima por ponto, fonte, falhas). Open-Meteo primeiro; no primeiro erro, WeatherAPI.
    Fallback que funcionou não é falha: só vira aviso no log."""
    try:
        return buscar_calor(pontos), "Open-Meteo", []
    except Exception as exc_om:
        print(f"[Alertas] Open-Meteo falhou ({exc_om}): calor pela WeatherAPI")
        try:
            return buscar_calor_weatherapi(pontos), "WeatherAPI", []
        except Exception as exc_wa:
            return None, "", [f"Open-Meteo: {exc_om}", f"WeatherAPI: {exc_wa}"]


# ── Gravação ──────────────────────────────────────────────────────────────────

def deve_criar_evento(novo: dict, anterior: dict | None, evento_recente: bool) -> bool:
    """Evento no feed quando o alerta é novo ou piorou (forte → extremo, região → perto).
    Sem repetição: 1 por trilha e tipo a cada FEED_DEDUPE_H, a menos que tenha piorado.
    Calor forte não vai para o feed: no verão do Sudeste ele aparece quase todo dia (13 de 22
    trilhas monitoradas em 26/12/2026) e viraria um post diário por favorita. Ele continua no
    card, na página, no e-mail e no Story."""
    if novo.get("tipo") == "calor" and novo["nivel"] == "forte":
        return False
    if anterior is None:
        return not evento_recente
    return NIVEL_ORDEM[novo["nivel"]] > NIVEL_ORDEM.get(anterior.get("nivel"), 0)


def main() -> int:
    if not ff.ligado("alertas_risco", env="ALERTAS_RISCO_ENABLED"):
        print("[Alertas] desligado")
        return 0
    if not SUPABASE_KEY:
        print("[Alertas] SUPABASE_SERVICE_KEY ausente")
        return 1

    agora = datetime.now(timezone.utc)
    print(f"[Alertas] {agora.astimezone(BRT):%d/%m/%Y %H:%M} BRT")
    trilhas = carregar_trilhas_monitoradas()
    print(f"[Alertas] {len(trilhas)} trilha(s) monitorada(s)")
    if not trilhas:
        return 0

    falhas = []
    # Fogo
    grupos, fonte_fogo = None, None
    try:
        focos, fonte_fogo = buscar_focos_com_fallback(agora)
        grupos = agrupar_focos(focos)
        print(f"[Alertas] {fonte_fogo}: {len(focos)} focos nas últimas {FOCOS_JANELA_H}h → {len(grupos)} após agrupar")
    except Exception as exc:
        falhas.append(f"Fogo: {exc}")
        print(f"[Alertas] [ERRO] Fogo: {exc}")

    # Calor
    try:
        todas = _sb_get("trilhas?select=id,lat,lon&aprovada=eq.true")
    except Exception as exc:  # noqa: BLE001
        print(f"[Alertas] [aviso] coordenadas de todas as trilhas indisponíveis ({exc}) — "
              "agrupando o calor só entre as monitoradas")
        todas = None
    chave = pontos_de_calor(trilhas, todas)
    clima, fonte_calor, falhas_calor = buscar_calor_com_fallback(sorted(set(chave.values())))
    if clima is not None:
        print(f"[Alertas] {fonte_calor}: {len(clima)} ponto(s)")
    for f in falhas_calor:
        print(f"[Alertas] [ERRO] {f}")
    falhas += falhas_calor

    novos, sem_alerta = [], {"calor": [], "incendio": []}
    for t in trilhas:
        lat, lon = float(t["lat"]), float(t["lon"])
        if grupos is not None:
            a = avaliar_incendio(lat, lon, grupos, agora, fonte_fogo)
            (novos.append({**a, "trilha_id": t["id"], "nome": t["name"]}) if a else sem_alerta["incendio"].append(t["id"]))
        # Ponto sem resposta (WeatherAPI falhou só nele) não conta como "sem alerta":
        # apagaria o alerta que ele tinha.
        if clima is not None and chave[t["id"]] in clima:
            hourly = clima[chave[t["id"]]]
            a = avaliar_calor(hourly, agora, fonte_calor) if hourly else None
            (novos.append({**a, "trilha_id": t["id"], "nome": t["name"]}) if a else sem_alerta["calor"].append(t["id"]))

    if "--dry-run" in sys.argv:
        for a in sorted(novos, key=lambda x: (x["tipo"], x["nome"])):
            print(f"  [{a['tipo']}/{a['nivel']}] {a['nome']}: {a['chip']}\n      {a['texto']}")
        print(f"[Alertas] --dry-run: {len(novos)} alerta(s), nada gravado")
        return 1 if falhas else 0

    anteriores = {(r["trilha_id"], r["tipo"]): r for r in _sb_get("alertas_trilha?select=trilha_id,tipo,nivel")}
    desde = (agora - timedelta(hours=FEED_DEDUPE_H)).isoformat()
    recentes = {(r["trilha_id"], r["tipo"]) for r in _sb_get(
        "feed_eventos?select=trilha_id,tipo&tipo=in.(alerta_calor,alerta_incendio)"
        f"&created_at=gte.{urllib.parse.quote(desde)}")}

    valido_ate = (agora + timedelta(hours=VALIDADE_H)).isoformat()
    linhas = [{
        "trilha_id": a["trilha_id"], "tipo": a["tipo"], "nivel": a["nivel"], "titulo": a["titulo"],
        "chip": a["chip"], "texto": a["texto"], "dados": a["dados"],
        "valido_ate": valido_ate, "atualizado_em": agora.isoformat(),
    } for a in novos]
    for lote in _em_lotes(linhas, 200):
        _http(f"{SUPABASE_URL}/rest/v1/alertas_trilha?on_conflict=trilha_id,tipo", "POST", lote,
              _sb_headers({"Prefer": "resolution=merge-duplicates,return=minimal"}))

    # Some o alerta de quem foi avaliado e não tem mais risco (só da fonte que respondeu)
    for tipo, ids in sem_alerta.items():
        for lote in _em_lotes(ids, 100):
            _http(f"{SUPABASE_URL}/rest/v1/alertas_trilha?tipo=eq.{tipo}&trilha_id=in.({','.join(lote)})",
                  "DELETE", headers=_sb_headers({"Prefer": "return=minimal"}))
    _http(f"{SUPABASE_URL}/rest/v1/alertas_trilha?valido_ate=lt.{urllib.parse.quote(agora.isoformat())}",
          "DELETE", headers=_sb_headers({"Prefer": "return=minimal"}))

    eventos = []
    for a in novos:
        k = (a["trilha_id"], a["tipo"])
        tipo_evento = f"alerta_{a['tipo']}"
        if deve_criar_evento(a, anteriores.get(k), (a["trilha_id"], tipo_evento) in recentes):
            # veredicto guarda o nível (forte/extremo/perto/regiao): o card do feed tira o título dele
            eventos.append({"trilha_id": a["trilha_id"], "tipo": tipo_evento, "texto": a["texto"], "veredicto": a["nivel"]})
    if eventos:
        _http(f"{SUPABASE_URL}/rest/v1/feed_eventos", "POST", eventos, _sb_headers({"Prefer": "return=minimal"}))

    for a in sorted(novos, key=lambda x: (x["tipo"], x["nome"])):
        print(f"  [{a['tipo']}/{a['nivel']}] {a['nome']}: {a['chip']}")
    n_calor = sum(1 for a in novos if a["tipo"] == "calor")
    print(f"[Alertas] calor={n_calor} incendio={len(novos) - n_calor} eventos_feed={len(eventos)}")

    if falhas:
        print(f"[Alertas] {len(falhas)} fonte(s) com falha: {'; '.join(falhas)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
