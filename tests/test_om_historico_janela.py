"""Janela do histórico do Open-Meteo (_OM_JANELA_HIST) no mtb-forecast.py — sem rede e sem banco.

Usa respostas reais gravadas em 24/12/2026 às 20h57 BRT (tests/fixtures/om_historico_24dez2026.json)
para dois pontos: Passo do Sabão (-30.059,-51.119, item 0) e Pindamonhangaba (-22.772,-45.531,
item 1). "antigo" = past_days=2&forecast_days=0 (terminava ontem 23h), "novo" =
past_hours=68&forecast_hours=1 (48 + hora 20), "nowcast" = ICON seamless past_hours=6&forecast_hours=1.

Rodar:  python -m unittest discover -s tests -v
"""

import contextlib
import importlib.util
import io
import json
import sys
import unittest
from datetime import datetime as _dt
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))


def _carregar():
    # O script troca sys.stdout no import; isola para não fechar o stdout de outros testes.
    out, err = sys.stdout, sys.stderr
    try:
        spec = importlib.util.spec_from_file_location("mtb_forecast_janela", RAIZ / "mtb-forecast.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.stdout, sys.stderr = out, err


mf = _carregar()
FIX = json.loads((RAIZ / "tests" / "fixtures" / "om_historico_24dez2026.json").read_text(encoding="utf-8"))
AGORA = _dt(2026, 12, 24, 20, 57, tzinfo=mf.BRT)
SABAO, PINDA = 0, 1
TRILHA = {"name": "Teste", "lat": -30.059, "lon": -51.119, "local_key": "teste"}


class _DataFixa(_dt):
    @classmethod
    def now(cls, tz=None):
        return AGORA if tz is None else AGORA.astimezone(tz)


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _hourly(chave, idx):
    h = FIX[chave][idx]["hourly"]
    return list(h["time"]), list(h["precipitation"])


def _rodar(hist, nowcast=None, meia_vida=36.0):
    """Roda fetch_historico_chuva_om com os caches preenchidos pela fixture."""
    times, precips = hist
    cache_precips = list(precips)
    nc = {}
    if nowcast is not None:
        nc = {t: float(p or 0.0) for t, p in zip(*nowcast)}
    with contextlib.ExitStack() as st:
        st.enter_context(mock.patch.object(mf, "datetime", _DataFixa))
        st.enter_context(mock.patch.object(mf, "_lookup_bioma", return_value={"chuva_penetracao": 1.0}))
        st.enter_context(mock.patch.dict(mf._CACHE_OM_CHUVA_RAW, {"teste": (times, cache_precips)}, clear=True))
        st.enter_context(mock.patch.dict(mf._CACHE_OM_NOWCAST_RAW, {"teste": nc}, clear=True))
        st.enter_context(contextlib.redirect_stdout(io.StringIO()))
        r = mf.fetch_historico_chuva_om(dict(TRILHA), meia_vida)
    return r, cache_precips


def _soma(hist, desde):
    return round(sum(p or 0 for t, p in zip(*hist) if desde <= t <= "2026-12-24T20:00"), 1)


class TestConsultas(unittest.TestCase):
    def test_codigo_nao_usa_mais_janela_que_para_ontem(self):
        fonte = (RAIZ / "mtb-forecast.py").read_text(encoding="utf-8")
        codigo = "\n".join(l.split("#")[0] for l in fonte.splitlines())
        self.assertNotIn("past_days=2", codigo)
        self.assertNotIn("forecast_days=0", codigo)
        self.assertEqual(codigo.count("&past_hours={_om_past_hours_hist()}&forecast_hours=1"), 3)  # batch + 2 individuais
        self.assertEqual(codigo.count("&past_hours=6&forecast_hours=1"), 2)   # batch + individual

    def test_chamada_individual_do_historico(self):
        urls = []

        def fake(url, timeout=20):
            urls.append(url)
            return _Resp(json.dumps(FIX["novo"][SABAO]).encode())

        with mock.patch.object(mf, "_om_urlopen", side_effect=fake), \
             mock.patch.object(mf, "datetime", _DataFixa), \
             mock.patch.object(mf, "_lookup_bioma", return_value={"chuva_penetracao": 1.0}), \
             mock.patch.object(mf, "_fetch_om_nowcast_bridge", return_value={}), \
             mock.patch.dict(mf._CACHE_OM_CHUVA_RAW, {}, clear=True):
            r = mf.fetch_historico_chuva_om(dict(TRILHA), 36.0)
        self.assertIn("past_hours=68&forecast_hours=1", urls[0])
        self.assertEqual(r["chuva_solo_48h_mm"], _soma(_hourly("novo", SABAO), "2026-12-23T00:00"))

    def test_chamada_individual_do_nowcast(self):
        urls = []

        def fake(url, timeout=20):
            urls.append(url)
            return _Resp(json.dumps(FIX["nowcast"][PINDA]).encode())

        with mock.patch.object(mf, "_om_urlopen", side_effect=fake), \
             mock.patch.dict(mf._CACHE_OM_NOWCAST_RAW, {}, clear=True):
            r = mf._fetch_om_nowcast_bridge(dict(TRILHA))
        self.assertIn("past_hours=6&forecast_hours=1", urls[0])
        self.assertEqual(len(r), 7)
        self.assertEqual(max(r), "2026-12-24T20:00")


    def test_past_hours_comeca_anteontem_00h(self):
        for hora, esperado in ((0, 48), (6, 54), (12, 60), (20, 68), (23, 71)):
            self.assertEqual(mf._om_past_hours_hist(AGORA.replace(hour=hora)), esperado)


class TestJanelaComRespostasReais(unittest.TestCase):
    def test_resposta_nova_e_a_antiga_mais_hoje(self):
        for idx in (SABAO, PINDA):
            times, precips = _hourly("novo", idx)
            times_antigo, precips_antigo = _hourly("antigo", idx)
            self.assertEqual(times_antigo[-1], "2026-12-23T23:00")
            self.assertEqual(times[-1], "2026-12-24T20:00")
            # Mesmo início (anteontem 00h): nada que o modelo já via ficou de fora.
            self.assertEqual(times[:len(times_antigo)], times_antigo)
            self.assertEqual(precips[:len(precips_antigo)], precips_antigo)

    def test_chuva_de_hoje_entra_no_historico(self):
        antigo, _ = _rodar(_hourly("antigo", SABAO))
        novo, _ = _rodar(_hourly("novo", SABAO))
        hoje = _soma(_hourly("novo", SABAO), "2026-12-24T00:00")
        self.assertEqual(hoje, 13.8)
        # Antes: "hoje+ontem" só via ontem (1.4 mm); agora vê ontem + os 13.8 mm de hoje.
        self.assertEqual(antigo["chuva_solo_48h_mm"], 1.4)
        self.assertEqual(novo["chuva_solo_48h_mm"], round(1.4 + hoje, 1))
        self.assertEqual(novo["chuva_solo_mm"], round(antigo["chuva_solo_mm"] + hoje, 1))
        self.assertGreater(novo["efetivo"], antigo["efetivo"] + 10)

    def test_ultima_chuva_e_real(self):
        antigo, _ = _rodar(_hourly("antigo", SABAO))
        novo, _ = _rodar(_hourly("novo", SABAO))
        # Última hora com chuva: entrada 19:00 (antes: 23/12 15:00, mais de um dia atrás).
        self.assertAlmostEqual(novo["ultima_chuva_h"], 1.9, delta=0.1)
        self.assertGreater(antigo["ultima_chuva_h"], 29)

    def test_nowcast_passa_a_casar_com_o_historico(self):
        nowcast = _hourly("nowcast", PINDA)
        antigo, _ = _rodar(_hourly("antigo", PINDA), nowcast)
        sem_nc, _ = _rodar(_hourly("novo", PINDA))
        novo, cache = _rodar(_hourly("novo", PINDA), nowcast)
        # Janela antiga: nenhuma hora do nowcast existia no histórico → overlay sem efeito.
        antigo_sem_nc, _ = _rodar(_hourly("antigo", PINDA))
        self.assertEqual(antigo["chuva_solo_48h_mm"], antigo_sem_nc["chuva_solo_48h_mm"])
        # Janela nova: das 14h às 17h os dois modelos veem chuva e vale o maior (+14.9 mm).
        # 18h: ICON 1.2mm e OM 0.0 discordam, a hora não conta (regra de concordância, 25/12).
        self.assertEqual(round(novo["chuva_solo_48h_mm"] - sem_nc["chuva_solo_48h_mm"], 1), 14.9)
        # Invariante 13: o array do cache não é alterado pelo overlay.
        self.assertEqual(cache, _hourly("novo", PINDA)[1])

    def test_hora_futura_nao_entra(self):
        times, precips = _hourly("novo", SABAO)
        times.append("2026-12-24T21:00")
        precips.append(50.0)
        r, _ = _rodar((times, precips))
        self.assertEqual(r["chuva_solo_48h_mm"], 15.2)


if __name__ == "__main__":
    unittest.main()
