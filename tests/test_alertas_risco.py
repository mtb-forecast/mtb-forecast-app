"""Testes de scripts/alertas_risco.py — sem rede e sem banco."""

import importlib.util
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

_RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("alertas_risco", os.path.join(_RAIZ, "scripts", "alertas_risco.py"))
ar = importlib.util.module_from_spec(_spec)
sys.modules["alertas_risco"] = ar
_spec.loader.exec_module(ar)

BRT = ar.BRT
TRILHA = (-23.10, -46.55)   # ponto de referência (Atibaia)


def _foco(dlat_km=0.0, dlon_km=0.0, horas=2.0, risco=None, dias=None, agora=None):
    agora = agora or datetime(2026, 12, 26, 15, 0, tzinfo=timezone.utc)
    return {
        "lat": TRILHA[0] + dlat_km / 111.0,
        "lon": TRILHA[1] + dlon_km / (111.0 * 0.92),
        "hora": agora - timedelta(hours=horas),
        "risco": risco, "dias_sem_chuva": dias,
    }


class TestGeografia(unittest.TestCase):
    def test_distancia_conhecida(self):
        # 1 grau de latitude ~ 111 km
        self.assertAlmostEqual(ar.distancia_km(-23, -46, -22, -46), 111.2, delta=0.5)

    def test_direcao(self):
        lat, lon = TRILHA
        self.assertEqual(ar.direcao_texto(ar.rumo_graus(lat, lon, lat + 0.05, lon)), "ao norte")
        self.assertEqual(ar.direcao_texto(ar.rumo_graus(lat, lon, lat, lon + 0.05)), "a leste")
        self.assertEqual(ar.direcao_texto(ar.rumo_graus(lat, lon, lat - 0.05, lon)), "ao sul")
        self.assertEqual(ar.direcao_texto(ar.rumo_graus(lat, lon, lat - 0.05, lon - 0.05)), "a sudoeste")


class TestFocos(unittest.TestCase):
    CSV = (
        "id,lat,lon,data_hora_gmt,satelite,municipio,estado,pais,municipio_id,estado_id,pais_id,"
        "numero_dias_sem_chuva,precipitacao,risco_fogo,bioma,frp\n"
        "a,  -1.699700, -52.433000,2026-12-25 00:00:00,GOES-19,PORTO DE MOZ,PARÁ,Brasil,1,15,33,6,0.0,1.0,Amazônia,68.1\n"
        "b,  -1.699700, -52.412600,2026-12-26 11:40:00,GOES-19,PORTO DE MOZ,PARÁ,Brasil,1,15,33,,,,Amazônia,82.3\n"
        "c,  -999, -52.4,2026-12-26 11:40:00,GOES-19,X,Y,Brasil,1,15,33,,,,Amazônia,1\n"
    )

    def test_le_csv_e_campos_vazios(self):
        focos = ar.ler_focos_csv(self.CSV)
        self.assertEqual(len(focos), 2)
        self.assertEqual(focos[0]["risco"], 1.0)
        self.assertEqual(focos[0]["dias_sem_chuva"], 6.0)
        self.assertIsNone(focos[1]["risco"])  # focos recentes chegam sem risco
        self.assertEqual(focos[1]["hora"].tzinfo, timezone.utc)

    def test_agrupa_repeticoes_do_satelite(self):
        focos = [_foco(3, 0, horas=1), _foco(3.3, 0, horas=3, risco=0.97), _foco(10, 0)]
        grupos = ar.agrupar_focos(focos)
        self.assertEqual(len(grupos), 2)
        g = min(grupos, key=lambda x: x["lat"])
        self.assertEqual(g["deteccoes"], 2)
        self.assertEqual(g["risco"], 0.97)
        # fica a detecção mais recente
        self.assertEqual(g["hora"], focos[0]["hora"])


