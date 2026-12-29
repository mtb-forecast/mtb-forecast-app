"""
MTB Agent V6.4
- Email HTML com visual organizado para Gmail
- Cards por trilha, tabela D+1/D+2/D+3 com dados reais por dia, seções bem separadas
- Análise gerada pelo Claude AI
- Assunto: "Monitoramento de Trilhas para MTB — DD/MM/YYYY"

Alterações V5.24:
- Campo `bioma` lido do trilhas.csv (coluna opcional, ex: "Mata Atlântica")
- fator_tolerancia(): threshold mais conservador para biomas com instabilidade orográfica
  · Mata Atlântica + altitude >= 1200m + fechada → threshold mais conservador (era 600m até 28/12/2026)
  · Mata Atlântica demais casos → threshold 10% menor
  · Outros biomas → sem ajuste
- Badge 🌿 Mata Atlântica exibido no card quando bioma identificado
- threshold_solo_descansado() aceita trail= para aplicar fator de bioma

Alterações V5.23:
- One Call API 3.0 (OpenWeather) substitui /data/2.5/forecast como fonte principal
  · fetch_onecall(): previsão horária das próximas 48h (/data/3.0/onecall)
  · fetch_onecall_historico(): histórico real hora a hora 48h (/data/3.0/onecall/timemachine)
  · Duas chamadas timemachine por trilha (48h atrás e 24h atrás) — sem janela cega
  · Chuva da madrugada capturada integralmente ao rodar às 07:00 BRT
- Cascata de previsão: OpenWeather (primário) → Open-Meteo (fallback) → WeatherAPI (último recurso)
- pico_3h calculado com granularidade horária (48 pontos vs 16 anteriores)
- janela, horarios_chuva, resumo_12h e resumo_dia operando com dados horários
- Open-Meteo mantido para previsão (fallback) e vento histórico (rajadas)
- Cron ajustado para 07:00 BRT (0 10 * * *)

Alterações V5.22:
- Sazonalidade: thresholds de acúmulo efetivo derivados de ERA5-Land 30 anos (Climatempo)
- ENSO Nível 3: multiplicador sobre threshold sazonal via ONI NOAA (fetch_oni_atual)
- Card do email exibe fase ENSO, ONI e threshold em vigor por trilha
- Prompt Claude inclui fase ENSO para análise contextualizada

Alterações V5.21:
- Modelo de secagem do solo por decaimento exponencial
- fetch_openmeteo_historico() retorna dict com chuva_solo_mm, efetivo, ultima_chuva_h, meia_vida_h
- Tabela meia_vida_secagem (Supabase): taxa de secagem por (solo_type, exposicao)

Alterações V5.20:
- Badge automático "⛏ Quadrilátero Ferrífero" no card da trilha

Alterações V5.19:
- Novo solo_type "misto_mg"

Alterações V5.18:
- Novo solo_type "ferro"

Alterações V5.17:
- Calibração do fator de absorção para bikepark em mata fechada

Alterações V5.16:
- Título do card de cada trilha é agora um hiperlink clicável

Alterações V5.15:
- Histórico de vento das últimas 48h via média Open-Meteo + OpenWeather
- Alerta de árvores caídas no card da trilha

Alterações V5.14:
- Seção de doação via Pix entre o ranking e a tabela de previsão

Alterações V5.13:
- Envio segmentado por região

Alterações V5.12:
- Lista de BCC lida do arquivo emails.txt
- Nova regra de aderência/veredicto para bikepark saturado

Alterações V5.11:
- Novo campo opcional `desnivel_m` e `extensao_km`

Alterações V5.10:
- Novo tipo de solo "preto"
- trail_type simplificado para "natural" e "bikepark"
- Nomenclatura: GRIP PERFEITO / BOA ADERÊNCIA - ÚMIDO / BAIXA ADERÊNCIA
- Veredicto: DROP LIBERADO / DROP LIBERADO - Veja os alertas / MELHOR ESPERAR

Alterações V5.4:
- Histórico real de chuva das últimas 48h via Open-Meteo

Alterações V5.3:
- Integração com Open-Meteo como segunda fonte meteorológica

Correções V5.2.2:
- FIX: BCC funciona via envelope SMTP sem expor endereços no header
- FIX: renomeado import html para html_lib para evitar conflito com variável local

Remoção V6.5:
- Campo trail_drainage removido do modelo — drenagem já capturada por solo_type,
  exposicao, trail_type e inclinacao. Remoção evita dupla contagem de benefício.
"""

import os
import json
import math
import html as html_lib
import ssl
import urllib.request
import urllib.error
import urllib.parse
import time
import re
from datetime import datetime, timezone, timedelta, date
from mtb_api_logger import log_api as _log_api, gravar_uso_api as _gravar_uso_api
import mtb_chuva_metar as _metar
import mtb_regras_previsao as _regras
import mtb_grupo_clima as _grupo_clima
import mtb_metno as _metno

import sys  # noqa: E402
# Console do Windows (cp1252) não imprime emoji nem "⚠"/"→": o print levantava
# UnicodeEncodeError. Força UTF-8 na saída quando ela permite (no Actions já é).
for _fluxo in (sys.stdout, sys.stderr):
    if hasattr(_fluxo, "reconfigure"):
        try:
            _fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass


def _clat(trail: dict) -> float:
    """Latitude do ponto de previsão do grupo de clima (mtb_grupo_clima)."""
    return _grupo_clima.coord_clima(trail)[0]


def _clon(trail: dict) -> float:
    """Longitude do ponto de previsão do grupo de clima (mtb_grupo_clima)."""
    return _grupo_clima.coord_clima(trail)[1]

# SSL context reutilizável para chamadas Open-Meteo — evita renegociação a cada request
_SSL_CTX = ssl.create_default_context()


# Disjuntor do Open-Meteo (26/12/2026). O limite gratuito do OM é por IP, e os runners do
# GitHub dividem IP com outros usuários: na rodada de 26/12 12h, todas as chamadas deram 429
# sem consumo nosso, e as novas tentativas por trilha levaram a rodada a 18 min (normal ~5).
# Regra: nenhuma consulta ao OM é repetida (no primeiro erro entra a reserva) e o primeiro
# 429 desliga o OM no resto da execução. Mesma ideia do _OWM_COTA_ESGOTADA.
# Reservas: previsão → OWM (já é a principal); histórico de chuva/clima → WeatherAPI hora a
# hora (_weatherapi_hist_horario) → última condição gravada; vento → WeatherAPI; nowcast → sem.
_OM_INDISPONIVEL = False


class OMIndisponivel(Exception):
    """O Open-Meteo deu 429 nesta execução: as chamadas seguintes nem saem."""


def _om_urlopen(url: str, timeout: int = 20):
    """urlopen com SSL context explícito para api.open-meteo.com. 429 liga o disjuntor."""
    global _OM_INDISPONIVEL
    if _OM_INDISPONIVEL:
        raise OMIndisponivel("Open-Meteo desligado nesta execução (429 anterior)")
    try:
        return urllib.request.urlopen(url, timeout=timeout, context=_SSL_CTX)
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            _OM_INDISPONIVEL = True
            print("  [OM] HTTP 429 — limite do IP do runner; sem Open-Meteo no resto da execução "
                  "(reservas: OWM na previsão, WeatherAPI no histórico e no vento)")
        raise

TRAILS = []

OPENWEATHER_KEY  = os.getenv("OPENWEATHER_API_KEY")
ANTHROPIC_KEY    = os.getenv("ANTHROPIC_API_KEY")
DEEPSEEK_KEY     = os.getenv("DEEPSEEK_API_KEY")
GEMINI_KEY       = os.getenv("GEMINI_API_KEY")
GROQ_KEY         = os.getenv("GROQ_API_KEY")
DEBUG_MODEL      = os.getenv("DEBUG_MODEL", "false").lower() == "true"
WEATHERAPI_KEY   = os.getenv("WEATHERAPI_KEY", "")

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")

def _validar_env() -> None:
    obrigatorias = {
        "OPENWEATHER_API_KEY":  OPENWEATHER_KEY,
        "SUPABASE_URL":         SUPABASE_URL,
        "SUPABASE_SERVICE_KEY": SUPABASE_KEY,
    }
    faltando = [k for k, v in obrigatorias.items() if not v]
    if faltando:
        raise EnvironmentError(
            f"Variáveis de ambiente obrigatórias não definidas: {', '.join(faltando)}"
        )

BRT = timezone(timedelta(hours=-3))

# ---------------------------------------------------------------------------
# Sazonalidade e ENSO — V5.22
# ---------------------------------------------------------------------------

_CACHE_ONI: dict = {}  # {"oni": float, "ts": float} — TTL 24h (ONI muda mensalmente)

def fetch_oni_atual() -> float:
    if "oni" in _CACHE_ONI and (time.time() - _CACHE_ONI.get("ts", 0)) < 86400:
        return _CACHE_ONI["oni"]
    try:
        url = "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"
        req = urllib.request.Request(url, headers={"User-Agent": "MTBAgent/5.23"})
        with urllib.request.urlopen(req, timeout=15) as r:
            linhas = r.read().decode("utf-8").splitlines()

        # Camada 1: número de colunas no header (formato esperado: SEAS YR TOTAL ANOM = 4 cols)
        header = linhas[0].split() if linhas else []
        if len(header) != 4:
            print(f"[ENSO] AVISO formato: header com {len(header)} colunas (esperado 4): {linhas[0]!r}")

        oni_val = 0.0
        formato_ok = True
        for linha in reversed(linhas):
            partes = linha.split()
            if len(partes) >= 4:
                try:
                    sst   = float(partes[2])  # col 2 = TOTAL (SST absoluto, ~20-32°C)
                    anom  = float(partes[3])  # col 3 = ANOM  (anomalia ONI, -4 a +4)
                except ValueError:
                    continue

                # Camada 2: SST fora de 20-32°C indica coluna errada
                if not (20.0 <= sst <= 32.0):
                    print(f"[ENSO] AVISO formato: partes[2]={sst} fora de 20-32°C (esperado SST) — arquivo pode ter mudado de formato")
                    formato_ok = False
                    break

                # Camada 3: anomalia ONI fora de -4 a +4 indica coluna errada
                if not (-4.0 <= anom <= 4.0):
                    print(f"[ENSO] AVISO formato: partes[3]={anom} fora de -4..+4 (esperado anomalia ONI) — arquivo pode ter mudado de formato")
                    formato_ok = False
                    break

                oni_val = anom
                break

        if not formato_ok:
            print("[ENSO] Formato inesperado — usando neutro (0.0). Verifique oni.ascii.txt manualmente.")

        _CACHE_ONI["oni"] = oni_val
        _CACHE_ONI["ts"]  = time.time()
        _log_api("noaa", "oni_ascii", sucesso=1)
        return oni_val
    except Exception as exc:
        print(f"[ENSO] Falha ao buscar ONI: {exc} — usando neutro (0.0)")
        _log_api("noaa", "oni_ascii", sucesso=0, falhas=1)
        _CACHE_ONI["oni"] = 0.0
        _CACHE_ONI["ts"]  = time.time()
        return 0.0


def classificar_enso(oni: float) -> dict:
    _FASE_DISPLAY = {
        "el_nino_forte": "El Niño Forte",
        "el_nino":       "El Niño",
        "neutro":        "ENSO Neutro",
        "la_nina":       "La Niña",
        "la_nina_forte": "La Niña Forte",
    }
    for cfg in _carregar_enso_config():
        min_v = cfg.get("oni_min")
        max_v = cfg.get("oni_max")
        if min_v is not None and max_v is not None:
            # Fases El Niño (min_v >= 0): lower inclusivo, upper exclusivo
            # Fases La Niña (min_v < 0):  lower exclusivo, upper inclusivo
            match = (min_v <= oni < max_v) if min_v >= 0 else (min_v < oni <= max_v)
        elif min_v is not None:
            match = oni >= min_v          # el_nino_forte: sem limite superior
        else:
            match = max_v is not None and oni <= max_v  # la_nina_forte: sem limite inferior
        if match:
            return {
                "fase":     _FASE_DISPLAY.get(cfg["fase"], cfg["fase"]),
                "fase_raw": cfg["fase"],
                "oni":      oni,
                "mult":     cfg["multiplicador"],
                "emoji":    cfg["emoji"],
            }
    return {"fase": "ENSO Neutro", "fase_raw": "neutro", "oni": oni, "mult": 1.00, "emoji": "⚪"}


# Mapeamento UF → macro-região geográfica brasileira
_UF_MACRO_REGIAO: dict[str, str] = {
    "SP": "SUDESTE", "MG": "SUDESTE", "RJ": "SUDESTE", "ES": "SUDESTE",
    "PR": "SUL",     "SC": "SUL",     "RS": "SUL",
    "MS": "CENTRO-OESTE", "MT": "CENTRO-OESTE", "GO": "CENTRO-OESTE", "DF": "CENTRO-OESTE",
    "BA": "NORDESTE", "SE": "NORDESTE", "AL": "NORDESTE", "PE": "NORDESTE",
    "PB": "NORDESTE", "RN": "NORDESTE", "CE": "NORDESTE", "PI": "NORDESTE", "MA": "NORDESTE",
    "PA": "NORTE",    "AM": "NORTE",    "AC": "NORTE",    "RO": "NORTE",
    "RR": "NORTE",    "AP": "NORTE",    "TO": "NORTE",
}


def _macro_regiao(uf: str) -> str:
    """Converte UF (ex: 'SC') para macro-região (ex: 'SUL'). Retorna 'DEFAULT' se desconhecida."""
    return _UF_MACRO_REGIAO.get((uf or "").upper().strip(), "DEFAULT")


def _enso_mult_regional(enso: dict, uf: str) -> float:
    """Retorna multiplicador ENSO para a macro-região da UF. Fallback: enso['mult'] global."""
    if not uf:
        return enso["mult"]
    tabela = _carregar_enso_regional_mult()
    fase_raw  = enso.get("fase_raw", "neutro")
    macro_reg = _macro_regiao(uf)
    return tabela.get((fase_raw, macro_reg), enso["mult"])


def _threshold_tabela(uf: str, tabela_sb: dict) -> dict:
    """Lookup em cascata: UF específica → macro-região → DEFAULT."""
    macro = _macro_regiao(uf)
    return (
        tabela_sb.get(uf) or
        tabela_sb.get(macro) or
        tabela_sb.get("DEFAULT", {})
    )


def threshold_solo_descansado(mes: int, enso: dict, trail: dict = None) -> float:
    """Threshold dinâmico: sazonalidade × ENSO regional × microclima de bioma."""
    uf = ((trail or {}).get("regiao") or "").upper()
    tabela_sb = _carregar_threshold_sazonal()
    tabela = _threshold_tabela(uf, tabela_sb)
    base, _ = tabela.get(mes, (5.0, 10.0))
    valor = base * _enso_mult_regional(enso, uf)
    if trail is not None:
        valor *= fator_tolerancia(trail)
    return round(valor, 1)


def threshold_bikepark_saturado(mes: int, enso: dict, trail: dict = None) -> float:
    uf = ((trail or {}).get("regiao") or "").upper()
    tabela_sb = _carregar_threshold_sazonal()
    tabela = _threshold_tabela(uf, tabela_sb)
    _, sat = tabela.get(mes, (5.0, 10.0))
    valor = sat * _enso_mult_regional(enso, uf)
    if trail is not None:
        valor *= fator_tolerancia(trail)
    return round(valor, 1)


_BIKEPARK_MIN_NORM_BUFFER = 1.5  # bikepark sempre ganha ≥1.5mm normalizado acima do threshold de BAIXA (7.0)
_BAIXA_NORM_THRESHOLD    = 7.0  # ef_min de BAIXA ADERÊNCIA na tabela aderencia_thresholds

def _bikepark_saturado(trail: dict, acumulo_ef: float, ef_normalizado: float,
                       mes: int = None, enso: dict = None) -> bool:
    if mes is None:
        mes = datetime.now(timezone(timedelta(hours=-3))).month
    if enso is None:
        enso = {"mult": 1.0, "fase": "ENSO Neutro"}
    limite = threshold_bikepark_saturado(mes, enso, trail)  # sat × fator_tol
    # Garante buffer mínimo: mesmo em biomas muito conservadores (fator_tol=0.5),
    # o bikepark retém alguma vantagem de drenagem acima do threshold de BAIXA.
    # Para biomas menos conservadores, o threshold sazonal (maior) prevalece.
    limite = max(limite, _BAIXA_NORM_THRESHOLD + _BIKEPARK_MIN_NORM_BUFFER)
    return (
        trail.get("trail_type") == "bikepark"
        and ef_normalizado > limite
    )

def calcular_inclinacao(trail: dict) -> float | None:
    d = trail.get("desnivel_m")
    e = trail.get("extensao_km")
    if d is not None and e is not None and e > 0:
        return round((d / (e * 1000)) * 100, 1)
    return None

def proximos_dias() -> dict:
    hoje = datetime.now(BRT).date()
    d1   = hoje + timedelta(1)
    d2   = hoje + timedelta(2)
    d3   = hoje + timedelta(3)
    dias_semana = {0: "Seg", 1: "Ter", 2: "Qua", 3: "Qui", 4: "Sex", 5: "Sáb", 6: "Dom"}
    return {
        "d1": d1, "d1_label": f"{dias_semana[d1.weekday()]} {d1.strftime('%d/%m')}",
        "d2": d2, "d2_label": f"{dias_semana[d2.weekday()]} {d2.strftime('%d/%m')}",
        "d3": d3, "d3_label": f"{dias_semana[d3.weekday()]} {d3.strftime('%d/%m')}",
    }

# ---------------------------------------------------------------------------
# WeatherAPI.com — fallback para OW onecall e day_summary
# ---------------------------------------------------------------------------

def _fetch_weatherapi_forecast_as_ow(trail: dict) -> dict | None:
    """Busca WeatherAPI forecast.json e normaliza para formato OW hourly (48h)."""
    if not WEATHERAPI_KEY:
        return None
    url = (
        f"https://api.weatherapi.com/v1/forecast.json"
        f"?key={WEATHERAPI_KEY}&q={_clat(trail)},{_clon(trail)}&days=2&aqi=no"
    )
    try:  # 1 tentativa: depois da WeatherAPI ainda vem o MET Norway
        with urllib.request.urlopen(url, timeout=20) as r:
            data = json.loads(r.read().decode("utf-8"))
        hourly = []
        for day in data.get("forecast", {}).get("forecastday", []):
            for h in day.get("hour", []):
                hourly.append({
                    "temp":       h.get("temp_c", 0.0),
                    "rain":       {"1h": h.get("precip_mm", 0.0)},
                    "wind_speed": round(h.get("wind_kph", 0.0) / 3.6, 2),
                    "wind_gust":  round(h.get("gust_kph", 0.0) / 3.6, 2),
                    "pop":        h.get("chance_of_rain", 0) / 100.0,
                })
        _log_api("weatherapi", "forecast", sucesso=1)
        return {"hourly": hourly}
    except Exception as exc:
        _log_api("weatherapi", "forecast", sucesso=0, falhas=1)
        print(f"  [WeatherAPI forecast] Falha para {trail['name']}: {exc}")
        return None


_CACHE_WA_HIST: dict = {}  # local_key → série horária da WeatherAPI (ou None se falhou)


def _wa_horas_para_serie(dias: list, agora: datetime) -> dict:
    """Horas do history.json da WeatherAPI → série no formato do histórico do OM
    (horário BRT "AAAA-MM-DDTHH:00", de anteontem 00h até a hora corrente).
    O horário vem do `time_epoch` (o `time` é no fuso do local). Vento em km/h, como o OM."""
    agora_str = agora.strftime("%Y-%m-%dT%H:00")
    inicio = (agora - timedelta(days=2)).strftime("%Y-%m-%dT00:00")
    serie = {k: [] for k in ("times", "precip", "temp", "humidity", "clouds", "wind_speed", "gust", "dew_point")}
    vistos = set()
    for dia in dias:
        for h in dia.get("hour") or []:
            if h.get("time_epoch") is None:
                continue
            t = datetime.fromtimestamp(h["time_epoch"], BRT).strftime("%Y-%m-%dT%H:00")
            if t < inicio or t > agora_str or t in vistos:
                continue
            vistos.add(t)
            serie["times"].append(t)
            serie["precip"].append(h.get("precip_mm"))
            serie["temp"].append(h.get("temp_c"))
            serie["humidity"].append(h.get("humidity"))
            serie["clouds"].append(h.get("cloud"))
            serie["wind_speed"].append(h.get("wind_kph"))
            serie["gust"].append(h.get("gust_kph"))
            serie["dew_point"].append(h.get("dewpoint_c"))
    ordem = sorted(range(len(serie["times"])), key=lambda i: serie["times"][i])
    return {k: [v[i] for i in ordem] for k, v in serie.items()}


def _weatherapi_hist_horario(trail: dict) -> dict | None:
    """Reserva do histórico do Open-Meteo (26/12/2026): chuva, temperatura, umidade, nuvens e
    vento hora a hora pela WeatherAPI (history.json de anteontem, ontem e hoje). Uma consulta
    por grupo de clima, guardada em cache; falha também fica no cache (não repete).
    Limitação: as horas de hoje que ainda não passaram vêm da previsão e são cortadas aqui."""
    lk = trail.get("local_key")
    if lk and lk in _CACHE_WA_HIST:
        return _CACHE_WA_HIST[lk]
    resultado = None
    if WEATHERAPI_KEY:
        agora = datetime.now(BRT)
        dias = []
        try:
            for delta in (2, 1, 0):
                d = (agora - timedelta(days=delta)).strftime("%Y-%m-%d")
                url = (f"https://api.weatherapi.com/v1/history.json"
                       f"?key={WEATHERAPI_KEY}&q={_clat(trail)},{_clon(trail)}&dt={d}&aqi=no")
                with urllib.request.urlopen(url, timeout=20) as r:
                    dias += (json.loads(r.read().decode("utf-8")).get("forecast") or {}).get("forecastday") or []
            resultado = _wa_horas_para_serie(dias, agora)
            _log_api("weatherapi", "history_horario", sucesso=1)
        except Exception as exc:
            _log_api("weatherapi", "history_horario", sucesso=0, falhas=1)
            print(f"  [WeatherAPI hist] Falha para {trail['name']}: {exc}")
            resultado = None
    else:
        print("  [WeatherAPI hist] WEATHERAPI_KEY ausente — sem reserva hora a hora")
    if lk:
        _CACHE_WA_HIST[lk] = resultado
    return resultado


