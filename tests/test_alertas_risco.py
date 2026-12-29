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

    def test_sem_foco_ate_7km(self):
        # Região era até 15 km; desde 29/12/2026 vai até 7 km.
        self.assertIsNone(self._avaliar([_foco(20, 0)]))
        self.assertIsNone(self._avaliar([_foco(0, 7.5)]))

    def test_regiao(self):
        a = self._avaliar([_foco(0, 6.2)])
        self.assertEqual(a["nivel"], "regiao")
        self.assertEqual(a["chip"], "Focos a 6 km")
        self.assertIn("a leste", a["texto"])

    def test_perto_vence_regiao(self):
        a = self._avaliar([_foco(3, 0, horas=2.2), _foco(4.2, 0, horas=5), _foco(0, 6.5), _foco(0, 11)])
        self.assertEqual(a["nivel"], "perto")
        self.assertEqual(a["titulo"], "Fogo perto da trilha")
        self.assertEqual(a["chip"], "Fogo a 3 km · há 2h")
        self.assertIn("2 focos de fogo a 3–4 km ao norte", a["texto"])
        self.assertIn("Mais 1 foco a até 7 km", a["texto"])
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

    def test_chip_mostra_o_numero_que_deu_o_nivel(self):
        # Mestre Yoga, 26/12/2026: máxima de 37°C (extremo) com sensação de 38°C (só forte)
        a = ar.avaliar_calor(_hourly([{14: (38.0, 37.2)}, {}, {}]), _agora_brt(26, 7))
        self.assertEqual(a["nivel"], "extremo")
        self.assertEqual(a["chip"], "Calor extremo · máxima 37°C")
        # o texto continua citando os dois números
        self.assertIn("sensação térmica chega a 38°C", a["texto"])
        self.assertIn("máxima de 37°C", a["texto"])
        # sensação de 40°C já é extremo sozinha: o chip mostra a sensação
        a = ar.avaliar_calor(_hourly([{14: (40.0, 37.2)}, {}, {}]), _agora_brt(26, 7))
        self.assertEqual(a["chip"], "Calor extremo · sensação 40°C")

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


