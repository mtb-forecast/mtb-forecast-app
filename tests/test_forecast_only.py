"""Testes do mtb-forecast-only.py — sem rede e sem gravar no banco.

Rodar:  python -m unittest discover -s tests -v
"""

import importlib.util
import io
import json
import os
import sys
import unittest
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

os.environ.setdefault("SUPABASE_SERVICE_KEY", "teste-sem-banco")
os.environ.setdefault("OPENWEATHER_KEY", "teste-sem-owm")

_spec = importlib.util.spec_from_file_location("forecast_only", RAIZ / "mtb-forecast-only.py")
fo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fo)

BRT = fo.BRT


def _sem_rede(*_a, **_k):
    raise AssertionError("teste tentou acessar a rede")


def om_fake(agora: datetime, horas: int = 96, precip=0.0, vento_kmh=18.0,
            rajada_kmh=36.0, pop=50, temp=20.0) -> dict:
    """Batch OM como fetch_om_forecast_batch devolve: horários BRT sem offset desde 00h."""
    inicio = agora.astimezone(BRT).replace(hour=0, minute=0, second=0, microsecond=0)
    times = [(inicio + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(horas)]
    return {
        "times":   times,
        "precips": [precip] * horas,
        "winds":   [vento_kmh] * horas,
        "rajadas": [rajada_kmh] * horas,
        "pops":    [pop] * horas,
        "temps":   [temp] * horas,
    }


def owm_fake(agora: datetime, horas: int = 48, chuva=0.0, vento_ms=5.0, rajada_ms=10.0,
             pop=0.5, temp=22.0) -> dict:
    base = agora.astimezone(BRT).replace(minute=0, second=0, microsecond=0)
    return {"hourly": [
        {"dt": int((base + timedelta(hours=i)).timestamp()),
         "rain": {"1h": chuva}, "wind_speed": vento_ms, "wind_gust": rajada_ms,
         "pop": pop, "temp": temp}
        for i in range(horas)
    ]}


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _http_error(code):
    return urllib.error.HTTPError("https://api.openweathermap.org/x", code, "erro", {}, None)


# ── Conversão OM → formato OWM ───────────────────────────────────────────────
class TestConversaoOM(unittest.TestCase):
    def setUp(self):
        self.agora = datetime(2026, 12, 24, 14, 37, tzinfo=BRT)

    def test_corta_a_partir_da_hora_atual(self):
        h = fo.om_para_hourly_owm(om_fake(self.agora), self.agora)
        primeira = datetime.fromtimestamp(h[0]["dt"], tz=BRT)
        self.assertEqual(primeira, datetime(2026, 12, 24, 14, 0, tzinfo=BRT))
        self.assertEqual(len(h), 96 - 14)

    def test_unidades(self):
        h = fo.om_para_hourly_owm(
            om_fake(self.agora, vento_kmh=36.0, rajada_kmh=54.0, pop=80), self.agora)
        self.assertAlmostEqual(h[0]["wind_speed"], 10.0)   # 36 km/h → 10 m/s
        self.assertAlmostEqual(h[0]["wind_gust"], 15.0)    # 54 km/h → 15 m/s
        self.assertAlmostEqual(h[0]["pop"], 0.8)           # 80 % → 0.8

        rain, wind, pop, pico48, pico12, rajada = fo.compute_12h_metrics(h)
        self.assertEqual(wind, 10.0)     # wind_12h gravado em m/s (igual ao OWM)
        self.assertEqual(rajada, 54.0)   # rajada_12h gravada em km/h
        self.assertEqual(pop, 80)        # pop_12h em %

        blocos = fo.compute_blocos_24h(h, self.agora)
        self.assertEqual(blocos[0]["wind_max"], 10.0)
        self.assertEqual(blocos[0]["rajada_max"], 54.0)
        self.assertEqual(blocos[0]["pop_max"], 80)

    def test_rajada_de_tempestade_pelo_om_aciona_veredicto(self):
        h = fo.om_para_hourly_owm(om_fake(self.agora, rajada_kmh=52.0), self.agora)
        rain, _, _, _, pico12, rajada = fo.compute_12h_metrics(h)
        self.assertEqual(fo.veredicto_12h_simples(rain, pico12, rajada), "MELHOR ESPERAR")

    def test_usa_precipitation_e_trata_none(self):
        om = om_fake(self.agora, precip=1.5)
        om["precips"][15] = None   # 15h → 0 mm
        om["winds"][16] = None
        om["pops"][16] = None
        om["temps"][17] = None
        h = fo.om_para_hourly_owm(om, self.agora)
        por_hora = {datetime.fromtimestamp(x["dt"], tz=BRT).hour: x for x in h[:6]}
        self.assertEqual(por_hora[14]["rain"]["1h"], 1.5)
        self.assertEqual(por_hora[15]["rain"]["1h"], 0.0)
        self.assertEqual(por_hora[16]["wind_speed"], 0.0)
        self.assertEqual(por_hora[16]["pop"], 0.0)
        self.assertNotIn("temp", por_hora[17])       # não vira 0 °C
        rain_12h = fo.compute_12h_metrics(h)[0]
        self.assertEqual(rain_12h, 16.5)             # 11 h × 1.5 + 1 h × 0

    def test_temperatura_ausente_nao_derruba_media(self):
        om = om_fake(self.agora, temp=20.0)
        for i in range(15, 18):
            om["temps"][i] = None
        h = fo.om_para_hourly_owm(om, self.agora)
        self.assertEqual(fo.compute_blocos_24h(h, self.agora)[0]["temp_med"], 20)

    def test_fim_do_horizonte_com_none_e_ignorado(self):
        om = om_fake(self.agora)
        for i in range(90, 96):
            om["precips"][i] = None
            om["temps"][i] = None
        self.assertEqual(len(fo.om_para_hourly_owm(om, self.agora)), 90 - 14)

    def test_sem_dados(self):
        self.assertEqual(fo.om_para_hourly_owm(None, self.agora), [])
        self.assertEqual(fo.om_para_hourly_owm({}, self.agora), [])


# ── Requisição ao OWM ────────────────────────────────────────────────────────
class TestFetchOWM(unittest.TestCase):
    def _rodar(self, efeitos):
        sleeps = []
        with mock.patch.object(fo.urllib.request, "urlopen", side_effect=efeitos) as m:
            res = fo.fetch_owm_onecall(-23.5, -46.6, _sleep=sleeps.append)
        return res, m.call_count, sleeps

    def test_ok(self):
        (data, n), calls, _ = self._rodar([_Resp(json.dumps({"hourly": [1]}).encode())])
        self.assertEqual(data, {"hourly": [1]})
        self.assertEqual((n, calls), (1, 1))

    def test_429_nao_repete(self):
        with mock.patch.object(fo.urllib.request, "urlopen",
                               side_effect=[_http_error(429)]) as m:
            with self.assertRaises(fo.OWMCotaEsgotada) as ctx:
                fo.fetch_owm_onecall(-23.5, -46.6, _sleep=lambda s: None)
        self.assertEqual(m.call_count, 1)
        self.assertEqual(ctx.exception.tentativas, 1)

    def test_401_nao_repete(self):
        (data, n), calls, _ = self._rodar([_http_error(401)])
        self.assertIsNone(data)
        self.assertEqual(calls, 1)

    def test_5xx_nao_repete(self):
        # 26/12/2026: no primeiro erro o grupo usa o Open-Meteo / WeatherAPI
        (data, n), calls, sleeps = self._rodar([_http_error(502), _Resp(b'{"hourly": []}')])
        self.assertIsNone(data)
        self.assertEqual((n, calls), (1, 1))
        self.assertEqual(sleeps, [])

    def test_timeout_nao_repete(self):
        (data, n), calls, _ = self._rodar([TimeoutError("timed out"), _Resp(b'{"hourly": []}')])
        self.assertIsNone(data)
        self.assertEqual((n, calls), (1, 1))


# ── WeatherAPI, reserva do Open-Meteo ────────────────────────────────────────
class TestWeatherAPIReserva(unittest.TestCase):
    def setUp(self):
        self.agora = datetime(2026, 12, 24, 16, 2, tzinfo=BRT)

    def _corpo(self, dias=3):
        inicio = self.agora.replace(hour=0, minute=0)
        horas = []
        for i in range(24 * dias):
            dt = inicio + timedelta(hours=i)
            horas.append({"time_epoch": int(dt.timestamp()), "time": "ignorado", "precip_mm": 1.0 if dt.hour == 18 else 0.0,
                          "wind_kph": 18.0, "gust_kph": 36.0, "chance_of_rain": 70, "temp_c": 27.0})
        return {"forecast": {"forecastday": [{"hour": horas}]}}

    def test_formato_do_batch_do_om(self):
        om = fo.weatherapi_para_om(self._corpo())
        self.assertEqual(om["times"][16], "2026-12-24T16:00")
        h = fo.om_para_hourly_owm(om, self.agora)
        self.assertAlmostEqual(h[0]["wind_speed"], 5.0)      # 18 km/h → m/s
        self.assertAlmostEqual(h[0]["pop"], 0.7)
        fds = fo.compute_fds_om(om, self.agora)
        self.assertEqual(fds["d1"]["rajada"], 36.0)            # km/h, igual ao OM
        self.assertEqual(fds["d1"]["rain"], 1.0)
        self.assertNotIn("d3", fds)                            # plano gratuito: 3 dias

    def test_grupo_sem_om_usa_weatherapi(self):
        grupos = {"g0": {"lat": -23.0, "lon": -46.0}, "g1": {"lat": -24.0, "lon": -46.0}}
        om = {"g0": om_fake(self.agora)}
        wa = {"g1": fo.weatherapi_para_om(self._corpo())}
        _, fontes, _ = fo.escolher_fontes(grupos, {**om, **wa}, self.agora, False,
                                          pausa=0, grupos_weatherapi=frozenset(wa))
        self.assertEqual(fontes, {"g0": "om", "g1": "weatherapi"})

    def test_fetch_so_pede_os_que_faltam_e_tolera_falha(self):
        grupos = {"g0": {"lat": 1, "lon": 2}, "g1": {"lat": 3, "lon": 4}}
        corpo = json.dumps(self._corpo()).encode()
        with mock.patch.object(fo, "WEATHERAPI_KEY", "k"), \
             mock.patch.object(fo.urllib.request, "urlopen",
                               side_effect=[_Resp(corpo), TimeoutError("x")]) as u, \
             mock.patch("sys.stdout", new_callable=io.StringIO):
            res = fo.fetch_weatherapi_grupos(grupos, ["g0", "g1"])
        self.assertEqual(list(res), ["g0"])
        self.assertEqual(u.call_count, 2)

    def test_sem_chave_nao_chama(self):
        with mock.patch.object(fo, "WEATHERAPI_KEY", ""), \
             mock.patch.object(fo.urllib.request, "urlopen") as u, \
             mock.patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(fo.fetch_weatherapi_grupos({"g0": {"lat": 1, "lon": 2}}, ["g0"]), {})
        u.assert_not_called()


# ── Escolha de fonte por grupo ───────────────────────────────────────────────
class TestEscolherFontes(unittest.TestCase):
    def setUp(self):
        self.agora = datetime(2026, 12, 24, 16, 2, tzinfo=BRT)
        self.grupos = {f"g{i}": {"lat": -23.0 - i, "lon": -46.0} for i in range(4)}
        self.om = {lk: om_fake(self.agora) for lk in self.grupos}
        self.logs = []

    def _log(self, api, endpoint, **k):
        self.logs.append((api, endpoint, k))

    def test_owm_ok(self):
        fetch = mock.Mock(return_value=(owm_fake(self.agora), 1))
        hourly, fontes, cota = fo.escolher_fontes(
            self.grupos, self.om, self.agora, True, fetch_owm=fetch, log_api=self._log, pausa=0)
        self.assertEqual(set(fontes.values()), {"owm"})
        self.assertFalse(cota)
        self.assertEqual(fetch.call_count, 4)
        self.assertEqual(len(self.logs), 4)

    def test_owm_429_para_de_consultar_e_cai_no_om(self):
        fetch = mock.Mock(side_effect=[(owm_fake(self.agora), 1), fo.OWMCotaEsgotada(1)])
        hourly, fontes, cota = fo.escolher_fontes(
            self.grupos, self.om, self.agora, True, fetch_owm=fetch, log_api=self._log, pausa=0)
        self.assertTrue(cota)
        self.assertEqual(fetch.call_count, 2)          # g2 e g3 não chamam o OWM
        self.assertEqual(fontes, {"g0": "owm", "g1": "om", "g2": "om", "g3": "om"})
        self.assertEqual(self.logs[1][2]["falhas"], 1)
        self.assertEqual(self.logs[1][2]["chamadas"], 1)
        self.assertEqual(len(self.logs), 2)

    def test_owm_falha_em_um_grupo(self):
        fetch = mock.Mock(side_effect=[(owm_fake(self.agora), 1), (None, 3),
                                       (owm_fake(self.agora), 1), (owm_fake(self.agora), 1)])
        _, fontes, cota = fo.escolher_fontes(
            self.grupos, self.om, self.agora, True, fetch_owm=fetch, log_api=self._log, pausa=0)
        self.assertFalse(cota)
        self.assertEqual(fontes["g1"], "om")
        self.assertEqual(self.logs[1][2]["chamadas"], 3)

    def test_fora_do_horario_nao_chama_owm(self):
        fetch = mock.Mock()
        _, fontes, _ = fo.escolher_fontes(
            self.grupos, self.om, self.agora, False, fetch_owm=fetch, log_api=self._log, pausa=0)
        fetch.assert_not_called()
        self.assertEqual(set(fontes.values()), {"om"})
        self.assertEqual(self.logs, [])

    def test_ambos_falham(self):
        fetch = mock.Mock(return_value=(None, 3))
        om = {"g0": om_fake(self.agora)}   # só g0 tem OM
        _, fontes, _ = fo.escolher_fontes(
            self.grupos, om, self.agora, True, fetch_owm=fetch, log_api=self._log, pausa=0)
        self.assertEqual(fontes, {"g0": "om", "g1": None, "g2": None, "g3": None})

    def test_owm_so_nos_grupos_com_favorita(self):
        fetch = mock.Mock(return_value=(owm_fake(self.agora), 1))
        _, fontes, _ = fo.escolher_fontes(
            self.grupos, self.om, self.agora, True, fetch_owm=fetch, log_api=self._log, pausa=0,
            grupos_owm=frozenset({"g0", "g2"}))
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(fontes, {"g0": "owm", "g1": "om", "g2": "owm", "g3": "om"})

    def test_grupos_com_favorito(self):
        trails = [{"supabase_id": "a", "local_key": "L1"}, {"supabase_id": "b", "local_key": "L1"},
                  {"supabase_id": "c", "local_key": "L2"}, {"supabase_id": "d", "local_key": None}]
        self.assertEqual(fo.grupos_com_favorito(trails, {"b", "d"}), frozenset({"L1"}))
        self.assertIsNone(fo.grupos_com_favorito(trails, None))   # leitura falhou = todos

    def test_om_curto_demais_nao_serve(self):
        om = {lk: om_fake(self.agora, horas=24) for lk in self.grupos}   # 00h–23h, sobra 8h
        _, fontes, _ = fo.escolher_fontes(
            self.grupos, om, self.agora, False, log_api=self._log, pausa=0)
        self.assertEqual(set(fontes.values()), {None})


class TestHorario(unittest.TestCase):
    def test_horas_do_agendamento(self):
        permitidas = [h for h in range(24)
                      if fo.owm_hora_permitida(datetime(2026, 12, 24, h, 5, tzinfo=BRT))]
        self.assertEqual(permitidas, [2, 6, 10, 14, 18, 22])

    def test_usa_hora_brt_mesmo_com_relogio_utc(self):
        from datetime import timezone
        # 13h UTC = 10h BRT
        self.assertTrue(fo.owm_hora_permitida(datetime(2026, 12, 24, 13, 0, tzinfo=timezone.utc)))
        self.assertFalse(fo.owm_hora_permitida(datetime(2026, 12, 24, 15, 0, tzinfo=timezone.utc)))

    def test_parse_horas(self):
        self.assertEqual(fo._parse_horas("0, 6,12,x,25"), frozenset({0, 6, 12}))


# ── Regra de veredicto_12h ───────────────────────────────────────────────────
class TestVeredicto12h(unittest.TestCase):
    def test_upgrade(self):
        atual = {"status": "GRIP", "v12h": "DROP LIBERADO"}
        self.assertTrue(fo.deve_gravar_veredicto_12h("DROP LIBERADO - Veja os alertas", atual))
        self.assertTrue(fo.deve_gravar_veredicto_12h("MELHOR ESPERAR", atual))

    def test_nunca_rebaixa(self):
        atual = {"status": "LAMA", "v12h": "MELHOR ESPERAR"}
        self.assertFalse(fo.deve_gravar_veredicto_12h("DROP LIBERADO - Veja os alertas", atual))
        self.assertFalse(fo.deve_gravar_veredicto_12h("MELHOR ESPERAR", atual))

    def test_sem_favorito_e_sem_linha(self):
        self.assertFalse(fo.deve_gravar_veredicto_12h(
            "MELHOR ESPERAR", {"status": "SEM FAVORITO", "v12h": "Aguardando"}))
        self.assertFalse(fo.deve_gravar_veredicto_12h("MELHOR ESPERAR", None))
        self.assertFalse(fo.deve_gravar_veredicto_12h(None, {"status": "GRIP", "v12h": ""}))


# ── main() de ponta a ponta, sem rede e sem banco ────────────────────────────
class TestMain(unittest.TestCase):
    def _trilhas(self):
        return [
            {"supabase_id": "t-a", "name": "A", "lat": -23.1, "lon": -46.1, "local_key": "LA"},
            {"supabase_id": "t-b", "name": "B", "lat": -23.2, "lon": -46.2, "local_key": "LB"},
            {"supabase_id": "t-c", "name": "C", "lat": -23.3, "lon": -46.3, "local_key": "LC"},
        ]

    def _rodar(self, owm_permitido, fetch_owm, om_cache, status, reserva=None):
        patches, inserts = [], []
        agora = datetime.now(BRT)
        metno_mock = mock.Mock(return_value=reserva or ({}, 0, 0))
        with mock.patch.object(fo.urllib.request, "urlopen", side_effect=_sem_rede), \
             mock.patch.object(fo, "fetch_metno_dias", metno_mock), \
             mock.patch.object(fo, "load_trails", return_value=self._trilhas()), \
             mock.patch.object(fo, "load_status_atual", return_value=status), \
             mock.patch.object(fo, "fetch_om_forecast_batch", return_value=om_cache), \
             mock.patch.object(fo, "fetch_owm_onecall", side_effect=fetch_owm), \
             mock.patch.object(fo, "owm_hora_permitida", return_value=owm_permitido), \
             mock.patch.object(fo, "_sb_patch", side_effect=lambda t, f, p: patches.append((f, p))), \
             mock.patch.object(fo, "_sb_delete"), \
             mock.patch.object(fo, "_sb_insert", side_effect=lambda t, rows: inserts.append(rows)), \
             mock.patch.object(fo.time, "sleep"), \
             mock.patch("mtb_api_logger.gravar_uso_api"), \
             mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            rc = fo.main()
        self.metno_mock = metno_mock
        return rc, dict(patches), inserts, out.getvalue(), agora

    def test_owm_429_grava_om_e_termina_ok(self):
        agora = datetime.now(BRT)
        om = {lk: om_fake(agora, rajada_kmh=45.0) for lk in ("LA", "LB", "LC")}
        status = {"t-a": {"status": "GRIP", "v12h": "DROP LIBERADO"},
                  "t-b": {"status": "LAMA", "v12h": "MELHOR ESPERAR"},
                  "t-c": {"status": "SEM FAVORITO", "v12h": "Aguardando"}}
        chamadas = []

        def fetch(lat, lon):
            chamadas.append(lat)
            if len(chamadas) == 1:
                return owm_fake(agora, rajada_ms=8.0), 1
            raise fo.OWMCotaEsgotada(1)

        rc, patches, inserts, out, _ = self._rodar(True, fetch, om, status)
        self.assertEqual(rc, 0)
        self.assertEqual(len(chamadas), 2)                       # parou no 429
        self.assertIn("cota esgotada", out)
        self.assertIn("[fonte] LA: owm", out)
        self.assertIn("[fonte] LB: om", out)
        self.assertEqual(patches["trilha_id=eq.t-a"]["rajada_12h"], 28.8)   # OWM 8 m/s
        self.assertEqual(patches["trilha_id=eq.t-b"]["rajada_12h"], 45.0)   # OM km/h
        self.assertEqual(patches["trilha_id=eq.t-b"]["wind_12h"], 5.0)      # 18 km/h → m/s
        # B: rajada 45 → "Veja os alertas", mas atual é MELHOR ESPERAR → não rebaixa
        self.assertNotIn("veredicto_12h", patches["trilha_id=eq.t-b"])
        # C: SEM FAVORITO nunca recebe veredicto
        self.assertNotIn("veredicto_12h", patches["trilha_id=eq.t-c"])
        self.assertEqual(len(inserts), 3)                       # blocos nas 3 trilhas

    def test_fora_do_horario_upgrade_pelo_om(self):
        agora = datetime.now(BRT)
        om = {lk: om_fake(agora, rajada_kmh=45.0) for lk in ("LA", "LB", "LC")}
        status = {"t-a": {"status": "GRIP", "v12h": "DROP LIBERADO"}}
        rc, patches, _, out, _ = self._rodar(
            False, lambda *a: self.fail("não devia chamar o OWM"), om, status)
        self.assertEqual(rc, 0)
        self.assertIn("OWM nesta execução: não", out)
        self.assertEqual(patches["trilha_id=eq.t-a"]["veredicto_12h"],
                         "DROP LIBERADO - Veja os alertas")

    def test_ambos_falham_grava_o_resto_e_sai_1(self):
        agora = datetime.now(BRT)
        om = {"LA": om_fake(agora)}
        rc, patches, inserts, out, _ = self._rodar(
            True, lambda lat, lon: (None, 3), om, {})
        self.assertEqual(rc, 1)
        self.assertIn("trilha_id=eq.t-a", patches)              # gravou o que deu certo
        self.assertNotIn("trilha_id=eq.t-b", patches)
        self.assertEqual(len(inserts), 1)
        self.assertIn("ERRO: 2 grupo(s) sem previsão horária", out)


    def test_weatherapi_sem_d3_busca_no_met_norway(self):
        agora = datetime.now(BRT)
        om = {lk: om_fake(agora) for lk in ("LA", "LB", "LC")}
        om["LA"] = om_fake(agora, horas=72)                    # como a WeatherAPI: hoje, D+1, D+2
        d3 = {"rain": 12.0, "wind": 5.0, "rajada": None, "pop": 30, "temp_max": 27, "temp_min": 18}
        rc, patches, _, _, _ = self._rodar(False, lambda *a: self.fail("sem OWM"), om, {},
                                           reserva=({"LA": {"d3": d3}}, 1, 0))
        self.assertEqual(rc, 0)
        self.assertEqual(self.metno_mock.call_args[0][1], ["LA"])   # só o grupo sem D+3
        pa = patches["trilha_id=eq.t-a"]
        self.assertEqual(pa["fds_d3_rain"], 12.0)
        self.assertIsNone(pa["fds_d3_rajada"])                # MET Norway sem rajada: nunca a de outro dia
        self.assertEqual(pa["fds_d3_temp"], 27)
        self.assertNotIn("fds_d3_veredicto", pa)               # a cor é do pipeline
        self.assertNotEqual(patches["trilha_id=eq.t-b"]["fds_d3_rain"], None)

    def test_d3_sem_fonte_nenhuma_vira_nulo(self):
        agora = datetime.now(BRT)
        om = {lk: om_fake(agora, horas=72) for lk in ("LA", "LB", "LC")}
        rc, patches, _, _, _ = self._rodar(False, lambda *a: self.fail("sem OWM"), om, {},
                                           reserva=({}, 1, 1))
        self.assertEqual(rc, 0)
        pa = patches["trilha_id=eq.t-a"]
        for col in ("rain", "wind", "rajada", "pop", "temp", "temp_min"):
            self.assertIsNone(pa[f"fds_d3_{col}"])             # nunca fica o número de outro dia
        self.assertIsNotNone(pa["fds_d1_rain"])
        self.assertIsNotNone(pa["fds_d2_rain"])


# ── MET Norway: reserva dos cards D+1..D+3 ───────────────────────────────────
FIXTURE_METNO = RAIZ / "tests" / "fixtures" / "metno_compact_sjc_27dez2026.json"


def metno_fake(agora: datetime, horas_1h: int = 60, dias: int = 9, chuva_1h=0.5, chuva_6h=3.0,
               vento=4.0, temp=25.0) -> dict:
    """compact do MET Norway: passos de 1h desde a hora atual (UTC), depois de 6h."""
    t0 = agora.astimezone(fo.timezone.utc).replace(minute=0, second=0, microsecond=0)
    ts, t = [], t0
    fim = t0 + timedelta(days=dias)
    while t < fim:
        horario = t < t0 + timedelta(hours=horas_1h)
        if not horario and t.hour % 6:
            t += timedelta(hours=1)
            continue
        # coerente como a API real: no passo de 1h, o bloco de 6h é a soma das horas
        dados = {"instant": {"details": {"air_temperature": temp, "wind_speed": vento}},
                 "next_6_hours": {"details": {"precipitation_amount": chuva_1h * 6 if horario else chuva_6h}}}
        if horario:
            dados["next_1_hours"] = {"details": {"precipitation_amount": chuva_1h}}
        ts.append({"time": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "data": dados})
        t += timedelta(hours=1 if horario else 6)
    return {"properties": {"timeseries": ts}}


class TestMetNorwayDias(unittest.TestCase):
    def setUp(self):
        self.agora = datetime(2026, 12, 27, 16, 5, tzinfo=BRT)

    def test_resposta_real(self):
        data = json.loads(FIXTURE_METNO.read_text(encoding="utf-8"))
        d = fo.metno_para_dias(data, self.agora)
        self.assertEqual(set(d), {"d1", "d2", "d3"})
        # D+3 (30/12 BRT) = 03Z de 30/12 a 03Z de 31/12: horas de 03Z a 11Z no passo de 1h,
        # blocos de 12Z e 18Z inteiros e metade do bloco das 00Z de 31/12 (00Z–06Z)
        ts = {t["time"]: t["data"] for t in data["properties"]["timeseries"]}
        n1 = sum(ts[f"2026-12-30T{h:02d}:00:00Z"]["next_1_hours"]["details"]["precipitation_amount"]
                 for h in range(3, 12))
        n6 = lambda k: ts[k]["next_6_hours"]["details"]["precipitation_amount"]
        esperado = n1 + n6("2026-12-30T12:00:00Z") + n6("2026-12-30T18:00:00Z") + n6("2026-12-31T00:00:00Z") / 2
        self.assertAlmostEqual(d["d3"]["rain"], round(esperado, 1), places=1)
        self.assertIsNone(d["d3"]["rajada"])
        self.assertGreater(d["d3"]["wind"], 0)
        self.assertLess(d["d3"]["wind"], 30)                   # m/s, não km/h
        self.assertGreaterEqual(d["d3"]["temp_max"], d["d3"]["temp_min"])

    def test_bloco_de_6h_dividido_e_unidades(self):
        d = fo.metno_para_dias(metno_fake(self.agora, horas_1h=0, chuva_6h=6.0), self.agora)
        d3 = d["d3"]                                           # só blocos de 6h: 1 mm/h
        self.assertAlmostEqual(d3["rain"], 24.0)
        self.assertEqual(d3["pop"], 45)                        # pico de 3h = 3 mm × 15
        self.assertEqual((d3["wind"], d3["temp_max"], d3["temp_min"]), (4.0, 25, 25))
        self.assertIsNone(d3["rajada"])

    def test_dia_incompleto_fica_de_fora(self):
        d = fo.metno_para_dias(metno_fake(self.agora, dias=3), self.agora)
        self.assertIn("d1", d)
        self.assertNotIn("d3", d)

    def test_sem_chuva_pop_zero(self):
        d = fo.metno_para_dias(metno_fake(self.agora, chuva_1h=0.0, chuva_6h=0.0), self.agora)
        self.assertEqual((d["d3"]["rain"], d["d3"]["pop"]), (0.0, 0))

    def test_primeiro_erro_desliga(self):
        grupos = {"g0": {"lat": 1, "lon": 2}, "g1": {"lat": 3, "lon": 4}}
        with mock.patch.object(fo.urllib.request, "urlopen", side_effect=_http_error(429)) as u, \
             mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            res, chamadas, falhas = fo.fetch_metno_dias(grupos, ["g0", "g1"], self.agora)
        self.assertEqual((res, chamadas, falhas), ({}, 1, 1))
        self.assertEqual(u.call_count, 1)
        self.assertIn("MET Norway desligado", out.getvalue())

    def test_ok_user_agent_e_coordenada_com_4_casas(self):
        corpo = json.dumps(metno_fake(self.agora)).encode()
        with mock.patch.object(fo.urllib.request, "urlopen", return_value=_Resp(corpo)) as u, \
             mock.patch("sys.stdout", new_callable=io.StringIO):
            res, chamadas, falhas = fo.fetch_metno_dias(
                {"g0": {"lat": -23.123456, "lon": -45.987654}}, ["g0"], self.agora)
        self.assertEqual((chamadas, falhas), (1, 0))
        self.assertIn("d3", res["g0"])
        req = u.call_args[0][0]
        self.assertIn("lat=-23.1235&lon=-45.9877", req.full_url)
        self.assertIn("mtbforecaster.com.br", req.get_header("User-agent"))

    def test_sem_grupos_nao_chama(self):
        with mock.patch.object(fo.urllib.request, "urlopen") as u:
            self.assertEqual(fo.fetch_metno_dias({}, [], self.agora), ({}, 0, 0))
        u.assert_not_called()

    def test_dias_faltando(self):
        om_wa = om_fake(self.agora, horas=72)                  # WeatherAPI: sem D+3
        self.assertEqual(fo.dias_faltando([], om_wa, "weatherapi", self.agora), ["d3"])
        owm = owm_fake(self.agora)["hourly"]                   # só OWM (48h): D+1 inteiro só
        self.assertEqual(fo.dias_faltando(owm, None, "owm", self.agora), ["d2", "d3"])
        self.assertEqual(fo.dias_faltando([], om_fake(self.agora), "om", self.agora), [])

    def test_patch_fds(self):
        p = fo.patch_fds({"d1": {"rain": 1.0, "wind": 2.0, "rajada": None, "pop": 4,
                                 "temp_max": 30, "temp_min": 15}, "d2": None, "d3": None})
        self.assertEqual(p["fds_d1_rain"], 1.0)
        self.assertIsNone(p["fds_d1_rajada"])                  # campo que a fonte não tem: nulo
        self.assertIsNone(p["fds_d2_rain"])                    # dia sem fonte: nulo
        self.assertIsNone(p["fds_d3_temp_min"])
        self.assertEqual(len(p), 18)                           # 6 colunas × 3 dias, sempre
        self.assertFalse(any(k.endswith("_veredicto") for k in p))


class TestFdsDiaInteiro(unittest.TestCase):
    """D+2 pelo OWM só com o dia inteiro: com 48h o One Call corta D+2 na hora corrente
    e a chuva da tarde sumia (25/12/2026). Dia incompleto → OM (compute_fds_om)."""

    def _hourly(self, agora, chuva_em=None):
        h0 = agora.replace(minute=0, second=0, microsecond=0)
        saida = []
        for k in range(48):
            dt = h0 + timedelta(hours=k)
            h = {"dt": int(dt.timestamp()), "wind_speed": 2.0, "wind_gust": 4.0, "pop": 0.1, "temp": 20}
            if chuva_em is not None and dt == chuva_em:
                h["rain"] = {"1h": 15.0}
            saida.append(h)
        return saida

    def test_d2_incompleto_fica_de_fora_e_d1_completo_entra(self):
        agora = datetime(2026, 12, 25, 13, 30, tzinfo=BRT)
        fds = fo.compute_fds_owm(self._hourly(agora), agora)
        self.assertIn("d1", fds)
        self.assertNotIn("d2", fds)

    def test_owm_de_48h_nunca_cobre_d2_inteiro(self):
        """agora → agora+47h termina antes de D+2 23h em qualquer hora: D+2 sempre vem do OM."""
        for hora in (0, 6, 13, 23):
            agora = datetime(2026, 12, 25, hora, 5, tzinfo=BRT)
            fds = fo.compute_fds_owm(self._hourly(agora), agora)
            self.assertIn("d1", fds, hora)
            self.assertNotIn("d2", fds, hora)

    def test_chuva_da_tarde_de_d2_vem_do_om(self):
        agora = datetime(2026, 12, 25, 13, 30, tzinfo=BRT)
        om = om_fake(agora)
        i = om["times"].index("2026-12-27T18:00")
        om["precips"][i] = 15.0
        fds_owm = fo.compute_fds_owm(self._hourly(agora), agora)
        fds_om = fo.compute_fds_om(om, agora)
        d2 = fds_owm.get("d2") or fds_om.get("d2")
        self.assertEqual(d2["rain"], 15.0)


if __name__ == "__main__":
    unittest.main()
