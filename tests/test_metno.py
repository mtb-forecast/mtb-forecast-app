"""MET Norway (mtb_metno.py) e a última reserva da previsão no pipeline (`_fetch_metno_forecast`).

Sem rede e sem banco. Resposta real gravada em tests/fixtures/metno_compact_sjc_27dez2026.json
(SJC, 27/12/2026 16h BRT: chuva de 1h até 30/12 11Z, depois blocos de 6h).

Rodar:  python -m unittest discover -s tests -v
"""

import importlib.util
import io
import json
import sys
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import mtb_metno as metno  # noqa: E402

BRT = timezone(timedelta(hours=-3))
FIXTURE = RAIZ / "tests" / "fixtures" / "metno_compact_sjc_27dez2026.json"
AGORA = datetime(2026, 12, 27, 16, 5, tzinfo=BRT)


def _carregar_pipeline():
    # O script troca sys.stdout no import; isola para não fechar o stdout de outros testes.
    out, err = sys.stdout, sys.stderr
    try:
        spec = importlib.util.spec_from_file_location("mtb_forecast_metno", RAIZ / "mtb-forecast.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.stdout, sys.stderr = out, err


mf = _carregar_pipeline()


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _real():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class TestModulo(unittest.TestCase):
    def test_chuva_por_hora_cobre_a_transicao_de_passo(self):
        chuva = metno.chuva_por_hora(metno.serie(_real()))
        inicio = metno.utc("2026-12-27T19:00:00Z")
        horas = [inicio + timedelta(hours=k) for k in range(24 * 8)]
        self.assertTrue(all(h in chuva for h in horas))         # sem buraco na troca 1h → 6h
        bloco = metno.utc("2026-12-30T12:00:00Z")
        ts = {t["time"]: t["data"] for t in metno.serie(_real())}
        total = ts["2026-12-30T12:00:00Z"]["next_6_hours"]["details"]["precipitation_amount"]
        self.assertAlmostEqual(sum(chuva[bloco + timedelta(hours=k)] for k in range(6)), total)

    def test_resumo_48h_com_a_resposta_real(self):
        r = metno.resumo_48h(_real(), AGORA)
        chuva = metno.chuva_por_hora(metno.serie(_real()))
        hora = metno.utc("2026-12-27T19:00:00Z")
        self.assertAlmostEqual(r["rain"], round(sum(chuva[hora + timedelta(hours=k)] for k in range(24)), 1))
        self.assertIsNone(r["rajada_max"])                      # não vem no Brasil
        self.assertLess(r["wind"], 30)                          # m/s
        self.assertGreaterEqual(r["tmax"], r["tmin"])
        self.assertEqual(r["pop"], metno.pop_estimado(r["pico_3h"]))

    def test_resumo_sem_24h_cobertas_e_none(self):
        depois = AGORA + timedelta(days=9)
        self.assertIsNone(metno.resumo_48h(_real(), depois))
        self.assertIsNone(metno.resumo_48h({}, AGORA))

    def test_pop_estimado(self):
        self.assertEqual([metno.pop_estimado(p) for p in (0, 0.5, 5, 10)], [0, 20, 75, 90])

    def test_buscar_user_agent_e_4_casas(self):
        corpo = json.dumps({"properties": {"timeseries": []}}).encode()
        with mock.patch.object(metno.urllib.request, "urlopen", return_value=_Resp(corpo)) as u:
            metno.buscar(-23.123456, -45.987654)
        req = u.call_args[0][0]
        self.assertIn("lat=-23.1235&lon=-45.9877", req.full_url)
        self.assertIn("mtbforecaster.com.br", req.get_header("User-agent"))


class TestReservaDoPipeline(unittest.TestCase):
    TRILHA = {"name": "Teste", "lat": -23.18, "lon": -45.88, "local_key": "g1"}

    def setUp(self):
        mf._CACHE_METNO.clear()
        mf._METNO_FORA = False
        self.addCleanup(mf._CACHE_METNO.clear)
        mock.patch.object(mf, "_log_api").start()
        mock.patch.object(mf.time, "sleep").start()
        self.addCleanup(mock.patch.stopall)

    def test_uma_consulta_por_ponto_do_grupo(self):
        with mock.patch.object(mf._metno, "buscar", return_value=_real()) as b, \
             mock.patch.object(mf, "datetime", wraps=datetime) as dt, \
             mock.patch("sys.stdout", new_callable=io.StringIO):
            dt.now.return_value = AGORA
            r1 = mf._fetch_metno_forecast(self.TRILHA)
            r2 = mf._fetch_metno_forecast(dict(self.TRILHA, name="Vizinha"))
        self.assertIsNotNone(r1)
        self.assertIs(r1, r2)
        self.assertEqual(b.call_count, 1)
        self.assertIsNone(r1["rajada_max"])

    def test_duas_falhas_desligam_no_resto_da_execucao(self):
        erro = urllib.error.HTTPError("https://api.met.no/x", 503, "erro", {}, None)
        with mock.patch.object(mf._metno, "buscar", side_effect=erro) as b, \
             mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertIsNone(mf._fetch_metno_forecast(self.TRILHA))
            self.assertIsNone(mf._fetch_metno_forecast(dict(self.TRILHA, lat=-20.0, local_key="g2")))
        self.assertEqual(b.call_count, 2)                       # 2 tentativas, depois desligado
        self.assertTrue(mf._METNO_FORA)
        self.assertIn("desligado no resto da execução", out.getvalue())


if __name__ == "__main__":
    unittest.main()