class TestCalorFallback(unittest.TestCase):
    """Open-Meteo dá 429 por IP no runner do GitHub: o calor vem da WeatherAPI na hora."""

    def _wa(self, horas):
        # horas: [(epoch, temp, sens, uv)]
        return {"forecast": {"forecastday": [{"hour": [
            {"time_epoch": e, "temp_c": t, "feelslike_c": f, "uv": u, "time": "x"} for e, t, f, u in horas]}]}}

    def test_conversao_usa_epoch_em_brt(self):
        # 2026-12-26 17:00 UTC = 14:00 BRT (o `time` local da WeatherAPI é ignorado)
        e = int(datetime(2026, 12, 26, 17, tzinfo=timezone.utc).timestamp())
        h = ar.weatherapi_para_hourly(self._wa([(e, 35.2, 39.1, 11)]))
        self.assertEqual(h["time"], ["2026-12-26T14:00"])
        self.assertEqual(h["temperature_2m"], [35.2])
        self.assertEqual(h["apparent_temperature"], [39.1])
        self.assertEqual(h["uv_index"], [11])

    def test_alerta_da_weatherapi_marca_a_fonte(self):
        agora = datetime(2026, 12, 26, 9, tzinfo=BRT_)
        horas = [(int(datetime(2026, 12, 26, hh, tzinfo=BRT_).timestamp()), 33.0, 41.0 if hh == 14 else 28.0, 9)
                 for hh in range(9, 21)]
        a = ar.avaliar_calor(ar.weatherapi_para_hourly(self._wa(horas)), agora, "WeatherAPI")
        self.assertEqual(a["nivel"], "extremo")
        self.assertEqual(a["dados"]["fonte"], "WeatherAPI")
        self.assertIn("sensação 41°C", a["chip"])

    def test_om_ok_nao_chama_weatherapi(self):
        from unittest import mock
        with mock.patch.object(ar, "buscar_calor", return_value={(1, 2): {}}), \
             mock.patch.object(ar, "buscar_calor_weatherapi") as wa:
            clima, fonte, falhas = ar.buscar_calor_com_fallback([(1, 2)])
        wa.assert_not_called()
        self.assertEqual((fonte, falhas), ("Open-Meteo", []))

    def test_om_429_vai_para_weatherapi_sem_falha(self):
        from unittest import mock
        with mock.patch.object(ar, "buscar_calor", side_effect=RuntimeError("HTTP Error 429")), \
             mock.patch.object(ar, "buscar_calor_weatherapi", return_value={(1, 2): {"time": []}}):
            clima, fonte, falhas = ar.buscar_calor_com_fallback([(1, 2)])
        self.assertEqual(fonte, "WeatherAPI")
        self.assertEqual(falhas, [])
        self.assertIn((1, 2), clima)

    def test_os_dois_falham_vira_falha(self):
        from unittest import mock
        with mock.patch.object(ar, "buscar_calor", side_effect=RuntimeError("429")), \
             mock.patch.object(ar, "buscar_calor_weatherapi", side_effect=RuntimeError("401")):
            clima, fonte, falhas = ar.buscar_calor_com_fallback([(1, 2)])
        self.assertIsNone(clima)
        self.assertEqual(len(falhas), 2)

    def test_weatherapi_ponto_que_falha_fica_de_fora(self):
        from unittest import mock
        respostas = {"1,2": json_ok(), "3,4": RuntimeError("timeout")}

        def falso(url, timeout=None):
            r = respostas["1,2" if "q=1,2" in url else "3,4"]
            if isinstance(r, Exception):
                raise r
            return r
        with mock.patch.object(ar, "WEATHERAPI_KEY", "k"), mock.patch.object(ar, "_http", falso):
            res = ar.buscar_calor_weatherapi([(1, 2), (3, 4)])
        self.assertEqual(list(res), [(1, 2)])

    def test_weatherapi_sem_chave_levanta(self):
        from unittest import mock
        with mock.patch.object(ar, "WEATHERAPI_KEY", ""):
            with self.assertRaises(RuntimeError):
                ar.buscar_calor_weatherapi([(1, 2)])


def json_ok() -> bytes:
    return b'{"forecast": {"forecastday": [{"hour": []}]}}'


BRT_ = timezone(timedelta(hours=-3))

CSV_FIRMS = (
    "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,confidence,version,bright_ti5,frp,daynight\n"
    "-23.10,-46.55,330.1,0.4,0.4,2026-12-26,1342,N,VIIRS,n,2.0NRT,290.1,5.2,D\n"
    "-23.12,-46.56,340.1,0.4,0.4,2026-12-26,0405,N,VIIRS,h,2.0NRT,290.1,9.9,N\n"
    "-23.20,-46.60,301.0,0.4,0.4,2026-12-26,1342,N,VIIRS,l,2.0NRT,290.1,0.5,D\n"
)


