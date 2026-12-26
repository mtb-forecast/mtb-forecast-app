"""Reservas do Open-Meteo no pipeline completo (mtb-forecast.py) — sem rede e sem banco.

26/12/2026, rodada das 12h: o IP do runner levou 429 do OM em todas as chamadas. Regras:
- nenhuma consulta ao OM é repetida; no primeiro erro entra a reserva;
- o primeiro 429 desliga o OM no resto da execução (disjuntor);
- histórico de chuva/clima/vento: WeatherAPI hora a hora, depois a última condição gravada.

Rodar:  python -m unittest discover -s tests -v
"""

import contextlib
import importlib.util
import io
import sys
import unittest
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))


def _carregar():
    out, err = sys.stdout, sys.stderr
    try:
        spec = importlib.util.spec_from_file_location("mtb_forecast_fb", RAIZ / "mtb-forecast.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.stdout, sys.stderr = out, err


mf = _carregar()
BRT = mf.BRT


def _http(code):
    return urllib.error.HTTPError("https://api.open-meteo.com", code, "erro", {}, io.BytesIO(b""))


def _serie_wa(agora, chuva_por_hora_atras=None):
    """Série no formato de _weatherapi_hist_horario, de anteontem 00h até agora."""
    chuva_por_hora_atras = chuva_por_hora_atras or {}
    inicio = (agora - timedelta(days=2)).replace(hour=0, minute=0, second=0, microsecond=0)
    times, n = [], 0
    t = inicio
    while t <= agora:
        times.append(t.strftime("%Y-%m-%dT%H:00"))
        t += timedelta(hours=1)
    n = len(times)
    atual = agora.replace(minute=0, second=0, microsecond=0)
    precip = []
    for s in times:
        h = int((atual - datetime.strptime(s, "%Y-%m-%dT%H:00").replace(tzinfo=BRT)).total_seconds() // 3600)
        precip.append(chuva_por_hora_atras.get(h, 0.0))
    return {"times": times, "precip": precip, "temp": [30.0] * n, "humidity": [60] * n,
            "clouds": [20] * n, "wind_speed": [12.0] * n, "gust": [25.0] * n, "dew_point": [18.0] * n}


class _Base(unittest.TestCase):
    def setUp(self):
        st = contextlib.ExitStack()
        self.addCleanup(st.close)
        st.enter_context(mock.patch.object(mf, "_OM_INDISPONIVEL", False))
        st.enter_context(mock.patch.object(mf.time, "sleep"))
        st.enter_context(mock.patch.object(mf, "_log_api"))
        for nome in ("_CACHE_OM_CHUVA_RAW", "_CACHE_OM_CLIMA_RAW", "_CACHE_OM_VENTO_RAW",
                     "_CACHE_OM_NOWCAST_RAW", "_CACHE_OM_FORECAST", "_CACHE_WA_HIST"):
            st.enter_context(mock.patch.dict(getattr(mf, nome), {}, clear=True))
        st.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.st = st
        self.trail = {"name": "Teste", "lat": -23.0, "lon": -46.0, "local_key": "t1", "supabase_id": "x"}


class TestDisjuntor(_Base):
    def test_429_desliga_e_a_proxima_nem_sai(self):
        chamadas = []

        def fake(url, timeout=None, context=None):
            chamadas.append(url)
            raise _http(429)
        with mock.patch.object(mf.urllib.request, "urlopen", side_effect=fake):
            with self.assertRaises(urllib.error.HTTPError):
                mf._om_urlopen("https://api.open-meteo.com/a")
            self.assertTrue(mf._OM_INDISPONIVEL)
            with self.assertRaises(mf.OMIndisponivel):
                mf._om_urlopen("https://api.open-meteo.com/b")
        self.assertEqual(len(chamadas), 1)

    def test_timeout_nao_desliga(self):
        with mock.patch.object(mf.urllib.request, "urlopen", side_effect=TimeoutError("lento")):
            with self.assertRaises(TimeoutError):
                mf._om_urlopen("https://api.open-meteo.com/a")
        self.assertFalse(mf._OM_INDISPONIVEL)

    def test_forecast_individual_uma_tentativa(self):
        with mock.patch.object(mf, "_om_urlopen", side_effect=_http(503)) as om:
            self.assertIsNone(mf.fetch_openmeteo(self.trail))
        self.assertEqual(om.call_count, 1)


class TestHistoricoChuva(_Base):
    def test_om_falha_usa_weatherapi_hora_a_hora(self):
        agora = datetime.now(BRT)
        serie = _serie_wa(agora, {3: 6.0, 4: 2.0})
        with mock.patch.object(mf, "_om_urlopen", side_effect=_http(429)) as om, \
             mock.patch.object(mf, "_weatherapi_hist_horario", return_value=serie), \
             mock.patch.object(mf, "_buscar_ultima_condicao_supabase") as anterior, \
             mock.patch.object(mf, "_fetch_om_nowcast_bridge", return_value={}):
            r = mf.fetch_historico_chuva_om(self.trail, 36.0)
        self.assertEqual(om.call_count, 1)             # sem nova tentativa
        anterior.assert_not_called()                   # a WeatherAPI respondeu
        self.assertGreater(r["chuva_ceu_48h_mm"], 7.9)
        self.assertGreater(r["efetivo"], 0)
        self.assertIsNotNone(r["ultima_chuva_h"])
        self.assertLess(r["ultima_chuva_h"], 5)

    def test_om_e_weatherapi_falham_usa_condicao_anterior(self):
        prev = {"acumulo_ef": 4.0, "chuva_solo_48h": 5.0, "ultima_chuva_h": 2.0,
                "gerado_em": datetime.now(BRT).isoformat()}
        with mock.patch.object(mf, "_om_urlopen", side_effect=_http(429)), \
             mock.patch.object(mf, "_weatherapi_hist_horario", return_value=None), \
             mock.patch.object(mf, "_buscar_ultima_condicao_supabase", return_value=prev):
            r = mf.fetch_historico_chuva_om(self.trail, 36.0)
        self.assertEqual(r["chuva_solo_48h_mm"], 5.0)
        self.assertAlmostEqual(r["efetivo"], 4.0, places=1)


class TestClimaEVento(_Base):
    def test_clima_do_historico_vem_da_weatherapi_sem_batch(self):
        serie = _serie_wa(datetime.now(BRT))
        with mock.patch.object(mf, "_weatherapi_hist_horario", return_value=serie):
            h = mf.fetch_onecall_historico(self.trail)
        self.assertIn("t1", mf._CACHE_OM_CLIMA_RAW)
        self.assertAlmostEqual(h["temp_media_c"], 30.0, places=0)

    def test_vento_usa_a_mesma_serie_da_weatherapi(self):
        serie = _serie_wa(datetime.now(BRT))
        with mock.patch.object(mf, "_om_urlopen", side_effect=_http(429)), \
             mock.patch.object(mf, "_weatherapi_hist_horario", return_value=serie), \
             mock.patch.object(mf, "_fetch_vento_weatherapi") as antigo:
            v = mf.fetch_vento_historico(self.trail)
        antigo.assert_not_called()
        self.assertEqual(v["rajada_max_kmh"], 25.0)


class TestSerieWeatherAPI(unittest.TestCase):
    def test_epoch_em_brt_e_janela(self):
        agora = datetime(2026, 12, 26, 12, 30, tzinfo=BRT)
        def hora(dt, mm):
            return {"time_epoch": int(dt.timestamp()), "precip_mm": mm, "temp_c": 25, "humidity": 70,
                    "cloud": 50, "wind_kph": 10, "gust_kph": 20, "dewpoint_c": 18, "time": "ignorado"}
        dias = [{"hour": [
            hora(datetime(2026, 12, 23, 23, tzinfo=BRT), 9.0),   # antes de anteontem 00h: fora
            hora(datetime(2026, 12, 24, 0, tzinfo=BRT), 1.0),    # anteontem 00h: dentro
            hora(datetime(2026, 12, 26, 12, tzinfo=BRT), 2.0),   # hora corrente: dentro
            hora(datetime(2026, 12, 26, 13, tzinfo=BRT), 5.0),   # futuro (previsão): fora
        ]}]
        s = mf._wa_horas_para_serie(dias, agora)
        self.assertEqual(s["times"], ["2026-12-24T00:00", "2026-12-26T12:00"])
        self.assertEqual(s["precip"], [1.0, 2.0])

    def test_falha_fica_no_cache_e_nao_repete(self):
        trail = {"name": "T", "lat": 1, "lon": 2, "local_key": "k9"}
        with mock.patch.dict(mf._CACHE_WA_HIST, {}, clear=True), \
             mock.patch.object(mf, "WEATHERAPI_KEY", "k"), \
             mock.patch.object(mf, "_log_api"), \
             mock.patch.object(mf.urllib.request, "urlopen", side_effect=TimeoutError("x")) as u, \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertIsNone(mf._weatherapi_hist_horario(trail))
            self.assertIsNone(mf._weatherapi_hist_horario(trail))
        self.assertEqual(u.call_count, 1)


class TestNarrativaUmaTentativa(unittest.TestCase):
    """Cada provider de IA faz 1 tentativa; 2 falhas seguidas o tiram da execução."""

    def setUp(self):
        st = contextlib.ExitStack()
        self.addCleanup(st.close)
        st.enter_context(mock.patch.dict(mf._LLM_FALHAS_SEGUIDAS, {}, clear=True))
        st.enter_context(mock.patch.object(mf, "_log_api"))
        st.enter_context(mock.patch.object(mf.time, "sleep"))
        st.enter_context(mock.patch.object(mf, "DEEPSEEK_KEY", "k"))
        st.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.st = st

    def test_deepseek_erro_nao_repete(self):
        with mock.patch.object(mf.urllib.request, "urlopen", side_effect=TimeoutError("lento")) as u:
            self.assertIsNone(mf._narrativa_via_deepseek("p", {}))
        self.assertEqual(u.call_count, 1)

    def test_duas_falhas_seguidas_desligam_o_provider(self):
        with mock.patch.object(mf.urllib.request, "urlopen", side_effect=TimeoutError("lento")) as u:
            mf._narrativa_via_deepseek("p", {})
            mf._narrativa_via_deepseek("p", {})
            mf._narrativa_via_deepseek("p", {})      # já desligado: nem chama
        self.assertEqual(u.call_count, 2)
        self.assertTrue(mf._llm_desligado("deepseek"))

    def test_sucesso_zera_a_contagem(self):
        mf._llm_resultado("deepseek", False)
        mf._llm_resultado("deepseek", True)
        mf._llm_resultado("deepseek", False)
        self.assertFalse(mf._llm_desligado("deepseek"))


if __name__ == "__main__":
    unittest.main()
