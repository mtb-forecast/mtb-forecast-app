"""
mtb-forecast-only.py — Atualização horária de previsão meteorológica.

Módulo independente: NÃO toca no modelo de solo (acumulo_ef, aderencia_status,
meia_vida_h, veredicto principal). Atualiza somente colunas de previsão futura.

Colunas atualizadas em `condicoes` (PATCH):
  rain_12h, wind_12h, rajada_12h, pop_12h, pico_3h
  veredicto_12h  — somente para UPGRADE (chuva ou rajada >= limiar, nunca rebaixa);
                   nunca em trilha SEM FAVORITO (sem modelo de solo, ver load_status_atual)
  fds_d1_rain/wind/rajada/pop/temp/temp_min
  fds_d2_rain/wind/rajada/pop/temp/temp_min
  fds_d3_rain/wind/rajada/pop/temp/temp_min

rajada_12h/fds_d*_rajada alimentam a detecção antecipada de tempestade (rajada
>=40km/h alerta, >=50km/h tempestade — mesmos limiares do pipeline completo):
como este job roda a cada 4 horas (vs. 1-2x/dia do pipeline completo), é o
mecanismo de early-warning mais rápido para vento iminente.

Unidades gravadas iguais às do pipeline completo: vento (wind) em m/s,
rajada em km/h. O frontend converte wind × 3.6 para exibir km/h.

Tabela `previsao_blocos`: DELETE + INSERT (4 blocos de 6h por trilha).

Fonte da previsão horária (métricas 12h, pico 48h, veredicto_12h, blocos 24h):
  · OWM One Call 3.0 — só nas horas BRT de OWM_HORAS_BRT (padrão 2,6,10,14,18,22).
  · Open-Meteo (batch que já é baixado para o D+3) — nas demais horas, quando o
    OWM falha para um grupo, ou depois de um 429 (cota esgotada: o OWM não é mais
    consultado no resto da execução). Ver om_para_hourly_owm().
  · WeatherAPI (forecast.json, 3 dias, 1 chamada por grupo) — reserva do OM: grupos que
    ficaram sem o batch do OM (26/12/2026). Convertida para o formato do batch do OM
    (weatherapi_para_om), então D+1/D+2/D+3 e as métricas de 12h saem pelas mesmas funções.
  Nenhuma consulta é repetida: no primeiro erro entra a fonte seguinte (26/12/2026).
  Se as três falham para algum grupo, grava o que deu certo e termina com exit 1.

Cards D+1 a D+3 (fds_d*): OWM (só dia com as 24h) → OM/WeatherAPI → MET Norway (27/12/2026,
fetch_metno_dias, 1 chamada por grupo que ficou sem algum dia: com a WeatherAPI falta o D+3,
com só o OWM falta o D+2; grátis e sem chave). O primeiro erro desliga a fonte no resto da execução. Dia sem
nenhuma fonte tem os números gravados como nulos (patch_fds): o app data os cards a partir de
hoje, e os da rodada anterior podiam ser de outro dia. O fds_d*_veredicto é do pipeline.

Grupos sem trilha favoritada não usam o OWM (26/12/2026, grupos_com_favorito): a previsão
deles vem do Open-Meteo. Trilha sem favorito no grupo de uma monitorada recebe a mesma
previsão da monitorada.

APIs por execução (165 trilhas, 96 grupos em 27/12/2026, 34 com favorita):
  Open-Meteo forecast batch : 1 chamada (gratuita)
  OWM onecall               : 33 chamadas (só grupos com favorita), só 6x/dia (198/dia).
                              Somado ao pipeline completo (121 por rodada) fica em
                              ~325–446/dia, abaixo do limite de 1.000/dia (api_limits).
                              Se a leitura de favoritos falhar, volta a 96 por rodada.
                              Conta completa no CLAUDE.md ("Quota de API OWM").
  MET Norway (sem chave)    : 0 com o OM no ar; 1 por grupo que ficou sem algum dia D+N
                              (OM fora), parando no primeiro erro.
Agendamento: a cada 4 horas a partir das 10h (02h, 06h, 10h, 14h, 18h e 22h BRT) pelo
cron-job.org desde 27/12/2026 (antes 00h/04h/…/20h, desde 24/12/2026), então hoje toda execução cai numa hora de OWM_HORAS_BRT. Antes rodava 24x/dia
com OWM em toda execução (commit 8578441) → ~2.400 chamadas/dia e 429 a partir de ~1.000.
Se voltar a rodar de hora em hora, OWM_HORAS_BRT segura o consumo nos mesmos 198/dia.

Para remover: delete este arquivo e .github/workflows/mtb-forecast-hourly.yml.
"""

import os
import sys
import json
import time
import urllib.request
import urllib.error
from datetime import datetime, timedelta, timezone

import mtb_regras_previsao as _regras
import mtb_grupo_clima as _grupo_clima

# ── Configuração ─────────────────────────────────────────────────────────────
SUPABASE_URL = os.getenv("SUPABASE_URL", "https://eydlkvrjopffyqpdstzh.supabase.co")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")
OWM_KEY      = os.getenv("OPENWEATHER_KEY", "")
WEATHERAPI_KEY = os.getenv("WEATHERAPI_KEY", "")

BRT = timezone(timedelta(hours=-3))


def _parse_horas(valor: str) -> frozenset[int]:
    horas = set()
    for parte in (valor or "").split(","):
        parte = parte.strip()
        if parte.isdigit() and 0 <= int(parte) <= 23:
            horas.add(int(parte))
    return frozenset(horas)


