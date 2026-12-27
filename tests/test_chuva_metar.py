"""Confirmação de chuva por METAR (mtb_chuva_metar.py) — funções puras, sem rede.

Boletins reais de 26–27/12/2026 (aviationweather.gov). Caso de origem: Mobai Bike Park (SJC),
"choveu 19.5mm" pelo OWM, com SBSJ (9 km) sem chuva em nenhum boletim.

Rodar:  python -m unittest tests.test_chuva_metar -v
"""

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import mtb_chuva_metar as m  # noqa: E402


class TestClassificarBoletim(unittest.TestCase):
    def test_chuva_no_aeroporto(self):
        for raw in (
            "METAR SBJV 262100Z 15020G31KT 130V190 9000 -TSRA BKN025 SCT035CB 32/27 Q1006=",
            "METAR SBJV 270200Z 36006KT 5000 -RA BR SCT013 SCT025 BKN050 26/25 Q1010=",
            "METAR SBTA 262000Z 15013G23KT 100V200 6000 -TSRA BKN040 FEW045CB BKN100 26/20 Q1010 RETSRA=",
            "METAR SBXX 261200Z 00000KT 4000 SHRA BKN020 22/20 Q1012",
            "METAR SBXX 261200Z 00000KT 9999 FEW030 22/20 Q1012 RERA",
            "METAR SBXX 261200Z 00000KT 3000 +RA BKN010 22/20 Q1012",
            "METAR SBXX 261200Z 00000KT 5000 DZ BKN005 18/17 Q1015",
        ):
            self.assertEqual(m.classificar_boletim(raw), "chuva", raw)

    def test_conveccao_perto_sem_chuva_no_aeroporto(self):
        for raw in (
            "METAR SBJV 262200Z 13006KT 090V170 9999 TS SCT025 FEW035CB BKN100 28/24 Q1008=",
            "METAR SBJV 262300Z 17005KT 130V220 9999 BKN040 SCT100 28/24 Q1010 RETS=",
            "METAR SBFL 262100Z 08009KT 9999 VCSH VCTS BKN035 FEW038CB 28/21 Q1008 RETS=",
            "METAR SBFL 261800Z 17015KT 140V200 9999 VCSH BKN036 FEW040TCU 32/22 Q1005",
        ):
            self.assertEqual(m.classificar_boletim(raw), "conveccao", raw)

    def test_seco(self):
        for raw in (
            "METAR SBSJ 261900Z 25011G22KT 9999 SCT045 FEW050TCU 37/18 Q1011",   # TCU não é CB
            "METAR SBSJ 270000Z 31002KT CAVOK 27/20 Q1014",
            "METAR SBSP 270500Z 00000KT 3600 BR NSC 20/19 Q1016",                 # névoa úmida
        ):
            self.assertEqual(m.classificar_boletim(raw), "seco", raw)

    def test_previsao_de_pouso_e_rmk_nao_contam(self):
        raw = "METAR SBXX 261200Z 00000KT CAVOK 25/18 Q1015 TEMPO 3000 TSRA RMK RA"
        self.assertEqual(m.classificar_boletim(raw), "seco")


def _boletins(icao, inicio, horas, tempo_por_hora=None, pular=()):
    out = []
    for k in range(horas + 1):
        if k in pular:
            continue
        t = inicio + timedelta(hours=k)
        tempo = (tempo_por_hora or {}).get(k, "CAVOK")
        out.append({"icaoId": icao, "obsTime": int(t.timestamp()),
                    "rawOb": f"METAR {icao} {t:%d%H}00Z 00000KT {tempo} 25/18 Q1015"})
    return out


SBSJ = {"icaoId": "SBSJ", "lat": -23.229, "lon": -45.871, "siteType": ["METAR", "TAF"]}
SBTA = {"icaoId": "SBTA", "lat": -23.038, "lon": -45.516, "siteType": ["METAR"]}
MOBAI = (-23.2914, -45.8146)
INICIO = datetime(2026, 12, 26, 3, tzinfo=timezone.utc)   # 26/12 00h BRT
AGORA = datetime(2026, 12, 27, 9, tzinfo=timezone.utc)    # 27/12 06h BRT