def _fetch_weatherapi_precip_dia(trail: dict, date_str: str) -> float:
    """Retorna precipitação total (mm) do dia via WeatherAPI history.json."""
    if not WEATHERAPI_KEY:
        return 0.0
    url = (
        f"https://api.weatherapi.com/v1/history.json"
        f"?key={WEATHERAPI_KEY}&q={_clat(trail)},{_clon(trail)}&dt={date_str}&aqi=no"
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                data = json.loads(r.read().decode("utf-8"))
            mm = float(
                data.get("forecast", {})
                    .get("forecastday", [{}])[0]
                    .get("day", {})
                    .get("totalprecip_mm", 0.0) or 0.0
            )
            _log_api("weatherapi", "history", sucesso=1)
            print(f"  [WeatherAPI history] {trail['name']} {date_str}: {mm:.1f}mm (fallback OW)")
            return mm
        except Exception as exc:
            if attempt == 2:
                _log_api("weatherapi", "history", sucesso=0, falhas=1)
                print(f"  [WeatherAPI history] Falha {date_str} para {trail['name']}: {exc}")
                return 0.0
            time.sleep(2 ** attempt)
    return 0.0


# ---------------------------------------------------------------------------
# MET Norway — reserva 4 da previsão (27/12/2026, no lugar do Windy)
# Locationforecast 2.0 `compact`, grátis e sem chave (leitura em mtb_metno.py). A chave de teste do
# Windy devolve dados embaralhados, e não deu para confirmar o plano da nossa. No Brasil não há
# rajada nem probabilidade de chuva: rajada fica de fora (o veredicto não vê rajada prevista nessa
# reserva, só o vento médio) e a probabilidade é estimada pelo pico de 3h.
# Uma consulta por ponto do grupo de clima (cache); 2 tentativas por ser a última fonte da cadeia,
# e a falha desliga o MET Norway no resto da execução.
# ---------------------------------------------------------------------------
_CACHE_METNO: dict = {}      # (lat, lon) do grupo → resumo de 24/48h (ou None)
_METNO_FORA = False


def _fetch_metno_forecast(trail: dict) -> dict | None:
    """Resumo de 24/48h do MET Norway no formato de resumo_openmeteo (rajada_max = None)."""
    global _METNO_FORA
    chave = (round(_clat(trail), 4), round(_clon(trail), 4))
    if chave in _CACHE_METNO:
        return _CACHE_METNO[chave]
    if _METNO_FORA:
        return None
    for attempt in range(2):
        try:
            data = _metno.buscar(*chave)
            break
        except Exception as exc:
            if attempt == 1:
                _METNO_FORA = True
                _log_api("met_norway", "locationforecast", chamadas=2, sucesso=0, falhas=1)
                erro = getattr(exc, "code", None) or type(exc).__name__
                print(f"  [MET Norway] Falha para {trail['name']} ({erro}) — desligado no resto da execução")
                return None
            time.sleep(2)
    resumo = _metno.resumo_48h(data, datetime.now(BRT))
    _CACHE_METNO[chave] = resumo
    _log_api("met_norway", "locationforecast", chamadas=attempt + 1,
             sucesso=1 if resumo else 0, falhas=0 if resumo else 1)
    if resumo:
        print(f"  [MET Norway] {trail['name']}: rain={resumo['rain']}mm pico={resumo['pico_3h']}mm "
              f"pop~{resumo['pop']}% (fallback OW+OM+WeatherAPI)")
    return resumo


# ---------------------------------------------------------------------------
# One Call API 3.0 — V5.23
# ---------------------------------------------------------------------------

# Cota do OpenWeather (25/12/2026). HTTP 429 = cota diária esgotada: repetir não adianta e
# cada repetição custava ~3s. Em 24–25/12 as rodadas com cota esgotada levaram ~15 min
# (normal ~5): 144 consultas × 3 tentativas + esperas. Agora o 429 não é repetido e desliga o
# OWM no resto da execução; as reservas (Open-Meteo na previsão, WeatherAPI na chuva diária)
# assumem direto. Mesma regra do Hourly (mtb-forecast-only.py).
_OWM_COTA_ESGOTADA = False


def _owm_get(url: str, rotulo: str, _sleep=None) -> tuple[dict | None, int]:
    """GET no OpenWeather. Devolve (json ou None, requisições feitas).

    Uma tentativa só (26/12/2026): no primeiro erro entra a reserva (Open-Meteo na previsão,
    WeatherAPI na chuva diária), que traz o mesmo dado. 429 também liga _OWM_COTA_ESGOTADA
    (as chamadas seguintes nem saem). `_sleep` ficou por compatibilidade.
    """
    global _OWM_COTA_ESGOTADA
    if _OWM_COTA_ESGOTADA:
        return None, 0
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            return json.loads(r.read().decode("utf-8")), 1
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            _OWM_COTA_ESGOTADA = True
            print(f"  [OWM] HTTP 429 em {rotulo} — cota esgotada; sem OWM no resto da execução "
                  "(previsão via Open-Meteo, chuva diária via WeatherAPI)")
        else:
            print(f"  [OWM] HTTP {exc.code} em {rotulo} — reserva assume")
    except Exception as exc:  # timeout, rede, JSON truncado
        print(f"  [OWM] {rotulo}: {exc} — reserva assume")
    return None, 1


def fetch_onecall(trail: dict) -> dict | None:
    lk = trail.get("local_key")
    if lk and lk in _CACHE_OW_ONECALL:
        # Cache hit — nenhuma chamada HTTP real acontece aqui, então não conta
        # para o rastreamento de consumo (senão infla o número acima da quota real da OWM).
        return _CACHE_OW_ONECALL[lk]
    url = (
        "https://api.openweathermap.org/data/3.0/onecall"
        f"?lat={_clat(trail)}&lon={_clon(trail)}"
        f"&appid={OPENWEATHER_KEY}&units=metric&lang=pt_br"
        "&exclude=minutely,daily,alerts"
    )
    resultado, tentativas = _owm_get(url, f"onecall {trail.get('name', '')}")
    if tentativas:
        _log_api("openweathermap", "onecall", chamadas=tentativas,
                 sucesso=1 if resultado is not None else 0,
                 falhas=0 if resultado is not None else 1)
    if lk and resultado is not None:
        _CACHE_OW_ONECALL[lk] = resultado
    return resultado


def resumo_onecall(data: dict) -> dict | None:
    if not data:
        return None
    try:
        hourly    = data.get("hourly", [])[:24]
        hourly_48 = data.get("hourly", [])[:48]
        precip    = [h.get("rain", {}).get("1h", 0.0) or 0.0 for h in hourly]
        precip_48 = [h.get("rain", {}).get("1h", 0.0) or 0.0 for h in hourly_48]
        wind      = [h.get("wind_speed", 0.0) or 0.0 for h in hourly]
        rajadas     = [h.get("wind_gust", 0.0) or 0.0 for h in hourly]
        pop       = [h.get("pop", 0.0) or 0.0 for h in hourly]

        rain_mm  = round(sum(precip), 1)
        wind_max = round(max(wind, default=0.0), 1)
        rajada_max = round(max(rajadas, default=0.0), 1)
        pop_max  = round(max(pop, default=0.0) * 100)
        pico_3h  = round(
            max((sum(precip_48[i:i+3]) for i in range(max(1, len(precip_48) - 2))), default=0.0), 1
        )
        tmax = round(max((h.get("temp", 0) for h in hourly), default=0))
        tmin = round(min((h.get("temp", 999) for h in hourly if h.get("temp") is not None), default=tmax))

        return {
            "rain":     rain_mm,
            "wind":     wind_max,
            "pop":      pop_max,
            "pico_3h":  pico_3h,
            "tmax":     tmax,
            "tmin":     tmin,
            "rajada_max": rajada_max,
        }
    except (KeyError, TypeError):
        return None


def fetch_onecall_historico(trail: dict) -> dict:
    """
    Lê temp/vento/nuvens/umidade do cache batch OM histórico (prefetch_om_batch).
    Chamadas OW timemachine removidas — dados vêm da mesma requisição batch que já
    busca precipitação e vento, eliminando 3 chamadas HTTP por trilha.
    Assinatura e retorno preservados para compatibilidade com processar_trilha.
    """
    agora     = datetime.now(BRT)
    agora_str = agora.strftime("%Y-%m-%dT%H:00")
    meia_vida_base = _meia_vida(trail)

    lk    = trail.get("local_key")
    clima = _CACHE_OM_CLIMA_RAW.get(lk, {}) if lk else {}
    if not clima.get("times"):
        # Batch histórico do OM falhou: clima do histórico pela WeatherAPI (mesma consulta
        # que serve de reserva para a chuva e o vento). Sem isso, 0 amostras e meia-vida sem
        # os multiplicadores de clima (rodada de 26/12/2026 12h).
        wa = _weatherapi_hist_horario(trail)
        if wa and wa["times"]:
            clima = {"times": wa["times"], "temp": wa["temp"], "humidity": wa["humidity"],
                     "clouds": wa["clouds"], "wind_speed": wa["wind_speed"],
                     "dew_point": wa["dew_point"], "weather_codes": [None] * len(wa["times"])}
            if lk:
                _CACHE_OM_CLIMA_RAW[lk] = clima
    times_cl      = clima.get("times", [])
    temps         = clima.get("temp", [])
    humidity      = clima.get("humidity", [])
    clouds        = clima.get("clouds", [])
    wind_speeds   = clima.get("wind_speed", [])   # km/h (unidade padrão OM)
    dew_points    = clima.get("dew_point", [])
    weather_codes = clima.get("weather_codes", [])

    amostras_temp     = []
    amostras_wind_ms  = []
    amostras_cloud    = []
    amostras_humidity = []
    amostras_dew      = []

    # Amostras diurnas (8h-18h local): usadas pra temp/nuvens/umidade em vez da
    # média das 48h cheias, que dilui sol forte de meio-dia com madrugadas/noites
    # nubladas e dias de chuva anteriores — mascarando o efeito de secagem do sol.
    amostras_temp_dia     = []
    amostras_cloud_dia    = []
    amostras_humidity_dia = []
    JANELA_DIURNA = range(8, 19)  # 8h-18h inclusive

    for i, t in enumerate(times_cl):
        if t > agora_str:
            continue
        hora_local = int(t[11:13])
        eh_diurno = hora_local in JANELA_DIURNA
        if i < len(temps)       and temps[i]       is not None:
            amostras_temp.append(temps[i])
            if eh_diurno: amostras_temp_dia.append(temps[i])
        if i < len(wind_speeds) and wind_speeds[i]  is not None: amostras_wind_ms.append(wind_speeds[i] / 3.6)
        if i < len(clouds)      and clouds[i]       is not None:
            amostras_cloud.append(clouds[i])
            if eh_diurno: amostras_cloud_dia.append(clouds[i])
        if i < len(humidity)    and humidity[i]     is not None:
            amostras_humidity.append(humidity[i])
            if eh_diurno: amostras_humidity_dia.append(humidity[i])
        if i < len(dew_points)  and dew_points[i]   is not None: amostras_dew.append(dew_points[i])

    # Remendo de 13/12/2026: o batch "histórico" antigo (past_days=2&forecast_days=0)
    # não trazia HOJE, então temp/nuvens/umidade de hoje vinham do batch de forecast.
    # Desde 24/12/2026 o histórico já inclui hoje até a hora corrente (_OM_JANELA_HIST);
    # o remendo fica como rede de segurança e não duplica horas (só entra o que for
    # posterior a times_cl[-1] e <= agora_str — normalmente nada).
    fc_hourly = (_CACHE_OM_FORECAST.get(lk, {}) or {}).get("hourly", {}) if lk else {}
    fc_times   = fc_hourly.get("time", [])
    fc_temp    = fc_hourly.get("temperature_2m", [])
    fc_cloud   = fc_hourly.get("cloud_cover", [])
    fc_hum     = fc_hourly.get("relative_humidity_2m", [])
    fc_precip  = fc_hourly.get("precipitation", [])
    fc_weather = fc_hourly.get("weather_code", [])

    # Horas fora do batch histórico (se houver) também completam os arrays brutos
    # usados pela detecção de garoa abaixo.
    times_hoje     = []
    humidity_hoje  = []
    clouds_hoje    = []
    precip_hoje    = []
    weather_hoje   = []

    for i, t in enumerate(fc_times):
        if t > agora_str:
            continue
        if times_cl and t <= times_cl[-1]:
            continue  # já coberto pelo batch histórico, evita contar a mesma hora 2x
        hora_local = int(t[11:13])
        eh_diurno = hora_local in JANELA_DIURNA
        if i < len(fc_temp)  and fc_temp[i]  is not None:
            amostras_temp.append(fc_temp[i])
            if eh_diurno: amostras_temp_dia.append(fc_temp[i])
        if i < len(fc_cloud) and fc_cloud[i] is not None:
            amostras_cloud.append(fc_cloud[i])
            if eh_diurno: amostras_cloud_dia.append(fc_cloud[i])
        if i < len(fc_hum)   and fc_hum[i]   is not None:
            amostras_humidity.append(fc_hum[i])
            if eh_diurno: amostras_humidity_dia.append(fc_hum[i])

        times_hoje.append(t)
        humidity_hoje.append(fc_hum[i]    if i < len(fc_hum)    else None)
        clouds_hoje.append(fc_cloud[i]    if i < len(fc_cloud)  else None)
        precip_hoje.append(fc_precip[i]   if i < len(fc_precip) else None)
        weather_hoje.append(fc_weather[i] if i < len(fc_weather) else None)

    # Arrays completos (histórico + hoje) pra detecção de garoa mais abaixo.
    times_garoa    = times_cl + times_hoje
    humidity_garoa = humidity + humidity_hoje
    clouds_garoa   = clouds + clouds_hoje
    weather_garoa  = weather_codes + weather_hoje
    precip_garoa   = (_CACHE_OM_CHUVA_RAW.get(lk, ([], []))[1] if lk and lk in _CACHE_OM_CHUVA_RAW else []) + precip_hoje

    if times_hoje:
        origem_hoje = f"{len(times_hoje)}h completadas pela previsão — histórico parou em {times_cl[-1][11:16] if times_cl else '—'}"
    else:
        origem_hoje = f"histórico até {agora_str[11:16]}"
    print(f"  [OM hist clima] {trail['name']}: {len(amostras_temp)} amostras horárias "
          f"({len(amostras_temp_dia)} diurnas 8h-18h, {origem_hoje}) temp/vento/nuvens/umidade/dewpoint")

    # Diurna tem prioridade (reflete o sol que realmente bate na trilha); cai pra
    # média das 48h cheias só se não houver nenhuma amostra diurna na janela.
    temp_media     = round(sum(amostras_temp_dia)     / len(amostras_temp_dia),     1) if amostras_temp_dia     else (round(sum(amostras_temp)     / len(amostras_temp),     1) if amostras_temp     else None)
    vento_medio    = round(sum(amostras_wind_ms)  / len(amostras_wind_ms),  1) if amostras_wind_ms  else None
    nublado_medio  = round(sum(amostras_cloud_dia)    / len(amostras_cloud_dia),    1) if amostras_cloud_dia    else (round(sum(amostras_cloud)    / len(amostras_cloud),    1) if amostras_cloud    else None)
    umidade_media  = round(sum(amostras_humidity_dia) / len(amostras_humidity_dia), 1) if amostras_humidity_dia else (round(sum(amostras_humidity) / len(amostras_humidity), 1) if amostras_humidity else None)
    dew_point_media = round(sum(amostras_dew)     / len(amostras_dew),      1) if amostras_dew      else None

    # WMO weather_code nas últimas 4h: 45/48=névoa, 51-57=garoa/drizzle
    # Usa times_garoa/weather_garoa (histórico + eventual complemento do forecast).
    _WMO_GAROA = {45, 48, 51, 53, 55, 56, 57}
    agora_m4h_str = (agora - timedelta(hours=4)).strftime("%Y-%m-%dT%H:00")
    is_garoa_wmo = any(
        wc is not None and int(wc) in _WMO_GAROA
        for i, t in enumerate(times_garoa)
        if agora_m4h_str <= t <= agora_str
        for wc in [weather_garoa[i] if i < len(weather_garoa) else None]
    )

    # Garoa persistente: padrão de 48h com chuva leve acumulada em condições saturadas.
    # Captura o cenário frio+nublado+garoando que o acumulo_ef (filtrado por chuva_penetracao) não enxerga.
    # Conta horas passadas com umidade ≥ 85%, nuvens ≥ 70% e precipitação > 0.05mm/h simultaneamente.
    # Mesma correção: times_garoa/humidity_garoa/clouds_garoa/precip_garoa incluem hoje.
    # Hora que o METAR já descartou como garoa de modelo (menos de METAR_SECO_MAX_MM com o
    # aeroporto seco, mesma regra de fetch_historico_chuva_om) não conta (29/12/2026: Paredão
    # e Travessão, 1.9mm descartados no solo e "persistente 6h/48h" com as mesmas horas → GRIP
    # virou ÚMIDO e MELHOR ESPERAR). Sem aeroporto perto, o conjunto vem vazio e vale o modelo.
    horas_secas_metar = _horas_secas_metar(trail)

    def _hora_seca_metar(t: str, p: float) -> bool:
        if not horas_secas_metar or not (0 < p < METAR_SECO_MAX_MM):
            return False
        dt_utc = datetime.fromisoformat(t).replace(tzinfo=BRT).astimezone(timezone.utc)
        return dt_utc in horas_secas_metar

    garoa_horas_hist = sum(
        1 for i, t in enumerate(times_garoa)
        if t <= agora_str
        and i < len(humidity_garoa) and humidity_garoa[i] is not None and float(humidity_garoa[i]) >= 85
        and i < len(clouds_garoa)   and clouds_garoa[i]   is not None and float(clouds_garoa[i])   >= 70
        and i < len(precip_garoa)  and precip_garoa[i]  is not None and float(precip_garoa[i])  > 0.05
        and not _hora_seca_metar(t, float(precip_garoa[i]))
    )
    is_garoa_persistente = garoa_horas_hist >= 6

    meia_vida = _ajustar_meia_vida_clima(
        meia_vida_base,
        trail,
        temp_c=temp_media,
        wind_ms=vento_medio,
        cloud_pct=nublado_medio,
        humidity_pct=umidade_media,
    )

    return {
        "chuva_solo_mm":    0.0,
        "efetivo":          0.0,
        "ultima_chuva_h":   None,
        "meia_vida_base_h": meia_vida_base,
        "meia_vida_h":      meia_vida,
        "temp_media_c":     temp_media,
        "vento_medio_ms":   vento_medio,
        "nublado_pct":      nublado_medio,
        "umidade_pct":      umidade_media,
        "dew_point_media":      dew_point_media,
        "is_garoa_wmo":         is_garoa_wmo,
        "is_garoa_persistente": is_garoa_persistente,
        "garoa_horas_hist":     garoa_horas_hist,
        "vento_max_kmh_ow": None,  # timemachine removido; vento máx calculado exclusivamente via OM hist
    }


def fetch_historico_chuva_om(trail: dict, meia_vida: float) -> dict:
    """
    Busca precipitação hora a hora no Open-Meteo archive (ERA5) para as últimas 48h.
    Calcula chuva_solo_mm, efetivo (decaimento exponencial) e ultima_chuva_h.
    Substitui o histórico do One Call timemachine, que retorna apenas 1 ponto por chamada.
    """
    agora     = datetime.now(BRT)
    agora_str = agora.strftime("%Y-%m-%dT%H:00")

    lk = trail.get("local_key")
    # fonte: "om" | "weatherapi" (modelos que conferem o OWM no detector de lag) | "supabase" |
    # "nenhuma" (sem série horária: nada para conferir, o OWM vale sozinho).
    fonte_hist = "om"
    if lk and lk in _CACHE_OM_CHUVA_RAW:
        times, precips = _CACHE_OM_CHUVA_RAW[lk]
        fonte_hist = _CACHE_OM_CHUVA_FONTE.get(lk, "om")
    else:
        data = None
        times = precips = None
        try:
            url = (
                "https://api.open-meteo.com/v1/forecast"
                f"?latitude={_clat(trail)}&longitude={_clon(trail)}"
                f"&past_hours={_om_past_hours_hist()}&forecast_hours=1"  # anteontem 00h → hora corrente (ver _OM_JANELA_HIST)
                "&hourly=precipitation"
                "&timezone=America%2FSao_Paulo"
            )
            with _om_urlopen(url) as r:
                data = json.loads(r.read())
        except Exception as exc:
            # Sem nova tentativa: no primeiro erro entra a reserva (disjuntor do OM).
            print(f"  [OM hist] Falha: {exc} — tentando WeatherAPI hora a hora")
            wa = _weatherapi_hist_horario(trail)
            if wa and wa["times"]:
                times, precips = wa["times"], wa["precip"]
                fonte_hist = "weatherapi"
                print(f"  [OM hist] reserva WeatherAPI: {len(times)} horas, {sum(p or 0 for p in precips):.1f}mm")
            else:
                # Última reserva: reusar registro anterior do Supabase com decaimento
                fallback = _buscar_ultima_condicao_supabase(trail)
                if fallback:
                    ef_prev   = float(fallback.get("acumulo_ef")   or 0.0)
                    b48_prev  = float(fallback.get("chuva_solo_48h")  or 0.0)
                    uc_prev   = fallback.get("ultima_chuva_h")
                    ref_str   = fallback.get("historico_atualizado_em") or fallback.get("gerado_em")
                    horas_delta = 0.0
                    if ref_str:
                        try:
                            ref_dt = datetime.fromisoformat(ref_str)
                            if ref_dt.tzinfo is None:
                                ref_dt = ref_dt.replace(tzinfo=BRT)
                            horas_delta = max(0.0, (datetime.now(BRT) - ref_dt).total_seconds() / 3600)
                        except Exception:
                            pass
                    new_ef = round(ef_prev * (0.5 ** (horas_delta / meia_vida)), 2) if meia_vida > 0 else 0.0
                    uc_adj = round(uc_prev + horas_delta, 1) if uc_prev is not None else None
                    print(f"  [OM hist] ⚠️  fallback Supabase: ef {ef_prev:.1f}→{new_ef:.1f}mm (Δ{horas_delta:.0f}h) — veredicto conservador")
                    # Mesmas chaves do retorno normal: processar_trilha lê chuva_solo_48h_mm
                    # direto (sem elas, KeyError derrubava a trilha e a condição ficava velha).
                    return {"chuva_solo_mm": b48_prev, "chuva_ceu_mm": b48_prev,
                            "chuva_solo_48h_mm": b48_prev, "chuva_ceu_48h_mm": b48_prev,
                            "efetivo": new_ef, "ultima_chuva_h": uc_adj, "fonte": "supabase"}
                print(f"  [OM hist] ⚠️  sem fallback disponível — usando 0mm (veredicto pode ser otimista)")
                return {"chuva_solo_mm": 0.0, "chuva_ceu_mm": 0.0,
                        "chuva_solo_48h_mm": 0.0, "chuva_ceu_48h_mm": 0.0,
                        "efetivo": 0.0, "ultima_chuva_h": None, "fonte": "nenhuma"}
        if data is not None:
            times   = data.get("hourly", {}).get("time", [])
            precips = data.get("hourly", {}).get("precipitation", [])
        if lk:
            _CACHE_OM_CHUVA_RAW[lk] = (times, precips)
            _CACHE_OM_CHUVA_FONTE[lk] = fonte_hist

    # Últimas 6h: as horas mais recentes do OM ainda são previsão de curto prazo, não medição.
    # Uma hora só conta como chuva se o OM e o ICON seamless concordarem (_combinar_hora_recente).
    # Cria cópia local — não altera _CACHE_OM_CHUVA_RAW (garoa detection usa o cache original).
    # Sem ICON (falha do nowcast), fica o OM: não há com quem conferir.
    nowcast_raw = _fetch_om_nowcast_bridge(trail)
    if nowcast_raw:
        precips = list(precips)
        horas_mudadas = []
        for i, t in enumerate(times):
            if t in nowcast_raw and i < len(precips):
                orig = float(precips[i] or 0.0)
                novo = _combinar_hora_recente(orig, float(nowcast_raw[t] or 0.0))
                if novo != orig:
                    precips[i] = novo
                    horas_mudadas.append((t, orig, novo))
        if horas_mudadas:
            desc = ", ".join(f"{t[11:16]} {o:.1f}→{n:.1f}" for t, o, n in horas_mudadas)
            print(f"  [OM nowcast] {trail['name']}: últimas 6h conferidas com ICON — {desc}")

    # chuva_penetracao: fração da precipitação que efetivamente chega ao solo (interceptação de dossel)
    mes              = datetime.now(BRT).month
    chuva_penetracao = _lookup_bioma(trail, mes).get("chuva_penetracao", 1.0)

    chuva_solo_mm      = 0.0
    chuva_ceu_mm       = 0.0   # precipitação bruta OM sem interceptação de dossel
    chuva_solo_48h_mm  = 0.0   # chuva_solo_mm restrito a 48h — janela comparável ao OW day_summary (hoje+ontem)
    chuva_ceu_48h_mm   = 0.0
    efetivo            = 0.0
    ultima_chuva_h     = None

    # OW day_summary cobre hoje + ontem (2 dias calendário). Para comparação de lag ser
    # justa, o chuva_solo_mm OM deve usar a mesma janela — senão chuva de 3+ dias atrás infla
    # om_chuva_solo_mm e dificulta detectar lag real de hoje.
    ontem_00h = (agora - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)

    # Garoa de modelo sob céu limpo (27/12/2026, Mobai): hora com menos de METAR_SECO_MAX_MM no
    # modelo e boletim seco no aeroporto até 20 km não é chuva (não entra no solo nem em
    # "última chuva"). Acima disso o modelo vale: pancada pode cair na trilha e não no aeroporto.
    horas_secas_metar = _horas_secas_metar(trail)
    descartado_metar  = 0.0

    for i, t in enumerate(times):
        if t > agora_str:
            continue
        p_bruto     = float(precips[i] or 0.0) if i < len(precips) else 0.0
        dt_entry    = datetime.fromisoformat(t).replace(tzinfo=BRT)
        if 0 < p_bruto < METAR_SECO_MAX_MM and dt_entry.astimezone(timezone.utc) in horas_secas_metar:
            descartado_metar += p_bruto
            p_bruto = 0.0
        p           = p_bruto * chuva_penetracao   # interceptação de dossel aplicada
        horas_atras = max(0, (agora - dt_entry).total_seconds() / 3600)

        chuva_solo_mm += p
        chuva_ceu_mm  += p_bruto
        peso           = 0.5 ** (horas_atras / meia_vida) if meia_vida > 0 else 0.0
        efetivo       += p * peso

        if dt_entry >= ontem_00h:
            chuva_solo_48h_mm += p
            chuva_ceu_48h_mm  += p_bruto

        # "Última chuva" só a partir de _CHUVA_MIN_ULTIMA_MM: 0.1mm é traço de modelo (garoa
        # de previsão curta sob céu limpo virou "choveu há 1h"). O acúmulo soma tudo.
        if p_bruto >= _CHUVA_MIN_ULTIMA_MM and (ultima_chuva_h is None or horas_atras < ultima_chuva_h):
            ultima_chuva_h = round(horas_atras, 1)

    if descartado_metar > 0:
        print(f"  [METAR] {trail['name']}: {descartado_metar:.1f}mm do modelo em horas sem chuva "
              f"no aeroporto descartados (garoa de modelo)")
        _RESUMO_METAR_GAROA.append((trail.get("name", "?"), round(descartado_metar, 1)))

    return {
        "chuva_solo_mm":     round(chuva_solo_mm, 1),
        "chuva_solo_48h_mm": round(chuva_solo_48h_mm, 1),
        "chuva_ceu_mm":      round(chuva_ceu_mm, 1),
        "chuva_ceu_48h_mm":  round(chuva_ceu_48h_mm, 1),
        "efetivo":           round(efetivo, 1),
        "ultima_chuva_h":    ultima_chuva_h,
        "fonte":             fonte_hist,
    }


def _fetch_om_nowcast_bridge(trail: dict) -> dict:
    """
    Busca últimas 6h até a hora corrente via Open-Meteo ICON seamless (ver _OM_JANELA_HIST).
    ICON tem lag ~1-2h vs 4-6h da análise NWP — patch para chuva recente não assimilada.
    Retorna {time_str: precip_bruto_mm}. Vazio em caso de falha (degradação elegante).
    """
    lk = trail.get("local_key")
    if lk and lk in _CACHE_OM_NOWCAST_RAW:
        return _CACHE_OM_NOWCAST_RAW[lk]
    try:
        url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={_clat(trail)}&longitude={_clon(trail)}"
            "&past_hours=6&forecast_hours=1"   # 6h + a hora que acabou de fechar (ver _OM_JANELA_HIST)
            "&hourly=precipitation"
            "&models=icon_seamless"
            "&timezone=America%2FSao_Paulo"
        )
        with _om_urlopen(url, timeout=15) as r:
            data = json.loads(r.read())
        times_nc   = data.get("hourly", {}).get("time", [])
        precips_nc = data.get("hourly", {}).get("precipitation", [])
        result = {t: float(p or 0.0) for t, p in zip(times_nc, precips_nc)}
        if lk:
            _CACHE_OM_NOWCAST_RAW[lk] = result
        return result
    except Exception as exc:
        print(f"  [OM nowcast] Falha para {trail['name']}: {exc}")
        return {}


# Resolução de um pluviômetro comum (báscula de 0.2mm): abaixo disso não conta como chuva
# para "última chuva". 25/12/2026: 0.1mm de garoa de modelo às 15h, céu limpo na trilha.
_CHUVA_MIN_ULTIMA_MM = 0.2


def _combinar_hora_recente(om_mm: float, icon_mm: float) -> float:
    """Chuva de uma hora das últimas 6h a partir de dois modelos (25/12/2026).

    Os dois veem chuva (>= _CHUVA_MIN_ULTIMA_MM) → o maior (pega a pancada que um assimilou
    antes). Discordam → o menor, que fica abaixo do limiar e não vira "última chuva".
    Caso: Reserva Natural Park, 25/12. O OM tinha 0.4mm às 14h e o ICON 0.0, com céu limpo.
    Chuva real que os dois perderem ainda entra pelo detector de lag do day_summary."""
    if min(om_mm, icon_mm) >= _CHUVA_MIN_ULTIMA_MM:
        return max(om_mm, icon_mm)
    return min(om_mm, icon_mm)


def fetch_ow_day_summary(trail: dict) -> dict:
    """
    Precipitação diária via /data/3.0/onecall/day_summary (2 chamadas: hoje + ontem).
    Mais confiável que timemachine para chuva total — retorna o dia inteiro em 1 chamada.
    Retorna {"chuva_ow_mm": mm_total, "hoje": mm_hoje, "ontem": mm_ontem}.
    """
    lk = trail.get("local_key")
    if lk and lk in _CACHE_OW_DAY_SUMMARY:
        return _CACHE_OW_DAY_SUMMARY[lk]

    if not OPENWEATHER_KEY and not WEATHERAPI_KEY:
        return {"chuva_ow_mm": 0.0, "hoje": 0.0, "ontem": 0.0}

    agora  = datetime.now(BRT)
    totais: dict[str, float] = {}
    ow_falhou: set[str] = set()
    _ow_day_ok = 0
    _ow_day_fail = 0
    _ow_day_req = 0   # requisições reais (com tentativas), para o api_usage_log

    for delta in range(2):          # 0 = hoje, 1 = ontem
        dia = (agora - timedelta(days=delta)).strftime("%Y-%m-%d")
        if not OPENWEATHER_KEY:
            ow_falhou.add(dia)
            continue
        url = (
            f"https://api.openweathermap.org/data/3.0/onecall/day_summary"
            f"?lat={_clat(trail)}&lon={_clon(trail)}&date={dia}"
            f"&appid={OPENWEATHER_KEY}&units=metric"
        )
        data, tentativas = _owm_get(url, f"day_summary {dia} {trail['name']}")
        _ow_day_req += tentativas
        if data is not None:
            try:
                totais[dia] = float(data.get("precipitation", {}).get("total", 0.0) or 0.0)
                _ow_day_ok += 1
                continue
            except (AttributeError, TypeError, ValueError) as exc:
                print(f"  [OW day_summary] Resposta inválida {dia} para {trail['name']}: {exc}")
        totais[dia] = 0.0
        ow_falhou.add(dia)
        if tentativas:
            _ow_day_fail += 1

    if _ow_day_req:
        _log_api("openweathermap", "day_summary",
                 chamadas=_ow_day_req,
                 sucesso=_ow_day_ok, falhas=_ow_day_fail)

    for dia in ow_falhou:
        totais[dia] = _fetch_weatherapi_precip_dia(trail, dia)

    hoje_str  = agora.strftime("%Y-%m-%d")
    ontem_str = (agora - timedelta(days=1)).strftime("%Y-%m-%d")
    hoje_mm     = totais.get(hoje_str,  0.0)
    ontem_mm    = totais.get(ontem_str, 0.0)
    chuva_ow_mm = round(hoje_mm + ontem_mm, 1)

    print(f"  [OW day_summary] {trail['name']}: hoje={hoje_mm:.1f}mm ontem={ontem_mm:.1f}mm → total={chuva_ow_mm:.1f}mm")

    resultado = {"chuva_ow_mm": chuva_ow_mm, "hoje": hoje_mm, "ontem": ontem_mm,
                 # O "hoje" do OWM e do WeatherAPI soma as horas que ainda não passaram com
                 # a previsão (ver chuva_prevista_resto_de_hoje).
                 "hoje_fonte": "weatherapi" if hoje_str in ow_falhou else "owm"}
    if lk:
        _CACHE_OW_DAY_SUMMARY[lk] = resultado
    return resultado


def fetch_openmeteo(trail: dict) -> dict | None:
    lk = trail.get("local_key")
    if lk and lk in _CACHE_OM_FORECAST:
        return _CACHE_OM_FORECAST[lk]
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={_clat(trail)}&longitude={_clon(trail)}"
        "&hourly=precipitation,windspeed_10m,windgusts_10m,precipitation_probability,temperature_2m,cloud_cover,relative_humidity_2m,weather_code"
        "&forecast_days=4&timezone=America%2FSao_Paulo"
    )
    resultado = None
    try:  # sem nova tentativa: a previsão principal é o OWM (disjuntor do OM)
        with _om_urlopen(url) as r:
            resultado = json.loads(r.read().decode("utf-8"))
    except Exception as exc:
        print(f"  [OM forecast] Falha para {trail['name']}: {exc}")
        resultado = None
    if lk and resultado is not None:
        _CACHE_OM_FORECAST[lk] = resultado
    return resultado

# ---------------------------------------------------------------------------
# Modelo de secagem do solo — V5.21
# ---------------------------------------------------------------------------

def fator_tolerancia(trail: dict) -> float:
    base = _lookup_bioma(trail).get("tolerancia_bioma", 1.0)
    sens = float(trail.get("sensibilidade") or 1.0)
    return base * sens


def _meia_vida(trail: dict) -> float:
    solo  = trail.get("solo_type", "terra")
    expo  = trail.get("exposicao", "fechada")
    if expo == "semi-aberta":
        expo = "mista"  # meia_vida_secagem não tem semi-aberta; 'mista' é o proxy mais próximo
    macro = _macro_regiao(trail.get("regiao") or "")   # 'SUL', 'SUDESTE', etc.
    tabela_mv = _carregar_meia_vida()
    return float(
        tabela_mv.get((solo, expo, macro)) or
        tabela_mv.get((solo, expo, "DEFAULT")) or
        24
    )

def _ajustar_meia_vida_clima(meia_vida_base: float, trail: dict,
                             temp_c: float | None = None,
                             wind_ms: float | None = None,
                             cloud_pct: float | None = None,
                             humidity_pct: float | None = None) -> float:
    meia_vida = float(meia_vida_base)
    registros = _carregar_meia_vida_clima_mult()

    # Coeficientes de dossel: filtram quanto do vento/sol externo chega ao solo
    mes       = datetime.now(BRT).month
    bioma_cfg = _lookup_bioma(trail, mes)
    vento_penetracao = bioma_cfg.get("vento_penetracao", 1.0)
    sol_penetracao   = bioma_cfg.get("sol_penetracao",   1.0)

    def _aplicar(valor: float, variavel: str, exposicao: str | None = None) -> None:
        nonlocal meia_vida
        for r in registros:
            if r["variavel"] != variavel:
                continue
            if exposicao is not None and r.get("exposicao") != exposicao:
                continue
            v_min = r["valor_min"]
            v_max = r["valor_max"]
            if (v_min is None or valor >= v_min) and (v_max is None or valor <= v_max):
                meia_vida *= r["multiplicador"]
                return

    if temp_c is not None:
        _aplicar(temp_c, "temperatura")

    if wind_ms is not None:
        # vento_penetracao: apenas a fração que chega ao nível do solo (dossel filtra o restante)
        wind_kmh = wind_ms * 3.6 * vento_penetracao
        _aplicar(wind_kmh, "vento")
        # Combo calor+vento: usa o vento efetivo ao solo
        if temp_c is not None and temp_c >= 30 and wind_kmh >= 20:
            combo = next((r["multiplicador"] for r in registros if r["variavel"] == "combo"), None)
            if combo is not None:
                meia_vida *= combo

    if cloud_pct is not None:
        # sol_penetracao: quanto do sol disponível realmente chega ao solo
        # cloud_efetivo: mesmo céu limpo, dossel fechado ≈ 98% de sombra
        cloud_efetivo = 100.0 - (100.0 - cloud_pct) * sol_penetracao
        _aplicar(cloud_efetivo, "nebulosidade")

    if humidity_pct is not None:
        _aplicar(humidity_pct, "umidade")

    # Combo garoa: umidade alta + nebulosidade alta simultaneamente
    # Captura dias frios/nublados com garoa persistente que não acumulam mm significativos
    if humidity_pct is not None and humidity_pct >= 85 and cloud_pct is not None and cloud_pct >= 70:
        combo_garoa = next(
            (r["multiplicador"] for r in registros if r["variavel"] == "umidade_nebulosidade_combo"),
            None,
        )
        if combo_garoa is not None:
            meia_vida *= combo_garoa

    # FIX #5: exposicao removida daqui — já está na tabela meia_vida_secagem (Supabase)
    # Manter aqui causava double counting (terra fechada=36h já embute o efeito)

    # trail_type_config: multiplica meia_vida por (trail_type × exposicao)
    # Substitui: bikepark rows em meia_vida_clima_mult + natural_meia_vida_mult em configuracoes_sistema
    meia_vida *= _lookup_trail_type(trail)["meia_vida_mult"]

    mv_min = float(_get_config("meia_vida_min") or 4.0)
    mv_max = float(_get_config("meia_vida_max") or 72.0)
    return round(max(mv_min, min(mv_max, meia_vida)), 1)


def _fetch_vento_weatherapi(trail: dict, agora: "datetime") -> tuple[float | None, float | None]:
    """
    Fallback de vento histórico via weatherapi.com quando Open-Meteo falha.
    Retorna (vento_max_kmh, rajada_max_kmh) das últimas 48h ou (None, None) se indisponível.
    """
    if not WEATHERAPI_KEY:
        print("  [WeatherAPI] WEATHERAPI_KEY ausente — fallback indisponível")
        return None, None
    vento_max  = None
    rajada_max = None
    try:
        for delta_dias in range(2):
            dia = (agora - timedelta(days=delta_dias)).strftime("%Y-%m-%d")
            url = (
                f"https://api.weatherapi.com/v1/history.json"
                f"?key={WEATHERAPI_KEY}"
                f"&q={_clat(trail)},{_clon(trail)}"
                f"&dt={dia}"
            )
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=15) as r:
                data = json.loads(r.read().decode("utf-8"))
            for hora in data.get("forecast", {}).get("forecastday", [{}])[0].get("hour", []):
                v = hora.get("wind_kph")
                g = hora.get("gust_kph")
                if v is not None:
                    vento_max  = max(vento_max,  v) if vento_max  is not None else v
                if g is not None:
                    rajada_max = max(rajada_max, g) if rajada_max is not None else g
        print(f"  [WeatherAPI] vento={vento_max} km/h rajada={rajada_max} km/h")
    except Exception as exc:
        print(f"  [WeatherAPI] Falha no fallback: {exc}")
    return vento_max, rajada_max