# Horas BRT em que o OWM é consultado. Nas demais o job usa só o Open-Meteo.
# 6 rodadas × ~95 grupos ≈ 570 chamadas/dia (limite One Call 3.0: 1.000/dia).
OWM_HORAS_BRT = _parse_horas(os.getenv("OWM_HORAS_BRT", "2,6,10,14,18,22"))

# Mínimo de horas futuras no OM para ele servir de fonte (métricas 12h + blocos 24h).
_OM_MIN_HORAS = 24


# ── Supabase helpers ─────────────────────────────────────────────────────────
def _sb_headers():
    return {
        "apikey":        SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type":  "application/json",
    }


def _sb_get(path_qs: str):
    req = urllib.request.Request(
        f"{SUPABASE_URL}/rest/v1/{path_qs}",
        headers=_sb_headers(),
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def _sb_patch(table: str, filter_qs: str, payload: dict):
    req = urllib.request.Request(
        f"{SUPABASE_URL}/rest/v1/{table}?{filter_qs}",
        data=json.dumps(payload).encode(),
        headers={**_sb_headers(), "Prefer": "return=minimal"},
    )
    req.get_method = lambda: "PATCH"
    with urllib.request.urlopen(req, timeout=10):
        pass


def _sb_delete(table: str, filter_qs: str):
    req = urllib.request.Request(
        f"{SUPABASE_URL}/rest/v1/{table}?{filter_qs}",
        headers=_sb_headers(),
    )
    req.get_method = lambda: "DELETE"
    try:
        with urllib.request.urlopen(req, timeout=10):
            pass
    except Exception:
        pass


def _sb_insert(table: str, rows: list):
    req = urllib.request.Request(
        f"{SUPABASE_URL}/rest/v1/{table}",
        data=json.dumps(rows).encode(),
        headers={**_sb_headers(), "Prefer": "return=minimal"},
    )
    with urllib.request.urlopen(req, timeout=10):
        pass


# ── Carregar trilhas ──────────────────────────────────────────────────────────
def load_trails() -> list[dict]:
    rows = _sb_get(
        "trilhas"
        "?select=id,name,lat,lon,solo_type,exposicao,altitude_m,trail_type,regiao,"
        "desnivel_m,extensao_km,bioma,localidades(cidade,localidade)"
        "&aprovada=eq.true&order=name.asc"
    )
    trails = []
    for row in rows:
        loc = row.get("localidades") or {}
        if isinstance(loc, list):
            loc = loc[0] if loc else {}
        trails.append({
            "supabase_id": row["id"],
            "name":        row["name"],
            "lat":         float(row["lat"]),
            "lon":         float(row["lon"]),
            "solo_type":   row.get("solo_type", "terra"),
            "exposicao":   row.get("exposicao", "parcial"),
            "altitude_m":  int(row.get("altitude_m") or 900),
            "trail_type":  row.get("trail_type", "natural"),
            "regiao":      row.get("regiao"),
        })
    # Grupo de clima por distância, com todas as trilhas aprovadas (o mesmo do pipeline)
    _grupo_clima.aplicar(trails, campo_id="supabase_id")
    print(f"[Forecast-only] {len(trails)} trilha(s) carregada(s)")
    return trails


def load_status_atual() -> dict[str, dict]:
    """trilha_id → {"status": aderencia_status, "v12h": veredicto_12h} em condicoes.

    Trilhas 'SEM FAVORITO' não passam pelo modelo de solo: o pipeline completo grava
    um texto de espera no veredicto_12h. Este job não pode sobrescrever esse texto
    com um veredicto de chuva/vento — o frontend mostra o pior entre 12h e 48h e a
    trilha apareceria como 'MELHOR ESPERAR'/'Veja os alertas' sem dado de solo.
    O veredicto_12h atual serve para nunca rebaixar (ver deve_gravar_veredicto_12h).
    """
    rows = _sb_get("condicoes?select=trilha_id,aderencia_status,veredicto_12h")
    return {
        r["trilha_id"]: {
            "status": r.get("aderencia_status") or "",
            "v12h":   r.get("veredicto_12h") or "",
        }
        for r in rows
    }


def load_ids_com_favorito() -> set[str] | None:
    """trilha_id com ao menos 1 favorito. None se a leitura falhar: aí todos os grupos
    ficam elegíveis ao OWM, como antes (nunca piora a previsão por erro de leitura)."""
    try:
        rows = _sb_get("favoritos?select=trilha_id")
    except Exception as exc:
        print(f"[Forecast-only] favoritos: leitura falhou ({type(exc).__name__}) — OWM em todos os grupos")
        return None
    return {r["trilha_id"] for r in rows if r.get("trilha_id")}


def grupos_com_favorito(trails: list[dict], ids_fav: set[str] | None) -> frozenset[str] | None:
    """local_key dos grupos com ao menos uma trilha favoritada (26/12/2026).

    Só esses grupos gastam cota do OWM. Grupo só com trilhas sem favorito usa o Open-Meteo
    (gratuito): a trilha sem monitoramento mostra só o clima, sem modelo de solo, e a
    previsão do OM basta. Trilha sem favorito no MESMO grupo de uma monitorada recebe a
    mesma previsão dela (o grupo é calculado uma vez). None = sem filtro (todos)."""
    if ids_fav is None:
        return None
    return frozenset(t["local_key"] for t in trails
                     if t.get("local_key") and t["supabase_id"] in ids_fav)


def _gravidade_veredicto(v: str | None) -> int:
    """Mesma prioridade do frontend: ESPERAR/EVITAR > ALERTA > resto."""
    u = (v or "").upper()
    if "ESPERAR" in u or "EVITAR" in u:
        return 2
    if "ALERTA" in u:
        return 1
    return 0


def deve_gravar_veredicto_12h(novo: str | None, atual: dict | None) -> bool:
    """Só grava UPGRADE, e só em trilha com modelo de solo.

    - novo None (chuva/vento abaixo dos limiares) → nunca grava;
    - trilha sem linha em condicoes ou 'SEM FAVORITO' → nunca grava;
    - novo menos grave ou igual ao atual → não grava (não rebaixa um 'MELHOR ESPERAR'
      do pipeline completo para 'Veja os alertas').
    """
    if not novo or not atual:
        return False
    st = atual.get("status") or ""
    if not st or st == "SEM FAVORITO":
        return False
    return _gravidade_veredicto(novo) > _gravidade_veredicto(atual.get("v12h"))


# ── Open-Meteo forecast batch (1 chamada) ────────────────────────────────────
def fetch_om_forecast_batch(grupos: dict) -> dict:
    """
    Retorna dict: local_key → {times, precips, winds, pops, temps}
    Resposta com 1 coord = objeto; 2+ = lista — normaliza para lista.
    """
    keys  = list(grupos.keys())
    lat_s = ",".join(str(_grupo_clima.coord_clima(grupos[k])[0]) for k in keys)
    lon_s = ",".join(str(_grupo_clima.coord_clima(grupos[k])[1]) for k in keys)

    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat_s}&longitude={lon_s}"
        "&hourly=precipitation,windspeed_10m,windgusts_10m,precipitation_probability,temperature_2m"
        "&forecast_days=4&timezone=America%2FSao_Paulo"
    )

    try:  # sem nova tentativa: no primeiro erro entra a WeatherAPI por grupo
        with urllib.request.urlopen(url, timeout=60) as r:
            raw = json.loads(r.read())
    except Exception as exc:
        print(f"  [OM batch] Falha: {exc} — WeatherAPI por grupo como reserva")
        return {}

    items = raw if isinstance(raw, list) else [raw]
    result = {}
    for lk, item in zip(keys, items):
        h = item.get("hourly", {})
        result[lk] = {
            "times":   h.get("time", []),
            "precips": h.get("precipitation", []),
            "winds":   h.get("windspeed_10m", []),
            "rajadas":   h.get("windgusts_10m", []),
            "pops":    h.get("precipitation_probability", []),
            "temps":   h.get("temperature_2m", []),
        }
    print(f"  [OM batch forecast] OK — {len(result)} grupo(s)")
    return result


