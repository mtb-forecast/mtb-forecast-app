"""Testes de scripts/clima_sem_favorito.py — sem rede e sem banco.

Rodar:  python -m unittest discover -s tests -v
"""

import importlib.util
import io
import json
import os
import sys
import unittest
from datetime import datetime, timedelta
from unittest import mock

_RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("SUPABASE_SERVICE_KEY", "teste-sem-banco")
_spec = importlib.util.spec_from_file_location(
    "clima_sem_favorito", os.path.join(_RAIZ, "scripts", "clima_sem_favorito.py"))
cs = importlib.util.module_from_spec(_spec)
sys.modules["clima_sem_favorito"] = cs
_spec.loader.exec_module(cs)

BRT = cs.BRT
AGORA = datetime(2026, 12, 26, 16, 20, tzinfo=BRT)


def om_item(agora=AGORA, chuva=None, temp=22.0):
    """Resposta do OM como a API devolve: anteontem 00h até agora+24h, horário BRT sem offset.
    chuva: {datetime: mm}."""
    chuva = chuva or {}
    ini = (agora - timedelta(days=2)).replace(hour=0, minute=0, second=0, microsecond=0)
    fim = agora.replace(minute=0, second=0, microsecond=0) + timedelta(hours=24)
    h = {k: [] for k in ("time", "precipitation", "temperature_2m", "relative_humidity_2m",
                         "cloud_cover", "wind_speed_10m", "precipitation_probability")}
    dt = ini
    while dt <= fim:
        h["time"].append(dt.strftime("%Y-%m-%dT%H:%M"))
        h["precipitation"].append(chuva.get(dt, 0.0))
        h["temperature_2m"].append(temp + (5 if dt > agora else 0))
        h["relative_humidity_2m"].append(80)
        h["cloud_cover"].append(50)
        h["wind_speed_10m"].append(18.0)
        h["precipitation_probability"].append(40 if dt > agora else None)
        dt += timedelta(hours=1)
    return {"hourly": h}


def hora(d, h):
    return datetime(2026, 12, d, h, 0, tzinfo=BRT)


class TestResumirSerie(unittest.TestCase):
    def test_janela_ontem_e_hoje_e_ultima_chuva(self):
        serie = cs.serie_om(om_item(chuva={
            hora(24, 15): 9.0,    # anteontem: fora de "ontem e hoje", conta na última chuva
            hora(25, 10): 3.0,    # ontem
            hora(26, 14): 2.0,    # hoje, 2h20 atrás
            hora(26, 15): 0.1,    # traço de modelo: não é "última chuva"
            hora(26, 19): 7.0,    # futuro: previsão, não histórico
        }))
        r = cs.resumir_serie(serie, AGORA)
        self.assertEqual(r["chuva_ontem_hoje_mm"], 5.1)
        self.assertEqual(r["ultima_chuva_h"], 2.3)
        self.assertEqual(r["rain_mm"], 7.0)

    def test_previsao_24h_em_unidades_do_pipeline(self):
        r = cs.resumir_serie(cs.serie_om(om_item()), AGORA)
        self.assertEqual(r["temp_max"], 27)
        self.assertEqual(r["temp_min"], 27)
        self.assertEqual(r["wind_ms"], 5.0)        # 18 km/h → m/s
        self.assertEqual(r["pop_24h"], 40)
        self.assertEqual(r["temp_media_c"], 22.0)  # média só do passado
        self.assertIsNone(r["ultima_chuva_h"])

    def test_chuva_depois_do_report(self):
        serie = cs.serie_om(om_item(chuva={hora(26, 5): 4.0, hora(26, 13): 1.5}))
        r = cs.resumir_serie(serie, AGORA, desde=hora(26, 6))
        self.assertEqual(r["chuva_pos_mm"], 1.5)
        self.assertEqual(r["ultima_pos_h"], 3.3)


class TestOMBatch(unittest.TestCase):
    def test_uma_coordenada_vira_objeto_e_varias_lista(self):
        grupos = {"A": {"lat": -23.0, "lon": -46.0}}
        with mock.patch.object(cs, "_get_json", return_value=om_item()) as g:
            res = cs.buscar_om(grupos, AGORA)
        self.assertIn("past_hours=64&forecast_hours=25", g.call_args[0][0])
        self.assertIn("precipitation,", g.call_args[0][0])
        self.assertTrue(res["A"])
        grupos["B"] = {"lat": -22.0, "lon": -45.0}
        with mock.patch.object(cs, "_get_json", return_value=[om_item(), om_item(temp=10)]):
            res = cs.buscar_om(grupos, AGORA)
        self.assertEqual(res["B"][0]["t"], 10)