def fetch_vento_historico(trail: dict, ow_vento_max_kmh: float | None = None) -> dict:
    """
    Busca rajadas históricas (Open-Meteo /archive — ERA5 observado).
    Vento sustentado OW é recebido como parâmetro já extraído de fetch_onecall_historico,
    eliminando chamada redundante ao timemachine da One Call API.
    """
    agora     = datetime.now(BRT)
    agora_str = agora.strftime("%Y-%m-%dT%H:00")

    # Open-Meteo /forecast, anteontem 00h até a hora corrente: vento sustentado + rajadas históricas
    om_rajada_max = None
    om_vento_max  = None
    lk = trail.get("local_key")
    try:
        if lk and lk in _CACHE_OM_VENTO_RAW:
            times, speeds, rajadas = _CACHE_OM_VENTO_RAW[lk]
        else:
            url_om = (
                "https://api.open-meteo.com/v1/forecast"
                f"?latitude={_clat(trail)}&longitude={_clon(trail)}"
                f"&past_hours={_om_past_hours_hist()}&forecast_hours=1"  # anteontem 00h → hora corrente (ver _OM_JANELA_HIST)
                "&hourly=windspeed_10m,windgusts_10m"
                "&timezone=America%2FSao_Paulo"
            )
            with _om_urlopen(url_om) as r:  # sem nova tentativa (disjuntor do OM)
                data_om = json.loads(r.read().decode("utf-8"))
            times  = data_om.get("hourly", {}).get("time", [])
            speeds = data_om.get("hourly", {}).get("windspeed_10m", [])
            rajadas  = data_om.get("hourly", {}).get("windgusts_10m", [])
            if lk:
                _CACHE_OM_VENTO_RAW[lk] = (times, speeds, rajadas)
        passados = [i for i, t in enumerate(times) if t <= agora_str]
        if passados:
            om_vento_max  = max((speeds[i] for i in passados if speeds[i] is not None), default=None)
            om_rajada_max = max((rajadas[i]  for i in passados if i < len(rajadas) and rajadas[i] is not None), default=None)
    except Exception as exc:
        print(f"  [OM vento] Falha: {exc} — tentando WeatherAPI")
        wa = _weatherapi_hist_horario(trail)  # mesmo histórico da chuva (cache): sem chamada extra
        if wa and wa["times"]:
            vs = [v for v in wa["wind_speed"] if v is not None]
            gs = [g for g in wa["gust"] if g is not None]
            om_vento_max  = max(vs) if vs else None
            om_rajada_max = max(gs) if gs else None
            print(f"  [WeatherAPI] vento={om_vento_max} km/h rajada={om_rajada_max} km/h (histórico hora a hora)")
        else:
            om_vento_max, om_rajada_max = _fetch_vento_weatherapi(trail, agora)


    # Vento sustentado: média entre OW (timemachine, já coletado) e OM (archive)
    # OW fornece m/s → já convertido para km/h em fetch_onecall_historico
    fontes_sustentado = [v for v in [ow_vento_max_kmh, om_vento_max] if v is not None]
    vento_max_kmh  = round(sum(fontes_sustentado) / len(fontes_sustentado), 1) if fontes_sustentado else 0.0
    rajada_max_kmh = round(om_rajada_max, 1) if om_rajada_max is not None else None

    # Classificação graduada de risco de vento (3 níveis) — recalibrado
    raj = rajada_max_kmh or 0.0
    if vento_max_kmh > 60 or raj > 55:
        nivel_vento = 3   # Tempestade — alto risco de queda de árvores pela raiz
    elif vento_max_kmh > 55 or raj > 50:
        nivel_vento = 2   # Ventos fortes — árvores saudáveis em risco
    elif vento_max_kmh > 45 or raj > 40:
        nivel_vento = 1   # Moderado a forte — galhos comprometidos
    else:
        nivel_vento = 0

    fonte_str = []
    if om_vento_max is not None or om_rajada_max is not None:
        fonte_str.append("Open-Meteo (archive)")

    return {
        "vento_max_kmh":  vento_max_kmh,
        "rajada_max_kmh": rajada_max_kmh,
        "nivel_vento":    nivel_vento,
        "alerta_arvores": nivel_vento >= 1,
        "fonte":          " + ".join(fonte_str) if fonte_str else "indisponível",
    }


def _om_idx_hora_atual(times: list) -> int:
    """Índice da hora corrente na série horária do OM. O forecast começa HOJE 00h: sem esse
    corte, a chuva que já caiu hoje entrava como previsão (rain/pico_3h de 24h)."""
    agora_str = datetime.now(BRT).strftime("%Y-%m-%dT%H:00")
    for i, t in enumerate(times or []):
        if t >= agora_str:
            return i
    return len(times or [])


def om_forecast_para_hourly_ow(data: dict | None, horas: int = 48) -> list:
    """Previsão do Open-Meteo no formato `hourly` do One Call (a partir da hora corrente).
    Usada quando o OWM falha (cota esgotada, 5xx), para que 12h, blocos de 24h, horários de
    chuva, aderência futura e o override de chuva futura não fiquem cegos. Unidades do OWM:
    vento/rajada em m/s (OM entrega km/h), pop 0–1 (OM entrega %), `precipitation` (nunca só rain)."""
    h = (data or {}).get("hourly") or {}
    times = h.get("time") or []
    ini = _om_idx_hora_atual(times)

    def _v(chave, i, default=0.0):
        arr = h.get(chave) or []
        return float(arr[i]) if i < len(arr) and arr[i] is not None else default

    saida = []
    for i in range(ini, min(len(times), ini + horas)):
        p = _v("precipitation", i)
        item = {
            "dt":         int(datetime.fromisoformat(times[i]).replace(tzinfo=BRT).timestamp()),
            "temp":       _v("temperature_2m", i),
            "humidity":   _v("relative_humidity_2m", i),
            "clouds":     _v("cloud_cover", i),
            "wind_speed": _v("windspeed_10m", i) / 3.6,
            "wind_gust":  _v("windgusts_10m", i) / 3.6,
            "pop":        _v("precipitation_probability", i) / 100.0,
        }
        if p > 0:
            item["rain"] = {"1h": p}
        saida.append(item)
    return saida


def chuva_prevista_resto_de_hoje(oc_raw: dict | None, om_raw: dict | None,
                                 agora: datetime | None = None) -> tuple:
    """Chuva prevista do agora até 24h de hoje (mm de céu) e a fonte ("owm"/"om"/None).

    O day_summary do One Call devolve o dia INTEIRO. No dia corrente, as horas que ainda não
    passaram entram com a previsão. Em 25/12/2026 a Reserva Natural Park recebeu "hoje=6.2mm"
    às 15h50 com céu limpo: era a chuva prevista para 17h–22h. Esses mm iam para o detector de
    lag como chuva já caída (solo úmido, "choveu 6.3mm"). Quem chama desconta este valor.
    Usa o One Call (o mesmo modelo do day_summary); sem ele, a previsão do Open-Meteo."""
    agora = agora or datetime.now(BRT)
    fim_dia = agora.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    hourly = (oc_raw or {}).get("hourly") or []
    if hourly:
        fonte, fim_do_slot = "owm", False      # OWM: dt = início da hora
    else:
        hourly = om_forecast_para_hourly_ow(om_raw, horas=30) if om_raw else []
        fonte, fim_do_slot = "om", True        # OM: horário = fim da hora (soma da hora anterior)
    if not hourly:
        return 0.0, None
    total = 0.0
    t_agora, t_fim = agora.timestamp(), fim_dia.timestamp()
    for h in hourly:
        mm = (h.get("rain") or {}).get("1h", 0.0) or 0.0
        if mm <= 0:
            continue
        ini = h["dt"] - 3600 if fim_do_slot else h["dt"]
        sobra = min(ini + 3600, t_fim) - max(ini, t_agora)
        if sobra > 0:
            total += mm * sobra / 3600
    return round(total, 1), fonte


# ── Confirmação de chuva do OWM (27/12/2026) ─────────────────────────────────
# O day_summary do OWM NÃO é chuva medida: o "ontem" repete a previsão do dia mesmo quando a
# chuva não veio (Mobai Bike Park, 26/12: 17.7mm previstos, 16.1mm no "ontem", METAR de SJC sem
# chuva). O detector de lag somava isso ao solo sem conferir, e em 27/12 06h 20 de 25 "lags"
# tinham o Open-Meteo em 0.0mm. Agora o OWM só reforça chuva que outra fonte também viu.