# ── WeatherAPI (reserva do OM) ───────────────────────────────────────────────
def weatherapi_para_om(corpo: dict) -> dict:
    """forecast.json da WeatherAPI → mesmo formato do batch do OM (horário BRT sem offset,
    vento e rajada em km/h, pop 0–100), para om_para_hourly_owm e compute_fds_om servirem
    sem mudança. O horário vem do `time_epoch` (o `time` é no fuso do local)."""
    r = {k: [] for k in ("times", "precips", "winds", "rajadas", "pops", "temps")}
    for dia in (corpo.get("forecast") or {}).get("forecastday") or []:
        for h in dia.get("hour") or []:
            if h.get("time_epoch") is None:
                continue
            r["times"].append(datetime.fromtimestamp(h["time_epoch"], BRT).strftime("%Y-%m-%dT%H:%M"))
            r["precips"].append(h.get("precip_mm"))
            r["winds"].append(h.get("wind_kph"))
            r["rajadas"].append(h.get("gust_kph"))
            r["pops"].append(h.get("chance_of_rain"))
            r["temps"].append(h.get("temp_c"))
    return r


def fetch_weatherapi_grupos(grupos: dict, faltando: list) -> dict:
    """Previsão da WeatherAPI para os grupos sem OM. 1 chamada por grupo, sem nova tentativa.
    Devolve local_key → dados no formato do batch do OM (só os que responderam)."""
    if not WEATHERAPI_KEY or not faltando:
        if faltando:
            print("  [WeatherAPI] WEATHERAPI_KEY ausente — sem reserva para o OM")
        return {}
    res, erro = {}, None
    for lk in faltando:
        g_lat, g_lon = _grupo_clima.coord_clima(grupos[lk])
        url = ("https://api.weatherapi.com/v1/forecast.json"
               f"?key={WEATHERAPI_KEY}&q={g_lat},{g_lon}&days=3&aqi=no&alerts=no")
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                res[lk] = weatherapi_para_om(json.loads(r.read()))
        except Exception as exc:  # a chave nunca vai para o log (só o tipo/status)
            erro = getattr(exc, "code", None) or type(exc).__name__
    print(f"  [WeatherAPI] reserva do OM: {len(res)} de {len(faltando)} grupo(s)"
          + (f" (falha: {erro})" if erro else ""))
    return res


# ── MET Norway (reserva dos dias D+1 a D+3) ──────────────────────────────────
# A WeatherAPI do plano grátis traz só hoje, D+1 e D+2, e o One Call do OWM nunca cobre o D+2
# inteiro. Grupo que fica sem algum desses dias (o OM falhou) busca os dias no MET Norway
# (Locationforecast 2.0, serviço meteorológico público da Noruega, base ECMWF, ~9 dias, grátis e
# sem chave). Sem isso, o card ficava com os números da rodada anterior e, depois da meia-noite,
# com os de outro dia (27/12/2026). Antes era o Windy, trocado porque a chave de teste do Windy
# devolve dados embaralhados e não deu para confirmar o plano da nossa.
# Os termos de uso exigem User-Agent com o nome do app e um contato.
_DIAS_FDS = ((1, "d1"), (2, "d2"), (3, "d3"))
METNO_URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
METNO_USER_AGENT = os.getenv("METNO_USER_AGENT", "MTBForecaster/1.0 https://mtbforecaster.com.br")