class TestWeatherAPI(unittest.TestCase):
    def test_horario_por_epoch_e_deslocado_para_convencao_do_om(self):
        ep = int(hora(26, 13).timestamp())
        corpo = {"forecast": {"forecastday": [{"hour": [
            {"time_epoch": ep, "time": "2026-12-26 12:00", "precip_mm": 2.0, "temp_c": 20,
             "humidity": 90, "cloud": 100, "wind_kph": 10, "chance_of_rain": 80}]}]}}
        s = cs.serie_weatherapi(corpo, corpo)       # hora repetida entra uma vez
        self.assertEqual(len(s), 1)
        self.assertEqual(s[0]["dt"], hora(26, 14))  # chuva das 13h–14h fica em 14h
        r = cs.resumir_serie(s, AGORA)
        self.assertEqual(r["ultima_chuva_h"], 2.3)


class TestReferencia(unittest.TestCase):
    def _cond(self, **k):
        base = {"aderencia_status": "GRIP PERFEITO", "historico_atualizado_em": "2026-12-26T06:10:00-03:00",
                "ultima_chuva_h": 5.0, "chuva_solo_48h": 4.0, "temp_max": 30, "temp_min": 18,
                "temp_media_c": 23.0, "humidity_pct": 70.0, "cloud_pct": 40.0, "rain_mm": 1.0,
                "pop_24h": 30, "wind_ms": 3.0,
                "dados_json": json.dumps({"chuva_penetracao": 0.5, "chuva_ceu_48h": 8.0})}
        base.update(k)
        return base

    def test_so_report_de_hoje_e_modelado(self):
        self.assertIsNotNone(cs.referencia_valida(self._cond(), AGORA))
        self.assertIsNone(cs.referencia_valida(self._cond(aderencia_status="SEM FAVORITO"), AGORA))
        self.assertIsNone(cs.referencia_valida(
            self._cond(historico_atualizado_em="2026-12-25T23:00:00-03:00"), AGORA))
        self.assertIsNone(cs.referencia_valida(None, AGORA))

    def test_chuva_do_ceu_nunca_a_da_mata(self):
        ref = cs.referencia_valida(self._cond(), AGORA)
        self.assertEqual(cs.chuva_ceu_da_referencia(ref), 8.0)
        # Report antigo, sem chuva_ceu_48h: desfaz a penetração (4.0 / 0.5)
        ref = cs.referencia_valida(self._cond(dados_json=json.dumps({"chuva_penetracao": 0.5})), AGORA)
        self.assertEqual(cs.chuva_ceu_da_referencia(ref), 8.0)

    def test_grupos_separa_regiao_e_fora(self):
        trilhas = [
            {"id": "fav", "name": "Monitorada", "lat": -23, "lon": -46, "local_key": "Atibaia"},
            {"id": "s1", "name": "Vizinha", "lat": -23.01, "lon": -46.01, "local_key": "Atibaia"},
            {"id": "s2", "name": "Longe", "lat": -20, "lon": -44, "local_key": "Ouro Preto"},
        ]
        g = cs.montar_grupos(trilhas, {"fav"}, {"fav": self._cond()}, AGORA)
        self.assertEqual(set(g), {"Atibaia", "Ouro Preto"})
        self.assertEqual(g["Atibaia"]["ids"], ["s1"])
        self.assertEqual(g["Atibaia"]["ref"]["_nome"], "Monitorada")
        self.assertIsNone(g["Ouro Preto"]["ref"])

    def test_regiao_copia_report_e_soma_chuva_depois_dele(self):
        ref = {**cs.referencia_valida(self._cond(), AGORA), "_nome": "Monitorada"}
        serie = cs.serie_om(om_item(chuva={hora(26, 5): 9.0, hora(26, 14): 2.0}))
        p = cs.clima_do_grupo({"ref": ref}, serie, "Open-Meteo", AGORA)
        clima = json.loads(p["dados_json"])["clima"]
        self.assertEqual(clima["origem"], "regiao")
        self.assertEqual(clima["chuva_ontem_hoje_mm"], 10.0)   # 8.0 do report + 2.0 depois (5h já estava)
        self.assertEqual(p["ultima_chuva_h"], 2.3)             # chuva das 14h vence a do report
        self.assertEqual(p["temp_max"], 30)                    # previsão 24h do report
        self.assertEqual(p["fonte"], "Pipeline (mesma região) + Open-Meteo")

    def test_regiao_sem_serie_so_desloca_a_ultima_chuva(self):
        ref = {**cs.referencia_valida(self._cond(), AGORA), "_nome": "Monitorada"}
        p = cs.clima_do_grupo({"ref": ref}, None, None, AGORA)
        self.assertEqual(p["ultima_chuva_h"], 15.2)            # 5h no report das 06h10 + 10h10
        self.assertEqual(p["fonte"], "Pipeline (mesma região)")

    def test_fora_sem_serie_nao_grava(self):
        self.assertIsNone(cs.clima_do_grupo({"ref": None}, None, None, AGORA))
        p = cs.clima_do_grupo({"ref": None}, cs.serie_om(om_item()), "Open-Meteo", AGORA)
        self.assertEqual(json.loads(p["dados_json"])["clima"]["origem"], "api")
        self.assertNotIn("chuva_solo_48h", p)                  # solo nunca é tocado
        self.assertNotIn("aderencia_status", p)