def _janela_chuva_utc(agora: datetime | None = None) -> tuple:
    """Mesma janela de chuva_solo_48h (ontem 00h BRT → agora), em UTC."""
    agora = agora or datetime.now(BRT)
    inicio = (agora - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return inicio.astimezone(timezone.utc), agora.astimezone(timezone.utc)


def prefetch_metar(trails: list) -> None:
    """Busca os METARs dos aeroportos até 30 km das trilhas (1 consulta de estações + lotes).

    Falha = cache vazio e confirmação "sem_dado": o detector cai na regra dos modelos. Não há
    reserva para observação de aeroporto; sem ela o pipeline segue como antes."""
    _CACHE_METAR.clear()
    try:
        estacoes = _metar.buscar_estacoes()
    except Exception as exc:
        print(f"[METAR] Lista de estações indisponível: {exc} — confirmação só pelos modelos")
        _log_api("aviationweather", "stationinfo", sucesso=0, falhas=1)
        return
    _log_api("aviationweather", "stationinfo", sucesso=1)
    icaos: set[str] = set()
    for t in trails:
        try:
            icaos.update(icao for _, icao in _metar.estacoes_proximas(estacoes, float(t["lat"]), float(t["lon"])))
        except (KeyError, TypeError, ValueError):
            continue
    if not icaos:
        print("[METAR] Nenhum aeroporto até 30 km das trilhas")
        return
    inicio, agora = _janela_chuva_utc()
    horas = math.ceil((agora - inicio).total_seconds() / 3600) + 1
    boletins, ok, falhas = _metar.buscar_boletins(sorted(icaos), horas)
    _log_api("aviationweather", "metar", chamadas=ok + falhas, sucesso=ok, falhas=falhas)
    _CACHE_METAR.update({"estacoes": estacoes, "boletins": boletins})
    print(f"[METAR] {len(boletins)} de {len(icaos)} aeroporto(s) com boletim nas últimas {horas}h")


METAR_SECO_MAX_MM = 1.0   # garoa de modelo descartável quando o aeroporto está seco naquela hora
_RESUMO_METAR_GAROA: list = []


def _horas_secas_metar(trail: dict) -> set:
    if not _CACHE_METAR.get("boletins"):
        return set()
    inicio, agora = _janela_chuva_utc()
    try:
        return _metar.horas_secas(float(trail["lat"]), float(trail["lon"]), _CACHE_METAR["estacoes"],
                                  _CACHE_METAR["boletins"], inicio, agora)
    except Exception as exc:
        print(f"  [METAR] {trail.get('name', '?')}: falha nas horas secas ({exc})")
        return set()


def _confirmacao_metar(trail: dict) -> dict:
    if not _CACHE_METAR.get("boletins"):
        return {"estado": "sem_dado"}
    inicio, agora = _janela_chuva_utc()
    try:
        return _metar.avaliar(float(trail["lat"]), float(trail["lon"]), _CACHE_METAR["estacoes"],
                              _CACHE_METAR["boletins"], inicio, agora)
    except Exception as exc:
        print(f"  [METAR] {trail.get('name', '?')}: falha ao avaliar ({exc})")
        return {"estado": "sem_dado"}


LAG_LIMIAR_MM = 1.0              # OWM precisa passar o histórico em mais que isso (mm de solo)
LAG_TETO_SO_MODELO = 4.0         # sem METAR, o OWM vale no máximo 4× o que o histórico viu


def decidir_lag_owm(ow_solo_mm: float, om_solo_48h_mm: float, om_ceu_48h_mm: float,
                    fonte_hist: str, metar: dict) -> tuple[bool, str, float]:
    """Decide se a chuva que só o OWM viu entra no solo.

    Devolve (aceito, motivo, ow_solo_usado): ow_solo_usado é a chuva de solo do OWM que vale
    (com teto quando a confirmação é só do modelo).

    Ordem: o METAR (observação) vence os modelos. Sem METAR conclusivo, o OWM só vale se o
    histórico horário (Open-Meteo/ICON ou WeatherAPI) viu alguma chuva na janela, e no máximo
    LAG_TETO_SO_MODELO vezes o que ele viu (27/12/2026: na Asa Racing, 0.3mm do modelo
    confirmavam 8.7mm do OWM). Sem histórico horário (Supabase ou nada), não há com quem
    conferir e o OWM vale sozinho, como antes."""
    if ow_solo_mm <= om_solo_48h_mm + LAG_LIMIAR_MM:
        return False, "sem lag", ow_solo_mm
    est = metar.get("estado")
    onde = f"{metar.get('estacao')} a {metar.get('dist_km')} km"
    if est == "sem_chuva":
        return False, f"METAR {onde} sem chuva ({int(metar.get('cobertura', 0) * 100)}% das horas com boletim)", ow_solo_mm
    if est == "chuva":
        return True, f"METAR {onde} registrou chuva", ow_solo_mm
    if fonte_hist not in ("om", "weatherapi"):
        return True, f"sem histórico horário para conferir ({fonte_hist})", ow_solo_mm
    if om_ceu_48h_mm < _CHUVA_MIN_ULTIMA_MM:
        return False, f"histórico {fonte_hist} em {om_ceu_48h_mm:.1f}mm e METAR {est}", ow_solo_mm
    teto = round(om_solo_48h_mm * LAG_TETO_SO_MODELO, 1)
    if ow_solo_mm <= teto:
        return True, f"histórico {fonte_hist} viu {om_ceu_48h_mm:.1f}mm", ow_solo_mm
    if teto <= om_solo_48h_mm + LAG_LIMIAR_MM:
        return False, (f"histórico {fonte_hist} viu só {om_ceu_48h_mm:.1f}mm: o teto de "
                       f"{LAG_TETO_SO_MODELO:.0f}× ({teto:.1f}mm de solo) não passa do limiar"), ow_solo_mm
    return True, (f"histórico {fonte_hist} viu {om_ceu_48h_mm:.1f}mm; OWM limitado a "
                  f"{LAG_TETO_SO_MODELO:.0f}× ({ow_solo_mm:.1f}→{teto:.1f}mm de solo)"), teto


def resumo_openmeteo(data: dict) -> dict:
    if not data:
        return None
    try:
        hourly       = data["hourly"]
        ini          = _om_idx_hora_atual(hourly.get("time", []))   # só horas futuras
        precip       = hourly.get("precipitation", [])[ini:ini + 24]
        precip_48    = hourly.get("precipitation", [])[ini:ini + 48]
        wind         = hourly.get("windspeed_10m", [])[ini:ini + 24]
        rajadas        = hourly.get("windgusts_10m", [])[ini:ini + 24]
        pop          = hourly.get("precipitation_probability", [])[ini:ini + 24]
        temps        = hourly.get("temperature_2m", [])[ini:ini + 24]
        wind_ms      = [w / 3.6 for w in wind if w is not None]
        rajada_ms      = [g / 3.6 for g in rajadas if g is not None]
        temps_valid  = [t for t in temps if t is not None]
        rain_mm      = sum(p for p in precip if p is not None)
        pop_max      = max((p for p in pop if p is not None), default=0)
        wind_max     = max(wind_ms, default=0)
        rajada_max     = max(rajada_ms, default=0)
        precip_clean = [p if p is not None else 0.0 for p in precip_48]
        pico_3h      = max(
            (sum(precip_clean[i:i+3]) for i in range(max(1, len(precip_clean) - 2))),
            default=0.0
        )
        tmax = round(max(temps_valid, default=25))
        tmin = round(min(temps_valid, default=tmax))
        return {
            "rain":     round(rain_mm, 1),
            "wind":     round(wind_max, 1),
            "pop":      round(pop_max),
            "pico_3h":  round(pico_3h, 1),
            "rajada_max": round(rajada_max, 1),
            "tmax":     tmax,
            "tmin":     tmin,
        }
    except (KeyError, TypeError):
        return None

# ---------------------------------------------------------------------------
# Solo — Tabela Mestra Supabase
# ---------------------------------------------------------------------------

_CACHE_SOLO: dict = {}
_CACHE_TABELA_SOLO: list = []
_CACHE_OW_ONECALL: dict = {}      # local_key → raw JSON forecast
_CACHE_OM_CLIMA_RAW: dict = {}     # local_key → {times, temp, humidity, clouds, wind_speed, dew_point, weather_codes} do batch hist
_CACHE_OW_DAY_SUMMARY: dict = {}   # local_key → {"chuva_ow_mm", "hoje", "ontem"}
_CACHE_OM_FORECAST: dict = {}      # local_key → raw JSON forecast
# _OM_JANELA_HIST — janela das consultas de histórico/nowcast do Open-Meteo (24/12/2026).
# Era past_days=2&forecast_days=0: no OM "hoje" é o dia 1 da previsão, então a resposta
# terminava ONTEM 23h e a chuva de hoje (00h→agora) nunca entrava no histórico, no
# acumulo_ef nem no ultima_chuva_h — só chegava pelo detector de lag do OW day_summary
# (soma ×0.9 sem decaimento) e por uma estimativa sintética de horário. O nowcast bridge
# (últimas 6h, de hoje) também nunca casava com o histórico. Agora:
#   histórico: past_hours=48+hora_atual&forecast_hours=1   nowcast: past_hours=6&forecast_hours=1
# O histórico começa no MESMO ponto de antes (anteontem 00h) e vai até a hora corrente: não
# perde a chuva de 48–69h atrás que o efetivo/ultima_chuva_h já consideravam (uma janela
# móvel de 48h cortaria isso). past_hours=N termina na hora ANTERIOR à corrente; a precipitação
# do OM em T é a soma da hora anterior (T-1→T), então forecast_hours=1 traz a entrada de
# T=hora corrente, que já fechou (ex.: 20h54 → entrada 20:00 = chuva 19h–20h). O corte
# t <= agora_str mantém ela.
def _om_past_hours_hist(agora: datetime | None = None) -> int:
    """Horas passadas pedidas ao OM para o histórico: de anteontem 00h até a hora corrente."""
    return 48 + (agora or datetime.now(BRT)).hour


_CACHE_OM_CHUVA_RAW: dict = {}     # local_key → (times, precips)
_CACHE_OM_CHUVA_FONTE: dict = {}   # local_key → "om" | "weatherapi" (ausente = "om", do batch)
_CACHE_METAR: dict = {}            # {"estacoes": [...], "boletins": {ICAO: [...]}} — prefetch_metar
_RESUMO_LAG: dict = {"aceito": [], "descartado": []}   # impresso no fim da rodada
_CACHE_OM_VENTO_RAW: dict = {}     # local_key → (times, speeds, rajadas)
_CACHE_OM_NOWCAST_RAW: dict = {}   # local_key → {time_str: precip_bruto_mm} — ICON seamless, past_hours=6
_CACHE_THRESHOLD: dict = {}
_CACHE_MEIA_VIDA: dict = {}
_CACHE_ENSO_REGIONAL: dict = {}
_CACHE_CONFIG: dict = {}
_CACHE_ENSO_CONFIG: list = []
_CACHE_ADERENCIA_THRESHOLDS: list = []
_CACHE_VEREDICTO_PESOS: list = []
_CACHE_VEREDICTO_LIMIARES: list = []
_CACHE_MEIA_VIDA_CLIMA_MULT: list = []
_CACHE_BIOMAS: list = []
_CACHE_TRAIL_TYPE_CONFIG: list = []
_CACHE_SOLO_TYPE_CONFIG: list = []
_CACHE_INCLINACAO_CONFIG: list = []
_CACHE_SCORE_CONFIG: dict = {}
_CACHE_ADERENCIA_DESCRICOES: dict = {}

# Tabela local de fallback — usada se Supabase estiver indisponível
def _carregar_configuracoes() -> dict:
    """
    Carrega configurações do sistema da tabela configuracoes_sistema.
    Usa service key — não exposto para usuários.
    Fallback para variáveis de ambiente se Supabase falhar.
    """
    global _CACHE_CONFIG
    if _CACHE_CONFIG:
        return _CACHE_CONFIG
    try:
        url = f"{SUPABASE_URL}/rest/v1/configuracoes_sistema?select=chave,valor"
        req = urllib.request.Request(url, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
            "Content-Type":  "application/json",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            dados = json.loads(r.read())
        config = {row["chave"]: row["valor"] for row in dados}
        _CACHE_CONFIG = config
        print(f"  [Config] Carregado do Supabase: {list(config.keys())}")
        return config
    except Exception as exc:
        print(f"  [Config] Erro: {exc} — usando variáveis de ambiente")
        return {}


def _get_config(chave: str, fallback_env: str = None) -> str | None:
    """Busca configuração do Supabase com fallback para variável de ambiente."""
    config = _carregar_configuracoes()
    valor = config.get(chave)
    if valor:
        return valor
    if fallback_env:
        return os.getenv(fallback_env)
    return None


def _carregar_tabela_solo() -> list:
    """Carrega tabela mestra de solo do Supabase uma única vez por execução."""
    global _CACHE_TABELA_SOLO
    if _CACHE_TABELA_SOLO:
        return _CACHE_TABELA_SOLO

    if not SUPABASE_KEY:
        print("  [ERRO CRÍTICO] SUPABASE_KEY ausente — tabela_solo indisponível")
        return []

    try:
        url = (
            f"{SUPABASE_URL}/rest/v1/tabela_solo"
            f"?select=solo_type,bioma,regiao,clay_pct,sand_pct,texture_class"
            f"&order=solo_type.asc"
        )
        req = urllib.request.Request(
            url,
            headers={
                "apikey":        SUPABASE_KEY,
                "Authorization": f"Bearer {SUPABASE_KEY}",
                "Content-Type":  "application/json",
            }
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            dados = json.loads(r.read())
        _CACHE_TABELA_SOLO = dados
        print(f"  [Solo] Tabela mestra carregada do Supabase: {len(dados)} registros")
        return dados
    except Exception as exc:
        print(f"  [ERRO CRÍTICO] tabela_solo indisponível no Supabase: {exc} — clay_pct não será calculado")
        return []


def _lookup_solo(solo_type: str, bioma: str, regiao: str) -> dict:
    """
    Consulta tabela mestra com prioridade:
    1. Match exato: solo_type + bioma + regiao
    2. Match: solo_type + bioma + regiao=NULL (wildcard de região)
    3. Fallback: solo_type + bioma=NULL + regiao=NULL (wildcard universal)
    4. Default misto padrão
    """
    tabela = _carregar_tabela_solo()
    regiao_upper = (regiao or "").upper().strip() or None
    bioma_norm   = (bioma or "").strip() or None
    solo_norm    = (solo_type or "misto").strip().lower()

    for row in tabela:
        if (row["solo_type"] == solo_norm and
                row["bioma"] == bioma_norm and
                row["regiao"] == regiao_upper):
            return {"clay_pct": row["clay_pct"], "sand_pct": row["sand_pct"], "texture_class": row["texture_class"]}

    for row in tabela:
        if (row["solo_type"] == solo_norm and
                row["bioma"] == bioma_norm and
                row["regiao"] is None):
            return {"clay_pct": row["clay_pct"], "sand_pct": row["sand_pct"], "texture_class": row["texture_class"]}

    for row in tabela:
        if row["solo_type"] == solo_norm and row["bioma"] is None and row["regiao"] is None:
            return {"clay_pct": row["clay_pct"], "sand_pct": row["sand_pct"], "texture_class": row["texture_class"]}

    return {"clay_pct": 32, "sand_pct": 35, "texture_class": "Franco-argiloso"}


def _carregar_threshold_sazonal() -> dict:
    global _CACHE_THRESHOLD
    if _CACHE_THRESHOLD:
        return _CACHE_THRESHOLD
    try:
        url = (
            f"{SUPABASE_URL}/rest/v1/threshold_sazonal"
            f"?select=regiao,mes,threshold_descansado,threshold_saturado"
        )
        req = urllib.request.Request(url, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            dados = json.loads(r.read())
        tabela: dict = {}
        for row in dados:
            regiao = row["regiao"]
            mes    = row["mes"]
            if regiao not in tabela:
                tabela[regiao] = {}
            tabela[regiao][mes] = (row["threshold_descansado"], row["threshold_saturado"])
        _CACHE_THRESHOLD = tabela
        print(f"  [Threshold] Carregado do Supabase: {len(dados)} registros")
        return tabela
    except Exception as exc:
        print(f"  [Threshold] Erro: {exc} — sem dados; threshold de mes usa (5.0, 10.0)")
        return {}


def _carregar_meia_vida() -> dict:
    global _CACHE_MEIA_VIDA
    if _CACHE_MEIA_VIDA:
        return _CACHE_MEIA_VIDA
    try:
        url = (
            f"{SUPABASE_URL}/rest/v1/meia_vida_secagem"
            f"?select=solo_type,exposicao,regiao,meia_vida_h"
        )
        req = urllib.request.Request(url, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            dados = json.loads(r.read())
        tabela: dict = {}
        for row in dados:
            # chave (solo_type, exposicao, regiao) — regiao pode ser None (entrada global)
            tabela[(row["solo_type"], row["exposicao"], row.get("regiao"))] = row["meia_vida_h"]
        _CACHE_MEIA_VIDA = tabela
        print(f"  [MeiaVida] Carregado do Supabase: {len(dados)} registros")
        return tabela
    except Exception as exc:
        print(f"  [ERRO CRÍTICO] meia_vida_secagem indisponível no Supabase: {exc} — meia_vida usará default 24h")
        return {}


def _carregar_enso_config() -> list:
    """Carrega multiplicadores ENSO do Supabase. Fallback: registro neutro (mult=1.0)."""
    global _CACHE_ENSO_CONFIG
    if _CACHE_ENSO_CONFIG:
        return _CACHE_ENSO_CONFIG
    try:
        url = (
            f"{SUPABASE_URL}/rest/v1/enso_config"
            f"?select=fase,oni_min,oni_max,multiplicador,emoji"
            f"&ativo=eq.true&order=oni_min.desc.nullslast"
        )
        req = urllib.request.Request(url, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            dados = json.loads(r.read())
        _CACHE_ENSO_CONFIG = dados
        print(f"  [ENSO] Config carregada do Supabase: {len(dados)} fases")
        return dados
    except Exception as exc:
        print(f"  [ENSO] Erro: {exc} — usando neutro como fallback")
        return [{"fase": "neutro", "oni_min": -0.5, "oni_max": 0.5, "multiplicador": 1.00, "emoji": "🌤️"}]


def _carregar_enso_regional_mult() -> dict:
    """Carrega multiplicadores ENSO por região. Estrutura: {(fase_raw, regiao): mult}."""
    global _CACHE_ENSO_REGIONAL
    if _CACHE_ENSO_REGIONAL:
        return _CACHE_ENSO_REGIONAL
    try:
        url = (
            f"{SUPABASE_URL}/rest/v1/enso_regional_mult"
            f"?select=fase,regiao,multiplicador&ativo=eq.true"
        )
        req = urllib.request.Request(url, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            dados = json.loads(r.read())
        tabela: dict = {}
        for row in dados:
            tabela[(row["fase"], row["regiao"])] = float(row["multiplicador"])
        _CACHE_ENSO_REGIONAL = tabela
        print(f"  [ENSO Regional] Carregado do Supabase: {len(dados)} registros")
        return tabela
    except Exception as exc:
        print(f"  [ENSO Regional] Erro: {exc} — usando multiplicador global")
        return {}


def _carregar_aderencia_thresholds() -> list:
    """Carrega thresholds de aderência do Supabase. Fallback: thresholds padrão."""
    global _CACHE_ADERENCIA_THRESHOLDS
    if _CACHE_ADERENCIA_THRESHOLDS:
        return _CACHE_ADERENCIA_THRESHOLDS
    try:
        url = (
            f"{SUPABASE_URL}/rest/v1/aderencia_thresholds"
            f"?select=status,ef_min,ef_max"
            f"&ativo=eq.true&order=ef_min.asc.nullsfirst"
        )
        req = urllib.request.Request(url, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            dados = json.loads(r.read())
        _CACHE_ADERENCIA_THRESHOLDS = dados
        print(f"  [Aderência] Thresholds carregados do Supabase: {len(dados)} registros")
        return dados
    except Exception as exc:
        print(f"  [Aderência] Erro: {exc} — usando thresholds padrão")
        return [
            {"status": "SECO",                  "ef_min": None, "ef_max": 0.0},
            {"status": "GRIP PERFEITO",         "ef_min": 0.0,  "ef_max": 3.0},
            {"status": "BOA ADERÊNCIA - ÚMIDO", "ef_min": 3.0,  "ef_max": 7.0},
            {"status": "BAIXA ADERÊNCIA",       "ef_min": 7.0,  "ef_max": None},
        ]


def _carregar_veredicto_pesos() -> list:
    """Carrega pesos de risco da tabela veredicto_pesos. Fallback: lista hardcoded."""
    global _CACHE_VEREDICTO_PESOS
    if _CACHE_VEREDICTO_PESOS:
        return _CACHE_VEREDICTO_PESOS
    try:
        url = (
            f"{SUPABASE_URL}/rest/v1/veredicto_pesos"
            f"?select=fator,peso"
            f"&ativo=eq.true"
        )
        req = urllib.request.Request(url, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            dados = json.loads(r.read())
        _CACHE_VEREDICTO_PESOS = dados
        print(f"  [Veredicto] Pesos carregados do Supabase: {len(dados)} fatores")
        return dados
    except Exception as exc:
        print(f"  [Veredicto] Erro ao carregar pesos: {exc} — usando fallback")
        return [
            {"fator": "aderencia_baixa",       "peso": 3},
            {"fator": "aderencia_boa_umido",    "peso": 2},
            {"fator": "aderencia_grip",        "peso": 1},
            {"fator": "pico_3h_muito_alto",    "peso": 2},
            {"fator": "pico_3h_alto",          "peso": 1},
            {"fator": "rain_alto",             "peso": 1},
            {"fator": "vento_alto",            "peso": 1},
            {"fator": "inclinacao_alta",       "peso": 2},
            {"fator": "inclinacao_media",      "peso": 1},
            {"fator": "vento_estrutural_alto", "peso": 2},
            {"fator": "vento_estrutural_med",  "peso": 1},
            {"fator": "solo_encharcado",       "peso": 1},
            {"fator": "chuva_iminente_alta",   "peso": 2},
            {"fator": "chuva_iminente",        "peso": 1},
        ]


def _carregar_veredicto_limiares() -> list:
    """Carrega limiares de decisão da tabela veredicto_limiares. Fallback: DROP≤1, ALERTAS≤3."""
    global _CACHE_VEREDICTO_LIMIARES
    if _CACHE_VEREDICTO_LIMIARES:
        return _CACHE_VEREDICTO_LIMIARES
    try:
        url = (
            f"{SUPABASE_URL}/rest/v1/veredicto_limiares"
            f"?select=limiar_max,texto_veredicto"
            f"&ativo=eq.true&order=ordem.asc"
        )
        req = urllib.request.Request(url, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            dados = json.loads(r.read())
        _CACHE_VEREDICTO_LIMIARES = dados
        print(f"  [Veredicto] Limiares carregados do Supabase: {len(dados)} registros")
        return dados
    except Exception as exc:
        print(f"  [Veredicto] Erro ao carregar limiares: {exc} — usando fallback")
        return [
            {"limiar_max": 1, "texto_veredicto": "DROP LIBERADO"},
            {"limiar_max": 3, "texto_veredicto": "DROP LIBERADO - Veja os alertas"},
        ]


def _carregar_meia_vida_clima_mult() -> list:
    """Carrega multiplicadores climáticos de meia-vida do Supabase. Fallback: valores originais hardcoded."""
    global _CACHE_MEIA_VIDA_CLIMA_MULT
    if _CACHE_MEIA_VIDA_CLIMA_MULT:
        return _CACHE_MEIA_VIDA_CLIMA_MULT
    try:
        url = (
            f"{SUPABASE_URL}/rest/v1/meia_vida_clima_mult"
            f"?select=variavel,valor_min,valor_max,exposicao,multiplicador"
            f"&ativo=eq.true&order=id.asc"
        )
        req = urllib.request.Request(url, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            dados = json.loads(r.read())
        _CACHE_MEIA_VIDA_CLIMA_MULT = dados
        print(f"  [MeiaVida] Mult clima carregados do Supabase: {len(dados)} registros")
        return dados
    except Exception as exc:
        print(f"  [MeiaVida] Erro: {exc} — usando multiplicadores padrão")
        return [
            {"variavel": "temperatura",  "valor_min": 35,   "valor_max": None, "exposicao": None,      "multiplicador": 0.65},
            {"variavel": "temperatura",  "valor_min": 30,   "valor_max": 35,   "exposicao": None,      "multiplicador": 0.75},
            {"variavel": "temperatura",  "valor_min": 26,   "valor_max": 30,   "exposicao": None,      "multiplicador": 0.86},
            {"variavel": "temperatura",  "valor_min": None, "valor_max": 16,   "exposicao": None,      "multiplicador": 1.12},
            {"variavel": "vento",        "valor_min": 40,   "valor_max": None, "exposicao": None,      "multiplicador": 0.75},
            {"variavel": "vento",        "valor_min": 20,   "valor_max": 40,   "exposicao": None,      "multiplicador": 0.85},
            {"variavel": "vento",        "valor_min": 10.8, "valor_max": 20,   "exposicao": None,      "multiplicador": 0.92},
            {"variavel": "vento",        "valor_min": None, "valor_max": 3.6,  "exposicao": None,      "multiplicador": 1.05},
            {"variavel": "combo",        "valor_min": None, "valor_max": None, "exposicao": None,      "multiplicador": 0.80},
            {"variavel": "nebulosidade", "valor_min": 90,   "valor_max": None, "exposicao": None,      "multiplicador": 1.12},
            {"variavel": "nebulosidade", "valor_min": 70,   "valor_max": 90,   "exposicao": None,      "multiplicador": 1.06},
            {"variavel": "nebulosidade", "valor_min": None, "valor_max": 25,   "exposicao": None,      "multiplicador": 0.94},
            {"variavel": "umidade",      "valor_min": 95,   "valor_max": None, "exposicao": None,      "multiplicador": 1.15},
            {"variavel": "umidade",      "valor_min": 85,   "valor_max": 95,   "exposicao": None,      "multiplicador": 1.08},
            {"variavel": "umidade",      "valor_min": None, "valor_max": 45,   "exposicao": None,      "multiplicador": 0.93},
            {"variavel": "bikepark",     "valor_min": None, "valor_max": None, "exposicao": "fechada", "multiplicador": 0.60},
            {"variavel": "bikepark",     "valor_min": None, "valor_max": None, "exposicao": "aberta",  "multiplicador": 0.35},
        ]


# Reserva da tabela `biomas` quando a consulta falha: cópia das 17 linhas ativas do banco
# (conferida em 28/12/2026). Mudou a calibração no banco: mudar aqui e no fixture
# tests/fixtures/calibracao_modelo_25dez2026.json; tests/test_biomas_reserva.py compara os dois.
_BIOMAS_CAMPOS = ('bioma', 'exposicao', 'altitude_min', 'cidade', 'chuva_penetracao', 'vento_penetracao', 'sol_penetracao', 'tolerancia_bioma', 'mes_sazonal_inicio', 'mes_sazonal_fim', 'chuva_penetracao_sazonal', 'vento_penetracao_sazonal', 'sol_penetracao_sazonal')
_BIOMAS_RESERVA = [dict(zip(_BIOMAS_CAMPOS, t)) for t in [
    # (bioma, exposicao, altitude_min, cidade, chuva, vento, sol, tolerancia,
    #  mes_sazonal_inicio, mes_sazonal_fim, chuva_sazonal, vento_sazonal, sol_sazonal)
    ('Amazônia', 'aberta', None, None, 0.965, 0.575, 0.8, 1.0, None, None, None, None, None),
    ('Amazônia', 'fechada', None, None, 0.25, 0.1, 0.02, 1.0, None, None, None, None, None),
    ('Caatinga', 'aberta', None, None, 0.995, 0.9, 0.975, 1.0, 6, 11, 0.997, 0.95, 0.99),
    ('Caatinga', 'fechada', None, None, 0.65, 0.325, 0.225, 1.0, 6, 9, 0.85, 0.65, 0.55),
    ('Cerrado', 'aberta', 900, None, 0.99, 0.92, 0.9, 1.0, 4, 9, 0.99, 0.95, 0.95),
    ('Cerrado', 'aberta', None, None, 0.99, 0.85, 0.925, 1.0, 4, 9, 0.99, 0.93, 0.97),
    ('Cerrado', 'fechada', 900, None, 0.58, 0.26, 0.16, 1.0, 4, 9, 0.46, 0.32, 0.22),
    ('Cerrado', 'fechada', None, None, 0.6, 0.275, 0.175, 1.0, 4, 9, 0.75, 0.55, 0.45),
    ('Mata Atlântica', 'aberta', 600, None, 0.975, 0.85, 0.82, 0.75, None, None, None, None, None),
    ('Mata Atlântica', 'aberta', None, None, 0.965, 0.6, 0.775, 0.9, None, None, None, None, None),
    ('Mata Atlântica', 'fechada', 1200, None, 0.5, 0.1, 0.025, 0.5, None, None, None, None, None),
    ('Mata Atlântica', 'fechada', None, 'Jundiaí', 0.55, 0.125, 0.015, 0.7, None, None, None, None, None),
    ('Mata Atlântica', 'fechada', None, None, 0.55, 0.125, 0.015, 0.7, None, None, None, None, None),
    ('Pampa', 'aberta', None, None, 0.99, 0.95, 0.94, 1.0, 3, 8, 0.992, 0.97, 0.97),
    ('Pampa', 'fechada', None, None, 0.55, 0.225, 0.14, 1.0, 3, 8, 0.42, 0.27, 0.18),
    ('Pantanal', 'aberta', None, None, 0.99, 0.8, 0.9, 1.0, 4, 9, 0.992, 0.92, 0.96),
    ('Pantanal', 'fechada', None, None, 0.5, 0.175, 0.1, 1.0, 4, 9, 0.38, 0.22, 0.14),
]]


def _carregar_biomas() -> list:
    """Fonte única de verdade para coeficientes de dossel por bioma × exposição.
    Substitui microclima_config para drying logic (chuva_penetracao, vento_penetracao, sol_penetracao, tolerancia_bioma)."""
    global _CACHE_BIOMAS
    if _CACHE_BIOMAS:
        return _CACHE_BIOMAS
    try:
        url = (
            f"{SUPABASE_URL}/rest/v1/biomas"
            f"?select=bioma,exposicao,altitude_min,cidade,chuva_penetracao,vento_penetracao,sol_penetracao"
            f",mes_sazonal_inicio,mes_sazonal_fim"
            f",chuva_penetracao_sazonal,vento_penetracao_sazonal,sol_penetracao_sazonal"
            f",tolerancia_bioma"
            f"&ativo=eq.true&order=altitude_min.desc.nullslast"
        )
        req = urllib.request.Request(url, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            dados = json.loads(r.read())
        _CACHE_BIOMAS = dados
        print(f"  [Biomas] Tabela carregada: {len(dados)} registros")
        return dados
    except Exception as exc:
        print(f"  [Biomas] Erro: {exc} — usando a reserva do código (cópia da tabela)")
        # Guarda a reserva no cache: sem isso, cada trilha tentaria o banco de novo
        # (até 10 s de espera por trilha com o banco fora do ar).
        _CACHE_BIOMAS = [dict(r) for r in _BIOMAS_RESERVA]
        return _CACHE_BIOMAS


# Bioma dominante por macro-região, usado só quando trilhas.bioma vem nulo/desconhecido.
# Geografia padrão do Brasil: nunca deve substituir um bioma explicitamente cadastrado.
_MACRO_BIOMA_DEFAULT = {
    "SUDESTE": "Mata Atlântica",
    "SUL": "Mata Atlântica",
    "CENTRO-OESTE": "Cerrado",
    "NORDESTE": "Caatinga",
    "NORTE": "Amazônia",
}


def _lookup_bioma(trail: dict, mes: int = None) -> dict:
    """Retorna coeficientes do bioma para a trilha, aplicando sazonalidade se aplicável.
    Prioridade: override de cidade (mais específico) > altitude_min preenchida > NULL (geral).
    Fallback: sem interceptação (coeficientes = 1.0).
    mista/semi-aberta → usa 'fechada' como proxy conservador (biomas não tem essas linhas).
    bioma nulo/desconhecido → tenta o bioma dominante da macro-região da UF antes de cair
    no fallback neutro (evitar tratar trilha sem bioma cadastrado como se não tivesse
    dossel nenhum, que é o cenário MAIS leniente do sistema, não o mais conservador)."""
    bioma     = trail.get("bioma") or "Desconhecido"
    exposicao = trail.get("exposicao", "fechada")
    altitude  = trail.get("altitude_m", 0) or 0
    cidade    = trail.get("cidade")
    lookup_exposicao = "fechada" if exposicao in ("mista", "semi-aberta") else exposicao

    biomas_conhecidos = {row["bioma"] for row in _carregar_biomas()}
    if bioma not in biomas_conhecidos:
        macro = _macro_regiao(trail.get("regiao") or "")
        bioma = _MACRO_BIOMA_DEFAULT.get(macro, bioma)

    candidatos = []
    for row in _carregar_biomas():
        if row["bioma"] != bioma or row["exposicao"] != lookup_exposicao:
            continue
        row_cidade = row.get("cidade")
        if row_cidade and row_cidade != cidade:
            continue
        alt_min = row.get("altitude_min")
        if alt_min is not None and altitude < alt_min:
            continue
        candidatos.append(row)

    if not candidatos:
        return {"chuva_penetracao": 1.0, "vento_penetracao": 1.0, "sol_penetracao": 1.0, "tolerancia_bioma": 1.0}

    # Override de cidade vence qualquer faixa de altitude genérica (ex: Jundiaí/Serra
    # do Japi não segue a calibração de altitude pensada para Mantiqueira/Campos do
    # Jordão — solo granítico local drena rápido mesmo em altitude).
    candidatos.sort(key=lambda r: (0 if r.get("cidade") else 1, 0 if r.get("altitude_min") is not None else 1))
    row = candidatos[0]

    # Aplica sazonalidade se estiver no período de dossel aberto.
    # ini <= fim: intervalo normal (ex: 4-9). ini > fim: intervalo cruza a
    # virada do ano (ex: 11-2 = nov,dez,jan,fev) -- nenhum bioma usa isso
    # hoje, mas o cascateamento cobre o caso pra nao quebrar silenciosamente
    # se uma calibracao futura precisar.
    ini = row.get("mes_sazonal_inicio")
    fim = row.get("mes_sazonal_fim")
    em_periodo = bool(mes and ini and fim and (
        ini <= mes <= fim if ini <= fim else (mes >= ini or mes <= fim)
    ))
    if em_periodo:
        return {**row,
            "chuva_penetracao": row["chuva_penetracao_sazonal"],
            "vento_penetracao": row["vento_penetracao_sazonal"],
            "sol_penetracao":   row["sol_penetracao_sazonal"],
        }
    return row


def _carregar_trail_type_config() -> list:
    """Multiplicadores de meia_vida e score por trail_type × exposição.
    Centraliza: natural_meia_vida_mult (era configuracoes_sistema) e bikepark mult
    (era meia_vida_clima_mult variavel=bikepark, agora desativados nessa tabela)."""
    global _CACHE_TRAIL_TYPE_CONFIG
    if _CACHE_TRAIL_TYPE_CONFIG:
        return _CACHE_TRAIL_TYPE_CONFIG
    try:
        url = (
            f"{SUPABASE_URL}/rest/v1/trail_type_config"
            f"?select=trail_type,exposicao,meia_vida_mult,score_mult"
            f"&ativo=eq.true"
        )
        req = urllib.request.Request(url, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            dados = json.loads(r.read())
        _CACHE_TRAIL_TYPE_CONFIG = dados
        print(f"  [TrailType] Config carregada do Supabase: {len(dados)} registros")
        return dados
    except Exception as exc:
        print(f"  [TrailType] Erro: {exc} — usando valores padrão")
        return [
            {"trail_type": "natural",  "exposicao": "aberta",  "meia_vida_mult": 1.08, "score_mult": 1.00},
            {"trail_type": "natural",  "exposicao": "mista",   "meia_vida_mult": 1.15, "score_mult": 1.00},
            {"trail_type": "natural",  "exposicao": "fechada", "meia_vida_mult": 1.22, "score_mult": 1.00},
            {"trail_type": "bikepark", "exposicao": "aberta",  "meia_vida_mult": 0.35, "score_mult": 0.90},
            {"trail_type": "bikepark", "exposicao": "mista",   "meia_vida_mult": 0.48, "score_mult": 0.90},
            {"trail_type": "bikepark", "exposicao": "fechada", "meia_vida_mult": 0.60, "score_mult": 0.90},
        ]


def _lookup_trail_type(trail: dict) -> dict:
    """Retorna multiplicadores (meia_vida_mult, score_mult) para (trail_type, exposicao).
    Prioridade: match exato de exposição → row com exposicao NULL → padrão neutro."""
    trail_type = trail.get("trail_type", "natural")
    exposicao  = trail.get("exposicao", "fechada")
    rows       = _carregar_trail_type_config()

    exact   = next((r for r in rows if r["trail_type"] == trail_type and r["exposicao"] == exposicao), None)
    if exact:
        return exact
    generic = next((r for r in rows if r["trail_type"] == trail_type and r["exposicao"] is None), None)
    if generic:
        return generic
    return {"meia_vida_mult": 1.0, "score_mult": 1.0}


def _carregar_solo_type_config() -> list:
    """Carrega configuração de solo_type do Supabase. Fallback: valores originais hardcoded."""
    global _CACHE_SOLO_TYPE_CONFIG
    if _CACHE_SOLO_TYPE_CONFIG:
        return _CACHE_SOLO_TYPE_CONFIG
    try:
        url = (
            f"{SUPABASE_URL}/rest/v1/solo_type_config"
            f"?select=solo_type,fator_absorcao_base,score_mult"
            f"&ativo=eq.true"
        )
        req = urllib.request.Request(url, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            dados = json.loads(r.read())
        _CACHE_SOLO_TYPE_CONFIG = dados
        print(f"  [Solo] Config carregada do Supabase: {len(dados)} tipos")
        return dados
    except Exception as exc:
        print(f"  [Solo] Erro: {exc} — usando valores padrão")
        return [
            {"solo_type": "terra",    "fator_absorcao_base": 0.80, "score_mult": 1.05},
            {"solo_type": "preto",    "fator_absorcao_base": 0.60, "score_mult": 0.95},
            {"solo_type": "misto",    "fator_absorcao_base": 0.55, "score_mult": 1.00},
            {"solo_type": "misto_mg", "fator_absorcao_base": 0.45, "score_mult": 0.92},
            {"solo_type": "pedra",    "fator_absorcao_base": 0.25, "score_mult": 0.80},
            {"solo_type": "ferro",    "fator_absorcao_base": 0.30, "score_mult": 0.85},
        ]


def _carregar_inclinacao_config() -> list:
    """Carrega penalizadores de inclinação do Supabase. Fallback: valores originais hardcoded."""
    global _CACHE_INCLINACAO_CONFIG
    if _CACHE_INCLINACAO_CONFIG:
        return _CACHE_INCLINACAO_CONFIG
    try:
        url = (
            f"{SUPABASE_URL}/rest/v1/inclinacao_config"
            f"?select=tipo,valor_min,valor_max,delta_fator"
            f"&ativo=eq.true&order=id.asc"
        )
        req = urllib.request.Request(url, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            dados = json.loads(r.read())
        _CACHE_INCLINACAO_CONFIG = dados
        print(f"  [Inclinação] Config carregada do Supabase: {len(dados)} registros")
        return dados
    except Exception as exc:
        print(f"  [Inclinação] Erro: {exc} — usando valores padrão")
        return [
            {"tipo": "inclinacao", "valor_min": 30,  "valor_max": None, "delta_fator": -0.22},
            {"tipo": "inclinacao", "valor_min": 20,  "valor_max": 30,   "delta_fator": -0.15},
            {"tipo": "inclinacao", "valor_min": 10,  "valor_max": 20,   "delta_fator": -0.08},
            {"tipo": "desnivel",   "valor_min": 800, "valor_max": None, "delta_fator": -0.18},
            {"tipo": "desnivel",   "valor_min": 500, "valor_max": 800,  "delta_fator": -0.10},
            {"tipo": "desnivel",   "valor_min": 300, "valor_max": 500,  "delta_fator": -0.05},
        ]


def _carregar_score_config() -> dict:
    """Carrega coeficientes de score de configuracoes_sistema (grupo=scoring). Fallback: hardcoded."""
    global _CACHE_SCORE_CONFIG
    if _CACHE_SCORE_CONFIG:
        return _CACHE_SCORE_CONFIG
    try:
        url = (
            f"{SUPABASE_URL}/rest/v1/configuracoes_sistema"
            f"?select=chave,valor"
            f"&grupo=eq.scoring&ativo=eq.true"
        )
        req = urllib.request.Request(url, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            dados = json.loads(r.read())
        config = {}
        for row in dados:
            try:
                config[row["chave"]] = float(row["valor"])
            except (ValueError, TypeError):
                pass  # ignora linhas com valor não-numérico (ex: notas de migração)
        _CACHE_SCORE_CONFIG = config
        print(f"  [Score] Config carregada do Supabase: {len(config)} chaves")
        return config
    except Exception as exc:
        print(f"  [Score] Erro: {exc} — usando valores padrão")
        return {
            "coef_rain":                  0.6,
            "coef_pico_descansado":       0.7,
            "coef_pico_molhado":          1.0,
            "coef_acumulo":               0.3,
            "coef_base":                 10.0,
            "pico_threshold":            10.0,
            "bikepark_acumulo_threshold":  5.0,
            "bikepark_score_mult":         0.90,
            "bikepark_saturado_threshold": 10.0,
        }


def _carregar_aderencia_descricoes() -> dict:
    """Carrega descrições de aderência do Supabase. Fallback: {} (dict inline de _descricao_aderencia())."""
    global _CACHE_ADERENCIA_DESCRICOES
    if _CACHE_ADERENCIA_DESCRICOES:
        return _CACHE_ADERENCIA_DESCRICOES
    try:
        url = (
            f"{SUPABASE_URL}/rest/v1/aderencia_descricoes"
            f"?select=status,solo_type,texto"
            f"&ativo=eq.true"
        )
        req = urllib.request.Request(url, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            dados = json.loads(r.read())
        config = {(row["status"], row["solo_type"]): row["texto"] for row in dados}
        _CACHE_ADERENCIA_DESCRICOES = config
        print(f"  [Aderência] Descrições carregadas do Supabase: {len(config)} registros")
        return config
    except Exception as exc:
        print(f"  [Aderência] Erro ao carregar descrições: {exc} — usando dict inline")
        return {}


def _resolver_solo(lat: float, lon: float, solo_type: str = "misto",
                   bioma: str = "Desconhecido", regiao: str = "SP") -> dict | None:
    """Resolve clay_pct/sand_pct/texture_class via tabela mestra do Supabase."""
    key = (round(lat, 4), round(lon, 4))
    if key in _CACHE_SOLO:
        return _CACHE_SOLO[key]

    resultado = _lookup_solo(solo_type, bioma, regiao)
    _CACHE_SOLO[key] = resultado
    print(f"  [Solo] {solo_type}/{bioma}/{regiao} → clay={resultado['clay_pct']}%, sand={resultado['sand_pct']}%, texture={resultado['texture_class']}")
    return resultado


def fator_absorcao(trail: dict) -> float:
    solo_cfgs = _carregar_solo_type_config()
    solo_cfg  = next((c for c in solo_cfgs if c["solo_type"] == trail.get("solo_type")), None)

    if trail.get("clay_pct") is not None:
        base = round(0.20 + (trail["clay_pct"] / 100) * 1.60, 3)
        base = max(0.25, min(0.90, base))
    else:
        base = solo_cfg["fator_absorcao_base"] if solo_cfg else 0.55

    # FIX #5: exposicao removida daqui — já está embutida na meia_vida base por (solo_type, exposicao)
    # Manter aqui causava triple counting: fator_absorcao + _meia_vida + _ajustar_meia_vida_clima
    alt_bonus_min = float(_get_config("altitude_bonus_min") or 1200)
    alt_bonus     = float(_get_config("altitude_bonus")     or 0.05)
    if trail.get("altitude_m") is not None and trail["altitude_m"] > alt_bonus_min:
        base += alt_bonus
    # bikepark: terra compactada e drenagem projetada — comportamento neutro
    # penalizador removido; proteção de veredicto já garantida pela regra BAIXA ADERÊNCIA

    inclinacao = calcular_inclinacao(trail)
    inclinacao_cfgs = _carregar_inclinacao_config()
    if inclinacao is not None:
        for ic in (c for c in inclinacao_cfgs if c["tipo"] == "inclinacao"):
            if inclinacao >= ic["valor_min"] and (ic["valor_max"] is None or inclinacao <= ic["valor_max"]):
                base += ic["delta_fator"]
                break
    elif trail.get("desnivel_m") is not None:
        d = trail["desnivel_m"]
        for ic in (c for c in inclinacao_cfgs if c["tipo"] == "desnivel"):
            if d >= ic["valor_min"] and (ic["valor_max"] is None or d <= ic["valor_max"]):
                base += ic["delta_fator"]
                break

    return max(0.05, min(1.0, base))

def calcular_score_trilha(rain_mm: float, acumulo_ef: float, pico_3h: float,
                          trail: dict, mes: int, enso: dict) -> dict:
    sc              = _carregar_score_config()
    pico_thr        = float(sc.get("pico_threshold",           10.0))
    coef_pico_desc  = float(sc.get("coef_pico_descansado",      0.7))
    coef_pico_mol   = float(sc.get("coef_pico_molhado",         1.0))
    coef_rain       = float(sc.get("coef_rain",                 0.6))
    coef_acumulo    = float(sc.get("coef_acumulo",              0.3))
    coef_base       = float(sc.get("coef_base",                10.0))
    bk_acumulo_thr  = float(sc.get("bikepark_acumulo_threshold", 5.0))
    ttc_score_mult  = _lookup_trail_type(trail)["score_mult"]

    limiar_descanso = threshold_solo_descansado(mes, enso, trail)
    fator  = fator_absorcao(trail)
    solo_descansado = acumulo_ef < limiar_descanso

    if pico_3h >= pico_thr:
        impacto = pico_3h * (coef_pico_desc if solo_descansado else coef_pico_mol)
    else:
        impacto = rain_mm * coef_rain if solo_descansado else (rain_mm + acumulo_ef * coef_acumulo)

    impacto *= fator

    # FIX #7: solo_mult só aplicado quando clay_pct NÃO disponível
    # Quando clay_pct vem da tabela mestra, fator_absorcao já é calculado por ele
    # aplicar solo_mult manual por cima contradiz o dado real de argila
    if trail.get("clay_pct") is None:
        solo_cfg = next(
            (c for c in _carregar_solo_type_config() if c["solo_type"] == trail.get("solo_type", "terra")),
            None,
        )
        impacto *= solo_cfg["score_mult"] if solo_cfg else 1.0

    if trail.get("trail_type") == "bikepark":
        if acumulo_ef < bk_acumulo_thr:
            impacto *= ttc_score_mult

    score = max(0.0, min(100.0, impacto * coef_base))
    return {
        "score": round(score, 1),
        "solo_descansado": solo_descansado,
        "limiar_descanso": round(limiar_descanso, 1),
        "impacto": round(impacto, 2),
    }

def _descricao_aderencia(status: str, trail: dict, saturado: bool = False) -> str:
    trail_type = trail.get("trail_type", "natural")
    descricoes = _carregar_aderencia_descricoes()
    if trail_type == "bikepark" and saturado:
        texto = descricoes.get(("BIKEPARK_SATURADO", "default"))
        return texto or "Bike park saturado. Drenagem insuficiente para o volume acumulado — risco de lama, valetas e perda de tração."
    solo_type = trail["solo_type"]
    texto = descricoes.get((status, solo_type)) or descricoes.get((status, "default"))
    return texto or f"Solo em condição de {status.lower()}."

def calcular_aderencia(rain_mm: float, trail: dict, acumulo_ef: float = 0.0,
                       pico_3h: float = 0.0, mes: int = None, enso: dict = None,
                       garoa_ativa: bool = False,
                       secagem_bloqueada: bool = False) -> dict:
    if mes is None:
        mes = datetime.now(timezone(timedelta(hours=-3))).month
    if enso is None:
        enso = {"mult": 1.0, "fase": "ENSO Neutro"}

    base = calcular_score_trilha(rain_mm, acumulo_ef, pico_3h, trail, mes, enso)
    s = base["score"]

    # ef_normalizado calculado antes de _bikepark_saturado: ambas as comparações
    # (aderência e saturação de bikepark) precisam operar no mesmo espaço normalizado
    # para evitar o gap onde ef_norm > 7.0 (BAIXA) mas acumulo_ef < sat×fator_tol (BOA).
    fator_tol = fator_tolerancia(trail)
    ef_normalizado = acumulo_ef / fator_tol if fator_tol > 0 else acumulo_ef

    saturado = _bikepark_saturado(trail, acumulo_ef, ef_normalizado, mes, enso)

    # Thresholds carregados do Supabase (tabela aderencia_thresholds).
    # aderencia_status reflete o estado ATUAL do solo (histórico), sem pico_3h forecast.
    # pico_3h entra no veredicto como fator de risco, não na condição presente do solo.

    status = "BAIXA ADERÊNCIA"  # default seguro caso nenhum threshold dê match
    for thr in _carregar_aderencia_thresholds():
        ef_min = thr["ef_min"]
        ef_max = thr["ef_max"]
        # SECO (ef_min=null): inclusivo no upper (captura ef==0)
        # Demais: lower inclusivo, upper exclusivo
        acima  = ef_min is None or ef_normalizado >= ef_min
        abaixo = (ef_max is None or
                  (ef_normalizado <= ef_max if ef_min is None else ef_normalizado < ef_max))
        if acima and abaixo:
            status = thr["status"]
            break

    # Fator de recuperação: solo abaixo de 1.5x o threshold sazonal não justifica BAIXA ADERÊNCIA
    # 2.5x era excessivo: com base=8mm em junho (SP), bloqueava BAIXA até 18mm de ef — irreal.
    # 1.5x: em verão (base≈2mm) o guard nunca dispara (BAIXA começa em 6.3mm); em inverno
    # (base=8mm, limiar_descanso≈7.2) bloqueia até 10.8mm, deixando trilhas >11mm irem a BAIXA.
    # Exceções: bikepark saturado mantém BAIXA; atmosfera saturada (umidade + nuvens observadas)
    # bloqueia a recuperação. A chuva PREVISTA não entra aqui (27/12/2026): o status é o solo de
    # agora, e previsão não é chuva que caiu. Ela pesa no veredicto (score, overrides de chuva
    # futura) e na aderencia_futura.
    limiar_descanso = threshold_solo_descansado(mes, enso, trail)
    if (status == "BAIXA ADERÊNCIA"
            and acumulo_ef < limiar_descanso * 1.5
            and not saturado
            and not secagem_bloqueada):
        status = "BOA ADERÊNCIA - ÚMIDO"

    if trail.get("trail_type") == "bikepark":
        if saturado:
            pass  # BAIXA ADERÊNCIA permitida — solo saturado (threshold dinâmico com sensibilidade)
        else:
            if status == "BAIXA ADERÊNCIA":
                status = "BOA ADERÊNCIA - ÚMIDO"  # teto quando solo não está saturado
        if acumulo_ef >= 2.0 and status == "SECO":
            status = "GRIP PERFEITO"  # nunca SECO com umidade real no solo

    # Garoa ativa: superfície molhada mesmo com solo em GRIP PERFEITO.
    # O dossel intercepta ~80% dos mm (chuva_penetracao), mas raízes/pedras/folhas da trilha
    # ficam molhadas. Badge verde enganaria o rider — sinalizar como ÚMIDO.
    if garoa_ativa and status == "GRIP PERFEITO":
        status = "BOA ADERÊNCIA - ÚMIDO"

    emojis = {"SECO": "🟡", "GRIP PERFEITO": "🟢", "BOA ADERÊNCIA - ÚMIDO": "🔵", "BAIXA ADERÊNCIA": "🔴"}
    cores  = {"SECO": "#eab308", "GRIP PERFEITO": "#22c55e", "BOA ADERÊNCIA - ÚMIDO": "#84cc16", "BAIXA ADERÊNCIA": "#ef4444"}
    desc = _descricao_aderencia(status, trail, saturado=saturado)

    # Threshold efetivo para GRIP PERFEITO em unidades de acumulo_ef (estado histórico do solo).
    # Frontend usa este valor para a barra de progresso — elimina o 3.0 hardcoded.
    grip_ef_max = next(
        (t["ef_max"] for t in _carregar_aderencia_thresholds() if t.get("status") == "GRIP PERFEITO"),
        3.0
    )
    grip_threshold_ef = round(grip_ef_max * fator_tol, 3) if fator_tol > 0 else grip_ef_max

    return {
        "status": status,
        "score": s,
        "solo_descansado": base["solo_descansado"],
        "limiar_descanso": base["limiar_descanso"],
        "impacto": base["impacto"],
        "saturado": saturado,
        "emoji": emojis[status],
        "cor": cores[status],
        "desc": desc,
        "grip_threshold_ef": grip_threshold_ef,
    }

_TETO_PONTOS_PREVISAO = 2


def veredicto(aderencia: dict, rain_mm: float, wind_ms: float, pico_3h: float = 0.0,
              inclinacao: float | None = None, trail: dict | None = None,
              acumulo_ef: float = 0.0, vento_hist: dict | None = None,
              aderencia_futura: dict = None,
              pico_proximas_3h: float = 0.0) -> dict:
    # NOTA: avaliação sempre acontece em Python. Adicionar fator no banco
    # sem atualizar o código não tem efeito.
    peso_por_fator = {p["fator"]: p["peso"] for p in _carregar_veredicto_pesos()}
    limiares       = _carregar_veredicto_limiares()
    lim_liberado   = limiares[0]["limiar_max"] if len(limiares) > 0 else 1
    lim_alertas    = limiares[1]["limiar_max"] if len(limiares) > 1 else 3

    status = aderencia["status"]
    risco = 0
    # Pontos que vêm só da PREVISÃO (chuva, pancada, vento, piora prevista do solo) somam no
    # máximo _TETO_PONTOS_PREVISAO (27/12/2026). Antes a mesma chuva prevista entrava 4–5 vezes
    # (rain_alto, pico, piora_prevista_severa, inclinada com chuva...) e grip perfeito com 7–9 mm
    # previstos e céu limpo saía MELHOR ESPERAR (ZigZag, Trilha do cipó). Com o solo bom, a
    # previsão sozinha leva no máximo a "Veja os alertas"; ESPERAR por previsão vem das regras
    # fortes (mtb_regras_previsao e pisos de rajada).
    risco_prev = 0
    motivos = []

    if status == "BAIXA ADERÊNCIA":
        risco += peso_por_fator.get("aderencia_baixa", 3)
        motivos.append("aderência baixa")
    elif status == "BOA ADERÊNCIA - ÚMIDO":
        risco += peso_por_fator.get("aderencia_boa_umido", 2)
        motivos.append("solo úmido")
    elif status == "GRIP PERFEITO":
        risco += peso_por_fator.get("aderencia_grip", 1)
        motivos.append("aderência boa")

    if pico_3h >= 15.0:
        risco_prev += peso_por_fator.get("pico_3h_muito_alto", 2)
        motivos.append("pico_3h muito alto")
    elif pico_3h >= 10.0:
        risco_prev += peso_por_fator.get("pico_3h_alto", 1)
        motivos.append("pico_3h alto")

    if pico_proximas_3h >= 10.0:
        risco_prev += peso_por_fator.get("chuva_iminente_alta", 2)
        motivos.append("chuva intensa iminente nas próximas 3h")
    elif pico_proximas_3h >= 5.0:
        risco_prev += peso_por_fator.get("chuva_iminente", 1)
        motivos.append("chuva iminente nas próximas 3h")

    if rain_mm >= 8.0:
        risco_prev += peso_por_fator.get("rain_alto", 1)
        motivos.append("chuva acumulada relevante")

    if wind_ms >= 12.0:
        risco_prev += peso_por_fator.get("vento_alto", 1)
        motivos.append("vento forte")

    if inclinacao is not None:
        # Inclinação só agrava com o solo molhado de verdade (27/12/2026). Antes bastava chuva
        # prevista ou 0.1mm no solo, e grip perfeito em trilha íngreme ganhava +2.
        solo_com_umidade = status in ("BOA ADERÊNCIA - ÚMIDO", "BAIXA ADERÊNCIA")
        if solo_com_umidade:
            if inclinacao > 30:
                risco += peso_por_fator.get("inclinacao_alta", 2)
                motivos.append("inclinação muito alta")
            elif inclinacao > 20:
                risco += peso_por_fator.get("inclinacao_media", 1)
                motivos.append("inclinação alta")

    if trail is not None and trail.get("trail_type") == "bikepark":
        # Solo em BAIXA ADERÊNCIA = encharcado além da drenagem do bikepark — não reduz
        if status != "BAIXA ADERÊNCIA":
            risco -= peso_por_fator.get("bikepark_reduz", 1)
            motivos.append("bikepark reduz severidade")
        if aderencia.get("saturado"):
            risco += peso_por_fator.get("bikepark_saturado", 2)
            motivos.append("bikepark saturado")

    if trail is not None and trail.get("trail_type") == "natural":
        if status in ("BOA ADERÊNCIA - ÚMIDO", "BAIXA ADERÊNCIA"):
            risco += peso_por_fator.get("trilha_natural_umida", 1)
            motivos.append("trilha natural com solo úmido")
        elif inclinacao is not None and inclinacao > 20 and rain_mm > 0:
            risco_prev += peso_por_fator.get("trilha_natural_inclinada", 1)
            motivos.append("trilha natural inclinada com chuva prevista")

    # Vento histórico: impacto no veredicto por nível graduado. O motivo diz "nas últimas 48h"
    # (29/12/2026): sem isso, "vento de tempestade" parecia previsão (Descida Bananal, rajada
    # prevista de 19 km/h).
    if vento_hist is not None:
        nivel = vento_hist.get("nivel_vento", 0)
        solo_encharcado = aderencia.get("solo_descansado") is False  # acumulo_ef >= threshold

        if nivel >= 3:
            # Tempestade (>60 km/h sustentado ou >55 km/h rajada): sobe veredicto automaticamente
            risco += peso_por_fator.get("vento_estrutural_alto", 2)
            motivos.append("vento de tempestade nas últimas 48h — risco de árvores caídas na trilha")
        elif nivel == 2:
            # Ventos fortes (55–60 km/h sustentado ou 50–55 km/h rajada)
            risco += peso_por_fator.get("vento_estrutural_med", 1)
            motivos.append("ventos fortes nas últimas 48h — atenção a galhos e árvores na trilha")
            # Combinação solo encharcado + ventos fortes: raízes instáveis → adicional
            if solo_encharcado:
                risco += peso_por_fator.get("solo_encharcado", 1)
                motivos.append("solo encharcado aumenta o risco de queda de árvores")
        elif nivel == 1:
            # Moderado a forte (45–55 km/h sustentado ou 40–50 km/h rajada): impacto só se solo encharcado
            if solo_encharcado:
                risco += peso_por_fator.get("solo_encharcado", 1)
                motivos.append("vento moderado nas últimas 48h com solo encharcado — atenção a galhos")

    rajada_kmh = trail.get("rajada_max_kmh", 0.0) if trail else 0.0
    exposicao = (trail or {}).get("exposicao", "aberta")
    thresh_rajada = 25.0 if exposicao == "aberta" else 30.0
    if rajada_kmh >= _regras.RAJADA_ALERTA_KMH:
        # Rajada de tempestade PREVISTA (não histórica). Peso 2 desde 27/12/2026 (era 3): com 3,
        # 40 km/h levava grip perfeito em trilha natural a MELHOR ESPERAR, enquanto a regra das
        # 12h e a dos 3 dias dizem que 40–50 km/h é alerta. Os pisos abaixo garantem a mesma
        # régua: >= 40 nunca DROP LIBERADO limpo, >= 50 sempre MELHOR ESPERAR.
        risco += peso_por_fator.get("rajada_tempestade", 2)
        motivos.append(f"rajada de tempestade prevista {rajada_kmh} km/h — risco severo de queda de árvores")
    elif rajada_kmh >= thresh_rajada:
        risco_prev += peso_por_fator.get("rajada_prevista", 1)
        motivos.append(f"rajada prevista {rajada_kmh} km/h ({exposicao})")

    _sev = {"SECO": 0, "GRIP PERFEITO": 1, "BOA ADERÊNCIA - ÚMIDO": 2, "BAIXA ADERÊNCIA": 3}
    if aderencia_futura is not None:
        sev_a = _sev.get(status, 0)
        sev_f = _sev.get(aderencia_futura.get("status", status), 0)
        if sev_f > sev_a:
            if aderencia_futura["status"] == "BAIXA ADERÊNCIA" and status != "BAIXA ADERÊNCIA":
                risco_prev += peso_por_fator.get("piora_prevista_severa", 2)
                motivos.append("piora prevista severa")
            elif aderencia_futura["status"] == "BOA ADERÊNCIA - ÚMIDO" and status in ("SECO", "GRIP PERFEITO"):
                risco_prev += peso_por_fator.get("piora_prevista", 1)
                motivos.append("piora prevista")
        elif sev_f < sev_a:
            risco_prev -= peso_por_fator.get("melhora_prevista", 1)
            motivos.append("melhora prevista")

    risco = max(0, risco + min(risco_prev, _TETO_PONTOS_PREVISAO))
    if rajada_kmh >= _regras.RAJADA_ESPERAR_KMH:
        risco = max(risco, lim_alertas + 1)
    elif rajada_kmh >= _regras.RAJADA_ALERTA_KMH:
        risco = max(risco, lim_liberado + 1)

    if risco <= lim_liberado:
        return {
            "texto": "DROP LIBERADO",
            "emoji": "✅",
            "cor": "#16a34a",
            "bg": "#f0fdf4",
            "risco": risco,
            "motivo": ", ".join(motivos) if motivos else "condição favorável",
            "texto_dinamico": "",
        }
    elif risco <= lim_alertas:
        return {
            "texto": "DROP LIBERADO - Veja os alertas",
            "emoji": "⚠️",
            "cor": "#d97706",
            "bg": "#fffbeb",
            "risco": risco,
            "motivo": ", ".join(motivos) if motivos else "atenção por combinação de fatores",
            "texto_dinamico": "",
        }
    return {
        "texto": "MELHOR ESPERAR",
        "emoji": "🛑",
        "cor": "#ef4444",
        "bg": "#fef2f2",
        "risco": risco,
        "motivo": ", ".join(motivos) if motivos else "risco elevado",
        "texto_dinamico": "",
    }


def _carregar_ids_com_favorito() -> set | None:
    """
    Retorna conjunto de trilha_id (UUID) que possuem ao menos 1 favorito.
    Retorna None em caso de erro na API — o chamador deve processar tudo como fallback.
    """
    if not SUPABASE_KEY:
        return None
    try:
        url = f"{SUPABASE_URL}/rest/v1/favoritos?select=trilha_id"
        req = urllib.request.Request(url, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            rows = json.loads(r.read())
        ids = {row["trilha_id"] for row in rows}
        print(f"  [Favoritos] {len(ids)} trilha(s) com ao menos 1 favorito")
        return ids
    except Exception as exc:
        print(f"  [Favoritos] Erro ao carregar: {exc} — processando todas as trilhas")
        return None


# Upsert com merge-duplicates so sobrescreve as colunas presentes no payload --
# ao contrario do antigo DELETE+INSERT, uma trilha desfavoritada nao teria mais
# nenhum campo velho (rain_mm, meia_vida_h, veredicto antigo, etc.) limpo,
# ficando com dados de dias atras "congelados" sob um gerado_em novo. Lista
# explicita todo campo de condicoes fora trilha_id/gerado_em/aderencia_status/
# veredicto/veredicto_12h como null para replicar a limpeza completa.
_CONDICOES_CAMPOS_NULOS = {
    "aderencia_score": None, "aderencia_desc": None,
    "rain_mm": None, "rain_12h": None, "wind_ms": None, "wind_12h": None,
    "pop_24h": None, "pop_12h": None, "temp_max": None, "temp_min": None,
    "pico_3h": None, "chuva_solo_48h": None, "acumulo_ef": None, "ultima_chuva_h": None,
    "meia_vida_base_h": None, "meia_vida_h": None, "cloud_pct": None, "humidity_pct": None,
    "temp_media_c": None, "rajada_max_kmh": None, "horarios_chuva": None, "frase_secagem": None,
    "solo_descansado": None, "limiar_descanso": None, "clay_pct": None, "sand_pct": None,
    "texture_class": None, "inclinacao": None, "enso_fase": None, "enso_oni": None,
    "fonte": None, "alerta_vento_nivel": None, "alerta_vento_kmh": None, "alerta_rajada_kmh": None,
    "aderencia_futura_status": None, "aderencia_futura_label": None, "aderencia_futura_rain": None,
    "texto_dinamico": None, "motivo_veredicto": None, "grip_threshold_ef": None,
    "fds_d1_veredicto": None, "fds_d1_rain": None, "fds_d1_wind": None, "fds_d1_rajada": None,
    "fds_d1_temp": None, "fds_d1_temp_min": None, "fds_d1_pop": None,
    "fds_d2_veredicto": None, "fds_d2_rain": None, "fds_d2_wind": None, "fds_d2_rajada": None,
    "fds_d2_temp": None, "fds_d2_temp_min": None, "fds_d2_pop": None,
    "fds_d3_veredicto": None, "fds_d3_rain": None, "fds_d3_wind": None, "fds_d3_rajada": None,
    "fds_d3_temp": None, "fds_d3_temp_min": None, "fds_d3_pop": None,
    "dados_json": None, "historico_atualizado_em": None,
}

# Colunas de previsão do tempo que o Hourly (mtb-forecast-only.py) grava para TODAS as
# trilhas, inclusive as sem favorito (26/12/2026). O 'SEM FAVORITO' não apaga essas: são só
# o tempo do grupo de clima, valem com ou sem modelo de solo, e apagá-las deixava a trilha
# sem previsão até a rodada seguinte do Hourly. O resto (solo, veredictos, histórico) continua
# nulo aqui e o histórico de clima é regravado logo depois por scripts/clima_sem_favorito.py.
_CONDICOES_PREVISAO_HOURLY = frozenset({
    "rain_12h", "wind_12h", "pop_12h", "pico_3h",
    *(f"fds_d{d}_{c}" for d in (1, 2, 3) for c in ("rain", "wind", "rajada", "temp", "temp_min", "pop")),
})


def gravar_sem_favorito_bulk(trilhas: list) -> None:
    """
    Grava em lote registros 'SEM FAVORITO' em condicoes.
    Upsert bulk (on_conflict=trilha_id): 1 chamada API, atomica -- nunca existe
    uma janela sem a linha (ao contrario do antigo DELETE bulk + INSERT bulk).
    Mantém a previsão do Hourly (_CONDICOES_PREVISAO_HOURLY).
    """
    if not SUPABASE_KEY or not trilhas:
        return
    gerado_em = datetime.now(BRT).isoformat()
    nulos = {k: v for k, v in _CONDICOES_CAMPOS_NULOS.items() if k not in _CONDICOES_PREVISAO_HOURLY}

    payload = json.dumps([{
        **nulos,
        "trilha_id":        t["id"],
        "gerado_em":        gerado_em,
        "aderencia_status": "SEM FAVORITO",
        "veredicto":        "Favorite esta trilha para gerar as condições",
        "veredicto_12h":    "Favorite esta trilha para gerar as condições",
    } for t in trilhas]).encode("utf-8")

    url_ins = f"{SUPABASE_URL}/rest/v1/condicoes?on_conflict=trilha_id"
    req_ins = urllib.request.Request(url_ins, data=payload, headers={
        "apikey":        SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type":  "application/json",
        "Prefer":        "resolution=merge-duplicates,return=minimal",
    })
    req_ins.get_method = lambda: "POST"
    try:
        with urllib.request.urlopen(req_ins, timeout=15):
            pass
        print(f"  [SEM FAVORITO] {len(trilhas)} trilha(s) gravadas em lote (upsert, 1 chamada API)")
    except Exception as exc:
        print(f"  [Supabase] [ERRO] gravar_sem_favorito_bulk: {exc}")


def gravar_supabase(trilha_name: str, resultado: dict):
    """
    Grava condições da trilha no Supabase após processar.
    Retorna trilha_id (str) em caso de sucesso, None caso contrário.
    Falha silenciosa — nunca interrompe o fluxo do agent.
    """
    if not SUPABASE_KEY:
        return None
    try:
        # Busca o id da trilha pelo nome
        url_busca = (
            f"{SUPABASE_URL}/rest/v1/trilhas"
            f"?name=eq.{urllib.parse.quote(trilha_name)}"
            f"&select=id"
            f"&limit=1"
        )
        req = urllib.request.Request(
            url_busca,
            headers={
                "apikey": SUPABASE_KEY,
                "Authorization": f"Bearer {SUPABASE_KEY}",
                "Content-Type": "application/json",
            }
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            trilhas = json.loads(r.read())
        if not trilhas:
            print(f"  [Supabase] Trilha '{trilha_name}' não encontrada no banco.")
            return False
        trilha_id = trilhas[0]["id"]

        # Monta payload com condições
        aderencia = resultado.get("aderencia", {})
        veredicto = resultado.get("veredicto", {})
        veredicto_12h = resultado.get("veredicto_12h", {})
        vento_hist = resultado.get("vento_hist", {})
        enso = resultado.get("enso", {})
        fds = resultado.get("fds", {})

        payload = json.dumps({
            "trilha_id":          trilha_id,
            "gerado_em":          datetime.now(BRT).isoformat(),
            "aderencia_status":   aderencia.get("status"),
            "aderencia_score":    aderencia.get("score"),
            "aderencia_desc":     aderencia.get("desc"),
            "veredicto":          veredicto.get("texto"),
            "veredicto_12h":      veredicto_12h.get("veredicto", {}).get("texto"),
            "rain_mm":            resultado.get("rain"),
            "rain_12h":           veredicto_12h.get("rain"),
            "wind_ms":            resultado.get("wind"),
            "wind_12h":           veredicto_12h.get("wind"),
            # Rajada das próximas 12h: a do veredicto do dia e dos alertas no app/e-mail
            # (28/12/2026). Antes só o Hourly gravava esta coluna; o pipeline, só no log.
            "rajada_12h":         veredicto_12h.get("rajada"),
            "pop_24h":            resultado.get("pop"),
            "pop_12h":            veredicto_12h.get("pop"),
            "temp_max":           resultado.get("temp_max"),
            "temp_min":           resultado.get("temp_min"),
            "pico_3h":            resultado.get("pico_3h"),
            "chuva_solo_48h":        resultado.get("chuva_solo_48h"),
            "acumulo_ef":         resultado.get("acumulo_ef"),
            "ultima_chuva_h":     resultado.get("ultima_chuva_h"),
            "meia_vida_base_h":   resultado.get("meia_vida_base_h"),
            "meia_vida_h":        resultado.get("meia_vida_h"),
            "cloud_pct":          resultado.get("nublado_pct"),
            "humidity_pct":       resultado.get("umidade_pct"),
            "temp_media_c":       resultado.get("temp_media_c"),
            "rajada_max_kmh":       resultado.get("rajada_max_kmh"),
            "horarios_chuva":     resultado.get("horarios_chuva"),
            "frase_secagem":      resultado.get("resumo_secagem_frase"),
            "solo_descansado":    aderencia.get("solo_descansado"),
            "limiar_descanso":    resultado.get("limiar_descanso"),
            "clay_pct":           resultado.get("clay_pct"),
            "sand_pct":           resultado.get("sand_pct"),
            "texture_class":      resultado.get("texture_class"),
            "inclinacao":         resultado.get("inclinacao"),
            "enso_fase":          enso.get("fase"),
            "enso_oni":           enso.get("oni"),
            "fonte":              resultado.get("fonte"),
            "alerta_vento_nivel": vento_hist.get("nivel_vento"),
            "alerta_vento_kmh":   vento_hist.get("vento_max_kmh"),
            "alerta_rajada_kmh":  vento_hist.get("rajada_max_kmh"),
            "aderencia_futura_status": resultado.get("aderencia_futura", {}).get("status"),
            "aderencia_futura_label":  resultado.get("aderencia_futura", {}).get("label"),
            "aderencia_futura_rain":   resultado.get("aderencia_futura", {}).get("rain_mm"),
            "texto_dinamico":          veredicto.get("texto_dinamico"),
            "motivo_veredicto":        veredicto.get("motivo"),
            "grip_threshold_ef":       aderencia.get("grip_threshold_ef"),
            "fds_d1_veredicto":   fds.get("d1", {}).get("veredicto", {}).get("texto"),
            "fds_d1_rain":        fds.get("d1", {}).get("rain"),
            "fds_d1_wind":        fds.get("d1", {}).get("wind"),
            "fds_d1_rajada":        fds.get("d1", {}).get("rajada"),
            "fds_d1_temp":        fds.get("d1", {}).get("temp_max"),
            "fds_d1_temp_min":    fds.get("d1", {}).get("temp_min"),
            "fds_d1_pop":         fds.get("d1", {}).get("pop"),
            "fds_d2_veredicto":   fds.get("d2", {}).get("veredicto", {}).get("texto"),
            "fds_d2_rain":        fds.get("d2", {}).get("rain"),
            "fds_d2_wind":        fds.get("d2", {}).get("wind"),
            "fds_d2_rajada":        fds.get("d2", {}).get("rajada"),
            "fds_d2_temp":        fds.get("d2", {}).get("temp_max"),
            "fds_d2_temp_min":    fds.get("d2", {}).get("temp_min"),
            "fds_d2_pop":         fds.get("d2", {}).get("pop"),
            "fds_d3_veredicto":   fds.get("d3", {}).get("veredicto", {}).get("texto"),
            "fds_d3_rain":        fds.get("d3", {}).get("rain"),
            "fds_d3_wind":        fds.get("d3", {}).get("wind"),
            "fds_d3_rajada":        fds.get("d3", {}).get("rajada"),
            "fds_d3_temp":        fds.get("d3", {}).get("temp_max"),
            "fds_d3_temp_min":    fds.get("d3", {}).get("temp_min"),
            "fds_d3_pop":         fds.get("d3", {}).get("pop"),
            "dados_json":              json.dumps({
                "bioma":      resultado.get("bioma"),
                "trail_type": resultado.get("trail_type"),
                "exposicao":  resultado.get("exposicao_raw"),
                # Fração da chuva que chega ao solo: o app aplica na chuva prevista dos
                # blocos (recalcularSolo), igual a estimar_horas_para_grip.
                "chuva_penetracao": resultado.get("chuva_penetracao"),
                # Chuva do céu de ontem 00h até agora, sem a mata (chuva_solo_48h é a que
                # passou pela mata). scripts/clima_sem_favorito.py copia esta para as
                # trilhas sem favorito do mesmo grupo de clima (invariante 2).
                "chuva_ceu_48h": resultado.get("chuva_bruta_mm"),
                # Auditoria do detector de lag: aceito/descartado, motivo e o que o aeroporto viu.
                "chuva_confirmacao": resultado.get("chuva_confirmacao"),
            }),
            "historico_atualizado_em": resultado.get("historico_atualizado_em"),
        }).encode("utf-8")

        # Upsert (on_conflict=trilha_id): atomico, nunca existe uma janela sem
        # a linha -- substitui o antigo DELETE + INSERT em 2 chamadas separadas.
        url_insert = f"{SUPABASE_URL}/rest/v1/condicoes?on_conflict=trilha_id"
        req_insert = urllib.request.Request(
            url_insert,
            data=payload,
            headers={
                "apikey":        SUPABASE_KEY,
                "Authorization": f"Bearer {SUPABASE_KEY}",
                "Content-Type":  "application/json",
                "Prefer":        "resolution=merge-duplicates,return=minimal",
            }
        )
        req_insert.get_method = lambda: "POST"
        with urllib.request.urlopen(req_insert, timeout=10) as r:
            print(f"  [Supabase] [OK] {trilha_name} gravado (status {r.status})")

        # Grava previsao_blocos (4 linhas — uma por bloco de 6h)
        blocos = resultado.get("previsao_24h") or []
        if blocos:
            url_del_blocos = f"{SUPABASE_URL}/rest/v1/previsao_blocos?trilha_id=eq.{trilha_id}"
            req_del = urllib.request.Request(
                url_del_blocos,
                headers={
                    "apikey":        SUPABASE_KEY,
                    "Authorization": f"Bearer {SUPABASE_KEY}",
                    "Content-Type":  "application/json",
                }
            )
            req_del.get_method = lambda: "DELETE"
            try:
                with urllib.request.urlopen(req_del, timeout=10) as r:
                    pass
            except Exception:
                pass

            gerado_em = datetime.now(BRT).isoformat()
            payload_blocos = json.dumps([
                {
                    "trilha_id": trilha_id,
                    "bloco":     i,
                    "label":     b.get("label", f"bloco_{i}"),
                    "rain_mm":   b.get("rain_mm", 0),
                    "wind_max":  b.get("wind_max", 0),
                    "rajada_max":  b.get("rajada_max", 0),
                    "pop_max":   b.get("pop_max", 0),
                    "temp_med":  b.get("temp_med", 0),
                    "gerado_em": gerado_em,
                }
                for i, b in enumerate(blocos[:4])
            ]).encode("utf-8")

            url_ins_blocos = f"{SUPABASE_URL}/rest/v1/previsao_blocos"
            req_ins = urllib.request.Request(
                url_ins_blocos,
                data=payload_blocos,
                headers={
                    "apikey":        SUPABASE_KEY,
                    "Authorization": f"Bearer {SUPABASE_KEY}",
                    "Content-Type":  "application/json",
                    "Prefer":        "return=minimal",
                }
            )
            req_ins.get_method = lambda: "POST"
            with urllib.request.urlopen(req_ins, timeout=10) as r:
                pass

        # Grava condicoes_log — snapshot append-only p/ análise histórica
        # (condicoes é sobrescrita a cada execução, então sem isso não dá
        # pra comparar pop/pico_3h/veredicto entre execuções passadas)
        try:
            payload_log = json.dumps({
                "trilha_id":      trilha_id,
                "gerado_em":      datetime.now(BRT).isoformat(),
                "veredicto":      veredicto.get("texto"),
                "pop_12h":        veredicto_12h.get("pop"),
                "pop_24h":        resultado.get("pop"),
                "pico_3h":        resultado.get("pico_3h"),
                "rain_12h":       veredicto_12h.get("rain"),
                "chuva_solo_48h": resultado.get("chuva_solo_48h"),
                "acumulo_ef":     resultado.get("acumulo_ef"),
                "ultima_chuva_h": resultado.get("ultima_chuva_h"),
                # 27/12/2026: cor que o rider viu (pior entre 12h e 48h) e o gatilho dela
                "veredicto_12h":    (veredicto_12h.get("veredicto") or {}).get("texto"),
                "aderencia_status": (resultado.get("aderencia") or {}).get("status"),
                "motivo_veredicto": veredicto.get("motivo"),
                "rajada_12h":       veredicto_12h.get("rajada"),
            }).encode("utf-8")
            req_log = urllib.request.Request(
                f"{SUPABASE_URL}/rest/v1/condicoes_log",
                data=payload_log,
                headers={
                    "apikey":        SUPABASE_KEY,
                    "Authorization": f"Bearer {SUPABASE_KEY}",
                    "Content-Type":  "application/json",
                    "Prefer":        "return=minimal",
                }
            )
            req_log.get_method = lambda: "POST"
            with urllib.request.urlopen(req_log, timeout=10) as r:
                pass
        except Exception as exc:
            print(f"  [Supabase] [condicoes_log] falha ao gravar histórico (ignorado): {exc}")

        return trilha_id

    except Exception as exc:
        print(f"  [Supabase] [ERRO] {trilha_name}: {exc}")
        return None





def _buscar_ultima_condicao_supabase(trail: dict) -> dict | None:
    """
    Busca o registro mais recente de condicoes para a trilha usando supabase_id.
    Usado como fallback quando fetch_historico_chuva_om falha por indisponibilidade de rede.
    """
    if not SUPABASE_KEY:
        return None
    trilha_id = trail.get("supabase_id")
    if not trilha_id:
        return None
    try:
        campos = (
            "acumulo_ef,chuva_solo_48h,meia_vida_h,ultima_chuva_h,gerado_em,"
            "alerta_vento_nivel,alerta_vento_kmh,alerta_rajada_kmh,"
            "historico_atualizado_em"
        )
        url = (
            f"{SUPABASE_URL}/rest/v1/condicoes"
            f"?trilha_id=eq.{trilha_id}"
            f"&select={campos}"
            f"&limit=1"
        )
        req = urllib.request.Request(url, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            rows = json.loads(r.read())
        return rows[0] if rows else None
    except Exception as exc:
        print(f"  [OM hist] Falha ao buscar condição Supabase (fallback): {exc}")
        return None



def processar_trilha(trail: dict, datas: dict) -> dict:
    oc_raw = fetch_onecall(trail)
    oc     = resumo_onecall(oc_raw)

    om_raw = fetch_openmeteo(trail)
    om     = resumo_openmeteo(om_raw)

    if oc:
        rain        = oc["rain"]
        wind        = oc["wind"]
        pop         = oc["pop"]
        pico_3h     = oc["pico_3h"]
        rajada_max_ms = oc.get("rajada_max", 0.0)
        tmax        = oc["tmax"]
        tmin        = oc.get("tmin")
        fonte       = "OpenWeather"
    elif om:
        rain        = om["rain"]
        wind        = om["wind"]
        pop         = om["pop"]
        pico_3h     = om["pico_3h"]
        rajada_max_ms = om.get("rajada_max", 0.0)
        tmax        = om.get("tmax", 25)
        tmin        = om.get("tmin")
        fonte       = "Open-Meteo (fallback OW)"
    else:
        wapi_raw    = _fetch_weatherapi_forecast_as_ow(trail)
        wapi        = resumo_onecall(wapi_raw) if wapi_raw else None
        if wapi:
            rain        = wapi["rain"]
            wind        = wapi["wind"]
            pop         = wapi["pop"]
            pico_3h     = wapi["pico_3h"]
            rajada_max_ms = wapi.get("rajada_max", 0.0)
            tmax        = wapi.get("tmax", 25)
            tmin        = wapi.get("tmin")
            fonte       = "WeatherAPI (fallback OW+OM)"
        else:
            metno = _fetch_metno_forecast(trail)
            if metno:
                rain        = metno["rain"]
                wind        = metno["wind"]
                pop         = metno["pop"]
                pico_3h     = metno["pico_3h"]
                rajada_max_ms = metno.get("rajada_max") or 0.0   # sem rajada no Brasil
                tmax        = metno.get("tmax", 25)
                tmin        = metno.get("tmin")
                fonte       = "MET Norway (fallback OW+OM+WeatherAPI)"
            else:
                rain        = 0.0
                wind        = 0.0
                pop         = 0
                pico_3h     = 0.0
                rajada_max_ms = 0.0
                tmax        = 25
                tmin        = None
                fonte       = "sem dados"

    rajada_max_kmh = round(rajada_max_ms * 3.6, 1)

    inclinacao = calcular_inclinacao(trail)

    mes  = datetime.now(BRT).month
    oni  = fetch_oni_atual()
    enso = classificar_enso(oni)
    limiar_descanso = threshold_solo_descansado(mes, enso, trail)

    hist         = fetch_onecall_historico(trail)
    hist_om      = fetch_historico_chuva_om(trail, hist["meia_vida_h"])

    # ── Blend OW day_summary + OM histórico horário ───────────────────────
    # OW day_summary: total diário real (hoje + ontem), sem lag NWP
    # OM histórico: anteontem 00h até a hora corrente (_OM_JANELA_HIST), decaimento por hora
    # Fonte primária de efetivo = OM (granularidade horária)
    # OW detecta lag: se OW > OM + 1mm, chuva não chegou ao OM ainda

    day_sum     = fetch_ow_day_summary(trail)
    ow_hoje_raw = day_sum.get("hoje", 0.0)
    if ow_hoje_raw > 0:
        # Hoje = observado + previsão do resto do dia, no OWM e no WeatherAPI (25/12/2026: com
        # o OWM em 429, o WeatherAPI deu 1.2mm "hoje" na Reserva, com os 4 modelos em zero e a
        # chuva prevista para a noite; virou "última chuva há 8.2h"). Fica só o que já passou.
        resto_hoje, fonte_resto = chuva_prevista_resto_de_hoje(oc_raw, om_raw)
        if resto_hoje > 0:
            ow_hoje_raw = round(max(0.0, ow_hoje_raw - resto_hoje), 1)
            print(f"  [OW day_summary] {trail['name']}: hoje={day_sum['hoje']:.1f}mm "
                  f"({day_sum.get('hoje_fonte', 'owm')}) − {resto_hoje:.1f}mm previstos até 24h "
                  f"({fonte_resto}) → já caiu {ow_hoje_raw:.1f}mm")
    ow_chuva_ceu_mm = round(ow_hoje_raw + day_sum.get("ontem", 0.0), 1)

    # Aplicar chuva_penetracao (interceptação de dossel) ao OW — mesma escala do OM
    mes_atual = datetime.now(BRT).month
    chuva_penetracao_blend = _lookup_bioma(trail, mes_atual).get("chuva_penetracao", 1.0)
    ow_chuva_solo_mm = round(ow_chuva_ceu_mm * chuva_penetracao_blend, 1)

    om_chuva_solo_mm     = hist_om["chuva_solo_mm"]
    om_chuva_solo_48h_mm = hist_om["chuva_solo_48h_mm"]   # OM restrito à janela hoje+ontem — comparável ao OW
    om_chuva_ceu_mm      = hist_om.get("chuva_ceu_mm", om_chuva_solo_mm)
    om_ef         = hist_om["efetivo"]
    om_uc         = hist_om["ultima_chuva_h"]

    om_chuva_ceu_48h_mm = hist_om.get("chuva_ceu_48h_mm", om_chuva_ceu_mm)

    # Comparação de lag usa janela alinhada (ambas cobrem hoje+ontem, com chuva_penetracao nas
    # duas fontes). Desde 27/12/2026 o lag só entra com confirmação (decidir_lag_owm): METAR
    # do aeroporto perto e, sem ele, alguma chuva no histórico horário. O OWM sozinho, com o
    # Open-Meteo e o ICON em zero, era previsão que não veio (Mobai, "choveu 19.5mm" sob céu limpo).
    metar_info = _confirmacao_metar(trail)
    fonte_hist = hist_om.get("fonte", "om")
    lag_detectado, motivo_lag, ow_solo_usado = decidir_lag_owm(
        ow_chuva_solo_mm, om_chuva_solo_48h_mm, om_chuva_ceu_48h_mm, fonte_hist, metar_info)
    lag_bruto = ow_chuva_solo_mm > om_chuva_solo_48h_mm + LAG_LIMIAR_MM

    if lag_detectado:
        # Chuva vista pelo OW e confirmada, mas não pelo OM (lag NWP) — tratar como RECENTE
        # Peso 0.9 = conservador: protege o rider de falso "solo seco"
        acumulo_ef   = round(om_ef + (ow_solo_usado - om_chuva_solo_48h_mm) * 0.9, 2)
        chuva_solo_48h = ow_solo_usado
        ow_ceu_usado = (ow_solo_usado / chuva_penetracao_blend if chuva_penetracao_blend
                        else ow_chuva_ceu_mm)
        chuva_bruta_mm = round(max(om_chuva_ceu_48h_mm, min(ow_chuva_ceu_mm, ow_ceu_usado)), 1)
        print(f"  [chuva hist] lag OM detectado: OW={ow_chuva_solo_mm:.1f}mm OM_48h={om_chuva_solo_48h_mm:.1f}mm (chuva_penetracao={chuva_penetracao_blend:.2f}) → ef={acumulo_ef:.2f}mm | confirmado: {motivo_lag}")
    else:
        # Sem lag confirmado, a chuva do OWM não entra em nada (solo, texto, "última chuva").
        acumulo_ef = om_ef
        chuva_solo_48h = om_chuva_solo_48h_mm
        chuva_bruta_mm = round(om_chuva_ceu_48h_mm, 1)
        if lag_bruto:
            print(f"  [chuva hist] lag OWM descartado: OW={ow_chuva_solo_mm:.1f}mm OM_48h={om_chuva_solo_48h_mm:.1f}mm | {motivo_lag}")
    if lag_bruto:
        _RESUMO_LAG["aceito" if lag_detectado else "descartado"].append(f"{trail['name']} ({motivo_lag})")
    if metar_info.get("estado") == "chuva" and not lag_detectado and om_chuva_ceu_48h_mm < _CHUVA_MIN_ULTIMA_MM:
        # Auditoria: o aeroporto viu chuva que nenhum modelo viu (sem mm, não entra no solo).
        print(f"  [METAR] {trail['name']}: {metar_info['estacao']} ({metar_info['dist_km']} km) registrou chuva "
              f"há {metar_info.get('ultima_chuva_h')}h que OM/OWM não viram")

    # Horário da última chuva quando só o lag confirmado sabe dela: o do METAR, se ele viu;
    # senão 2.0h (conservador). Nunca estimar pela hora do dia (era hora/2: "há 3h" às 06h
    # em todas as trilhas com lag).
    ultima_chuva = om_uc
    if lag_detectado and (om_uc is None or om_uc > 12.0):
        uc_metar = metar_info.get("ultima_chuva_h") if metar_info.get("estado") == "chuva" else None
        if uc_metar is not None:
            ultima_chuva = uc_metar
            print(f"  [chuva-timing] {trail.get('name','?')}: última chuva pelo METAR {metar_info['estacao']} = {uc_metar}h (OM={om_uc}h)")
        elif om_uc is None:
            ultima_chuva = 2.0
            print(f"  [chuva hist] lag confirmado e OM sem ultima_chuva — setando 2.0h (conservador)")

    # Umidade residual de inverno: Mata Atlântica com dossel denso retém umidade
    # estrutural no solo mesmo sem precipitação registrada — condensação noturna,
    # serrapilheira e sombra mantêm o solo levemente úmido (≈ GRIP PERFEITO).
    # Aplica baseline 0.3mm apenas quando acumulo_ef=0 para evitar classificação
    # SECO em dias frios+úmidos sem chuva recente.
    _bioma_str = (trail.get("bioma") or "").lower()
    if (acumulo_ef == 0.0
            and "mata atlântica" in _bioma_str
            and 5 <= mes <= 9
            and (hist.get("umidade_pct") or 0) >= 70):
        acumulo_ef = 0.3
        print(f"  [umid-residual] {trail['name']}: Mata Atlântica inverno "
              f"umid={hist.get('umidade_pct', 0):.0f}% → ef baseline=0.3mm (GRIP PERFEITO)")

    vento_hist   = fetch_vento_historico(trail, ow_vento_max_kmh=hist.get("vento_max_kmh_ow"))

    meia_vida_h = hist["meia_vida_h"]

    # Garoa ativa: superfície molhada não capturada pelo acumulo_ef.
    # Precipitação (qualquer fonte que detecte chuva leve/garoa agora):
    ow_current    = (oc_raw or {}).get("current", {})
    chuva_1h_ow   = float((ow_current.get("rain") or {}).get("1h", 0.0) or 0.0)
    weather_id_ow = ((ow_current.get("weather") or [{}])[0]).get("id", 0)
    is_garoa_ow   = chuva_1h_ow > 0 or (300 <= weather_id_ow < 322)   # nowcast OW
    is_garoa_wmo         = hist.get("is_garoa_wmo", False)                    # WMO 45/48/51-57 nas últimas 4h
    is_garoa_era5        = ultima_chuva is not None and ultima_chuva <= 4.0   # fallback ERA5
    is_garoa_persistente = hist.get("is_garoa_persistente", False)            # ≥6h húmido+nublado+chuva nas 48h
    garoa_horas_hist     = hist.get("garoa_horas_hist", 0)

    # Garoa de modelo sob aeroporto seco (28/12/2026): o código WMO do Open-Meteo e o "current"
    # do OWM são modelo, não observação. Paredão e Travessão às 06h: 0.3mm no solo, última chuva
    # há 37h, "drizzle/fog" no OM e umidade de 87% de madrugada → GRIP virou ÚMIDO e o veredicto
    # piorou, com o METAR (até 20 km) seco nas mesmas horas que já tinha descartado a garoa
    # do modelo no histórico. Mesma regra de METAR_SECO: aeroporto com boletim seco em pelo menos
    # 3 das últimas 4 horas derruba esses dois sinais. Sem aeroporto perto (ou fechado de
    # madrugada), vale o modelo.
    if is_garoa_wmo or is_garoa_ow:
        _secas = _horas_secas_metar(trail)
        if _secas:
            _h_utc = datetime.now(BRT).replace(minute=0, second=0, microsecond=0).astimezone(timezone.utc)
            _ult4 = {_h_utc - timedelta(hours=k) for k in range(4)}
            if len(_ult4 & _secas) >= 3:
                print(f"  [METAR] {trail['name']}: garoa do modelo nas últimas 4h descartada "
                      f"(aeroporto seco em {len(_ult4 & _secas)}/4h)")
                is_garoa_wmo = is_garoa_ow = False

    # Condição atmosférica (instantânea): OW current preferível à média 48h do OM.
    # Dew point: temp - dew_point < 2°C = ar fisicamente saturado (garoa/névoa).
    umidade_ref    = ow_current.get("humidity") or hist.get("umidade_pct") or 0
    dew_point_m    = hist.get("dew_point_media")
    temp_m         = hist.get("temp_media_c")
    ar_saturado    = (dew_point_m is not None and temp_m is not None
                      and (temp_m - dew_point_m) < 2.0)
    cond_atmo = ar_saturado or umidade_ref >= 85

    garoa_ativa = acumulo_ef < 2.0 and (
        # Garoa ativa agora: sinal instantâneo + confirmação atmosférica
        ((is_garoa_ow or is_garoa_wmo or is_garoa_era5) and cond_atmo)
        or
        # Padrão persistente de 48h: umidade já embutida na contagem de horas
        is_garoa_persistente
    )
    if garoa_ativa:
        sinais = []
        if is_garoa_ow:          sinais.append(f"OW current (1h={chuva_1h_ow:.2f}mm id={weather_id_ow})")
        if is_garoa_wmo:         sinais.append("OM WMO drizzle/fog")
        if is_garoa_era5:        sinais.append(f"ERA5 (últ. chuva {ultima_chuva:.1f}h)")
        if is_garoa_persistente: sinais.append(f"persistente {garoa_horas_hist}h/48h")
        if ar_saturado:          sinais.append(f"ar saturado (Td={dew_point_m:.1f}°C ΔT={temp_m-dew_point_m:.1f}°C)")
        print(f"  [garoa] {trail['name']}: {' + '.join(sinais)}, ef={acumulo_ef:.2f}mm, umidade={umidade_ref:.0f}% → superfície escorregadia")
    else:
        # Log de diagnóstico: mostra por que garoa não disparou
        bloq = []
        if not (is_garoa_ow or is_garoa_wmo or is_garoa_era5 or is_garoa_persistente):
            ult_h = f"{ultima_chuva:.1f}h" if ultima_chuva is not None else "?"
            bloq.append(f"sem sinal (OW={chuva_1h_ow:.2f}mm id={weather_id_ow} | WMO={is_garoa_wmo} | ERA5 últ={ult_h} | persist={garoa_horas_hist}h)")
        if acumulo_ef >= 2.0:
            bloq.append(f"ef={acumulo_ef:.2f}≥2.0")
        if not cond_atmo and (is_garoa_ow or is_garoa_wmo or is_garoa_era5):
            bloq.append(f"cond_atmo False (umid={umidade_ref:.0f}% Δdewpt={f'{temp_m-dew_point_m:.1f}°C' if dew_point_m and temp_m else '?'})")
        print(f"  [garoa-no] {trail['name']}: {' | '.join(bloq) if bloq else 'garoa=False'}")

    # Atmosfera bloqueia secagem: umidade ≥85% + nebulosidade ≥70% — solo úmido não se recupera
    # mesmo com ef abaixo do threshold de BAIXA. Passa ao fator de recuperação para impedir
    # que condições de garoa/dia fechado gerem BOA ADERÊNCIA incorretamente.
    _cloud_ref = hist.get("nublado_pct") or 0
    secagem_bloqueada = umidade_ref >= 85 and _cloud_ref >= 70
    aderencia = calcular_aderencia(rain, trail, acumulo_ef, pico_3h, mes, enso,
                                   garoa_ativa=garoa_ativa,
                                   secagem_bloqueada=secagem_bloqueada)
    hourly_oc = (oc_raw or {}).get("hourly", [])[:48]
    if not hourly_oc and om_raw:
        # OWM fora (429/5xx): sem isto, 12h, blocos de 24h, horários de chuva, aderência
        # futura e o override de chuva futura viam "sem chuva" mesmo com o OM prevendo chuva.
        hourly_oc = om_forecast_para_hourly_ow(om_raw)
        print(f"  [fonte] {trail['name']}: previsão horária via Open-Meteo ({len(hourly_oc)}h) — OWM indisponível")

    # Vento previsto no veredicto do dia: só as próximas 12h (28/12/2026, regra do usuário).
    # Antes o veredicto de 48h usava a rajada e o vento das 24h (e um override, já removido,
    # olhava até 3 dias à frente): Paredão, Travessão e E-Pedreira saíam MELHOR ESPERAR hoje por
    # rajada prevista para daqui a 3 dias. Vento dos dias seguintes fica nos cards D+N.
    # Sem série horária (WeatherAPI/MET Norway) fica o resumo de 24h, que é o que a fonte tem.
    _h12_vento = hourly_oc[:12]
    if _h12_vento:
        rajada_vered_kmh = round(max((h.get("wind_gust", 0.0) or 0.0 for h in _h12_vento), default=0.0) * 3.6, 1)
        wind_vered = round(max((h.get("wind_speed", 0.0) or 0.0 for h in _h12_vento), default=0.0), 1)
    else:
        rajada_vered_kmh, wind_vered = rajada_max_kmh, wind
    trail["rajada_max_kmh"] = rajada_vered_kmh

    # Horas do Open-Meteo para fallback de D+3 (4 dias = ~96h)
    # Estrutura diferente: chaves separadas por variável em vez de lista de dicts
    _om_hourly_raw = (om_raw or {}).get("hourly", {})
    _om_times  = _om_hourly_raw.get("time", [])
    _om_precip = _om_hourly_raw.get("precipitation", [])
    _om_wind   = _om_hourly_raw.get("windspeed_10m", [])
    _om_rajada   = _om_hourly_raw.get("windgusts_10m", [])
    _om_pop    = _om_hourly_raw.get("precipitation_probability", [])
    _om_temp   = _om_hourly_raw.get("temperature_2m", [])
    # Montar lista de dicts compatível com o formato interno usado por resumo_dia_oc
    hourly_om = [
        {
            "dt":    int(datetime.fromisoformat(t).replace(tzinfo=BRT).timestamp()),
            "precip": float(_om_precip[i] or 0.0),
            "wind":   float(_om_wind[i] or 0.0) / 3.6,   # km/h → m/s
            "rajada_kmh": float(_om_rajada[i]) if i < len(_om_rajada) and _om_rajada[i] is not None else 0.0,
            "pop":    float(_om_pop[i] or 0.0) / 100.0,  # % → fração
            "temp":   float(_om_temp[i]) if i < len(_om_temp) and _om_temp[i] is not None else 0.0,
        }
        for i, t in enumerate(_om_times)
        if i < len(_om_precip)
    ] if _om_times else []

    def _precip_hora(h: dict) -> float:
        return h.get("rain", {}).get("1h", 0.0) or 0.0

    # Série de chuva prevista contínua: OWM (48h) e, depois do fim dele, o OM (até ~96h).
    # Antes só o OWM entrava: a chuva da tarde de D+2 (fora das 48h) não chegava em D+3.
    _ultimo_dt_oc = max((h["dt"] for h in hourly_oc), default=0)
    serie_chuva_prevista = (
        [(h["dt"], _precip_hora(h)) for h in hourly_oc]
        + [(h["dt"], h["precip"]) for h in hourly_om if h["dt"] > _ultimo_dt_oc]
    )

    # Chuva prevista vira acumulo_ef só depois da interceptação da mata, como a chuva passada
    # (invariante 2). rain/pico_3h seguem crus: são sinais do tempo, não do solo.
    pen_chuva = chuva_penetracao_blend

    def acumulo_ate(alvo: date) -> float:
        # FIX #8: aplicar decaimento exponencial sobre acumulo_ef até o dia alvo
        # Sem isso, D+2 e D+3 superestimavam umidade residual pois ignoravam secagem
        agora_dt = datetime.now(BRT)
        alvo_dt  = datetime(alvo.year, alvo.month, alvo.day, 7, 0, tzinfo=BRT)
        horas_ate_alvo = max(0, (alvo_dt - agora_dt).total_seconds() / 3600)
        # Decaimento do acumulo_ef atual até o momento do alvo
        ef_decaido = acumulo_ef * (0.5 ** (horas_ate_alvo / meia_vida_h)) if meia_vida_h > 0 else 0.0
        alvo_str = str(alvo)
        chuva_prevista = sum(
            mm for dt, mm in serie_chuva_prevista
            if datetime.fromtimestamp(dt, tz=BRT).strftime("%Y-%m-%d") < alvo_str
        )
        return round(ef_decaido + chuva_prevista * pen_chuva, 1)

    def resumo_12h_oc() -> dict:
        h12      = hourly_oc[:12]
        r        = round(sum(_precip_hora(h) for h in h12), 1)
        p3       = round(max((sum([_precip_hora(h) for h in h12][i:i+3])
                              for i in range(max(1, len(h12) - 2))), default=0.0), 1)
        p3_iminente = round(sum(_precip_hora(h) for h in h12[:3]), 1)
        pp       = round(max((h.get("pop", 0) or 0 for h in h12), default=0) * 100)
        w        = round(max((h.get("wind_speed", 0) or 0 for h in h12), default=0), 1)
        tm       = round(max((h.get("temp", 0) or 0 for h in h12), default=0))
        inc      = calcular_inclinacao(trail)
        # Rajada máxima restrita às próximas 12h — evita que rajadas de h36–48
        # contaminem o veredicto de curto prazo com ATENÇÃO indevida
        rajada_12h = round(
            max((h.get("wind_gust", 0.0) or 0.0 for h in h12), default=0.0) * 3.6, 1
        )
        trail_12h = {**trail, "rajada_max_kmh": rajada_12h}
        ader = calcular_aderencia(r, trail, acumulo_ef, p3, mes, enso)
        return {
            "rain": r, "pico_3h": p3, "pop": pp, "wind": w, "temp_max": tm, "rajada": rajada_12h,
            "veredicto": veredicto(ader, r, w, p3, inc, trail_12h, acumulo_ef,
                                   pico_proximas_3h=p3_iminente),
        }

    def calcular_blocos_24h_oc() -> list:
        agora  = datetime.now(BRT)
        blocos = []
        for i in range(4):
            ini_dt  = agora + timedelta(hours=i * 6)
            fim_dt  = agora + timedelta(hours=(i + 1) * 6)
            label   = f"{ini_dt.hour:02d}h→{fim_dt.hour:02d}h"
            horas   = [
                h for h in hourly_oc
                if ini_dt <= datetime.fromtimestamp(h["dt"], tz=BRT) < fim_dt
            ]
            rain_mm  = round(sum(_precip_hora(h) for h in horas), 1)
            pop_max  = round(max((h.get("pop", 0) or 0 for h in horas), default=0) * 100)
            wind_max = round(max((h.get("wind_speed", 0) or 0 for h in horas), default=0), 1)
            rajada_max = round(max((h.get("wind_gust", 0.0) or 0.0 for h in horas), default=0.0) * 3.6, 1)
            temps    = [h.get("temp", 0) or 0 for h in horas]
            temp_med = round(sum(temps) / len(temps)) if temps else 0
            blocos.append({"label": label, "rain_mm": rain_mm, "pop_max": pop_max,
                           "wind_max": wind_max, "rajada_max": rajada_max, "temp_med": temp_med})
        return blocos

    def estimar_horas_para_grip(blocos: list) -> tuple:
        # Espelha CondicaoCard.tsx recalcularSolo() ("Option C") para que a narrativa
        # e a barra "Estado do Solo" do frontend citem o mesmo prazo. Ignora o bloco
        # 0 (0h-6h, iminente) — mesmo comportamento do frontend, que descarta o bloco
        # cujo horário de início já é <= agora no momento em que a página é aberta.
        threshold = aderencia.get("grip_threshold_ef", 3.0)
        if meia_vida_h <= 0 or threshold <= 0:
            return 0.0, False

        horas_secagem_atual = 0.0
        if acumulo_ef > threshold:
            horas_secagem_atual = max(0.0, round(meia_vida_h * math.log2(acumulo_ef / threshold), 1))

        last_rain_end_h = None
        peak_at_last_rain_end = 0.0
        prev_h, prev_acc = 0.0, acumulo_ef
        for i, bloco in enumerate(blocos[1:], start=1):
            h = i * 6.0
            acc_start = prev_acc * (0.5 ** ((h - prev_h) / meia_vida_h))
            acc_after = acc_start + bloco["rain_mm"] * pen_chuva
            if bloco["rain_mm"] > 0.5:
                last_rain_end_h = h + 6
                peak_at_last_rain_end = acc_after * (0.5 ** (6 / meia_vida_h))
            prev_h, prev_acc = h, acc_after

        tem_chuva_futura = last_rain_end_h is not None and peak_at_last_rain_end > threshold
        if tem_chuva_futura:
            horas = max(0.0, round(meia_vida_h * math.log2(peak_at_last_rain_end / threshold), 1))
        else:
            horas = horas_secagem_atual
        return horas, tem_chuva_futura

    def calcular_aderencia_futura_oc() -> dict:
        _ordem = {"SECO": 0, "GRIP PERFEITO": 1, "BOA ADERÊNCIA - ÚMIDO": 2, "BAIXA ADERÊNCIA": 3}
        agora = datetime.now(BRT)
        chuva_anterior = 0.0
        pior = None
        pior_score = -1
        for i in range(4):
            ini_dt = agora + timedelta(hours=i * 6)
            fim_dt = agora + timedelta(hours=(i + 1) * 6)
            label  = f"{ini_dt.hour:02d}h→{fim_dt.hour:02d}h"
            horas  = [
                h for h in hourly_oc
                if ini_dt <= datetime.fromtimestamp(h["dt"], tz=BRT) < fim_dt
            ]
            precips    = [_precip_hora(h) for h in horas]
            rain_bloco = round(sum(precips), 1)
            pico_bloco = round(
                max((sum(precips[j:j+3]) for j in range(max(1, len(precips) - 2))), default=0.0), 1
            )
            horas_ate    = i * 6
            ef_projetado = (
                acumulo_ef * (0.5 ** (horas_ate / meia_vida_h)) if meia_vida_h > 0 else 0.0
            ) + chuva_anterior
            adh = calcular_aderencia(rain_bloco, trail, ef_projetado, pico_bloco, mes, enso)
            _sev_atual = _ordem.get(adh["status"], 0)
            if _sev_atual > pior_score:
                pior_score = _sev_atual
                pior = {"status": adh["status"], "emoji": adh["emoji"],
                        "cor": adh["cor"], "label": label, "score": adh["score"],
                        "rain_mm": rain_bloco}
            chuva_anterior += rain_bloco * pen_chuva
        if pior is None or _ordem.get(pior["status"], 0) <= _ordem.get(aderencia["status"], 0):
            pior = {"status": aderencia["status"], "emoji": aderencia["emoji"],
                    "cor": aderencia["cor"], "label": "24h", "score": aderencia["score"],
                    "rain_mm": 0.0}
        return pior

    def resumo_dia_oc(alvo: date, acumulo_ate_val: float) -> dict:
        alvo_str = str(alvo)

        dia_oc = [h for h in hourly_oc
                  if datetime.fromtimestamp(h["dt"], tz=BRT).strftime("%Y-%m-%d") == alvo_str]
        dia_om = [h for h in hourly_om
                  if datetime.fromtimestamp(h["dt"], tz=BRT).strftime("%Y-%m-%d") == alvo_str]

        # OWM só se cobrir o dia inteiro: o One Call tem 48h, então D+2 costuma vir só até a
        # hora corrente (ex.: 00h–12h) — usar esse meio dia perdia a chuva da tarde.
        if dia_oc and (len(dia_oc) >= 24 or not dia_om):
            # OWM One Call 3.0 (primário, até ~48h)
            precips_oc = [_precip_hora(h) for h in dia_oc]
            r_oc  = sum(precips_oc)
            p3_oc = max((sum(precips_oc[i:i+3]) for i in range(max(1, len(precips_oc) - 2))), default=0.0)
            pp_oc = max((h.get("pop", 0) or 0 for h in dia_oc), default=0) * 100
            tm    = round(max((h.get("temp", 0) or 0 for h in dia_oc), default=0))
            tm_min = round(min((h.get("temp", 999) or 999 for h in dia_oc), default=0))
            w     = round(max((h.get("wind_speed", 0) or 0 for h in dia_oc), default=0), 1)
            rajada  = round(max((h.get("wind_gust", 0.0) or 0.0 for h in dia_oc), default=0.0) * 3.6, 1)
            clouds_pct = round(sum(h.get("clouds", 0) or 0 for h in dia_oc) / len(dia_oc)) if dia_oc else None

            r  = round(r_oc, 1)
            p3 = round(p3_oc, 1)
            pp = round(pp_oc)
            fonte_dia = "OC"
        elif dia_om:
            # Fallback Open-Meteo (D+3 quando OC não alcança)
            precips = [h["precip"] for h in dia_om]
            r    = round(sum(precips), 1)
            p3   = round(max((sum(precips[i:i+3]) for i in range(max(1, len(precips) - 2))),
                             default=0.0), 1)
            pp   = round(max((h["pop"] for h in dia_om), default=0.0) * 100)
            temps_om = [h["temp"] for h in dia_om if h["temp"] > 0]
            tm     = round(max(temps_om, default=0))
            tm_min = round(min(temps_om, default=0))
            w    = round(max((h["wind"] for h in dia_om), default=0.0), 1)
            rajada = round(max((h.get("rajada_kmh", 0.0) or 0.0 for h in dia_om), default=0.0), 1)
            clouds_pct = None  # OM forecast sem cloudcover
            fonte_dia = "OM"
        else:
            return {"disponivel": False}

        inc  = calcular_inclinacao(trail)
        # Para dias futuros, o veredicto representa a condição APÓS a chuva do dia cair.
        # Sem isso, D+1 com 17mm aparece como DROP LIBERADO porque o solo "começa seco"
        # e a chuva do dia não entra em acumulo_ef — só aparecia no D+2.
        ef_pos_chuva = round(acumulo_ate_val + r * pen_chuva, 1)
        ader = calcular_aderencia(r, trail, ef_pos_chuva, p3, mes, enso)
        # Rajada do dia sobrepõe o rajada_max_kmh "agora" do trail — sem isso, o
        # veredicto de D+1/D+2/D+3 avaliaria vento com a rajada atual, não a do dia futuro.
        trail_dia = {**trail, "rajada_max_kmh": rajada}
        vered_dia = veredicto(ader, r, w, p3, inc, trail_dia, ef_pos_chuva, vento_hist)
        if rajada >= 50.0 and vered_dia.get("texto") != "MELHOR ESPERAR":
            # Tempestade no dia (>= RAJADA_ESPERAR_KMH): o card do próprio dia sai MELHOR ESPERAR.
            # Desde 28/12/2026 é só aqui que o vento dos dias seguintes aparece: o veredicto de
            # hoje vê só as próximas 12h.
            vered_dia = {**vered_dia, "texto": "MELHOR ESPERAR", "emoji": "🌪️",
                         "cor": "#dc2626", "bg": "#fef2f2",
                         "motivo": ((vered_dia.get("motivo") or "") +
                                    f", tempestade — rajadas de até {rajada:.0f} km/h").lstrip(", ")}
        return {
            "disponivel": True, "rain": r, "pop": pp, "temp_max": tm, "temp_min": tm_min,
            "clouds_pct": clouds_pct, "wind": w, "rajada": rajada,
            "fonte_dia": fonte_dia,
            "veredicto": vered_dia,
            "debug_model": {
                "chuva_solo_48h": chuva_solo_48h,
                "acumulo_ef": acumulo_ef,
                "limiar_descanso": limiar_descanso,
                "solo_descansado": aderencia["solo_descansado"],
                "meia_vida_h": meia_vida_h,
                "temp_media_c": hist.get("temp_media_c"),
                "vento_medio_ms": hist.get("vento_medio_ms"),
                "nublado_pct": hist.get("nublado_pct"),
                "umidade_pct": hist.get("umidade_pct"),
                "score": aderencia["score"],
                "impacto": aderencia["impacto"],
                "saturado": aderencia["saturado"],
                "risco_final": vered.get("risco"),
                "motivo_veredicto": vered.get("motivo"),
            },
        }

    def calcular_horarios_chuva_oc() -> str:
        # FIX #10: exibir blocos separados por gap > 3h em vez de intervalo contínuo enganoso
        blocos_chuva = []
        bloco_inicio = None
        bloco_fim    = None
        pop_max      = 0

        for h in hourly_oc:
            p  = _precip_hora(h)
            pp = (h.get("pop", 0) or 0) * 100
            dt = datetime.fromtimestamp(h["dt"], tz=BRT)
            tem_chuva = p >= 1.0 or pp >= 40

            if tem_chuva:
                if bloco_inicio is None:
                    bloco_inicio = dt
                bloco_fim = dt + timedelta(hours=1)
                if pp > pop_max:
                    pop_max = pp
            else:
                if bloco_inicio is not None:
                    # Gap detectado — fechar bloco atual
                    gap = (dt - bloco_fim).total_seconds() / 3600 if bloco_fim else 0
                    if gap > 3:
                        blocos_chuva.append((bloco_inicio, bloco_fim))
                        bloco_inicio = None
                        bloco_fim    = None

        if bloco_inicio is not None and bloco_fim is not None:
            blocos_chuva.append((bloco_inicio, bloco_fim))

        if not blocos_chuva:
            return "Sem chuva prevista nas próximas 48h"

        partes = []
        for ini, fim in blocos_chuva:
            if ini.date() == fim.date():
                partes.append(f"{ini.strftime('%d/%m')} {ini.strftime('%Hh')}–{fim.strftime('%Hh')}")
            else:
                partes.append(f"{ini.strftime('%d/%m %Hh')}–{fim.strftime('%d/%m %Hh')}")

        return " · ".join(partes) + f" · pico {round(pop_max)}%"

    aderencia_futura = calcular_aderencia_futura_oc()
    pico_iminente_3h = round(sum(_precip_hora(h) for h in hourly_oc[:3]), 1)
    vered = veredicto(aderencia, rain, wind_vered, pico_3h, inclinacao, trail, acumulo_ef, vento_hist,
                      aderencia_futura=aderencia_futura, pico_proximas_3h=pico_iminente_3h)

    resumo_12h     = resumo_12h_oc()
    fds_resumo     = {
        "d1": resumo_dia_oc(datas["d1"], acumulo_ate(datas["d1"])),
        "d2": resumo_dia_oc(datas["d2"], acumulo_ate(datas["d2"])),
        "d3": resumo_dia_oc(datas["d3"], acumulo_ate(datas["d3"])),
    }
    horarios_chuva = calcular_horarios_chuva_oc()

    # Mesmo cálculo usado pela barra "Estado do Solo" do frontend (recalcularSolo em
    # CondicaoCard.tsx) — evita que a narrativa cite um prazo diferente do que a UI mostra.
    blocos_24h = calcular_blocos_24h_oc()
    horas_para_grip, chuva_futura_bloqueia_secagem = estimar_horas_para_grip(blocos_24h)
    estimativa_secagem = _fmt_horas_secagem(horas_para_grip, chuva_futura_bloqueia_secagem)

    # A narrativa NÃO é gerada aqui: os overrides do loop principal (chuva futura,
    # relato de rider) ainda mudam veredicto e aderência depois desta função.
    # Gerar aqui fazia o texto dizer "drop liberado" com o veredicto gravado em MELHOR
    # ESPERAR (25/12/2026). Guardamos só os dados fixos; finalizar_narrativa() monta o
    # prompt com o veredicto final, logo antes de gravar.
    narrativa_ctx = {
        "chuva_solo_48h":      chuva_solo_48h,
        "chuva_bruta_mm":   chuva_bruta_mm,   # chuva sem interceptação de dossel (texto humano)
        "acumulo_ef":       acumulo_ef,
        "ultima_chuva_h":   ultima_chuva,
        "meia_vida_h":      meia_vida_h,
        "limiar_descanso":  limiar_descanso,
        "pico_3h":          pico_3h,
        "trail_name":       trail["name"],
        "bioma":            trail.get("bioma", ""),
        "estimativa_secagem": estimativa_secagem,
    }

    return {
        "_narrativa_ctx": narrativa_ctx,
        "name":           trail["name"],
        "lat":            trail["lat"],
        "lon":            trail["lon"],
        "regiao":         trail["regiao"],
        "solo_type_raw":  trail["solo_type"],
        "rain":           rain, "pop": pop, "temp_max": tmax, "temp_min": tmin, "wind": wind,
        "pico_3h":        pico_3h,
        "chuva_solo_48h":    chuva_solo_48h,
        "acumulo_ef":     acumulo_ef,
        "ultima_chuva_h": ultima_chuva,
        "meia_vida_base_h": hist.get("meia_vida_base_h"),
        "meia_vida_h":    meia_vida_h,
        "temp_media_c":   hist.get("temp_media_c"),
        "vento_medio_ms": hist.get("vento_medio_ms"),
        "nublado_pct":    hist.get("nublado_pct"),
        "umidade_pct":    hist.get("umidade_pct"),
        "enso":           enso,
        "limiar_descanso": limiar_descanso,
        "fonte":          fonte,
        "bioma":          trail.get("bioma", "Desconhecido"),
        "trail_type":     trail.get("trail_type", "natural"),
        "exposicao_raw":  trail.get("exposicao", "aberta"),
        "chuva_penetracao": chuva_penetracao_blend,
        # Antes ficava só no _narrativa_ctx, e o dados_json.chuva_ceu_48h saía sempre nulo.
        "chuva_bruta_mm":   chuva_bruta_mm,
        "chuva_confirmacao": {
            "lag": ("aceito" if lag_detectado else "descartado") if lag_bruto else "sem_lag",
            "motivo": motivo_lag if lag_bruto else None,
            "ow_ceu_mm": ow_chuva_ceu_mm, "om_ceu_mm": om_chuva_ceu_48h_mm,
            "metar": metar_info,
        },
        "rajada_max_kmh":   rajada_max_kmh,
        "desnivel_m":     trail.get("desnivel_m"),
        "extensao_km":    trail.get("extensao_km"),
        "inclinacao":     inclinacao,
        "aderencia":         aderencia,
        "aderencia_futura":  aderencia_futura,
        "veredicto":         vered,
        "veredicto_12h":  resumo_12h,
        "previsao_24h":   blocos_24h,
        "vento_hist":     vento_hist,
        "horarios_chuva": horarios_chuva,
        "fds": fds_resumo,
        "resumo_secagem_frase": None,   # preenchidos por finalizar_narrativa()
        "resumo_secagem_cor":   None,
        "resumo_secagem_bg":    None,
        "historico_atualizado_em": datetime.now(BRT).isoformat(),
    }


def _aplicar_override_chuva_futura(resultado: dict) -> dict:
    """
    Override pós-modelo pela chuva e pela rajada das próximas 12h, nos veredictos de 48h E de
    12h (27/12/2026: o de 12h ficava de fora; Mobai com 10.6mm em 12h e "12h: DROP LIBERADO").
    A regra é `mtb_regras_previsao.nivel_previsao_12h`, a MESMA do Hourly
    (`veredicto_12h_simples`): nível 2 → MELHOR ESPERAR, nível 1 → tira o DROP LIBERADO limpo.
    NÃO mexe na aderência (27/12/2026): ela é o solo de AGORA (invariante 17).
    Não toca em BAIXA ADERÊNCIA (já dá ESPERAR) e nunca melhora um veredicto.
    Para remover: apagar esta função e a chamada no loop principal.
    """
    blocos = resultado.get("previsao_24h") or []
    r12    = resultado.get("veredicto_12h") or {}
    nivel, motivos = _regras.nivel_previsao_12h(
        r12.get("rain", 0) or 0, r12.get("pico_3h", 0) or 0, r12.get("rajada", 0) or 0,
        [b.get("rain_mm", 0) for b in blocos])
    if nivel == _regras.NADA:
        return resultado

    status = resultado.get("aderencia", {}).get("status", "")
    if status == "BAIXA ADERÊNCIA":
        return resultado

    for vered in (resultado.get("veredicto", {}), r12.get("veredicto")):
        if isinstance(vered, dict):
            _escalar_veredicto(vered, nivel, motivos)
    return resultado


def _escalar_veredicto(vered: dict, nivel: int, motivos: list) -> None:
    texto_atual = vered.get("texto", "")
    if nivel == _regras.ESPERAR and texto_atual in ("DROP LIBERADO", "DROP LIBERADO - Veja os alertas"):
        vered["texto"]  = "MELHOR ESPERAR"
        vered["emoji"]  = "🚫"
        vered["cor"]    = "#dc2626"
        vered["bg"]     = "#fef2f2"
    elif texto_atual == "DROP LIBERADO":
        vered["texto"]  = "DROP LIBERADO - Veja os alertas"
        vered["emoji"]  = "⚠️"
        vered["cor"]    = "#d97706"
        vered["bg"]     = "#fffbeb"
    motivo = vered.get("motivo") or ""
    for alerta in motivos:
        if alerta not in motivo:
            motivo = (motivo + ", " + alerta).lstrip(", ")
    vered["motivo"] = motivo


# _aplicar_override_vento_futuro REMOVIDO em 28/12/2026 (regra do usuário): ele olhava a rajada
# de amanhã, de 2 e de 3 dias e punha HOJE em MELHOR ESPERAR (>= 50 km/h) ou tirava o verde
# (40–50 km/h). Na rodada de 28/12 06h, 5 trilhas foram para ESPERAR por rajada prevista para
# daqui a 3 dias. O veredicto do dia vê só o vento das próximas 12h (processar_trilha); o vento
# dos dias seguintes fica no card de cada dia (resumo_dia_oc: >= 50 km/h → MELHOR ESPERAR).


# Mapeamento condição reportada → delta de risco (positivo = piora)
_CONDICAO_RISCO = {
    "seco":  -1,
    "grip":   0,
    "boa":    0,
    "baixa":  1,
    "lama":   2,
}

def ajustar_por_observacoes(resultado: dict, trail: dict) -> dict:
    """
    Pós-processador isolado: não toca em veredicto().
    Consulta observacoes_trilha das últimas 24h e ajusta o veredicto
    se riders reportaram condições piores que o previsto.
    Máximo de +2 no risco para não sobrescrever a física. Exceção: relato de lama
    leva a MELHOR ESPERAR, coerente com a aderência BAIXA que ele impõe.
    """
    trilha_id = trail.get("supabase_id")
    if not trilha_id or not SUPABASE_KEY:
        return resultado

    try:
        desde = (datetime.now(BRT) - timedelta(hours=24)).isoformat()
        url = (
            f"{SUPABASE_URL}/rest/v1/observacoes_trilha"
            f"?select=condicao_encontrada,veredicto_sistema,created_at"
            f"&trilha_id=eq.{trilha_id}"
            f"&condicao_encontrada=not.is.null"
            f"&created_at=gte.{desde}"
        )
        req = urllib.request.Request(
            url,
            headers={
                "apikey":        SUPABASE_KEY,
                "Authorization": f"Bearer {SUPABASE_KEY}",
                "Content-Type":  "application/json",
            }
        )
        with urllib.request.urlopen(req, timeout=8) as r:
            obs = json.loads(r.read()) or []

        if not obs:
            return resultado

        delta = 0
        condicoes_negativas = []
        for o in obs:
            d = _CONDICAO_RISCO.get(o.get("condicao_encontrada", ""), 0)
            if d > 0:
                delta += d
                condicoes_negativas.append(o["condicao_encontrada"])

        delta = min(delta, 2)  # cap: máximo +2

        if delta <= 0:
            return resultado

        vered = resultado.get("veredicto", {})
        risco_atual = vered.get("risco", 0)
        novo_risco  = risco_atual + delta
        # Mesma régua do veredicto() (27/12/2026): MELHOR ESPERAR acima do limiar de alertas
        # (hoje 3, ou seja, a partir de 4). Antes era ">= 3": um "escorregadio" levava uma
        # trilha com risco 2 direto a ESPERAR, onde o modelo daria só alerta.
        limiares    = _carregar_veredicto_limiares()
        lim_alertas = limiares[1]["limiar_max"] if len(limiares) > 1 else 3
        if "lama" in condicoes_negativas:
            # Lama relatada põe a aderência em BAIXA, e no modelo BAIXA sozinha já dá
            # MELHOR ESPERAR. Com o teto de +2, um dia seco ficava em "Veja os alertas".
            novo_risco = max(novo_risco, lim_alertas + 1)

        if novo_risco > lim_alertas and vered.get("texto") != "MELHOR ESPERAR":
            vered["texto"]  = "MELHOR ESPERAR"
            vered["emoji"]  = "🛑"
            vered["cor"]    = "#dc2626"
            vered["bg"]     = "#fef2f2"
        elif novo_risco >= 1 and vered.get("texto") == "DROP LIBERADO":
            vered["texto"]  = "DROP LIBERADO - Veja os alertas"
            vered["emoji"]  = "⚠️"
            vered["cor"]    = "#d97706"
            vered["bg"]     = "#fffbeb"

        vered["risco"] = novo_risco

        # Mensagem legível para o rider
        _label = {"baixa": "baixa aderência", "lama": "lama / encharcado"}
        labels_unicos = list(dict.fromkeys(_label.get(c, c) for c in condicoes_negativas))
        n_relatos = len(condicoes_negativas)
        tag = f"Relato{'s' if n_relatos > 1 else ''} de rider: {', '.join(labels_unicos)}"
        vered["motivo"] = tag
        resultado["veredicto"] = vered

        # Rebaixa aderência se pior que o modelo — a física calcula solo, não raízes/pó
        _ordem_ader = {"SECO": 0, "GRIP PERFEITO": 1, "BOA ADERÊNCIA - ÚMIDO": 2, "BAIXA ADERÊNCIA": 3}
        ader_rider = "BAIXA ADERÊNCIA"  # baixa ou lama → BAIXA ADERÊNCIA
        ader_atual = resultado.get("aderencia", {}).get("status", "")
        if _ordem_ader.get(ader_rider, 0) > _ordem_ader.get(ader_atual, 0):
            resultado["aderencia"]["status"] = ader_rider
            resultado["aderencia"]["emoji"]  = "🔴"
            resultado["aderencia"]["cor"]    = "#ef4444"
            resultado["aderencia"]["desc"]   = "Relato de rider: baixa aderência — avalie presencialmente"

        print(f"  [obs-ajuste] {trail['name']} — {n_relatos} relato(s): {labels_unicos}, delta=+{delta}, novo_risco={novo_risco}, aderencia→{resultado['aderencia']['status']}")

    except Exception as exc:
        print(f"  [obs-ajuste] erro ignorado para {trail.get('name','?')}: {exc}")

    return resultado


def _resumo_secagem_local(r: dict) -> tuple:
    """Texto sem LLM. Estado do solo e recomendação vêm de _conclusao_narrativa (aderência +
    veredicto exibido), nunca de uma escala própria."""
    bruto           = r.get("chuva_bruta_mm") or r.get("chuva_solo_48h", 0)
    efetivo         = r.get("acumulo_ef", 0)
    ult_h           = r.get("ultima_chuva_h")
    meia_vida       = r.get("meia_vida_h", 24)
    pico_3h         = r.get("pico_3h", 0)

    if bruto < 0.5:
        cor, bg = _narrativa_cor_bg(r)
        chuva = "Não choveu ontem nem hoje"
        if pico_3h >= 3:
            chuva += f", mas há previsão de até {pico_3h:.1f}mm em janelas de 3h nas próximas horas"
        return f"{chuva}. {_conclusao_narrativa(r)}", cor, bg

    reducao_pct = round((1 - efetivo / bruto) * 100) if bruto > 0 else 0
    if reducao_pct >= 70:
        parte_chuva = f"Choveu {bruto}mm entre ontem e hoje, mas a maior parte já escoou — impacto real no solo é de apenas {efetivo}mm"
    elif reducao_pct >= 40:
        parte_chuva = f"Choveu {bruto}mm entre ontem e hoje. Com a secagem natural, o impacto efetivo no solo é de {efetivo}mm"
    else:
        parte_chuva = f"Choveu {bruto}mm entre ontem e hoje e boa parte ainda está retida no solo — cerca de {efetivo}mm"

    if ult_h is None:     parte_tempo = ""
    elif ult_h < 3:       parte_tempo = f", e a chuva parou há menos de {max(1,round(ult_h))}h"
    elif ult_h < 12:      parte_tempo = f", com a última chuva há {round(ult_h)}h"
    else:                 parte_tempo = f", com a última chuva há {round(ult_h)}h atrás"

    if meia_vida <= 8:    parte_secagem = "Este solo drena muito rápido"
    elif meia_vida <= 14: parte_secagem = "Este solo drena bem"
    elif meia_vida <= 24: parte_secagem = "Este solo tem drenagem moderada"
    else:                 parte_secagem = "Este solo retém umidade por bastante tempo"

    cor, bg = _narrativa_cor_bg(r)
    return f"{parte_chuva}{parte_tempo}. {parte_secagem}. {_conclusao_narrativa(r)}", cor, bg


# ── Coerência da narrativa com o veredicto (25/12/2026) ─────────────────────
# O texto descreve o solo pela MESMA classificação da aderência (aderencia["status"]) e
# recomenda pelo MESMO veredicto que o app mostra (o pior entre 12h e 48h, regra de
# lib/veredicto.ts selecionarVeredicto). Antes, o texto usava "solo descansado"
# (acumulo_ef cru contra o limiar sazonal), outra escala: dava "solo saturado" com
# aderência GRIP PERFEITO.

def _sev_veredicto(v: str | None) -> int:
    """Mesma escala de veredictoSeverity (lib/veredicto.ts)."""
    if not v:
        return -1
    u = v.upper()
    if "ESPERAR" in u or "EVITAR" in u:
        return 2
    if "ALERTA" in u:
        return 1
    return 0


def _vered_dict(v) -> dict:
    """Aceita o dict do veredicto() ou só o texto."""
    if isinstance(v, dict):
        return v
    return {"texto": v} if isinstance(v, str) else {}


def _vered_12h_e_48h(r: dict) -> tuple:
    v48 = _vered_dict(r.get("veredicto"))
    v12_raw = r.get("veredicto_12h")
    v12 = _vered_dict(v12_raw.get("veredicto") if isinstance(v12_raw, dict) else v12_raw)
    return v12, v48


def _veredicto_exibido(r: dict) -> str:
    """O veredicto que o app mostra: o mais severo entre o de 12h e o de 48h."""
    v12d, v48d = _vered_12h_e_48h(r)
    v48 = (v48d.get("texto") or "").strip()
    v12 = (v12d.get("texto") or "").strip()
    if not v12:
        return v48
    if not v48:
        return v12
    return v12 if _sev_veredicto(v12) >= _sev_veredicto(v48) else v48


def _motivo_veredicto_exibido(r: dict) -> str:
    exibido = _veredicto_exibido(r)
    v12, v48 = _vered_12h_e_48h(r)
    escolhido = v12 if exibido and (v12.get("texto") or "").strip() == exibido else v48
    return escolhido.get("motivo") or ""


# Descrição do solo para o prompt, derivada só da aderência
_SOLO_POR_ADERENCIA = {
    "SECO":                  "seco",
    "GRIP PERFEITO":         "no ponto ideal, com grip ótimo (não chamar de úmido, molhado nem encharcado)",
    "BOA ADERÊNCIA - ÚMIDO": "úmido: dá tração, mas pede atenção",
    "BAIXA ADERÊNCIA":       "encharcado, com pouca aderência",
}


def _conclusao_narrativa(r: dict) -> str:
    """Frase final do texto local: estado do solo (aderência) + recomendação (veredicto exibido)."""
    status = (r.get("aderencia") or {}).get("status", "")
    solo = {
        "SECO":                  "O solo está seco",
        "GRIP PERFEITO":         "O solo está no ponto ideal, com grip ótimo",
        "BOA ADERÊNCIA - ÚMIDO": "O solo ainda está úmido, atenção na tração",
        "BAIXA ADERÊNCIA":       "O solo está encharcado, com pouca aderência",
    }.get(status, "")
    sev = _sev_veredicto(_veredicto_exibido(r))
    if sev >= 2:
        rec = "melhor esperar antes de pedalar"
    elif sev == 1:
        rec = "dá pra pedalar, mas veja os alertas"
    else:
        rec = "pode pedalar"
    if not solo:
        return rec[0].upper() + rec[1:] + "."
    conector = ", mas " if (status in ("SECO", "GRIP PERFEITO") and sev >= 1) else " — "
    return f"{solo}{conector}{rec}."


def _narrativa_cor_bg(r: dict) -> tuple:
    """Cor do texto pela recomendação exibida (nunca verde com veredicto de espera)."""
    sev = _sev_veredicto(_veredicto_exibido(r))
    if sev >= 2:
        return "#dc2626", "#fef2f2"
    if sev == 1 or (r.get("pico_3h", 0) or 0) >= 3:
        return "#d97706", "#fffbeb"
    return "#16a34a", "#f0fdf4"


# Palavras logo antes do trecho que mudam o sentido: negação ("não tá liberado",
# "sem lama") ou futuro ("só deve voltar a dar boa aderência em 2 dias").
_NEGACOES = ("não", "nao", "nem", "nunca", "sem", "longe de", "voltar a", "volta a", "até",
             "deve", "vai", "quando", "antes de")

_PADROES_LIBERADO = re.compile(
    r"liberad[oa]|pode ir\b|pode descer|pode pedalar|pode mandar|pode encarar|pode sair|sem medo|"
    r"vai fundo|bora pedalar|aproveit",
)
_PADROES_SOLO_RUIM = re.compile(r"saturad|encharcad|\blama\b|lamacent|barro\b|atoleir")
# "Úmido"/"molhado" com SECO ou GRIP PERFEITO (27/12/2026): o grip perfeito é o ponto ideal, e
# "grip perfeito, levemente úmido" fazia o rider achar que a trilha ainda não secou.
# "umidade" (o número de mm no solo) não casa.
_PADROES_SOLO_UMIDO = re.compile(r"úmid[oa]s?\b|\bumid[oa]s?\b|molhad|umedecid")
# Aderência melhor que BOA - ÚMIDO: "perfeita/perfeito", "seco"
_PADROES_SOLO_OTIMO = re.compile(
    r"grip (?:tá |está |ta |esta )?(?:perfeito|excelente)|"
    r"aderência (?:tá |está |ta |esta )?(?:perfeita|excelente|seca)|solo seco|seco e firme|"
    r"(?:aderência|trilha|solo) (?:tá |está |ta |esta )?no ponto")
# Aderência melhor que BAIXA
_PADROES_SOLO_BOM = re.compile(
    _PADROES_SOLO_OTIMO.pattern
    + r"|grip (?:tá |está |ta |esta )?(?:ótimo|otimo|bom)|"
      r"aderência (?:tá |está |ta |esta )?(?:boa|ótima|otima)|(?:com |tá com |está com )(?:boa|ótima) aderência")
_PADROES_JARGAO = re.compile(r"meia[- ]vida|dossel|acúmulo efetivo|acumulo efetivo|acumulo_ef|pico_3h|"
                             r"limiar de descanso")


def _achou_sem_negacao(padrao: re.Pattern, texto: str) -> str | None:
    """Primeiro trecho que casa com o padrão e não vem logo depois de negação/futuro."""
    for m in padrao.finditer(texto):
        antes = texto[max(0, m.start() - 16):m.start()]
        if any(re.search(rf"(?<!\w){n}(?!\w)", antes) for n in _NEGACOES):
            continue
        return m.group(0)
    return None


def _narrativa_contradiz(texto: str, r: dict) -> str | None:
    """Motivo se o texto contradiz os dados (aderência / veredicto exibido) ou usa jargão.
    None se estiver coerente. Na dúvida, aponta: o custo é cair no texto local coerente."""
    if not texto:
        return "texto vazio"
    t = texto.lower()
    status = (r.get("aderencia") or {}).get("status", "")
    sev = _sev_veredicto(_veredicto_exibido(r))

    j = _achou_sem_negacao(_PADROES_JARGAO, t)
    if j:
        return f"jargão técnico ('{j}')"
    if sev >= 2:
        m = _achou_sem_negacao(_PADROES_LIBERADO, t)
        if m:
            return f"texto libera ('{m}') com veredicto {_veredicto_exibido(r)}"
    if status in ("SECO", "GRIP PERFEITO"):
        m = _achou_sem_negacao(_PADROES_SOLO_RUIM, t)
        if m:
            return f"texto diz solo ruim ('{m}') com aderência {status}"
        m = _achou_sem_negacao(_PADROES_SOLO_UMIDO, t)
        if m:
            return f"texto diz solo úmido ('{m}') com aderência {status}"
    if status == "BOA ADERÊNCIA - ÚMIDO":
        m = _achou_sem_negacao(_PADROES_SOLO_OTIMO, t)
        if m:
            return f"texto diz solo melhor ('{m}') que a aderência {status}"
    if status == "BAIXA ADERÊNCIA":
        m = _achou_sem_negacao(_PADROES_SOLO_BOM, t)
        if m:
            return f"texto diz solo bom ('{m}') com aderência {status}"
    return None


_GEMINI_LAST_CALL: float = 0.0
_GEMINI_MIN_INTERVAL = 1.2  # segundos entre chamadas — evita 429 no free tier


# Modelos dos fallbacks da narrativa. Trocados em 24/12/2026 pelos substitutos documentados:
# gemini-2.0-flash foi desligado em 01/06/2026 e llama-3.3-70b-versatile em 16/08/2026.
# Os dois novos "pensam" antes de responder e o raciocínio conta no limite de tokens de saída:
# por isso o raciocínio vai no mínimo documentado e o limite subiu de 250 para 1024.
# O check de APIs (scripts/check_apis.py) lê estes nomes do código e confere se existem.
_GEMINI_MODEL = "gemini-3.6-flash"
_GROQ_MODEL   = "openai/gpt-oss-120b"
_FALLBACK_MAX_TOKENS = 1024


def _extrair_texto_gemini(data: dict) -> str:
    """Texto final do generateContent: junta as partes de texto que não são raciocínio
    (`thought: true`). Levanta ValueError se não sobrar texto (ex.: finishReason MAX_TOKENS
    com o limite consumido pelo raciocínio) — quem chama trata como falha do provider."""
    cand = (data.get("candidates") or [{}])[0]
    partes = (cand.get("content") or {}).get("parts") or []
    texto = "".join(p.get("text", "") for p in partes if not p.get("thought")).strip()
    if not texto:
        raise ValueError(f"Gemini sem texto (finishReason={cand.get('finishReason')})")
    return texto


# Narrativa (26/12/2026): cada provider faz UMA tentativa; no primeiro erro entra o próximo
# (DeepSeek → Claude → Gemini → Groq → texto local). Provider que falha 2 vezes seguidas sai
# do resto da execução: fora do ar, cada uma das ~56 trilhas esperaria o timeout dele.
_LLM_FALHAS_SEGUIDAS: dict = {}
_LLM_LIMITE_FALHAS = 2


def _llm_desligado(nome: str) -> bool:
    return _LLM_FALHAS_SEGUIDAS.get(nome, 0) >= _LLM_LIMITE_FALHAS


def _llm_resultado(nome: str, ok: bool) -> None:
    if ok:
        _LLM_FALHAS_SEGUIDAS[nome] = 0
        return
    _LLM_FALHAS_SEGUIDAS[nome] = _LLM_FALHAS_SEGUIDAS.get(nome, 0) + 1
    if _LLM_FALHAS_SEGUIDAS[nome] == _LLM_LIMITE_FALHAS:
        print(f"[Narrativa] {nome}: {_LLM_LIMITE_FALHAS} falhas seguidas — fora no resto da execução")


def _narrativa_via_gemini(prompt: str, r: dict) -> tuple | None:
    """Gemini Flash fallback — retorna (texto, cor, bg) ou None se falhar."""
    global _GEMINI_LAST_CALL
    if not GEMINI_KEY or _llm_desligado("gemini"):
        return None

    # Throttle global: garante intervalo mínimo entre chamadas consecutivas
    elapsed = time.time() - _GEMINI_LAST_CALL
    if elapsed < _GEMINI_MIN_INTERVAL:
        time.sleep(_GEMINI_MIN_INTERVAL - elapsed)

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{_GEMINI_MODEL}:generateContent?key={GEMINI_KEY}"
    )
    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "maxOutputTokens": _FALLBACK_MAX_TOKENS,
            "temperature": 0.7,
            # MINIMAL = "pouco ou nenhum raciocínio" (enum da ThinkingConfig, Gemini 3+)
            "thinkingConfig": {"thinkingLevel": "MINIMAL"},
        },
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload,
                                  headers={"Content-Type": "application/json"})
    try:  # 1 tentativa: no erro entra o próximo provider
        _GEMINI_LAST_CALL = time.time()
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read())
            texto = _extrair_texto_gemini(data)
            meta = data.get("usageMetadata", {})
            _log_api("gemini", "generateContent",
                     tokens_in=meta.get("promptTokenCount", 0),
                     # raciocínio é cobrado como saída
                     tokens_out=(meta.get("candidatesTokenCount", 0) or 0)
                                + (meta.get("thoughtsTokenCount", 0) or 0),
                     sucesso=1)
            cor, bg = _narrativa_cor_bg(r)
            print("[Gemini Narrativa] OK")
            _llm_resultado("gemini", True)
            return texto, cor, bg
    except Exception as exc:
        print(f"[Gemini Narrativa] Erro: {exc}")
        _log_api("gemini", "generateContent", sucesso=0, falhas=1)
        _llm_resultado("gemini", False)
    return None


def _extrair_texto_groq(data: dict) -> str:
    """Texto final do chat completions do Groq. No gpt-oss o raciocínio vem em
    message.reasoning (desligado com include_reasoning=false), nunca em content.
    Levanta ValueError se content vier vazio."""
    msg = ((data.get("choices") or [{}])[0].get("message") or {})
    texto = (msg.get("content") or "").strip()
    if not texto:
        fr = (data.get("choices") or [{}])[0].get("finish_reason")
        raise ValueError(f"Groq sem texto (finish_reason={fr})")
    return texto


def _narrativa_via_groq(prompt: str, r: dict) -> tuple | None:
    """Groq (gpt-oss-120b) fallback — retorna (texto, cor, bg) ou None se falhar."""
    if not GROQ_KEY or _llm_desligado("groq"):
        return None
    payload = json.dumps({
        "model": _GROQ_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        # max_tokens está obsoleto no Groq; max_completion_tokens é o campo atual
        "max_completion_tokens": _FALLBACK_MAX_TOKENS,
        "temperature": 0.7,
        "reasoning_effort": "low",     # gpt-oss aceita low/medium/high (padrão medium)
        "include_reasoning": False,    # não devolve o campo message.reasoning
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {GROQ_KEY}",
        },
    )
    try:  # 1 tentativa: no erro entra o texto local
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read())
            texto = _extrair_texto_groq(data)
            usage = data.get("usage", {})
            _log_api("groq", "chat_completions",
                     tokens_in=usage.get("prompt_tokens", 0),
                     tokens_out=usage.get("completion_tokens", 0),
                     sucesso=1)
            cor, bg = _narrativa_cor_bg(r)
            print("[Groq Narrativa] OK")
            _llm_resultado("groq", True)
            return texto, cor, bg
    except Exception as exc:
        print(f"[Groq Narrativa] Erro: {exc}")
        _log_api("groq", "chat_completions", sucesso=0, falhas=1)
        _llm_resultado("groq", False)
    return None


def _narrativa_via_deepseek(prompt: str, r: dict) -> tuple | None:
    """DeepSeek Flash (OpenAI-compatible) — retorna (texto, cor, bg) ou None se falhar."""
    if not DEEPSEEK_KEY or _llm_desligado("deepseek"):
        return None
    payload = json.dumps({
        # deepseek-chat (nome legado, descontinuado em 24/07/2026) era o modo SEM raciocínio
        # do V4 Flash. deepseek-flash raciocina por padrão: thinking=disabled mantém o
        # comportamento antigo (temperature vale e o raciocínio não come o max_tokens).
        "model": "deepseek-flash",
        "thinking": {"type": "disabled"},
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 250,
        "temperature": 0.7,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.deepseek.com/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {DEEPSEEK_KEY}",
        },
    )
    try:  # 1 tentativa: no erro entra o Claude
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read())
            texto = (data["choices"][0]["message"].get("content") or "").strip()
            if not texto:
                raise ValueError("DeepSeek sem texto")   # cai no próximo provider
            usage = data.get("usage", {})
            _log_api("deepseek", "chat_completions",
                     tokens_in=usage.get("prompt_tokens", 0),
                     tokens_out=usage.get("completion_tokens", 0),
                     sucesso=1)
            cor, bg = _narrativa_cor_bg(r)
            print("[DeepSeek Narrativa] OK")
            _llm_resultado("deepseek", True)
            return texto, cor, bg
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        print(f"[DeepSeek Narrativa] HTTP {exc.code}: {body}")
    except Exception as exc:
        print(f"[DeepSeek Narrativa] Erro: {exc}")
    _log_api("deepseek", "chat_completions", sucesso=0, falhas=1)
    _llm_resultado("deepseek", False)
    return None


def _fmt_horas_secagem(horas: float, tem_chuva_futura: bool) -> str:
    if horas <= 0:
        return "já está em boa aderência agora"
    sufixo = " (chuva prevista adia a secagem)" if tem_chuva_futura else ""
    if horas < 24:
        return f"~{round(horas)}h para atingir boa aderência{sufixo}"
    dias, hrs = int(horas // 24), round(horas % 24)
    prazo = f"~{dias}d {hrs}h" if hrs else f"~{dias}d"
    return f"{prazo} para atingir boa aderência{sufixo}"


def _build_narrativa_prompt(r: dict) -> str:
    bruto           = r.get("chuva_bruta_mm") or r.get("chuva_solo_48h", 0)
    efetivo         = r.get("acumulo_ef", 0)
    ult_h           = r.get("ultima_chuva_h")
    meia_vida       = r.get("meia_vida_h", 24)
    limiar_descanso = r.get("limiar_descanso", 5.0)
    pico_3h         = r.get("pico_3h", 0)
    ult_h_str       = f"{round(ult_h)}h atrás" if ult_h is not None else "não identificada"

    aderencia_status = r.get("aderencia", {}).get("status", "")
    solo_desc        = _SOLO_POR_ADERENCIA.get(aderencia_status, aderencia_status or "sem dado")
    ader_futura      = r.get("aderencia_futura") or {}
    af_status        = ader_futura.get("status", aderencia_status)
    af_label         = ader_futura.get("label", "24h")
    vered_exibido    = _veredicto_exibido(r) or "sem veredicto"
    vered_motivo     = _motivo_veredicto_exibido(r)
    sev_exibido      = _sev_veredicto(vered_exibido)
    if sev_exibido >= 2:
        recomendacao = ("recomende ESPERAR. É proibido dizer que está liberado, que pode ir, "
                        "pode descer ou pedalar tranquilo — mesmo se o solo estiver bom. "
                        "Explique o motivo do veredicto em linguagem natural")
    elif sev_exibido == 1:
        recomendacao = "dá pra pedalar com atenção; cite o alerta principal (o motivo do veredicto)"
    else:
        recomendacao = "pode recomendar pedalar"
    trail_name       = r.get("trail_name", "trilha")
    bioma            = r.get("bioma", "")
    fds              = r.get("fds", {})
    estimativa_secagem = r.get("estimativa_secagem", "")

    def _fds_str(dia: dict) -> str:
        if not dia:
            return "sem dados"
        vt = dia.get("veredicto", {}).get("texto", "?")
        rn = dia.get("rain", 0)
        return f"{vt} · {rn}mm"

    return f"""Você é especialista em trilhas de mountain bike DH e Enduro no Brasil.
Escreva uma análise (3 a 5 frases) em português do Brasil contando a história completa das condições desta trilha: o que aconteceu ontem e hoje, como está o solo agora e o que esperar nos próximos dias.

REGRA CRÍTICA: seja 100% consistente com os dados abaixo — eles são a verdade absoluta.
NUNCA contradiga o veredicto. NUNCA sugira condição melhor do que o veredicto indica.
NUNCA diga "solo secando rapidamente" se choveu recentemente ou há chuva prevista.
Se pico previsto (próximas 48h) >= 3mm: mencione que chuva está chegando e oriente o rider a monitorar.

Trilha: {trail_name}{f" · bioma {bioma}" if bioma else ""}

PASSADO — ontem e hoje (desde ontem 00h até agora):
- Chuva acumulada (precipitação total captada): {bruto}mm
- Umidade retida no solo agora (após dossel + tempo): {efetivo}mm
- Última chuva: {ult_h_str}
- Meia-vida de secagem deste solo: {meia_vida}h

AGORA:
- Aderência atual: {aderencia_status} — o solo está {solo_desc}
- VEREDICTO MOSTRADO NO APP: {vered_exibido}
- Motivo do veredicto (dados internos, traduza; nunca copie os termos): {vered_motivo or "—"}
- Pico de chuva previsto (máx. janela 3h nas próximas 48h): {pico_3h}mm

FUTURO:
- Aderência esperada em {af_label}: {af_status}
- Dia 1: {_fds_str(fds.get("d1", {}))}
- Dia 2: {_fds_str(fds.get("d2", {}))}
- Dia 3: {_fds_str(fds.get("d3", {}))}
- Prazo até boa aderência (mesmo cálculo da barra "Estado do Solo" do app): {estimativa_secagem}

Escreva em tom conversacional, como se estivesse avisando um amigo antes de ele sair
pra pedalar — NÃO como um relatório técnico. Evite jargão de hidrologia/solo:
- NUNCA escreva "meia-vida de secagem", "dossel", "acúmulo efetivo" ou termos assim.
  Traduza esses conceitos pra linguagem natural, por exemplo:
  · meia-vida alta / drenagem lenta → "esse tipo de mata segura a umidade por mais
    tempo", "esse solo demora mais pra secar"
  · meia-vida baixa / drenagem rápida → "esse solo seca rápido", "a água escoa bem aqui"
  · dossel fechado protegendo o solo → "a mata fechada não deixa o sol bater direito
    no chão", "com essa cobertura de árvores, a trilha demora mais pra secar"
- Pode e deve citar os números de chuva (mm) e tempo (horas/dias) — eles ajudam o
  rider a entender a situação. Só o vocabulário técnico deve ser evitado.

Estilo obrigatório — escreva como o exemplo abaixo (de um dia com DROP LIBERADO; copie o
estilo, não a recomendação), direto e com os números:
"Choveu 31.4mm entre ontem e hoje, mas a maior parte já escoou — no solo mesmo ainda tem
uns 6.3mm de umidade, e a última chuva foi há 9h. Esse solo seca rápido. Tá com boa
aderência — pode ir sem medo."

Regras:
- Frase 1: chuva bruta de ontem e hoje + contraste com o que realmente ficou no solo
  (acumulo_ef, sem chamar de "acúmulo efetivo") + tempo desde última chuva
- Frase 2: como esse solo/mata se comporta (seca rápido ou demora), em linguagem natural
- Frase 3: estado atual da aderência + recomendação direta. Com o veredicto
  "{vered_exibido}": {recomendacao}
- Descreva o solo SÓ pela "Aderência atual". Com SECO ou GRIP PERFEITO, NUNCA escreva
  "úmido", "molhado", "saturado", "encharcado", "lama" ou "barro" (grip perfeito é o solo no
  ponto ideal, não um solo úmido). Com BAIXA ADERÊNCIA, NUNCA diga que o
  grip/aderência está bom
- Se pico previsto >= 3mm: adicione frase curta alertando que chuva está chegando
- Se mencionar prazo para a trilha secar/melhorar (ex: "em X dias", "no Yº dia"), use
  EXATAMENTE o "Prazo até boa aderência" informado acima — NUNCA infira um prazo
  diferente a partir dos vereditos de Dia 1/Dia 2/Dia 3
- NUNCA contradiga o veredicto. NUNCA sugira condição melhor do que os dados indicam
- Sem markdown, sem bullet points, sem título, sem saudações
- Máximo 500 caracteres"""


def _gerar_narrativa_claude(r: dict) -> tuple:
    """Narrativa da LLM, conferida contra os dados. Se contradizer a aderência ou o
    veredicto exibido (ou usar jargão), troca pelo texto local, que é coerente por
    construção. Melhor um texto simples e certo do que um bonito e errado."""
    texto, cor, bg = _narrativa_providers(r)
    motivo = _narrativa_contradiz(texto, r)
    if motivo:
        print(f"  [Narrativa] {r.get('trail_name', '?')}: descartada ({motivo}) — usando texto local")
        _log_api("narrativa", "coerencia", sucesso=0, falhas=1)
        return _resumo_secagem_local(r)
    return texto, cor, bg


def _com_sufixo_pedalar(narrativa: str, sev: int) -> str:
    """Fecha com "Avalie as condições antes de pedalar." quando o texto não fala em pedalar.
    Checagem por palavra-chave, não por frase exata: a LLM parafraseia a recomendação
    ("avalie as condições no local antes de pedalar") e o match exato duplicava o sufixo.
    Com veredicto de esperar (sev >= 2) não entra (27/12/2026): o texto já manda esperar, e
    saía "chuva chegando! — avalie as condições antes de pedalar" (Mobai). Vira frase própria,
    em vez de ser colado com travessão depois de "!" ou "?"."""
    if not narrativa or sev >= 2 or "pedalar" in narrativa.lower():
        return narrativa
    texto = narrativa.rstrip()
    if texto[-1:] not in ".!?":
        texto += "."
    return texto + " Avalie as condições antes de pedalar."


def finalizar_narrativa(dados: dict) -> dict:
    """Gera o texto_dinamico com o veredicto e a aderência FINAIS (depois dos overrides
    de chuva futura e relato de rider). Chamar logo antes de gravar."""
    ctx = dict(dados.pop("_narrativa_ctx", None) or {})
    ctx.update({
        "aderencia":        dados.get("aderencia") or {},
        "aderencia_futura": dados.get("aderencia_futura"),
        "veredicto":        dados.get("veredicto") or {},
        "veredicto_12h":    dados.get("veredicto_12h") or {},
        "fds":              dados.get("fds") or {},
    })
    ctx.setdefault("trail_name", dados.get("name", "trilha"))
    narrativa, cor_n, bg_n = _gerar_narrativa_claude(ctx)
    narrativa = _com_sufixo_pedalar(narrativa, _sev_veredicto(_veredicto_exibido(ctx)))
    dados.setdefault("veredicto", {})["texto_dinamico"] = narrativa
    dados["resumo_secagem_frase"] = narrativa
    dados["resumo_secagem_cor"]   = cor_n
    dados["resumo_secagem_bg"]    = bg_n
    return dados


def _narrativa_providers(r: dict) -> tuple:
    prompt = _build_narrativa_prompt(r)

    def _fallback():
        return (
            _narrativa_via_gemini(prompt, r)
            or _narrativa_via_groq(prompt, r)
            or _resumo_secagem_local(r)
        )

    # DeepSeek é o provider primário
    ds = _narrativa_via_deepseek(prompt, r)
    if ds:
        return ds

    if not ANTHROPIC_KEY or _llm_desligado("anthropic"):
        return _fallback()

    payload = json.dumps({
        "model": "claude-haiku-4-5-20251001",
        "max_tokens": 250,
        "messages": [{"role": "user", "content": prompt}]
    }).encode("utf-8")

    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "x-api-key": ANTHROPIC_KEY,
            "anthropic-version": "2023-06-01",
        },
    )
    try:  # 1 tentativa: no erro entram Gemini, Groq e o texto local
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read())
            narrativa = data["content"][0]["text"].strip()
            usage = data.get("usage", {})
            _log_api("anthropic", "messages",
                     tokens_in=usage.get("input_tokens", 0),
                     tokens_out=usage.get("output_tokens", 0),
                     sucesso=1)
            cor, bg = _narrativa_cor_bg(r)
            _llm_resultado("anthropic", True)
            return narrativa, cor, bg
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        print(f"[Claude Narrativa] HTTP {exc.code}: {body}")
    except Exception as exc:
        print(f"[Claude Narrativa] Erro: {exc}")
    _log_api("anthropic", "messages", sucesso=0, falhas=1)
    _llm_resultado("anthropic", False)
    return _fallback()


def _disparar_workflows_notificacao() -> None:
    """Dispara mtb-email.yml via GitHub Actions API."""
    token = os.getenv("GH_DISPATCH_TOKEN")
    repo  = os.getenv("GITHUB_REPOSITORY")
    ref   = os.getenv("GITHUB_REF_NAME", "main")

    if not token or not repo:
        print("  [GitHub] GH_DISPATCH_TOKEN ou GITHUB_REPOSITORY ausentes — workflows não disparados")
        return

    print(f"\n[MTBForecaster] Disparando workflows de notificação (ref={ref})...")
    for workflow in ("mtb-email.yml",):
        url     = f"https://api.github.com/repos/{repo}/actions/workflows/{workflow}/dispatches"
        payload = json.dumps({"ref": ref}).encode("utf-8")
        req     = urllib.request.Request(
            url,
            data=payload,
            method="POST",
            headers={
                "Authorization":        f"Bearer {token}",
                "Accept":               "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "Content-Type":         "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                # 204 No Content = sucesso
                print(f"  [GitHub] {workflow} disparado (HTTP {r.status})")
                _log_api("github_actions", "workflow_dispatch", sucesso=1)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            print(f"  [GitHub] Erro ao disparar {workflow}: HTTP {exc.code} — {body}")
            _log_api("github_actions", "workflow_dispatch", sucesso=0, falhas=1)
        except Exception as exc:
            print(f"  [GitHub] Erro ao disparar {workflow}: {exc}")
            _log_api("github_actions", "workflow_dispatch", sucesso=0, falhas=1)


def prefetch_om_batch(trails: list) -> None:
    """
    Pré-busca dados Open-Meteo em BATCH para todos os grupos de clima antes do loop de trilhas.
    3 chamadas batch cobrem todos os grupos: forecast (4d) + histórico NWP (48h) + nowcast ICON (6h).
    Popula _CACHE_OM_FORECAST, _CACHE_OM_CHUVA_RAW, _CACHE_OM_VENTO_RAW e _CACHE_OM_NOWCAST_RAW.
    Se qualquer batch falhar, o cache correspondente fica vazio e as funções individuais fazem fallback.
    """
    # Deduplica grupos por local_key; o ponto é o centro do grupo (clima_lat/clima_lon, mtb_grupo_clima)
    grupos: dict[str, dict] = {}
    for trail in trails:
        lk = trail.get("local_key")
        if lk and lk not in grupos:
            grupos[lk] = trail

    if not grupos:
        return

    keys  = list(grupos.keys())
    n     = len(keys)
    lat_s = ",".join(str(_clat(grupos[k])) for k in keys)
    lon_s = ",".join(str(_clon(grupos[k])) for k in keys)

    print(f"[OM batch] Pré-fetch de {n} grupo(s) de clima em 2 chamadas...")

    def _parse(raw):
        """Resposta com 1 coord = dict; com 2+ = lista. Normaliza para lista."""
        return raw if isinstance(raw, list) else [raw]

    # ── 1. Forecast (4 dias) — alimenta fetch_openmeteo ───────────────────────
    url_fc = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat_s}&longitude={lon_s}"
        "&hourly=precipitation,windspeed_10m,windgusts_10m,precipitation_probability,temperature_2m,cloud_cover,relative_humidity_2m,weather_code"
        "&forecast_days=4&timezone=America%2FSao_Paulo"
    )
    try:
        with _om_urlopen(url_fc, timeout=30) as r:  # sem nova tentativa (disjuntor do OM)
            fc_items = _parse(json.loads(r.read()))
        for lk, item in zip(keys, fc_items):
            _CACHE_OM_FORECAST[lk] = item
        print(f"  [OM batch forecast] OK — {len(fc_items)} grupo(s) em cache")
        _log_api("open_meteo", "forecast_batch", sucesso=1)
    except Exception as exc:
        print(f"  [OM batch forecast] Falha: {exc} — chamadas individuais como fallback")
        _log_api("open_meteo", "forecast_batch", sucesso=0, falhas=1)

    # ── 2. Histórico anteontem 00h → hora corrente — alimenta fetch_historico_chuva_om + fetch_vento_historico + fetch_onecall_historico
    url_hist = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat_s}&longitude={lon_s}"
        f"&past_hours={_om_past_hours_hist()}&forecast_hours=1"  # anteontem 00h → hora corrente (ver _OM_JANELA_HIST)
        "&hourly=precipitation,windspeed_10m,windgusts_10m,temperature_2m,relative_humidity_2m,cloud_cover,dew_point_2m,weather_code"
        "&timezone=America%2FSao_Paulo"
    )
    try:
        with _om_urlopen(url_hist, timeout=30) as r:  # sem nova tentativa (disjuntor do OM)
            hist_items = _parse(json.loads(r.read()))
        for lk, item in zip(keys, hist_items):
            h = item.get("hourly", {})
            times   = h.get("time", [])
            precips = h.get("precipitation", [])
            speeds  = h.get("windspeed_10m", [])
            rajadas   = h.get("windgusts_10m", [])
            _CACHE_OM_CHUVA_RAW[lk] = (times, precips)
            _CACHE_OM_VENTO_RAW[lk] = (times, speeds, rajadas)
            _CACHE_OM_CLIMA_RAW[lk] = {
                "times":         times,
                "temp":          h.get("temperature_2m", []),
                "humidity":      h.get("relative_humidity_2m", []),
                "clouds":        h.get("cloud_cover", []),
                "wind_speed":    speeds,
                "dew_point":     h.get("dew_point_2m", []),
                "weather_codes": h.get("weather_code", []),
            }
        print(f"  [OM batch histórico] OK — {len(hist_items)} grupo(s) em cache (chuva + vento + clima)")
        _log_api("open_meteo", "historico_era5_batch", sucesso=1)
    except Exception as exc:
        print(f"  [OM batch histórico] Falha: {exc} — chamadas individuais como fallback")
        _log_api("open_meteo", "historico_era5_batch", sucesso=0, falhas=1)

    # ── 3. Nowcast bridge 6h até a hora corrente (ICON seamless) — patch últimas 6h sem lag NWP ──
    url_nowcast = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat_s}&longitude={lon_s}"
        "&past_hours=6&forecast_hours=1"   # 6h + a hora que acabou de fechar (ver _OM_JANELA_HIST)
        "&hourly=precipitation"
        "&models=icon_seamless"
        "&timezone=America%2FSao_Paulo"
    )
    try:
        with _om_urlopen(url_nowcast, timeout=30) as r:  # sem nova tentativa (disjuntor do OM)
            nowcast_items = _parse(json.loads(r.read()))
        for lk, item in zip(keys, nowcast_items):
            h = item.get("hourly", {})
            times_nc   = h.get("time", [])
            precips_nc = h.get("precipitation", [])
            _CACHE_OM_NOWCAST_RAW[lk] = {t: float(p or 0.0) for t, p in zip(times_nc, precips_nc)}
        print(f"  [OM batch nowcast] OK — {len(nowcast_items)} grupo(s) em cache (ICON seamless, lag ~1-2h)")
        _log_api("open_meteo", "nowcast_icon_batch", sucesso=1)
    except Exception as exc:
        print(f"  [OM batch nowcast] Falha: {exc} — bridge individual como fallback")
        _log_api("open_meteo", "nowcast_icon_batch", sucesso=0, falhas=1)


def _pipeline_run_iniciar() -> str | None:
    """Insere registro de início na tabela pipeline_runs. Retorna o UUID do run."""
    if not SUPABASE_KEY:
        return None
    try:
        git_sha = os.getenv("GITHUB_SHA", "")[:12] or None
        payload = json.dumps({"status": "running", "git_sha": git_sha}).encode("utf-8")
        req = urllib.request.Request(
            f"{SUPABASE_URL}/rest/v1/pipeline_runs",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "apikey": SUPABASE_KEY,
                "Authorization": f"Bearer {SUPABASE_KEY}",
                "Prefer": "return=representation",
            },
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
            run_id = (data[0] if isinstance(data, list) else data).get("id")
            print(f"[Health] Pipeline run iniciado: {run_id}")
            return run_id
    except Exception as exc:
        print(f"[Health] Falha ao registrar início: {exc}")
        return None


def _pipeline_run_concluir(run_id: str, status: str, n_ok: int, n_erro: int, erro_msg: str | None = None) -> None:
    """Atualiza o registro de pipeline_runs com resultado final."""
    if not run_id or not SUPABASE_KEY:
        return
    try:
        payload = json.dumps({
            "status": status,
            "concluido_em": datetime.now(timezone.utc).isoformat(),
            "trilhas_ok": n_ok,
            "trilhas_erro": n_erro,
            "erro_msg": erro_msg,
        }).encode("utf-8")
        req = urllib.request.Request(
            f"{SUPABASE_URL}/rest/v1/pipeline_runs?id=eq.{run_id}",
            data=payload,
            method="PATCH",
            headers={
                "Content-Type": "application/json",
                "apikey": SUPABASE_KEY,
                "Authorization": f"Bearer {SUPABASE_KEY}",
            },
        )
        with urllib.request.urlopen(req, timeout=10):
            pass
        print(f"[Health] Pipeline run concluído: status={status} ok={n_ok} erro={n_erro}")
    except Exception as exc:
        print(f"[Health] Falha ao registrar conclusão: {exc}")


def _pipeline_health_check() -> None:
    """Verifica se última execução bem-sucedida foi há mais de 8h. Alerta se sim."""
    if not SUPABASE_KEY:
        return
    try:
        url = (
            f"{SUPABASE_URL}/rest/v1/pipeline_runs"
            f"?select=concluido_em&status=eq.ok&order=concluido_em.desc&limit=1"
        )
        req = urllib.request.Request(url, headers={
            "apikey": SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        })
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
        if not data:
            return  # primeira execução
        ultima = datetime.fromisoformat(data[0]["concluido_em"].replace("Z", "+00:00"))
        horas = (datetime.now(timezone.utc) - ultima).total_seconds() / 3600
        if horas > 8:
            msg = f"⚠️ MTB Forecaster: pipeline sem execução bem-sucedida há {horas:.1f}h (última: {ultima.strftime('%d/%m %H:%M')} UTC)"
            print(f"[Health] ALERTA — {msg}")
    except Exception as exc:
        print(f"[Health] Falha ao verificar health: {exc}")


def main() -> None:
    import sys
    global TRAILS

    _validar_env()
    _pipeline_health_check()
    _run_id = _pipeline_run_iniciar()
    _n_ok = 0; _n_erro = 0

    # 1. Carrega IDs com favorito (query leve: só trilha_id)
    ids_com_favorito = _carregar_ids_com_favorito()

    # 2. Carrega id+name de todas as trilhas aprovadas (query leve)
    todos_ids = _carregar_ids_trilhas_supabase()

    # 3. Separa favoritas e sem favorito
    if ids_com_favorito is not None:
        sem_favorito  = [t for t in todos_ids if t["id"] not in ids_com_favorito]
        ids_favoritas = {t["id"] for t in todos_ids if t["id"] in ids_com_favorito}
    else:
        # Erro na carga de favoritos — processa todas como fallback seguro
        sem_favorito  = []
        ids_favoritas = None

    # 4. Carrega dados completos apenas das trilhas favoritas
    TRAILS = _carregar_trilhas_supabase(ids=ids_favoritas)

    # 5. Filtra por estado se MTB_ESTADO estiver definido (execução manual por UF)
    estado_filtro = (os.getenv("MTB_ESTADO") or "").strip().upper()
    if estado_filtro:
        antes = len(TRAILS)
        TRAILS = [t for t in TRAILS if (t.get("regiao") or "").upper() == estado_filtro]
        print(f"[MTBForecaster] Filtro de estado: {estado_filtro} → {len(TRAILS)}/{antes} trilha(s)")

    # 5b. Filtro de debug — TRILHA_DEBUG aceita UUID exato ou nome parcial (case-insensitive)
    trilha_debug = os.getenv("TRILHA_DEBUG", "").strip()
    if trilha_debug:
        antes = len(TRAILS)
        _is_uuid = len(trilha_debug) == 36 and trilha_debug.count("-") == 4
        if _is_uuid:
            TRAILS = [t for t in TRAILS if t.get("supabase_id") == trilha_debug]
        else:
            TRAILS = [t for t in TRAILS if trilha_debug.lower() in t["name"].lower()]
        print(f"[MTBForecaster] Filtro trilha ({'UUID' if _is_uuid else 'nome'}) '{trilha_debug}': {len(TRAILS)}/{antes} → {[t['name'] for t in TRAILS]}")

    print("[MTBForecaster] Carregando configurações do Supabase...")
    _carregar_configuracoes()
    _carregar_tabela_solo()
    _carregar_threshold_sazonal()
    _carregar_meia_vida()
    _carregar_enso_config()
    _carregar_enso_regional_mult()
    _carregar_aderencia_thresholds()
    _carregar_veredicto_pesos()
    _carregar_veredicto_limiares()
    _carregar_meia_vida_clima_mult()
    _carregar_biomas()
    _carregar_trail_type_config()
    _carregar_solo_type_config()
    _carregar_inclinacao_config()
    _carregar_score_config()
    _carregar_aderencia_descricoes()

    hoje  = datetime.now(BRT).strftime("%d/%m/%Y")
    datas = proximos_dias()
    print(f"[MTBForecaster] {hoje} — D+1: {datas['d1_label']} | D+2: {datas['d2_label']} | D+3: {datas['d3_label']}")

    # 5. Grava "SEM FAVORITO" em lote para todas as trilhas sem favorito (2 chamadas API)
    if sem_favorito:
        print(f"\n[MTBForecaster] Gravando {len(sem_favorito)} trilha(s) sem favorito em lote...")
        gravar_sem_favorito_bulk(sem_favorito)

    resultados_global: list = []

    trails_por_regiao: dict[str, list] = {}
    for trail in TRAILS:
        trails_por_regiao.setdefault(trail["regiao"], []).append(trail)

    grupos: dict[str, int] = {}
    for trail in TRAILS:
        lk = trail.get("local_key")
        if lk:
            grupos[lk] = grupos.get(lk, 0) + 1
    sem_grupo = sum(1 for t in TRAILS if not t.get("local_key"))
    if grupos:
        resumo = ", ".join(f"{k}({v})" for k, v in sorted(grupos.items()))
        print(f"[MTBForecaster] Grupos de clima: {resumo}" + (f" | {sem_grupo} sem grupo" if sem_grupo else ""))

    prefetch_om_batch(TRAILS)
    prefetch_metar(TRAILS)

    print("[MTBForecaster] Buscando dados de solo via tabela mestra...")
    for trail in TRAILS:
        dados_solo = _resolver_solo(
            trail["lat"], trail["lon"],
            solo_type=trail.get("solo_type", "misto"),
            bioma=trail.get("bioma", "Desconhecido"),
            regiao=trail.get("regiao", "SP"),
        )
        if dados_solo:
            trail.update(dados_solo)
            print(f"  [Solo] {trail['name']}: clay={dados_solo['clay_pct']}%, sand={dados_solo['sand_pct']}% → {dados_solo['texture_class']}")
        else:
            print(f"  [Solo] {trail['name']}: API indisponível — usando fallback '{trail['solo_type']}'")

    for regiao, trails in sorted(trails_por_regiao.items()):

        print(f"\n[MTBForecaster] Processando região {regiao} ({len(trails)} trilha(s))...")
        resultados = []

        for trail in trails:
            try:
                dados = processar_trilha(trail, datas)
                dados = _aplicar_override_chuva_futura(dados)
                dados = ajustar_por_observacoes(dados, trail)
                # Por último: o texto precisa ver o veredicto e a aderência finais.
                dados = finalizar_narrativa(dados)
                resultados.append(dados)
                trilha_id = gravar_supabase(trail["name"], dados)
                dados["trilha_id"] = trilha_id
                resultados_global.append(dados)
                _n_ok += 1
                inc_str = f" | inclinação={dados['inclinacao']}%" if dados['inclinacao'] is not None else ""
                print(f"  [OK] {trail['name']} [{trail.get('trail_type','natural')} / {trail['solo_type']}]{inc_str} — {dados['aderencia']['status']} | pico={dados['pico_3h']}mm | 12h: {dados['veredicto_12h']['veredicto']['texto']} | 48h: {dados['veredicto']['texto']}")
            except Exception as exc:
                _n_erro += 1
                print(f"  [ERRO] {trail['name']}: {exc}")

            if DEBUG_MODEL:
                try:
                    dbg = dados["fds"]["d1"].get("debug_model", {})
                    print(
                        f"  [DEBUG] {trail['name']} | "
                        f"bruto={dbg.get('chuva_solo_48h')} | "
                        f"ef={dbg.get('acumulo_ef')} | "
                        f"th={dbg.get('limiar_descanso')} | "
                        f"solo_desc={dbg.get('solo_descansado')} | "
                        f"meia_vida={dbg.get('meia_vida_h')}h | "
                        f"temp={dbg.get('temp_media_c')}C | "
                        f"vento={dbg.get('vento_medio_ms')}m/s | "
                        f"umidade={dbg.get('umidade_pct')}% | "
                        f"nuvens={dbg.get('nublado_pct')}% | "
                        f"impacto={dbg.get('impacto')} | "
                        f"score={dbg.get('score')} | "
                        f"saturado={dbg.get('saturado')} | "
                        f"risco={dbg.get('risco_final')} | "
                        f"motivo={dbg.get('motivo_veredicto')}"
                    )
                except Exception:
                    pass

    # Processa pump tracks — apenas no workflow principal (SKIP_PUMPTRACKS bloqueia debug/estado)
    if not os.getenv("SKIP_PUMPTRACKS"):
        print("\n[Pump Tracks] Iniciando processamento de pump tracks...")
        _processar_pumptracks()
    else:
        print("\n[Pump Tracks] Ignorado (SKIP_PUMPTRACKS=true).")

    # Resumo do detector de lag: quanto da chuva "só do OWM" entrou e quanto foi barrado.
    print(f"\n[chuva-conf] lag OWM: {len(_RESUMO_LAG['aceito'])} aceito(s), "
          f"{len(_RESUMO_LAG['descartado'])} descartado(s)")
    for rotulo in ("aceito", "descartado"):
        for linha in _RESUMO_LAG[rotulo]:
            print(f"  [chuva-conf] {rotulo}: {linha}")
    print(f"[chuva-conf] garoa de modelo descartada pelo METAR: {len(_RESUMO_METAR_GAROA)} trilha(s)")
    for nome, mm in _RESUMO_METAR_GAROA:
        print(f"  [chuva-conf] garoa: {nome} ({mm}mm)")

    print("\n[MTBForecaster] Concluído.")
    _pipeline_run_concluir(_run_id, "ok", _n_ok, _n_erro)
    _disparar_workflows_notificacao()
    _gravar_uso_api()

def _carregar_trilhas_supabase(ids: set | None = None) -> list:
    """
    Carrega trilhas aprovadas do Supabase.
    Se ids fornecido, carrega apenas as trilhas cujo id está no conjunto (filtro favoritas).
    """
    if not SUPABASE_KEY:
        raise RuntimeError("[Trilhas] SUPABASE_KEY ausente — impossível carregar trilhas.")

    filtro_ids = ""
    if ids:
        filtro_ids = f"&id=in.({','.join(ids)})"

    url = (
        f"{SUPABASE_URL}/rest/v1/trilhas"
        f"?select=id,name,lat,lon,solo_type,exposicao,altitude_m,trail_type,regiao,desnivel_m,extensao_km,bioma,sensibilidade,localidades!localidade_id(cidade,localidade)"
        f"&aprovada=eq.true"
        f"{filtro_ids}"
        f"&order=name.asc"
    )
    req = urllib.request.Request(url, headers={
        "apikey":        SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
    })
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            dados = json.loads(r.read())
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"[Trilhas] HTTP {exc.code} ao carregar trilhas: {body}") from exc
    if not dados:
        raise RuntimeError("[Trilhas] Nenhuma trilha aprovada encontrada no Supabase.")
    trilhas = []
    for row in dados:
        loc = row.get("localidades") or {}
        if isinstance(loc, list):
            loc = loc[0] if loc else {}
        trilhas.append({
            "supabase_id": row["id"],
            "name":        row["name"],
            "lat":         float(row["lat"]),
            "lon":         float(row["lon"]),
            "solo_type":   row["solo_type"],
            "exposicao":   row["exposicao"],
            "altitude_m":  int(row["altitude_m"] or 900),
            "trail_type":  row["trail_type"],
            "regiao":      row["regiao"],
            "desnivel_m":  row.get("desnivel_m"),
            "extensao_km": row.get("extensao_km"),
            "bioma":       row.get("bioma") or "Desconhecido",
            "cidade":      loc.get("cidade"),
            "localidade":  loc.get("localidade"),
        })
    # Grupo de clima por distância, calculado com TODAS as trilhas aprovadas (o Hourly e o
    # clima_sem_favorito agrupam com todas; aqui só as favoritas são processadas).
    todas = None
    if ids:
        try:
            req_t = urllib.request.Request(
                f"{SUPABASE_URL}/rest/v1/trilhas?select=id,lat,lon&aprovada=eq.true",
                headers={"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"})
            with urllib.request.urlopen(req_t, timeout=15) as r:
                todas = json.loads(r.read())
        except Exception as exc:
            print(f"  [Trilhas] AVISO: coordenadas de todas as trilhas indisponíveis ({exc}) — "
                  "agrupando o clima só entre as favoritas")
    n_grupos = _grupo_clima.aplicar(trilhas, todas, campo_id="supabase_id")
    print(f"  [Trilhas] {n_grupos} grupo(s) de clima (ligação de {_grupo_clima.LIGACAO_KM:g} km)")
    print(f"  [Trilhas] {len(trilhas)} trilha(s) carregada(s) do Supabase")
    return trilhas


def _carregar_ids_trilhas_supabase() -> list:
    """Query leve: retorna lista de {id, name} de todas as trilhas aprovadas."""
    if not SUPABASE_KEY:
        raise RuntimeError("[Trilhas] SUPABASE_KEY ausente — impossível carregar trilhas.")
    url = (
        f"{SUPABASE_URL}/rest/v1/trilhas"
        f"?select=id,name"
        f"&aprovada=eq.true"
        f"&order=name.asc"
    )
    req = urllib.request.Request(url, headers={
        "apikey":        SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
    })
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def _carregar_pumptracks_supabase() -> list:
    """Busca todos os pump tracks cadastrados no Supabase."""
    if not SUPABASE_KEY:
        return []
    try:
        url = (
            f"{SUPABASE_URL}/rest/v1/trilhas_pumptrack"
            f"?select=id,nome,latitude,longitude"
            f"&order=nome.asc"
        )
        req = urllib.request.Request(url, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())
    except Exception as exc:
        print(f"  [Pump Tracks] Erro ao carregar: {exc}")
        return []


def _gravar_condicao_pumptrack(pt_id: str, dados: dict) -> bool:
    """
    Grava (upsert) a previsão do pumptrack em condicoes_pumptrack.
    Usa DELETE + INSERT para respeitar o índice único por pumptrack_id.
    """
    if not SUPABASE_KEY:
        return False
    try:
        payload = json.dumps({
            "pumptrack_id": pt_id,
            "gerado_em":    datetime.now(BRT).isoformat(),
            "rain_mm":      dados.get("rain"),
            "pico_3h":      dados.get("pico_3h"),
            "wind_kmh":     round(dados.get("wind", 0) * 3.6, 1),
            "temp_max":     dados.get("temp_max"),
            "temp_min":     dados.get("temp_min"),
            "pop_12h":      dados.get("pop"),
        }).encode("utf-8")

        url_del = f"{SUPABASE_URL}/rest/v1/condicoes_pumptrack?pumptrack_id=eq.{pt_id}"
        req_del = urllib.request.Request(url_del, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
            "Content-Type":  "application/json",
        })
        req_del.get_method = lambda: "DELETE"
        try:
            with urllib.request.urlopen(req_del, timeout=10):
                pass
        except Exception:
            pass

        url_ins = f"{SUPABASE_URL}/rest/v1/condicoes_pumptrack"
        req_ins = urllib.request.Request(url_ins, data=payload, headers={
            "apikey":        SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
            "Content-Type":  "application/json",
            "Prefer":        "return=minimal",
        })
        req_ins.get_method = lambda: "POST"
        with urllib.request.urlopen(req_ins, timeout=10):
            pass
        return True
    except Exception as exc:
        print(f"  [Pump Tracks] Erro ao gravar {pt_id}: {exc}")
        return False


def _processar_pumptracks():
    """
    Busca previsão do tempo para cada pump track (sem histórico, sem cálculo de solo)
    e grava em condicoes_pumptrack.
    """
    pumptracks = _carregar_pumptracks_supabase()
    if not pumptracks:
        print("  [Pump Tracks] Nenhum pump track encontrado.")
        return

    print(f"  [Pump Tracks] {len(pumptracks)} pump track(s) a processar...")
    for pt in pumptracks:
        try:
            trail_proxy = {"lat": float(pt["latitude"]), "lon": float(pt["longitude"]),
                           "name": pt["nome"]}
            oc_raw = fetch_onecall(trail_proxy)
            oc     = resumo_onecall(oc_raw)

            om_raw = fetch_openmeteo(trail_proxy)
            om     = resumo_openmeteo(om_raw)

            if oc:
                rain    = oc["rain"]
                wind    = oc["wind"]
                pop     = oc["pop"]
                pico_3h = oc["pico_3h"]
                tmax_pt = oc.get("tmax", 25)
                tmin_pt = oc.get("tmin")
            elif om:
                rain    = om["rain"]
                wind    = om["wind"]
                pop     = om["pop"]
                pico_3h = om["pico_3h"]
                tmax_pt = om.get("tmax", 25)
                tmin_pt = om.get("tmin")
            else:
                wapi_raw = _fetch_weatherapi_forecast_as_ow(trail_proxy)
                wapi     = resumo_onecall(wapi_raw) if wapi_raw else None
                if wapi:
                    rain    = wapi["rain"]
                    wind    = wapi["wind"]
                    pop     = wapi["pop"]
                    pico_3h = wapi["pico_3h"]
                    tmax_pt = wapi.get("tmax", 25)
                    tmin_pt = wapi.get("tmin")
                else:
                    metno = _fetch_metno_forecast(trail_proxy)
                    if metno:
                        rain    = metno["rain"]
                        wind    = metno["wind"]
                        pop     = metno["pop"]
                        pico_3h = metno["pico_3h"]
                        tmax_pt = metno.get("tmax", 25)
                        tmin_pt = metno.get("tmin")
                    else:
                        rain    = 0.0
                        wind    = 0.0
                        pop     = 0
                        pico_3h = 0.0
                        tmax_pt = 25
                        tmin_pt = None

            dados = {
                "rain": rain, "wind": wind, "pop": pop,
                "pico_3h": pico_3h,
                "temp_max": tmax_pt,
                "temp_min": tmin_pt,
            }
            ok = _gravar_condicao_pumptrack(pt["id"], dados)
            if ok:
                print(f"  [Pump Tracks] [OK] {pt['nome']} — rain={rain}mm | pico={pico_3h}mm | vento={round(wind*3.6,0)}km/h")
        except Exception as exc:
            print(f"  [Pump Tracks] [ERRO] {pt['nome']}: {exc}")


if __name__ == "__main__":
    main()