def _pop_estimado(pico_3h: float) -> int:
    """Sem probabilidade de chuva na fonte (o MET Norway não traz no Brasil): mesma estimativa
    do pipeline para o Windy (_fetch_windy_forecast)."""
    return min(90, max(20, round(pico_3h * 15))) if pico_3h > 0 else 0


def _chuva_por_hora_metno(ts: list) -> dict[datetime, float]:
    """Chuva hora a hora (início da hora, UTC). Passo de 1h usa `next_1_hours`; depois de ~60h a
    previsão vem em blocos de 6h, e o bloco é dividido igualmente entre as horas que ainda não
    têm valor (o que sobra depois das horas que o passo horário já cobriu)."""
    horas: dict[datetime, float] = {}
    for t in ts:
        n1 = ((t.get("data") or {}).get("next_1_hours") or {}).get("details") or {}
        if n1.get("precipitation_amount") is not None:
            horas.setdefault(_utc(t["time"]), max(float(n1["precipitation_amount"]), 0.0))
    for t in ts:
        n6 = ((t.get("data") or {}).get("next_6_hours") or {}).get("details") or {}
        if n6.get("precipitation_amount") is None:
            continue
        ini = _utc(t["time"])
        janela = [ini + timedelta(hours=k) for k in range(6)]
        livres = [h for h in janela if h not in horas]
        if not livres:
            continue
        resto = max(float(n6["precipitation_amount"]) - sum(horas.get(h, 0.0) for h in janela), 0.0)
        for h in livres:
            horas[h] = resto / len(livres)
    return horas