class TestMain(unittest.TestCase):
    def _rodar(self, om_ok=True, favoritos=None):
        trilhas = [
            {"id": "fav", "name": "M", "lat": -23, "lon": -46, "local_key": "A"},
            {"id": "s1", "name": "V", "lat": -23, "lon": -46, "local_key": "A"},
            {"id": "s2", "name": "L", "lat": -20, "lon": -44, "local_key": "B"},
            {"id": "s3", "name": "Nova", "lat": -20, "lon": -44, "local_key": "B"},
        ]
        cond = {"fav": {"trilha_id": "fav", "aderencia_status": "SECO",
                        "historico_atualizado_em": AGORA.replace(hour=6).isoformat(),
                        "ultima_chuva_h": None, "dados_json": json.dumps({"chuva_ceu_48h": 0.0})},
                "s1": {"trilha_id": "s1", "aderencia_status": "SEM FAVORITO"},
                "s2": {"trilha_id": "s2", "aderencia_status": "SEM FAVORITO"}}
        patches, inserts = [], []

        def om(grupos, agora):
            if not om_ok:
                raise OSError("429")
            return {k: cs.serie_om(om_item(agora)) for k in grupos}

        # Relógio fixo em AGORA: o report da monitorada só vale se for de hoje
        # (referencia_valida), e com a hora real o teste só passava em 26/12/2026.
        relogio = mock.patch.object(cs, "datetime", wraps=datetime)
        with relogio as dt, \
             mock.patch.object(cs.ff, "ligado", return_value=True), \
             mock.patch.object(cs, "carregar_trilhas", return_value=trilhas), \
             mock.patch.object(cs, "carregar_favoritos", return_value=favoritos or {"fav"}), \
             mock.patch.object(cs, "carregar_condicoes", return_value=cond), \
             mock.patch.object(cs, "buscar_om", side_effect=om), \
             mock.patch.object(cs, "buscar_weatherapi", return_value={}), \
             mock.patch.object(cs, "_sb_patch", side_effect=lambda path, p: patches.append((path, p))), \
             mock.patch.object(cs, "_sb_insert_ignorando", side_effect=lambda t, rows: inserts.append(rows)), \
             mock.patch("mtb_api_logger.gravar_uso_api"), \
             mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            dt.now.return_value = AGORA
            rc = cs.main([])
        return rc, patches, inserts, out.getvalue()

    def test_grava_so_linhas_sem_favorito_e_cria_as_que_faltam(self):
        rc, patches, inserts, _ = self._rodar()
        self.assertEqual(rc, 0)
        self.assertEqual(len(patches), 2)
        for path, _ in patches:
            self.assertIn("aderencia_status=eq.SEM%20FAVORITO", path)
            self.assertNotIn("fav", path.split("in.(")[1].split(")")[0].split(","))
        self.assertEqual([r["trilha_id"] for r in inserts[0]], ["s3"])
        self.assertEqual(inserts[0][0]["aderencia_status"], "SEM FAVORITO")

    def test_om_fora_regiao_continua_e_fora_sem_fonte_sai_1(self):
        rc, patches, _, out = self._rodar(om_ok=False)
        self.assertEqual(rc, 1)                       # grupo B sem OM e sem WeatherAPI
        self.assertEqual(len(patches), 1)             # A grava pelo report do pipeline
        self.assertIn("trilha_id=in.(s1)", patches[0][0])
        self.assertIn("[sem fonte] B", out)


if __name__ == "__main__":
    unittest.main()