class TestAvaliar(unittest.TestCase):
    def test_distancia_mobai_sbsj(self):
        self.assertAlmostEqual(m.distancia_km(*MOBAI, SBSJ["lat"], SBSJ["lon"]), 8.9, delta=0.3)
        self.assertEqual([i for _, i in m.estacoes_proximas([SBSJ, SBTA], *MOBAI)], ["SBSJ"])

    def test_aeroporto_sem_boletim_numa_madrugada_ainda_vale(self):
        # 6 de 30 horas sem boletim: 80%, acima de COBERTURA_MIN.
        b = {"SBSJ": _boletins("SBSJ", INICIO, 30, pular=range(24, 30))}
        r = m.avaliar(*MOBAI, [SBSJ], b, INICIO, AGORA)
        self.assertEqual(r["estado"], "sem_chuva")
        self.assertEqual(r["estacao"], "SBSJ")
        self.assertGreaterEqual(r["cobertura"], m.COBERTURA_MIN)

    def test_mobai_27dez_aeroporto_fechado_nas_duas_madrugadas(self):
        # Dado real: SBSJ fechado de madrugada, 70% das horas. Sem chuva, mas sem cobertura para
        # vetar sozinho: fica "incerto" e quem descarta o OWM é o Open-Meteo em 0.0 (pipeline).
        b = {"SBSJ": _boletins("SBSJ", INICIO, 30, pular=list(range(0, 4)) + list(range(24, 30)))}
        r = m.avaliar(*MOBAI, [SBSJ], b, INICIO, AGORA)
        self.assertEqual(r["estado"], "incerto")
        self.assertFalse(r["chuva"])

    def test_chuva_confirmada_com_horario(self):
        b = {"SBSJ": _boletins("SBSJ", INICIO, 30, {20: "6000 -RA BKN030"})}
        r = m.avaliar(*MOBAI, [SBSJ], b, INICIO, AGORA)
        self.assertEqual(r["estado"], "chuva")
        self.assertEqual(r["ultima_chuva_h"], 10.0)

    def test_poucos_boletins_nao_viram_sem_chuva(self):
        b = {"SBSJ": _boletins("SBSJ", INICIO, 30, pular=range(5, 25))}
        self.assertEqual(m.avaliar(*MOBAI, [SBSJ], b, INICIO, AGORA)["estado"], "incerto")

    def test_nil_nao_conta_como_boletim(self):
        b = {"SBSJ": [{"icaoId": "SBSJ", "obsTime": int((INICIO + timedelta(hours=k)).timestamp()),
                       "rawOb": "METAR SBSJ 270300Z NIL="} for k in range(31)]}
        self.assertEqual(m.avaliar(*MOBAI, [SBSJ], b, INICIO, AGORA)["estado"], "incerto")

    def test_trovoada_impede_sem_chuva(self):
        b = {"SBSJ": _boletins("SBSJ", INICIO, 30, {16: "9999 VCTS FEW040CB"})}
        self.assertEqual(m.avaliar(*MOBAI, [SBSJ], b, INICIO, AGORA)["estado"], "incerto")

    def test_chuva_em_outro_aeroporto_ate_30km_confirma(self):
        perto = {"icaoId": "SBAA", "lat": MOBAI[0] + 0.1, "lon": MOBAI[1], "siteType": ["METAR"]}
        longe = {"icaoId": "SBBB", "lat": MOBAI[0] + 0.2, "lon": MOBAI[1], "siteType": ["METAR"]}
        b = {"SBAA": _boletins("SBAA", INICIO, 30),
             "SBBB": _boletins("SBBB", INICIO, 30, {10: "SHRA"})}
        r = m.avaliar(*MOBAI, [perto, longe], b, INICIO, AGORA)
        self.assertEqual((r["estado"], r["estacao"]), ("chuva", "SBBB"))

    def test_sem_aeroporto_ou_sem_boletim(self):
        self.assertEqual(m.avaliar(*MOBAI, [SBTA], {"SBTA": _boletins("SBTA", INICIO, 30)},
                                   INICIO, AGORA)["estado"], "sem_dado")
        self.assertEqual(m.avaliar(*MOBAI, [SBSJ], {}, INICIO, AGORA)["estado"], "sem_dado")

    def test_boletins_fora_da_janela_ignorados(self):
        antes = _boletins("SBSJ", INICIO - timedelta(hours=10), 5, {2: "+TSRA"})
        b = {"SBSJ": antes + _boletins("SBSJ", INICIO, 30)}
        self.assertEqual(m.avaliar(*MOBAI, [SBSJ], b, INICIO, AGORA)["estado"], "sem_chuva")