class TestFogoFirms(unittest.TestCase):
    """Reserva do INPE: NASA FIRMS no primeiro erro (regra de 26/12/2026)."""

    def test_le_csv_firms_sem_confianca_baixa(self):
        focos = ar.ler_focos_firms(CSV_FIRMS)
        self.assertEqual(len(focos), 2)
        self.assertEqual(focos[0]["hora"], datetime(2026, 12, 26, 13, 42, tzinfo=timezone.utc))
        self.assertEqual(focos[1]["hora"], datetime(2026, 12, 26, 4, 5, tzinfo=timezone.utc))
        self.assertIsNone(focos[0]["risco"])

    def test_hora_sem_zero_a_esquerda(self):
        csv = CSV_FIRMS.split("\n")[0] + "\n-23.1,-46.5,1,1,1,2026-12-26,5,N,VIIRS,n,2,1,1,N\n"
        self.assertEqual(ar.ler_focos_firms(csv)[0]["hora"], datetime(2026, 12, 26, 0, 5, tzinfo=timezone.utc))

    def test_erro_em_texto_com_http_200(self):
        with self.assertRaises(RuntimeError):
            ar.ler_focos_firms("Invalid MAP_KEY.")

    def test_inpe_falha_vai_para_firms_sem_nova_tentativa(self):
        from unittest import mock
        agora = datetime(2026, 12, 26, 15, 0, tzinfo=timezone.utc)
        urls = []

        def http(url, *a, **k):
            urls.append((url, k.get("tentativas", 3)))
            if "inpe" in url:
                raise ar.urllib.error.HTTPError(url, 503, "fora", {}, None)
            return CSV_FIRMS.encode()

        with mock.patch.object(ar, "_http", side_effect=http), mock.patch.object(ar, "FIRMS_MAP_KEY", "k"):
            focos, fonte = ar.buscar_focos_com_fallback(agora)
        self.assertEqual(fonte, "NASA FIRMS")
        self.assertEqual(len(focos), 6)  # 2 focos x 3 satélites (dedupe é do agrupar_focos)
        inpe = [u for u in urls if "inpe" in u[0]]
        self.assertEqual(len(inpe), 1)
        self.assertEqual(inpe[0][1], 1)

    def test_um_satelite_fora_nao_derruba(self):
        from unittest import mock
        agora = datetime(2026, 12, 26, 15, 0, tzinfo=timezone.utc)

        def http(url, *a, **k):
            if "NOAA21" in url:
                raise ar.urllib.error.HTTPError(url, 500, "fora", {}, None)
            return CSV_FIRMS.encode()

        with mock.patch.object(ar, "_http", side_effect=http), mock.patch.object(ar, "FIRMS_MAP_KEY", "k"):
            self.assertEqual(len(ar.buscar_focos_firms(agora)), 4)

    def test_as_duas_falham(self):
        from unittest import mock
        with mock.patch.object(ar, "_http", side_effect=ar.urllib.error.URLError("dns")), \
                mock.patch.object(ar, "FIRMS_MAP_KEY", "k"):
            with self.assertRaises(RuntimeError):
                ar.buscar_focos_com_fallback(datetime(2026, 12, 26, 15, 0, tzinfo=timezone.utc))

    def test_sem_chave_firms(self):
        from unittest import mock
        with mock.patch.object(ar, "FIRMS_MAP_KEY", ""):
            with self.assertRaises(RuntimeError):
                ar.buscar_focos_firms(datetime(2026, 12, 26, 15, 0, tzinfo=timezone.utc))

    def test_fonte_vai_para_o_alerta(self):
        agora = datetime(2026, 12, 26, 15, 0, tzinfo=timezone.utc)
        grupos = ar.agrupar_focos([_foco(2.0, 0, agora=agora)])
        a = ar.avaliar_incendio(*TRILHA, grupos, agora, "NASA FIRMS")
        self.assertEqual(a["dados"]["fonte"], "NASA FIRMS")
        self.assertIsNone(a["dados"]["risco"])


if __name__ == "__main__":
    unittest.main()


class TestPontosDeCalor(unittest.TestCase):
    def test_linhas_da_dh42_dividem_o_mesmo_ponto(self):
        """27/12/2026: a 34 m uma da outra, caíam em -46.59 e -46.58 no arredondamento, e só a
        Line 2 recebeu o alerta de calor."""
        trilhas = [{"id": "l1", "lat": -23.354024, "lon": -46.58533},
                   {"id": "l2", "lat": -23.354019, "lon": -46.58496}]
        chave = ar.pontos_de_calor(trilhas)
        self.assertEqual(chave["l1"], chave["l2"])

    def test_trilhas_longe_ficam_em_pontos_diferentes(self):
        trilhas = [{"id": "a", "lat": -23.35, "lon": -46.58}, {"id": "b", "lat": -23.40, "lon": -46.58}]
        chave = ar.pontos_de_calor(trilhas)
        self.assertNotEqual(chave["a"], chave["b"])

    def test_grupo_nao_depende_da_ordem_de_entrada(self):
        trilhas = [{"id": str(i), "lat": -23.35 + i * 0.004, "lon": -46.58} for i in range(6)]
        self.assertEqual(ar.pontos_de_calor(trilhas), ar.pontos_de_calor(list(reversed(trilhas))))

