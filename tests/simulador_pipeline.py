"""Simulador do pipeline completo (mtb-forecast.py) — sem rede, com a calibração de produção.

Roda o mesmo caminho do loop principal para uma trilha:
    processar_trilha → _aplicar_override_chuva_futura → _aplicar_override_vento_futuro
    → ajustar_por_observacoes → finalizar_narrativa → gravar_supabase
e devolve o que seria gravado no banco (condicoes, previsao_blocos, condicoes_log).

Fronteira simulada:
  - Supabase REST: tabelas de calibração vêm de tests/fixtures/calibracao_modelo_25dez2026.json;
    trilhas/observações/gravações são atendidas pelo FakeSupabase (gravações capturadas).
  - Open-Meteo e OpenWeather: as respostas entram pelos caches que o prefetch em batch preenche
    em produção (_CACHE_OM_*, _CACHE_OW_*), no mesmo formato. Assim fetch_historico_chuva_om,
    nowcast, clima, vento, day_summary e previsão rodam o código real.
  - LLM: sem chaves → narrativa cai no texto local (determinístico).

Não é um arquivo de teste (não começa com test_): é importado pelos testes de cenário.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import re
import sys
import urllib.error
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
_spec = importlib.util.spec_from_file_location("mtb_forecast_sim", RAIZ / "mtb-forecast.py")
mf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mf)

CAL = json.loads((RAIZ / "tests" / "fixtures" / "calibracao_modelo_25dez2026.json").read_text("utf-8"))
BRT = mf.BRT
TRILHA_ID = "00000000-0000-0000-0000-000000000sim"

_CACHES_DADOS = ("_CACHE_OW_ONECALL", "_CACHE_OM_CLIMA_RAW", "_CACHE_OW_DAY_SUMMARY",
                 "_CACHE_OM_FORECAST", "_CACHE_OM_CHUVA_RAW", "_CACHE_OM_NOWCAST_RAW",
                 "_CACHE_OM_VENTO_RAW", "_CACHE_WA_HIST", "_CACHE_OM_CHUVA_FONTE", "_CACHE_METAR")


class _Resp(io.BytesIO):
    status = 201

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeSupabase:
    """urlopen falso: atende o REST do Supabase; qualquer outra URL = sem rede."""

    def __init__(self, observacoes=None):
        self.observacoes = observacoes or []
        self.gravado: dict[str, list] = {}
        self.urls_externas: list[str] = []

    def __call__(self, req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        metodo = req.get_method() if hasattr(req, "get_method") else "GET"
        m = re.search(r"rest/v1/(\w+)", url)
        if not m:
            self.urls_externas.append(url)
            raise urllib.error.URLError("simulador: sem rede")
        tabela = m.group(1)
        if metodo in ("POST", "PATCH", "DELETE"):
            corpo = json.loads(req.data) if getattr(req, "data", None) else None
            self.gravado.setdefault(f"{metodo} {tabela}", []).append(corpo)
            return _Resp(b"")
        if tabela in CAL:
            return _Resp(json.dumps(CAL[tabela]).encode())
        if tabela == "trilhas":
            return _Resp(json.dumps([{"id": TRILHA_ID}]).encode())
        if tabela == "observacoes_trilha":
            return _Resp(json.dumps(self.observacoes).encode())
        if tabela == "condicoes":
            return _Resp(b"[]")
        return _Resp(b"[]")


def _hora(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:00")


@dataclass
class Cenario:
    """Descreve o tempo em volta da trilha. Horas relativas à hora cheia atual (BRT).

    chuva_passada: {horas_atrás: mm} — precipitação horária "do céu" (ERA5/OM histórico)
    nowcast:       {horas_atrás (0..6): mm} — ICON seamless das últimas 6h
    chuva_futura:  {horas_à_frente (0..95): mm} — previsão (OWM até 48h e OM até 96h)
    ow_hoje/ow_ontem: total diário do OWM day_summary (None = igual à soma do histórico)
    metar:         None = nenhum aeroporto perto; "seco" = boletim de hora em hora sem chuva;
                   "chuva" = idem, com "-RA" nas horas de metar_chuva_h (horas atrás);
                   "trovoada" = idem, com "VCTS ... CB" nas horas de metar_chuva_h
    """
    nome: str = "Trilha Simulada"
    regiao: str = "SP"
    bioma: str = "Mata Atlântica"
    exposicao: str = "fechada"
    solo_type: str = "terra"
    trail_type: str = "natural"
    altitude_m: float = 800
    desnivel_m: float | None = None
    extensao_km: float | None = None
    chuva_passada: dict = field(default_factory=dict)
    nowcast: dict = field(default_factory=dict)
    chuva_futura: dict = field(default_factory=dict)
    ow_hoje: float | None = None
    ow_ontem: float | None = None
    vento_futuro_ms: float = 2.0
    rajada_futura_ms: float = 4.0
    rajada_futura_por_hora: dict = field(default_factory=dict)   # {horas_à_frente: m/s}
    pop_com_chuva: float = 0.9
    temp: float = 24.0
    umidade: float = 65.0
    nuvens: float = 40.0
    dew_point: float = 15.0
    vento_hist_kmh: float = 8.0
    rajada_hist_kmh: float = 20.0
    weather_code_hist: int = 1
    ow_current_rain_1h: float = 0.0
    ow_current_weather_id: int = 800
    metar: str | None = None
    metar_chuva_h: tuple = ()
    metar_dist_km: float = 9.0
    owm_fora: bool = False         # OWM com cota esgotada (429)
    om_hist_fora: bool = False     # histórico OM indisponível (batch e individual)
    observacoes: list = field(default_factory=list)
    oni: float = 0.0

    def trail(self) -> dict:
        return {
            "name": self.nome, "lat": -23.0, "lon": -46.5, "regiao": self.regiao,
            "bioma": self.bioma, "exposicao": self.exposicao, "solo_type": self.solo_type,
            "trail_type": self.trail_type, "altitude_m": self.altitude_m,
            "desnivel_m": self.desnivel_m, "extensao_km": self.extensao_km,
            "local_key": f"sim:{self.nome}", "supabase_id": TRILHA_ID,
        }


def _montar_caches(c: Cenario, agora: datetime) -> None:
    lk = f"sim:{c.nome}"
    h0 = agora.replace(minute=0, second=0, microsecond=0)
    anteontem = (h0 - timedelta(days=2)).replace(hour=0)

    # Histórico OM (anteontem 00h → hora corrente), mesmo formato do batch
    horas_hist = []
    t = anteontem
    while t <= h0:
        horas_hist.append(t)
        t += timedelta(hours=1)
    times_hist = [_hora(x) for x in horas_hist]
    precip_hist = [float(c.chuva_passada.get(int(round((h0 - x).total_seconds() / 3600)), 0.0))
                   for x in horas_hist]
    if not c.om_hist_fora:
        mf._CACHE_OM_CHUVA_RAW[lk] = (times_hist, precip_hist)
    n = len(times_hist)
    codes = [c.weather_code_hist] * n
    mf._CACHE_OM_CLIMA_RAW[lk] = {
        "times": times_hist, "temp": [c.temp] * n, "humidity": [c.umidade] * n,
        "clouds": [c.nuvens] * n, "wind_speed": [c.vento_hist_kmh] * n,
        "dew_point": [c.dew_point] * n, "weather_codes": codes,
    }
    mf._CACHE_OM_VENTO_RAW[lk] = (times_hist, [c.vento_hist_kmh] * n, [c.rajada_hist_kmh] * n)
    # ICON das últimas 6h: por padrão concorda com o histórico; `nowcast` sobrescreve horas.
    mf._CACHE_OM_NOWCAST_RAW[lk] = {
        _hora(h0 - timedelta(hours=k)): float(c.nowcast.get(k, c.chuva_passada.get(k, 0.0)))
        for k in range(0, 7)
    }

    # day_summary (OWM): por padrão, igual ao histórico (sem lag)
    hoje_00 = h0.replace(hour=0)
    ontem_00 = hoje_00 - timedelta(days=1)
    soma_hoje = sum(p for x, p in zip(horas_hist, precip_hist) if x >= hoje_00)
    soma_ontem = sum(p for x, p in zip(horas_hist, precip_hist) if ontem_00 <= x < hoje_00)
    # Como a API real: o day_summary de HOJE soma a previsão das horas que ainda não passaram
    # (hora corrente pela fração que falta). ow_hoje, quando dado, já é esse total do dia.
    fim_hoje = hoje_00 + timedelta(days=1)
    resto_previsto = 0.0
    for k, mm in c.chuva_futura.items():
        ini = h0 + timedelta(hours=k)
        sobra = (min(ini + timedelta(hours=1), fim_hoje) - max(ini, agora)).total_seconds()
        if sobra > 0:
            resto_previsto += mm * sobra / 3600
    hoje = round(soma_hoje + resto_previsto, 2) if c.ow_hoje is None else c.ow_hoje
    ontem = soma_ontem if c.ow_ontem is None else c.ow_ontem
    mf._CACHE_OW_DAY_SUMMARY[lk] = {"chuva_ow_mm": round(hoje + ontem, 1), "hoje": hoje, "ontem": ontem,
                                    "hoje_fonte": "weatherapi" if c.owm_fora else "owm"}

    # Previsão OM (forecast_days=4: hoje 00h → +96h). Horas passadas de hoje = histórico.
    om_times, om_p, om_w, om_g, om_pop, om_t, om_cl, om_h, om_wc = ([] for _ in range(9))
    t = hoje_00
    while t < hoje_00 + timedelta(days=4):
        k = int(round((t - h0).total_seconds() / 3600))
        if k < 0:
            p = float(c.chuva_passada.get(-k, 0.0))
        else:
            p = float(c.chuva_futura.get(k, 0.0))
        g_ms = c.rajada_futura_por_hora.get(k, c.rajada_futura_ms) if k >= 0 else c.rajada_futura_ms
        om_times.append(_hora(t)); om_p.append(p)
        om_w.append(c.vento_futuro_ms * 3.6); om_g.append(g_ms * 3.6)
        om_pop.append(round(c.pop_com_chuva * 100) if p > 0 else 5)
        om_t.append(c.temp); om_cl.append(c.nuvens); om_h.append(c.umidade); om_wc.append(61 if p > 0 else 1)
        t += timedelta(hours=1)
    mf._CACHE_OM_FORECAST[lk] = {"hourly": {
        "time": om_times, "precipitation": om_p, "windspeed_10m": om_w, "windgusts_10m": om_g,
        "precipitation_probability": om_pop, "temperature_2m": om_t, "cloud_cover": om_cl,
        "relative_humidity_2m": om_h, "weather_code": om_wc,
    }}

    # METAR: um aeroporto ao norte da trilha, com boletim de hora em hora desde ontem 00h
    if c.metar:
        trail = c.trail()
        est = {"icaoId": "SBSI", "lat": trail["lat"] + c.metar_dist_km / 111.2, "lon": trail["lon"],
               "siteType": ["METAR"]}
        boletins = []
        t = ontem_00
        while t <= h0:
            k = int(round((h0 - t).total_seconds() / 3600))
            tempo = "CAVOK"
            if k in c.metar_chuva_h:
                tempo = "6000 -RA BKN030" if c.metar == "chuva" else "9999 VCTS FEW040CB"
            z = t.astimezone(mf.timezone.utc)
            boletins.append({"icaoId": "SBSI", "obsTime": int(t.timestamp()),
                             "rawOb": f"METAR SBSI {z:%d%H}00Z 00000KT {tempo} 25/18 Q1015"})
            t += timedelta(hours=1)
        mf._CACHE_METAR.update({"estacoes": [est], "boletins": {"SBSI": boletins}})

    # Previsão OWM One Call (hourly: 48h a partir da hora corrente)
    if not c.owm_fora:
        hourly = []
        for k in range(48):
            dt = h0 + timedelta(hours=k)
            p = float(c.chuva_futura.get(k, 0.0))
            h = {"dt": int(dt.timestamp()), "temp": c.temp, "humidity": c.umidade,
                 "clouds": c.nuvens, "wind_speed": c.vento_futuro_ms,
                 "wind_gust": c.rajada_futura_por_hora.get(k, c.rajada_futura_ms),
                 "pop": c.pop_com_chuva if p > 0 else 0.05}
            if p > 0:
                h["rain"] = {"1h": p}
            hourly.append(h)
        current = {"humidity": c.umidade, "weather": [{"id": c.ow_current_weather_id}]}
        if c.ow_current_rain_1h:
            current["rain"] = {"1h": c.ow_current_rain_1h}
        mf._CACHE_OW_ONECALL[lk] = {"current": current, "hourly": hourly}


@dataclass
class Resultado:
    dados: dict
    condicoes: dict
    blocos: list
    log: dict
    erro: Exception | None
    saida: str
    fake: FakeSupabase


def simular(c: Cenario, *, gravar: bool = True) -> Resultado:
    """Roda o pipeline de uma trilha no cenário e devolve o que seria gravado."""
    for nome in _CACHES_DADOS:
        getattr(mf, nome).clear()
    agora = datetime.now(BRT)
    _montar_caches(c, agora)
    fake = FakeSupabase(observacoes=c.observacoes)
    saida = io.StringIO()
    dados, erro = None, None
    with contextlib.ExitStack() as st:
        st.enter_context(mock.patch.object(mf.urllib.request, "urlopen", side_effect=fake))
        st.enter_context(mock.patch.object(mf.time, "sleep"))
        st.enter_context(mock.patch.object(mf, "fetch_oni_atual", return_value=c.oni))
        st.enter_context(mock.patch.object(mf, "_fetch_weatherapi_forecast_as_ow", return_value=None))
        st.enter_context(mock.patch.object(mf, "_fetch_metno_forecast", return_value=None))
        st.enter_context(mock.patch.object(mf, "_fetch_weatherapi_precip_dia", return_value=0.0))
        st.enter_context(mock.patch.object(mf, "_log_api"))
        for k in ("DEEPSEEK_KEY", "ANTHROPIC_KEY", "GEMINI_KEY", "GROQ_KEY", "WEATHERAPI_KEY"):
            st.enter_context(mock.patch.object(mf, k, None))
        st.enter_context(mock.patch.object(mf, "SUPABASE_KEY", "sim"))
        st.enter_context(mock.patch.object(mf, "SUPABASE_URL", "https://sim.supabase.co"))
        st.enter_context(mock.patch.object(mf, "OPENWEATHER_KEY", "sim"))
        st.enter_context(mock.patch.object(mf, "_OWM_COTA_ESGOTADA", c.owm_fora))
        st.enter_context(mock.patch.object(mf, "_OM_INDISPONIVEL", False))
        st.enter_context(contextlib.redirect_stdout(saida))
        trail = c.trail()
        try:
            dados = mf.processar_trilha(trail, mf.proximos_dias())
            dados = mf._aplicar_override_chuva_futura(dados)
            dados = mf._aplicar_override_vento_futuro(dados)
            dados = mf.ajustar_por_observacoes(dados, trail)
            dados = mf.finalizar_narrativa(dados)
            if gravar:
                mf.gravar_supabase(trail["name"], dados)
        except Exception as exc:  # o loop principal pula a trilha nesse caso
            erro = exc
    g = fake.gravado
    return Resultado(
        dados=dados or {},
        condicoes=(g.get("POST condicoes") or [{}])[0],
        blocos=(g.get("POST previsao_blocos") or [[]])[0],
        log=(g.get("POST condicoes_log") or [{}])[0],
        erro=erro, saida=saida.getvalue(), fake=fake,
    )


def coef_bioma(c: Cenario) -> dict:
    """Coeficientes de bioma que o pipeline usa para a trilha do cenário (com a calibração)."""
    fake = FakeSupabase()
    with mock.patch.object(mf.urllib.request, "urlopen", side_effect=fake), \
         mock.patch.object(mf, "SUPABASE_URL", "https://sim.supabase.co"), \
         contextlib.redirect_stdout(io.StringIO()):
        return mf._lookup_bioma(c.trail(), datetime.now(BRT).month)