if __name__ == "__main__":
    unittest.main()


class TestHorasSecas(unittest.TestCase):
    """27/12/2026, Mobai: 0.4mm do modelo ao meio-dia com CAVOK em SJC."""

    def setUp(self):
        from datetime import datetime, timedelta, timezone
        self.dt, self.td, self.tz = datetime, timedelta, timezone
        self.agora = datetime(2026, 12, 27, 15, 5, tzinfo=timezone.utc)
        self.inicio = self.agora - timedelta(hours=6)
        self.est = [{"icaoId": "SBSJ", "lat": -23.2289, "lon": -45.8711},
                    {"icaoId": "SBTA", "lat": -23.05, "lon": -45.75}]

    def _b(self, icao, h, tempo="CAVOK", minuto=0):
        t = self.dt(2026, 12, 27, h, minuto, tzinfo=self.tz.utc)
        return {"icaoId": icao, "obsTime": int(t.timestamp()),
                "rawOb": f"METAR {icao} 27{h:02d}{minuto:02d}Z 17005KT {tempo} 33/22 Q1015"}

    def test_cavok_vira_hora_seca_no_fim_da_hora(self):
        bol = {"SBSJ": [self._b("SBSJ", h) for h in range(10, 16)]}
        secas = m.horas_secas(-23.18, -45.88, self.est, bol, self.inicio, self.agora)
        self.assertIn(self.dt(2026, 12, 27, 15, tzinfo=self.tz.utc), secas)

    def test_speci_meia_hora_cai_na_hora_seguinte(self):
        bol = {"SBSJ": [self._b("SBSJ", 14, minuto=30)]}
        secas = m.horas_secas(-23.18, -45.88, self.est, bol, self.inicio, self.agora)
        self.assertEqual(secas, {self.dt(2026, 12, 27, 15, tzinfo=self.tz.utc)})

    def test_chuva_ou_conveccao_tira_a_hora(self):
        bol = {"SBSJ": [self._b("SBSJ", 14, "9999 -RA BKN030"), self._b("SBSJ", 13, "9999 VCSH FEW030")]}
        self.assertEqual(m.horas_secas(-23.18, -45.88, self.est, bol, self.inicio, self.agora), set())

    def test_chuva_em_outro_aeroporto_ate_30km_tira_a_hora(self):
        bol = {"SBSJ": [self._b("SBSJ", 14)], "SBTA": [self._b("SBTA", 14, "6000 -TSRA BKN030CB")]}
        self.assertEqual(m.horas_secas(-23.18, -45.88, self.est, bol, self.inicio, self.agora), set())

    def test_aeroporto_longe_nao_vale(self):
        bol = {"SBSJ": [self._b("SBSJ", 14)]}
        self.assertEqual(m.horas_secas(-23.40, -46.10, self.est, bol, self.inicio, self.agora), set())

    def test_nil_nao_conta(self):
        bol = {"SBSJ": [{"icaoId": "SBSJ", "obsTime": int(self.dt(2026, 12, 27, 14, tzinfo=self.tz.utc).timestamp()),
                         "rawOb": "METAR SBSJ 271400Z NIL"}]}
        self.assertEqual(m.horas_secas(-23.18, -45.88, self.est, bol, self.inicio, self.agora), set())

