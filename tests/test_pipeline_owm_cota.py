"""Cota do OpenWeather no pipeline completo (mtb-forecast.py) — sem rede e sem banco.

429 não é repetido e desliga o OWM no resto da execução; as reservas assumem direto.

Rodar:  python -m unittest discover -s tests -v
"""

import contextlib
import importlib.util
import io
import json
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))


def _carregar():
    # O script troca sys.stdout no import; isola para não fechar o stdout de outros testes.
    out, err = sys.stdout, sys.stderr
    try:
        spec = importlib.util.spec_from_file_location("mtb_forecast_owm", RAIZ / "mtb-forecast.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.stdout, sys.stderr = out, err


mf = _carregar()
TRILHA = {"name": "Teste", "lat": -23.0, "lon": -46.0, "local_key": "t1"}


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _http(code):
    return urllib.error.HTTPError("https://api.openweathermap.org", code, "erro", {}, io.BytesIO(b""))


class _Base(unittest.TestCase):
    def setUp(self):
        mf._OWM_COTA_ESGOTADA = False
        self.chamadas = []
        self.logs = []
        st = contextlib.ExitStack()
        self.addCleanup(st.close)
        st.enter_context(mock.patch.object(mf, "_log_api", side_effect=lambda *a, **k: self.logs.append((a, k))))
        st.enter_context(mock.patch.object(mf.time, "sleep"))
        st.enter_context(mock.patch.object(mf, "OPENWEATHER_KEY", "chave"))
        st.enter_context(mock.patch.dict(mf._CACHE_OW_ONECALL, {}, clear=True))
        st.enter_context(mock.patch.dict(mf._CACHE_OW_DAY_SUMMARY, {}, clear=True))
        st.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.st = st

    def _respostas(self, *seq):
        fila = list(seq)

        def fake(url, timeout=None):
            self.chamadas.append(url)
            r = fila.pop(0)
            if isinstance(r, Exception):
                raise r
            return _Resp(json.dumps(r).encode())
        self.st.enter_context(mock.patch.object(mf.urllib.request, "urlopen", side_effect=fake))


class TestOwmGet(_Base):
    def test_429_nao_repete_e_desliga_owm(self):
        self._respostas(_http(429))
        dados, n = mf._owm_get("u", "x")
        self.assertIsNone(dados)
        self.assertEqual(n, 1)
        self.assertTrue(mf._OWM_COTA_ESGOTADA)
        # Próxima chamada nem sai.
        self.assertEqual(mf._owm_get("u", "x"), (None, 0))
        self.assertEqual(len(self.chamadas), 1)

    def test_401_nao_repete_mas_nao_desliga(self):
        self._respostas(_http(401))
        self.assertEqual(mf._owm_get("u", "x"), (None, 1))
        self.assertFalse(mf._OWM_COTA_ESGOTADA)

    def test_5xx_nao_repete_reserva_assume(self):
        # 26/12/2026: no primeiro erro entra a reserva (Open-Meteo / WeatherAPI)
        self._respostas(_http(502), {"ok": 1})
        self.assertEqual(mf._owm_get("u", "x"), (None, 1))
        self.assertEqual(len(self.chamadas), 1)
        self.assertFalse(mf._OWM_COTA_ESGOTADA)

    def test_timeout_nao_repete_nem_desliga(self):
        self._respostas(TimeoutError("lento"), {"ok": 1})
        self.assertEqual(mf._owm_get("u", "x"), (None, 1))
        self.assertFalse(mf._OWM_COTA_ESGOTADA)
        # a próxima trilha tenta de novo (timeout é passageiro)
        self.assertEqual(mf._owm_get("u", "x"), ({"ok": 1}, 1))


class TestFetchOnecall(_Base):
    def test_429_loga_requisicao_real_e_proximas_trilhas_nao_chamam(self):
        self._respostas(_http(429))
        self.assertIsNone(mf.fetch_onecall(dict(TRILHA)))
        self.assertIsNone(mf.fetch_onecall({**TRILHA, "local_key": "t2"}))
        self.assertEqual(len(self.chamadas), 1)
        self.assertEqual(len(self.logs), 1)  # a 2ª trilha não fez requisição, não conta
        self.assertEqual(self.logs[0][1]["chamadas"], 1)
        self.assertEqual(self.logs[0][1]["falhas"], 1)

    def test_sucesso_vai_para_o_cache(self):
        self._respostas({"hourly": []})
        self.assertEqual(mf.fetch_onecall(dict(TRILHA)), {"hourly": []})
        self.assertIn("t1", mf._CACHE_OW_ONECALL)


class TestDaySummary(_Base):
    def test_429_cai_no_weatherapi_sem_repetir(self):
        self._respostas(_http(429))
        with mock.patch.object(mf, "_fetch_weatherapi_precip_dia", return_value=2.5) as wapi:
            r = mf.fetch_ow_day_summary(dict(TRILHA))
        self.assertEqual(len(self.chamadas), 1)        # hoje deu 429; ontem nem foi pedido ao OWM
        self.assertEqual(wapi.call_count, 2)          # hoje e ontem pela reserva
        self.assertEqual(r["chuva_ow_mm"], 5.0)
        self.assertEqual(self.logs[0][1]["chamadas"], 1)

    def test_com_cota_ja_esgotada_nao_loga_nem_chama(self):
        mf._OWM_COTA_ESGOTADA = True
        self._respostas()
        with mock.patch.object(mf, "_fetch_weatherapi_precip_dia", return_value=0.0):
            mf.fetch_ow_day_summary(dict(TRILHA))
        self.assertEqual(self.chamadas, [])
        self.assertEqual(self.logs, [])

    def test_sucesso_soma_hoje_e_ontem(self):
        self._respostas({"precipitation": {"total": 3.0}}, {"precipitation": {"total": 1.2}})
        r = mf.fetch_ow_day_summary(dict(TRILHA))
        self.assertEqual(r["chuva_ow_mm"], 4.2)
        self.assertEqual(self.logs[0][1], {"chamadas": 2, "sucesso": 2, "falhas": 0})


if __name__ == "__main__":
    unittest.main()