class TestIncendio(unittest.TestCase):
    agora = datetime(2026, 12, 26, 15, 0, tzinfo=timezone.utc)

    def _avaliar(self, focos):
        return ar.avaliar_incendio(TRILHA[0], TRILHA[1], ar.agrupar_focos(focos), self.agora)

    def test_sem_foco_ate_15km(self):
        self.assertIsNone(self._avaliar([_foco(20, 0)]))

    def test_regiao(self):
        a = self._avaliar([_foco(0, 12)])
        self.assertEqual(a["nivel"], "regiao")
        self.assertEqual(a["chip"], "Focos a 12 km")
        self.assertIn("a leste", a["texto"])

    def test_perto_vence_regiao(self):
        a = self._avaliar([_foco(3, 0, horas=2.2), _foco(4.2, 0, horas=5), _foco(0, 11)])
        self.assertEqual(a["nivel"], "perto")
        self.assertEqual(a["titulo"], "Fogo perto da trilha")
        self.assertEqual(a["chip"], "Fogo a 3 km · há 2h")
        self.assertIn("2 focos de fogo a 3–4 km ao norte", a["texto"])
        self.assertIn("Mais 1 foco a até 15 km", a["texto"])
        self.assertEqual(a["dados"]["km_mais_perto"], 3.0)

    def test_limite_5km_e_menos_de_1km(self):
        self.assertEqual(self._avaliar([_foco(4.9, 0)])["nivel"], "perto")
        self.assertEqual(self._avaliar([_foco(5.3, 0)])["nivel"], "regiao")
        a = self._avaliar([_foco(0.4, 0, horas=0.5)])
        self.assertEqual(a["chip"], "Fogo a menos de 1 km · há menos de 1h")

    def test_risco_e_dias_sem_chuva(self):
        a = self._avaliar([_foco(2, 0, risco=0.98, dias=21)])
        self.assertEqual(a["dados"]["risco"], "crítico")
        self.assertEqual(a["dados"]["dias_sem_chuva"], 21)


def _hourly(dias_valores, inicio="2026-12-26"):
    """dias_valores: lista (1 por dia) de dict hora -> (sens, temp)."""
    base = datetime.strptime(inicio, "%Y-%m-%d")
    times, sens, temp, uv = [], [], [], []
    for d, valores in enumerate(dias_valores):
        for h in range(24):
            dt = base + timedelta(days=d, hours=h)
            s, t = valores.get(h, (24.0, 22.0))
            times.append(dt.strftime("%Y-%m-%dT%H:%M"))
            sens.append(s)
            temp.append(t)
            uv.append(12.0 if h == 13 else 3.0)
    return {"time": times, "apparent_temperature": sens, "temperature_2m": temp, "uv_index": uv}


def _agora_brt(dia, hora):
    return datetime(2026, 12, dia, hora, 0, tzinfo=BRT)


class TestCalor(unittest.TestCase):
    def test_sem_calor(self):
        self.assertIsNone(ar.avaliar_calor(_hourly([{}, {}, {}]), _agora_brt(26, 7)))

    def test_forte_e_extremo(self):
        self.assertIsNone(ar.avaliar_calor(_hourly([{13: (36.0, 31.0)}, {}, {}]), _agora_brt(26, 7)))  # abaixo de 37
        forte = {13: (37.0, 31.0)}
        a = ar.avaliar_calor(_hourly([forte, {}, {}]), _agora_brt(26, 7))
        self.assertEqual(a["nivel"], "forte")
        self.assertEqual(a["chip"], "Calor forte · sensação 37°C")
        extremo = {h: (41.0 if h == 14 else 37.0, 35.0) for h in range(12, 17)}
        a = ar.avaliar_calor(_hourly([{}, extremo, {}]), _agora_brt(26, 7))
        self.assertEqual(a["nivel"], "extremo")
        self.assertEqual(a["chip"], "Calor extremo · sensação 41°C amanhã")
        self.assertTrue(a["texto"].startswith("Amanhã a sensação térmica chega a 41°C entre 12h e 16h"))

    def test_maxima_do_ar_sozinha_dispara(self):
        a = ar.avaliar_calor(_hourly([{15: (33.0, 37.5)}, {}, {}]), _agora_brt(26, 7))
        self.assertEqual(a["nivel"], "extremo")
        self.assertEqual(a["chip"], "Calor extremo · máxima 38°C")

    def test_nivel_segue_o_numero_mostrado(self):
        # 36.6°C aparece como "máxima de 37°C", e máxima de 37°C é extremo, não forte
        a = ar.avaliar_calor(_hourly([{15: (36.0, 36.6)}, {}, {}]), _agora_brt(26, 7))
        self.assertEqual(a["nivel"], "extremo")
        self.assertEqual(a["chip"], "Calor extremo · máxima 37°C")
        # 36.5 de sensação aparece como 37 e já é forte
        a = ar.avaliar_calor(_hourly([{13: (36.5, 31.0)}, {}, {}]), _agora_brt(26, 7))
        self.assertEqual(a["nivel"], "forte")
        self.assertEqual(a["chip"], "Calor forte · sensação 37°C")

    def test_pior_dia_vence_e_empate_fica_com_o_primeiro(self):
        a = ar.avaliar_calor(_hourly([{13: (38.0, 30.0)}, {}, {13: (42.0, 30.0)}]), _agora_brt(26, 7))
        self.assertEqual(a["nivel"], "extremo")
        self.assertEqual(a["dados"]["data"], "2026-12-28")
        self.assertTrue(a["texto"].startswith("Na segunda (28/12)"))
        a = ar.avaliar_calor(_hourly([{13: (38.0, 30.0)}, {13: (39.0, 30.0)}, {}]), _agora_brt(26, 7))
        self.assertEqual(a["dados"]["dia"], "hoje")

    def test_horas_que_ja_passaram_e_madrugada_nao_contam(self):
        # pico às 13h, mas já são 15h; e 42°C às 2h da manhã está fora da janela de pedal
        a = ar.avaliar_calor(_hourly([{13: (41.0, 30.0)}, {2: (42.0, 30.0)}, {}]), _agora_brt(26, 15))
        self.assertIsNone(a)

    def test_janela_fresca(self):
        dia = {h: (27.0, 25.0) for h in range(6, 9)}
        dia.update({h: (38.0, 33.0) for h in range(9, 19)})  # sensação 38 ≥ 37
        dia.update({19: (29.0, 27.0), 20: (28.0, 26.0)})
        a = ar.avaliar_calor(_hourly([dia, {}, {}]), _agora_brt(26, 5))
        self.assertIn("Melhor pedalar até as 9h ou a partir das 19h.", a["texto"])
        self.assertIn("Índice UV extremo", a["texto"])
        self.assertEqual(a["dados"]["horas"][0], {"h": 6, "sens": 27})

    def test_sem_horario_fresco(self):
        dia = {h: (38.0, 33.0) for h in range(6, 21)}
        a = ar.avaliar_calor(_hourly([dia, {}, {}]), _agora_brt(26, 5))
        self.assertIn("Não tem horário fresco", a["texto"])