def _utc(iso: str) -> datetime:
    return datetime.strptime(iso[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


def metno_para_dias(data: dict, agora: datetime) -> dict:
    """Resposta do MET Norway (compact) → {d1, d2, d3} no formato de compute_fds_om.

    Dia BRT de 00h a 24h. Só entra dia com as 24 horas de chuva (mesma regra do OWM: dia
    incompleto fica de fora). Vento em m/s (média de 10 min nos horários do dia), temperatura dos
    horários do dia. Rajada e probabilidade de chuva não vêm no Brasil: rajada = None (o card
    fica sem ela) e pop estimado pelo pico de 3h."""
    ts = ((data or {}).get("properties") or {}).get("timeseries") or []
    chuva = _chuva_por_hora_metno(ts)
    hoje = agora.astimezone(BRT).replace(hour=0, minute=0, second=0, microsecond=0)
    res: dict = {}
    for offset, key in _DIAS_FDS:
        ini = hoje + timedelta(days=offset)
        horas_dia = [ini + timedelta(hours=k) for k in range(24)]
        if any(h not in chuva for h in horas_dia):
            continue
        ps = [chuva[h] for h in horas_dia]
        ws, tcs = [], []
        for t in ts:
            if not (ini <= _utc(t["time"]) < ini + timedelta(days=1)):
                continue
            det = ((t.get("data") or {}).get("instant") or {}).get("details") or {}
            if det.get("wind_speed") is not None:
                ws.append(float(det["wind_speed"]))
            if det.get("air_temperature") is not None:
                tcs.append(float(det["air_temperature"]))
        pico = max(sum(ps[i:i + 3]) for i in range(22))
        res[key] = {
            "rain":     round(sum(ps), 1),
            "wind":     round(max(ws), 1) if ws else None,       # m/s
            "rajada":   None,                                    # não vem no Brasil
            "pop":      _pop_estimado(pico),
            "temp_max": round(max(tcs)) if tcs else None,
            "temp_min": round(min(tcs)) if tcs else None,
        }
    return res


def fetch_metno_dias(grupos: dict, lks: list, agora: datetime) -> tuple[dict, int, int]:
    """Dias D+1..D+3 do MET Norway para os grupos em `lks`. 1 chamada por grupo; o primeiro erro
    desliga a fonte no resto da execução. Coordenadas com no máximo 4 casas (exigência da API).
    Devolve (local_key → {d1, d2, d3}, chamadas, falhas)."""
    if not lks:
        return {}, 0, 0
    res, chamadas, erro = {}, 0, None
    for lk in lks:
        g_lat, g_lon = _grupo_clima.coord_clima(grupos[lk])
        url = f"{METNO_URL}?lat={round(float(g_lat), 4)}&lon={round(float(g_lon), 4)}"
        chamadas += 1
        try:
            req = urllib.request.Request(url, headers={"User-Agent": METNO_USER_AGENT})
            with urllib.request.urlopen(req, timeout=20) as r:
                dias = metno_para_dias(json.loads(r.read()), agora)
        except Exception as exc:
            erro = getattr(exc, "code", None) or type(exc).__name__
            break
        if dias:
            res[lk] = dias
    print(f"  [MET Norway] dias D+1..D+3: {len(res)} de {len(lks)} grupo(s)"
          + (f" (falha: {erro}; MET Norway desligado no resto da execução)" if erro else ""))
    return res, chamadas, 1 if erro else 0


# ── OWM One Call 3.0 por grupo ───────────────────────────────────────────────
class OWMCotaEsgotada(Exception):
    """HTTP 429 do OWM: não repetir e parar de consultar no resto da execução."""

    def __init__(self, tentativas: int):
        super().__init__("OWM HTTP 429 — cota esgotada")
        self.tentativas = tentativas


def owm_hora_permitida(agora: datetime) -> bool:
    return agora.astimezone(BRT).hour in OWM_HORAS_BRT


def fetch_owm_onecall(lat: float, lon: float, _sleep=time.sleep) -> tuple[dict | None, int]:
    """Retorna (dados ou None, nº de requisições HTTP feitas).

    Uma tentativa só (26/12/2026): no primeiro erro o grupo usa o Open-Meteo / WeatherAPI.
    - 429 → levanta OWMCotaEsgotada (para de consultar no resto da execução);
    - qualquer outro erro → None.
    A chave nunca aparece em mensagem de erro (só o status/motivo). `_sleep` ficou por
    compatibilidade.
    """
    url = (
        "https://api.openweathermap.org/data/3.0/onecall"
        f"?lat={lat}&lon={lon}&appid={OWM_KEY}&units=metric&lang=pt_br"
        "&exclude=minutely,daily,alerts"
    )
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            return json.loads(r.read()), 1
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise OWMCotaEsgotada(1) from None
        motivo = f"HTTP {exc.code}"
    except (urllib.error.URLError, OSError, ValueError) as exc:
        motivo = type(exc).__name__
    print(f"  [OWM] falhou ({motivo}) — reserva assume")
    return None, 1


# ── Open-Meteo → formato horário do OWM ──────────────────────────────────────
def om_para_hourly_owm(om_data: dict | None, agora: datetime) -> list[dict]:
    """Converte o batch horário do OM para a lista `hourly` do OWM, a partir da hora
    atual, para reaproveitar compute_12h_metrics / compute_blocos_24h sem duplicar
    regra.

    - horários do OM: BRT sem offset ('2026-12-24T14:00'), começando às 00h de hoje
      → interpreta como BRT e descarta as horas anteriores à hora atual;
    - precipitação: campo `precipitation` (rain + showers + snow), nunca só `rain`;
      vai em rain.1h porque é o campo que _precip_hora() lê;
    - vento e rajada: OM em km/h → m/s (as funções de cálculo esperam m/s, igual ao OWM);
    - pop: OM 0–100 → 0–1;
    - None → 0 em chuva/vento/pop; temperatura None fica de fora (não vira 0 °C).
    Horas sem precipitação nem temperatura (fim do horizonte do modelo) são ignoradas.
    """
    if not om_data:
        return []
    times   = om_data.get("times")   or []
    precips = om_data.get("precips") or []
    winds   = om_data.get("winds")   or []
    rajadas = om_data.get("rajadas") or []
    pops    = om_data.get("pops")    or []
    temps   = om_data.get("temps")   or []

    def _v(arr, i):
        return arr[i] if i < len(arr) else None

    hora_atual = agora.astimezone(BRT).replace(minute=0, second=0, microsecond=0)
    hourly: list[dict] = []
    for i, t in enumerate(times):
        try:
            dt = datetime.strptime(t[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=BRT)
        except (TypeError, ValueError):
            continue
        if dt < hora_atual:
            continue
        p, w, g, pp, tc = _v(precips, i), _v(winds, i), _v(rajadas, i), _v(pops, i), _v(temps, i)
        if p is None and tc is None:
            continue
        h = {
            "dt":         int(dt.timestamp()),
            "rain":       {"1h": float(p or 0.0)},
            "wind_speed": float(w or 0.0) / 3.6,
            "wind_gust":  float(g or 0.0) / 3.6,
            "pop":        float(pp or 0.0) / 100.0,
        }
        if tc is not None:
            h["temp"] = float(tc)
        hourly.append(h)
    return hourly


# ── Cálculos de previsão ─────────────────────────────────────────────────────
def _precip_hora(h: dict) -> float:
    r = h.get("rain", {})
    if isinstance(r, dict):
        return r.get("1h", 0.0) or 0.0
    return 0.0


def compute_12h_metrics(hourly_oc: list) -> tuple[float, float, int, float, float, float]:
    """Retorna (rain_12h, wind_12h, pop_12h, pico_3h_48h, pico_12h, rajada_12h)."""
    h12 = hourly_oc[:12]
    h48 = hourly_oc[:48]

    prec_12 = [_precip_hora(h) for h in h12]
    prec_48 = [_precip_hora(h) for h in h48]
    wind_12 = [h.get("wind_speed", 0) or 0.0 for h in h12]
    rajada_12 = [h.get("wind_gust", 0) or 0.0 for h in h12]
    pop_12  = [h.get("pop", 0) or 0.0 for h in h12]

    rain_12h = round(sum(prec_12), 1)
    wind_12h = round(max(wind_12, default=0.0), 1)
    rajada_12h = round(max(rajada_12, default=0.0) * 3.6, 1)   # m/s → km/h
    pop_12h  = round(max(pop_12, default=0.0) * 100)
    pico_48  = round(max((sum(prec_48[i:i+3]) for i in range(max(1, len(prec_48)-2))),
                         default=0.0), 1)
    pico_12  = round(max((sum(prec_12[i:i+3]) for i in range(max(1, len(prec_12)-2))),
                         default=0.0), 1)
    return rain_12h, wind_12h, pop_12h, pico_48, pico_12, rajada_12h


def veredicto_12h_simples(rain_12h: float, pico_12h: float, rajada_12h: float = 0.0,
                          blocos_6h_mm: list | None = None) -> str | None:
    """
    Texto de veredicto só para UPGRADE (chuva ou rajada relevante nas próximas 12h). None
    quando nada dispara: evita rebaixar o veredicto do pipeline completo (solo + secagem).
    A regra é a mesma do pipeline (`_aplicar_override_chuva_futura`), em
    `mtb_regras_previsao.nivel_previsao_12h` (27/12/2026). Não reimplementar aqui.
    """
    nivel, _ = _regras.nivel_previsao_12h(rain_12h, pico_12h, rajada_12h, blocos_6h_mm)
    if nivel == _regras.ESPERAR:
        return "MELHOR ESPERAR"
    if nivel == _regras.ALERTA:
        return "DROP LIBERADO - Veja os alertas"
    return None


def compute_blocos_24h(hourly_oc: list, agora: datetime) -> list[dict]:
    """4 blocos de 6h a partir de agora (hourly do OWM ou do OM via om_para_hourly_owm)."""
    blocos = []
    for i in range(4):
        ini = agora + timedelta(hours=i * 6)
        fim = agora + timedelta(hours=(i + 1) * 6)
        horas = [
            h for h in hourly_oc
            if ini <= datetime.fromtimestamp(h["dt"], tz=BRT) < fim
        ]
        prec     = [_precip_hora(h) for h in horas]
        wind     = [h.get("wind_speed", 0) or 0.0 for h in horas]
        rajada     = [h.get("wind_gust", 0) or 0.0 for h in horas]
        pop      = [h.get("pop", 0) or 0.0 for h in horas]
        temps    = [h["temp"] for h in horas if h.get("temp") is not None]
        temp_med = round(sum(temps) / len(temps)) if temps else 0

        blocos.append({
            "label":    f"{ini.hour:02d}h→{fim.hour:02d}h",
            "rain_mm":  round(sum(prec), 1),
            "pop_max":  round(max(pop, default=0.0) * 100),
            "wind_max": round(max(wind, default=0.0), 1),
            "rajada_max": round(max(rajada, default=0.0) * 3.6, 1),
            "temp_med": temp_med,
        })
    return blocos


def compute_fds_owm(hourly_oc: list, agora: datetime) -> dict:
    """Computa d1/d2 a partir dos dados horários OWM (48h).
    Só devolve o dia que o OWM cobre por inteiro (24h): o One Call tem 48h, então D+2
    costuma vir só até a hora corrente (ex.: 00h–16h) e a chuva da tarde sumia. Dia
    incompleto fica de fora e o main usa compute_fds_om (mesma regra do pipeline completo)."""
    result: dict = {}
    for offset, key in [(1, "d1"), (2, "d2")]:
        alvo  = (agora + timedelta(days=offset)).strftime("%Y-%m-%d")
        horas = [
            h for h in hourly_oc
            if datetime.fromtimestamp(h["dt"], tz=BRT).strftime("%Y-%m-%d") == alvo
        ]
        if len(horas) < 24:
            continue
        prec = [_precip_hora(h) for h in horas]
        wind = [h.get("wind_speed", 0) or 0.0 for h in horas]
        rajada = [h.get("wind_gust", 0) or 0.0 for h in horas]
        pop  = [h.get("pop", 0) or 0.0 for h in horas]
        ts   = [h.get("temp", 0) or 0.0 for h in horas]
        result[key] = {
            "rain":     round(sum(prec), 1),
            "wind":     round(max(wind, default=0.0), 1),
            "rajada":     round(max(rajada, default=0.0) * 3.6, 1),   # m/s → km/h
            "pop":      round(max(pop, default=0.0) * 100),
            "temp_max": round(max(ts, default=0.0)),
            "temp_min": round(min(ts, default=0.0)),
        }
    return result


def compute_fds_om(om_data: dict, agora: datetime) -> dict:
    """Computa d1/d2/d3 a partir dos dados OM forecast (4 dias)."""
    times   = om_data.get("times", [])
    precips = om_data.get("precips", [])
    winds   = om_data.get("winds", [])
    rajadas   = om_data.get("rajadas", [])
    pops    = om_data.get("pops", [])
    temps   = om_data.get("temps", [])

    result: dict = {}
    for offset, key in [(1, "d1"), (2, "d2"), (3, "d3")]:
        alvo = (agora + timedelta(days=offset)).strftime("%Y-%m-%d")
        idxs = [i for i, t in enumerate(times) if t.startswith(alvo)]
        if not idxs:
            continue
        ps = [precips[i] or 0.0 for i in idxs if i < len(precips)]
        ws = [winds[i]   or 0.0 for i in idxs if i < len(winds)]
        gs = [rajadas[i]   or 0.0 for i in idxs if i < len(rajadas)]
        pp = [pops[i]    or 0.0 for i in idxs if i < len(pops)]
        ts = [temps[i]          for i in idxs if i < len(temps) and temps[i] is not None]
        result[key] = {
            "rain":     round(sum(ps), 1),
            # windspeed_10m do OM vem em km/h; fds_d*_wind é gravado em m/s (igual ao
            # pipeline completo e ao ramo OWM) — o frontend exibe wind × 3.6.
            "wind":     round(max(ws, default=0.0) / 3.6, 1),
            "rajada":     round(max(gs, default=0.0), 1),   # windgusts_10m do OM já vem em km/h
            "pop":      round(max(pp, default=0.0)),
            "temp_max": round(max(ts, default=0.0)) if ts else None,
            "temp_min": round(min(ts, default=0.0)) if ts else None,
        }
    return result


def montar_fds(hourly_oc: list, om: dict | None, fonte: str | None, agora: datetime,
               reserva: dict | None = None) -> dict:
    """{d1, d2, d3}: OWM (só quando é a fonte e o dia tem 24h) → OM/WeatherAPI → MET Norway.
    Dia sem nenhuma fonte = None."""
    fds_owm = compute_fds_owm(hourly_oc, agora) if hourly_oc and fonte == "owm" else {}
    fds_om  = compute_fds_om(om, agora) if om else {}
    reserva = reserva or {}
    return {k: fds_owm.get(k) or fds_om.get(k) or reserva.get(k) for _, k in _DIAS_FDS}


def dias_faltando(hourly_oc: list, om: dict | None, fonte: str | None, agora: datetime) -> list[str]:
    """Dias D+1..D+3 que o OWM e o OM/WeatherAPI não cobrem (candidatos ao MET Norway)."""
    return [k for k, d in montar_fds(hourly_oc, om, fonte, agora).items() if not d]


# Colunas de um card D+N (sem o veredicto, que é do pipeline completo)
_CAMPOS_FDS = (("rain", "rain"), ("wind", "wind"), ("rajada", "rajada"), ("pop", "pop"),
               ("temp_max", "temp"), ("temp_min", "temp_min"))


def patch_fds(fds: dict) -> dict:
    """Colunas fds_d*_ do PATCH: as 6 de cada dia, sempre. Dia sem fonte nenhuma, ou campo que a
    fonte não tem (a rajada no MET Norway), vira nulo: o app data os cards a partir de hoje, então
    os números da rodada anterior podiam ser de outro dia (27/12/2026)."""
    patch: dict = {}
    for _, dk in _DIAS_FDS:
        d = fds.get(dk) or {}
        for campo, coluna in _CAMPOS_FDS:
            patch[f"fds_{dk}_{coluna}"] = d.get(campo)
    return patch


# ── Escolha de fonte por grupo ───────────────────────────────────────────────
def escolher_fontes(grupos: dict, om_cache: dict, agora: datetime,
                    usar_owm: bool, fetch_owm=None, log_api=None,
                    pausa: float = 0.1, grupos_weatherapi=frozenset(),
                    grupos_owm: frozenset | None = None) -> tuple[dict, dict, bool]:
    """Para cada grupo: OWM (se usar_owm, a cota não acabou e o grupo está em grupos_owm)
    → OM (ou WeatherAPI, que entra no om_cache dos grupos sem OM) → nenhuma.
    grupos_owm None = todos os grupos podem usar o OWM.

    Retorna (hourly por grupo, fonte por grupo, cota_esgotada).
    fonte ∈ {"owm", "om", "weatherapi", None}; None = nenhuma serviu (exit 1 no main).
    """
    fetch_owm = fetch_owm or fetch_owm_onecall
    log_api = log_api or (lambda *a, **k: None)

    hourly_por_grupo: dict[str, list] = {}
    fonte_por_grupo: dict[str, str | None] = {}
    owm_ativo = usar_owm
    cota_esgotada = False

    for lk, grupo in grupos.items():
        hourly: list = []
        fonte = None

        if owm_ativo and (grupos_owm is None or lk in grupos_owm):
            try:
                data, tentativas = fetch_owm(*_grupo_clima.coord_clima(grupo))
            except OWMCotaEsgotada as exc:
                data, tentativas = None, exc.tentativas
                owm_ativo = False
                cota_esgotada = True
                print("  [OWM] HTTP 429 — cota esgotada; sem OWM no resto da execução, "
                      "usando Open-Meteo nos grupos restantes")
            ok_owm = bool(data and data.get("hourly"))
            log_api("openweathermap", "onecall_hourly", chamadas=tentativas,
                    sucesso=1 if ok_owm else 0, falhas=0 if ok_owm else 1)
            if ok_owm:
                hourly, fonte = data["hourly"], "owm"
            if pausa:
                time.sleep(pausa)

        if not fonte:
            conv = om_para_hourly_owm(om_cache.get(lk), agora)
            if len(conv) >= _OM_MIN_HORAS:
                hourly, fonte = conv, ("weatherapi" if lk in grupos_weatherapi else "om")

        hourly_por_grupo[lk] = hourly
        fonte_por_grupo[lk] = fonte

    return hourly_por_grupo, fonte_por_grupo, cota_esgotada


# ── Main ─────────────────────────────────────────────────────────────────────
def main() -> int:
    from mtb_api_logger import log_api, gravar_uso_api

    agora = datetime.now(BRT)
    print(f"[Forecast-only] {agora.strftime('%Y-%m-%d %H:%M BRT')} — iniciando")

    if not SUPABASE_KEY:
        raise RuntimeError("SUPABASE_SERVICE_KEY ausente")

    usar_owm = owm_hora_permitida(agora)
    if usar_owm and not OWM_KEY:
        print("[Forecast-only] AVISO: OPENWEATHER_KEY ausente — usando só Open-Meteo")
        usar_owm = False
    horas_owm = ",".join(str(h) for h in sorted(OWM_HORAS_BRT)) or "nenhuma"
    print(f"[Forecast-only] OWM nesta execução: {'sim' if usar_owm else 'não'} "
          f"(horas BRT com OWM: {horas_owm})")

    # 1. Trilhas aprovadas + estado atual (SEM FAVORITO e veredicto_12h para não rebaixar)
    trails = load_trails()
    status_atual = load_status_atual()

    # 2. Deduplica grupos de clima por local_key (ponto = centro do grupo, mtb_grupo_clima)
    grupos: dict[str, dict] = {}
    for t in trails:
        lk = t.get("local_key")
        if lk and lk not in grupos:
            grupos[lk] = t
    print(f"[Forecast-only] {len(grupos)} grupo(s) de clima")

    # 2b. OWM só para grupos com trilha favoritada; os outros usam o Open-Meteo (gratuito)
    grupos_owm = grupos_com_favorito(trails, load_ids_com_favorito())
    if grupos_owm is not None:
        print(f"[Forecast-only] Grupos com favorita (elegíveis ao OWM): {len(grupos_owm)} de {len(grupos)}")

    # 3. OM forecast batch — 1 chamada gratuita para todos os grupos
    om_cache = fetch_om_forecast_batch(grupos)
    log_api("open_meteo", "forecast_only_batch",
            sucesso=1 if om_cache else 0,
            falhas=0 if om_cache else 1)

    # 3b. Grupos sem OM (batch falhou ou veio incompleto): WeatherAPI no mesmo formato
    faltando = [lk for lk in grupos if not (om_cache.get(lk) or {}).get("times")]
    wa_cache = fetch_weatherapi_grupos(grupos, faltando)
    if faltando:
        log_api("weatherapi", "forecast_only_reserva", chamadas=len(faltando),
                sucesso=len(wa_cache), falhas=len(faltando) - len(wa_cache))
    om_cache = {**om_cache, **wa_cache}

    # 4. Fonte da previsão horária por grupo: OWM (horas permitidas) → OM/WeatherAPI
    hourly_por_grupo, fonte_por_grupo, cota_esgotada = escolher_fontes(
        grupos, om_cache, agora, usar_owm, log_api=log_api, grupos_weatherapi=frozenset(wa_cache),
        grupos_owm=grupos_owm)

    for lk, fonte in fonte_por_grupo.items():
        print(f"  [fonte] {lk}: {fonte or 'NENHUMA (OWM, OM e WeatherAPI falharam)'}")

    # 4b. Dias D+1..D+3 que o OWM/OM/WeatherAPI não cobrem (WeatherAPI = 3 dias, sem D+3;
    #     só OWM = sem D+2): MET Norway por grupo. Só grupos que serão gravados.
    sem_dias = [lk for lk in grupos
                if (hourly_por_grupo.get(lk) or om_cache.get(lk))
                and dias_faltando(hourly_por_grupo.get(lk) or [], om_cache.get(lk),
                                  fonte_por_grupo.get(lk), agora)]
    metno_por_grupo, n_metno, falhas_metno = fetch_metno_dias(grupos, sem_dias, agora)
    if n_metno:
        log_api("met_norway", "forecast_only_dias", chamadas=n_metno,
                sucesso=len(metno_por_grupo), falhas=falhas_metno)
    n_owm = sum(1 for f in fonte_por_grupo.values() if f == "owm")
    n_om  = sum(1 for f in fonte_por_grupo.values() if f == "om")
    n_wa  = sum(1 for f in fonte_por_grupo.values() if f == "weatherapi")
    sem_fonte = [lk for lk, f in fonte_por_grupo.items() if not f]
    print(f"[Forecast-only] Fontes: OWM={n_owm} · Open-Meteo={n_om} · WeatherAPI={n_wa} · "
          f"nenhuma={len(sem_fonte)} (de {len(grupos)} grupos)"
          + (" · OWM com cota esgotada (429)" if cota_esgotada else ""))

    gerado_em = agora.isoformat()
    ok = 0
    erros = 0

    # 5. Por trilha: calcular e persistir
    for trail in trails:
        lk  = trail.get("local_key")
        tid = trail["supabase_id"]

        om        = om_cache.get(lk)
        hourly_oc = hourly_por_grupo.get(lk) or []
        fonte     = fonte_por_grupo.get(lk)

        if not hourly_oc and not om:
            continue

        # ── métricas 12h, pico 48h, veredicto_12h e blocos (OWM ou OM) ──
        if hourly_oc:
            rain_12h, wind_12h, pop_12h, pico_3h, pico_12h, rajada_12h = compute_12h_metrics(hourly_oc)
            blocos = compute_blocos_24h(hourly_oc, agora)
            v12h   = veredicto_12h_simples(rain_12h, pico_12h, rajada_12h,
                                           [b["rain_mm"] for b in blocos])
        else:
            rain_12h = wind_12h = pop_12h = pico_3h = rajada_12h = None
            v12h = None
            blocos = []

        # ── FDS: OWM (dia com 24h) → OM/WeatherAPI → MET Norway; dia sem fonte vira nulo ──
        fds = montar_fds(hourly_oc, om, fonte, agora, metno_por_grupo.get(lk))

        # ── monta PATCH (somente colunas de previsão) ────────────────
        patch: dict = {}
        if rain_12h is not None: patch["rain_12h"]  = rain_12h
        if wind_12h is not None: patch["wind_12h"]  = wind_12h
        if rajada_12h is not None: patch["rajada_12h"]  = rajada_12h
        if pop_12h  is not None: patch["pop_12h"]   = pop_12h
        if pico_3h  is not None: patch["pico_3h"]   = pico_3h
        # nunca rebaixa; e só em trilha com modelo de solo (status existente e != SEM FAVORITO)
        if deve_gravar_veredicto_12h(v12h, status_atual.get(tid)):
            patch["veredicto_12h"] = v12h

        patch.update(patch_fds(fds))

        try:
            if patch:
                _sb_patch("condicoes", f"trilha_id=eq.{tid}", patch)

            # previsao_blocos: DELETE + INSERT (dados horários de 6 em 6h)
            if blocos:
                _sb_delete("previsao_blocos", f"trilha_id=eq.{tid}")
                _sb_insert("previsao_blocos", [
                    {
                        "trilha_id": tid,
                        "bloco":     i,
                        "label":     b["label"],
                        "rain_mm":   b["rain_mm"],
                        "wind_max":  b["wind_max"],
                        "rajada_max":  b["rajada_max"],
                        "pop_max":   b["pop_max"],
                        "temp_med":  b["temp_med"],
                        "gerado_em": gerado_em,
                    }
                    for i, b in enumerate(blocos[:4])
                ])
            ok += 1
        except Exception as exc:
            print(f"  [ERR] {trail['name']}: {exc}")
            erros += 1

    print(f"[Forecast-only] Concluído — {ok} OK / {erros} erro(s)")
    gravar_uso_api()

    if sem_fonte:
        print(f"[Forecast-only] ERRO: {len(sem_fonte)} grupo(s) sem previsão horária "
              f"(OWM e Open-Meteo falharam): {', '.join(sem_fonte)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