class TestFeed(unittest.TestCase):
    def test_evento_so_quando_novo_ou_piora(self):
        novo = {"nivel": "perto"}
        self.assertTrue(ar.deve_criar_evento(novo, None, False))
        self.assertFalse(ar.deve_criar_evento(novo, None, True))        # já avisou nas últimas 20h
        self.assertTrue(ar.deve_criar_evento(novo, {"nivel": "regiao"}, True))   # piorou
        self.assertFalse(ar.deve_criar_evento(novo, {"nivel": "perto"}, False))  # continua igual
        self.assertFalse(ar.deve_criar_evento({"nivel": "regiao"}, {"nivel": "perto"}, False))

    def test_calor_forte_nao_vai_para_o_feed(self):
        self.assertFalse(ar.deve_criar_evento({"tipo": "calor", "nivel": "forte"}, None, False))
        self.assertTrue(ar.deve_criar_evento({"tipo": "calor", "nivel": "extremo"}, None, False))
        self.assertTrue(ar.deve_criar_evento({"tipo": "calor", "nivel": "extremo"}, {"nivel": "forte"}, True))


class TestDesligado(unittest.TestCase):
    def test_kill_switch(self):
        os.environ["ALERTAS_RISCO_ENABLED"] = "false"
        try:
            self.assertEqual(ar.main(), 0)
        finally:
            del os.environ["ALERTAS_RISCO_ENABLED"]


class TestHttp429(unittest.TestCase):
    """Open-Meteo dá 429 por IP no runner do GitHub: com espera_429, repete; sem, não."""

    def _rodar(self, respostas, **kw):
        import io as _io
        import urllib.error
        from unittest import mock
        chamadas = []

        def falso(req, timeout=None):
            chamadas.append(req.full_url)
            r = respostas.pop(0)
            if isinstance(r, int):
                raise urllib.error.HTTPError(req.full_url, r, "x", {}, _io.BytesIO(b""))
            cm = mock.MagicMock()
            cm.__enter__.return_value.read.return_value = r
            return cm

        with mock.patch.object(ar.urllib.request, "urlopen", falso), mock.patch.object(ar.time, "sleep") as dormir:
            try:
                return ar._http("https://api.open-meteo.com/v1/forecast", **kw), chamadas, dormir
            except urllib.error.HTTPError as e:
                return e.code, chamadas, dormir

    def test_429_com_espera_repete(self):
        res, chamadas, dormir = self._rodar([429, b"ok"], espera_429=45)
        self.assertEqual(res, b"ok")
        self.assertEqual(len(chamadas), 2)
        dormir.assert_called_with(45)

    def test_429_persistente_desiste_na_terceira(self):
        res, chamadas, _ = self._rodar([429, 429, 429], espera_429=45)
        self.assertEqual(res, 429)
        self.assertEqual(len(chamadas), 3)

    def test_429_sem_espera_nao_repete(self):
        res, chamadas, _ = self._rodar([429, b"ok"])
        self.assertEqual(res, 429)
        self.assertEqual(len(chamadas), 1)

    def test_calor_usa_espera(self):
        from unittest import mock
        with mock.patch.object(ar, "_http", return_value=b'{"hourly": {}}') as http:
            ar.buscar_calor([(-23.5, -46.6)])
        self.assertEqual(http.call_args.kwargs.get("espera_429"), ar.OM_ESPERA_429)


if __name__ == "__main__":
    unittest.main()
