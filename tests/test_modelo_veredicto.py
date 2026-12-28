"""Invariantes do modelo de aderência e veredicto, com a calibração de produção — sem rede.

Não fixam números exatos (a calibração muda no banco). Conferem propriedades que nunca
podem quebrar, em uma grade de trilhas e condições:
  - mais umidade no solo nunca melhora a aderência;
  - aderência pior, mais chuva prevista, mais vento ou rajada nunca melhoram o veredicto;
  - BAIXA ADERÊNCIA nunca sai como DROP LIBERADO limpo;
  - solo bom sem nenhum fator de risco sai DROP LIBERADO (o modelo não é alarmista à toa);
  - os overrides pós-modelo só pioram, nunca aliviam.

Calibração: tests/fixtures/calibracao_modelo_25dez2026.json (Supabase, 25/12/2026).
Rodar:  python -m unittest discover -s tests -v
"""

import contextlib
import importlib.util
import io
import itertools
import json
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
_spec = importlib.util.spec_from_file_location("mtb_forecast", RAIZ / "mtb-forecast.py")
mf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mf)

CAL = json.loads((RAIZ / "tests" / "fixtures" / "calibracao_modelo_25dez2026.json").read_text("utf-8"))

ADER_SEV = {"SECO": 0, "GRIP PERFEITO": 1, "BOA ADERÊNCIA - ÚMIDO": 2, "BAIXA ADERÊNCIA": 3}
NEUTRO = {"mult": 1.0, "fase": "ENSO Neutro", "fase_raw": "neutro"}

TRILHAS = [
    {"name": f"{tt}/{solo}/{bioma}/{exp}/{uf}", "trail_type": tt, "solo_type": solo, "bioma": bioma,
     "exposicao": exp, "regiao": uf}
    for tt, solo, bioma, exp, uf in itertools.product(
        ("natural", "bikepark"), ("terra", "areia", "argila"),
        ("Mata Atlântica", "Cerrado", "Desconhecido"), ("fechada", "aberta"), ("SP", "SC", "AM"))
]
EFS = [0.0, 0.2, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 10.0, 12.0, 15.0, 20.0, 30.0]


def _sev_v(texto: str) -> int:
    return mf._sev_veredicto(texto)


class _Base(unittest.TestCase):
    def setUp(self):
        mock.patch.object(mf.urllib.request, "urlopen", side_effect=urllib.error.URLError("offline")).start()
        mock.patch.object(mf, "_carregar_aderencia_thresholds", return_value=CAL["aderencia_thresholds"]).start()
        mock.patch.object(mf, "_carregar_veredicto_pesos", return_value=CAL["veredicto_pesos"]).start()
        mock.patch.object(mf, "_carregar_veredicto_limiares", return_value=CAL["veredicto_limiares"]).start()
        self._silencio = contextlib.redirect_stdout(io.StringIO())
        self._silencio.__enter__()
        self.addCleanup(self._silencio.__exit__, None, None, None)
        self.addCleanup(mock.patch.stopall)

    def ader(self, trail, ef, rain=0.0, mes=12, **kw):
        return mf.calcular_aderencia(rain, trail, ef, 0.0, mes, NEUTRO, **kw)


class TestAderencia(_Base):
    def test_mais_umidade_nunca_melhora_a_aderencia(self):
        for trail in TRILHAS:
            for mes in (1, 7):
                sevs = [ADER_SEV[self.ader(trail, ef, mes=mes)["status"]] for ef in EFS]
                self.assertEqual(sevs, sorted(sevs), (trail["name"], mes, list(zip(EFS, sevs))))

    def test_solo_sem_umidade_e_seco_e_encharcado_e_baixa_na_trilha_natural(self):
        for trail in (t for t in TRILHAS if t["trail_type"] == "natural"):
            self.assertEqual(self.ader(trail, 0.0)["status"], "SECO", trail["name"])
            self.assertEqual(self.ader(trail, 30.0)["status"], "BAIXA ADERÊNCIA", trail["name"])

    def test_garoa_ativa_nunca_deixa_grip_perfeito(self):
        for trail in TRILHAS:
            for ef in EFS:
                self.assertNotEqual(self.ader(trail, ef, garoa_ativa=True)["status"], "GRIP PERFEITO",
                                    (trail["name"], ef))


class TestVeredicto(_Base):
    FATORES = list(itertools.product(
        (0.0, 10.0, 15.0),      # pico_3h
        (0.0, 8.0),             # rain_mm
        (2.0, 12.0),            # wind_ms
        (None, 25.0, 35.0),     # inclinação
        (0.0, 5.0, 10.0),       # pico próximas 3h
    ))

    def vered(self, status, trail, pico=0.0, rain=0.0, wind=2.0, inc=None, iminente=0.0, ef=1.0, rajada=0.0):
        t = dict(trail, rajada_max_kmh=rajada)
        return mf.veredicto({"status": status, "saturado": False, "solo_descansado": True},
                            rain, wind, pico, inc, t, ef, None, None, iminente)

    def test_baixa_aderencia_nunca_sai_drop_liberado_limpo(self):
        for trail in TRILHAS[::7]:
            for pico, rain, wind, inc, imin in self.FATORES:
                v = self.vered("BAIXA ADERÊNCIA", trail, pico, rain, wind, inc, imin)
                self.assertNotEqual(v["texto"], "DROP LIBERADO", (trail["name"], pico, rain, wind, inc, imin))

    def test_aderencia_pior_nunca_melhora_o_veredicto(self):
        for trail in TRILHAS[::7]:
            for pico, rain, wind, inc, imin in self.FATORES:
                sevs = [_sev_v(self.vered(s, trail, pico, rain, wind, inc, imin)["texto"]) for s in ADER_SEV]
                self.assertEqual(sevs, sorted(sevs), (trail["name"], pico, rain, wind, inc, imin, sevs))

    def test_mais_chuva_vento_ou_rajada_nunca_melhora_o_veredicto(self):
        for trail in TRILHAS[::7]:
            for status in ADER_SEV:
                eixos = {
                    "pico_3h": [self.vered(status, trail, pico=p) for p in (0, 5, 10, 15, 30)],
                    "rain":    [self.vered(status, trail, rain=x) for x in (0, 4, 8, 20)],
                    "wind":    [self.vered(status, trail, wind=x) for x in (0, 6, 12, 20)],
                    "iminente": [self.vered(status, trail, iminente=x) for x in (0, 5, 10, 20)],
                    "rajada":  [self.vered(status, trail, rajada=x) for x in (0, 20, 30, 40, 60)],
                }
                for eixo, vs in eixos.items():
                    sevs = [_sev_v(v["texto"]) for v in vs]
                    self.assertEqual(sevs, sorted(sevs), (trail["name"], status, eixo, sevs))

    def test_solo_bom_sem_risco_sai_liberado(self):
        for trail in TRILHAS:
            for status in ("SECO", "GRIP PERFEITO"):
                v = self.vered(status, trail, ef=0.0 if status == "SECO" else 1.0)
                self.assertEqual(v["texto"], "DROP LIBERADO", (trail["name"], status, v["motivo"]))

    def test_previsao_sozinha_com_solo_bom_nunca_manda_esperar(self):
        """27/12/2026: a previsão soma no máximo 2 pontos. ZigZag (grip, 9 mm previstos, piora
        severa) e Trilha do cipó (grip, inclinação > 30%, 7.7 mm) saíam MELHOR ESPERAR."""
        baixa = {"status": "BAIXA ADERÊNCIA", "label": "24h"}
        for trail in TRILHAS[::5]:
            for status in ("SECO", "GRIP PERFEITO"):
                t = dict(trail, rajada_max_kmh=35.0)
                v = mf.veredicto({"status": status, "saturado": False, "solo_descansado": True},
                                 9.0, 12.0, 14.0, 35.0, t, 0.1, None, baixa, 9.0)
                self.assertNotEqual(v["texto"], "MELHOR ESPERAR", (trail["name"], status, v["motivo"]))

    def test_inclinacao_nao_pesa_com_solo_bom(self):
        for trail in TRILHAS[::5]:
            v = self.vered("GRIP PERFEITO", trail, inc=35.0, rain=5.0, ef=0.5)
            self.assertNotIn("inclinação", v["motivo"], trail["name"])
            v = self.vered("BOA ADERÊNCIA - ÚMIDO", trail, inc=35.0, ef=3.0)
            self.assertIn("inclinação muito alta", v["motivo"], trail["name"])

    def test_rajada_de_40_a_50_e_alerta_e_de_50_e_esperar(self):
        """27/12/2026: mesma régua da regra das 12h e dos 3 dias. Antes, grip perfeito em trilha
        natural + 40 km/h dava 4 pontos = MELHOR ESPERAR."""
        for trail in TRILHAS[::5]:
            for status in ("SECO", "GRIP PERFEITO"):
                ef = 0.0 if status == "SECO" else 1.0
                v42 = self.vered(status, trail, rajada=42.0, ef=ef)
                self.assertEqual(v42["texto"], "DROP LIBERADO - Veja os alertas", (trail["name"], status))
                v50 = self.vered(status, trail, rajada=50.0, ef=ef)
                self.assertEqual(v50["texto"], "MELHOR ESPERAR", (trail["name"], status))

    def test_rajada_de_tempestade_prevista_nunca_libera_limpo(self):
        for trail in TRILHAS[::5]:
            v = self.vered("SECO", trail, rajada=45.0, ef=0.0)
            self.assertNotEqual(v["texto"], "DROP LIBERADO", trail["name"])


class TestOverrides(_Base):
    def _res(self, status, texto, rain_12h=0.0, blocos=(), rajada=0.0):
        return {
            "aderencia": {"status": status, "desc": ""},
            "veredicto": {"texto": texto, "motivo": ""},
            "veredicto_12h": {"rain": rain_12h, "veredicto": {"texto": texto}},
            "previsao_24h": [{"rain_mm": b} for b in blocos],
            "fds": {"d1": {"rajada": rajada}, "d2": {"rajada": 0}, "d3": {"rajada": 0}},
            "solo_type_raw": "terra", "trail_type": "natural",
        }

    def test_overrides_nunca_aliviam(self):
        for status, texto, rain_12h, bloco, rajada in itertools.product(
                ADER_SEV, ("DROP LIBERADO", "DROP LIBERADO - Veja os alertas", "MELHOR ESPERAR"),
                (0.0, 4.0, 12.0), (0.0, 4.0), (0.0, 45.0, 55.0)):
            r = self._res(status, texto, rain_12h, (bloco, 0.0), rajada)
            r = mf._aplicar_override_chuva_futura(r)
            caso = (status, texto, rain_12h, bloco, rajada)
            self.assertGreaterEqual(_sev_v(r["veredicto"]["texto"]), _sev_v(texto), caso)
            self.assertGreaterEqual(ADER_SEV[r["aderencia"]["status"]], ADER_SEV[status], caso)

    def test_chuva_forte_nas_proximas_12h_manda_esperar(self):
        r = mf._aplicar_override_chuva_futura(self._res("SECO", "DROP LIBERADO", rain_12h=22.0))
        self.assertEqual(r["veredicto"]["texto"], "MELHOR ESPERAR")
        # o veredicto de 12h é o da janela da chuva (Mobai, 27/12: 10.6mm e "12h: DROP LIBERADO")
        self.assertEqual(r["veredicto_12h"]["veredicto"]["texto"], "MELHOR ESPERAR")

    def test_mobai_10mm_previstos_com_grip_e_alerta(self):
        """27/12/2026: 10.6 mm previstos com céu limpo e grip perfeito davam MELHOR ESPERAR."""
        r = mf._aplicar_override_chuva_futura(self._res("GRIP PERFEITO", "DROP LIBERADO", 10.6, (9.1, 1.5)))
        self.assertEqual(r["veredicto"]["texto"], "DROP LIBERADO - Veja os alertas")
        self.assertEqual(r["veredicto_12h"]["veredicto"]["texto"], "DROP LIBERADO - Veja os alertas")

    def test_chuva_prevista_nao_muda_o_solo_de_agora(self):
        # Previsão não é chuva que caiu: 41 de 56 cards em "Solo úmido" numa manhã de sol.
        for status in ("SECO", "GRIP PERFEITO", "BOA ADERÊNCIA - ÚMIDO"):
            for rain_12h, blocos in ((12.0, (6.0, 6.0)), (4.0, (4.0, 0.0))):
                r = mf._aplicar_override_chuva_futura(self._res(status, "DROP LIBERADO", rain_12h, blocos))
                self.assertEqual(r["aderencia"]["status"], status)

    def test_bloco_de_chuva_nas_12h_tira_o_liberado_limpo_dos_dois_veredictos(self):
        r = mf._aplicar_override_chuva_futura(self._res("SECO", "DROP LIBERADO", 4.0, (4.0, 0.0)))
        self.assertEqual(r["veredicto"]["texto"], "DROP LIBERADO - Veja os alertas")
        self.assertEqual(r["veredicto_12h"]["veredicto"]["texto"], "DROP LIBERADO - Veja os alertas")

    def test_calcular_aderencia_nao_usa_chuva_prevista(self):
        for trail in TRILHAS[::4]:
            for ef in (0.0, 1.0, 3.0, 6.0, 12.0):
                sem = mf.calcular_aderencia(0.0, trail, ef, 0.0, 12, NEUTRO)["status"]
                com = mf.calcular_aderencia(25.0, trail, ef, 15.0, 12, NEUTRO)["status"]
                self.assertEqual(sem, com, (trail["name"], ef))

    def test_vento_dos_proximos_dias_nao_muda_o_veredicto_de_hoje(self):
        # 28/12/2026: rajada de 55 km/h prevista para daqui a 2-3 dias punha hoje em ESPERAR.
        self.assertFalse(hasattr(mf, "_aplicar_override_vento_futuro"))
        r = mf._aplicar_override_chuva_futura(self._res("SECO", "DROP LIBERADO", rajada=55.0))
        self.assertEqual(r["veredicto"]["texto"], "DROP LIBERADO")


if __name__ == "__main__":
    unittest.main()


class TestRelatoMesmaRegua(_Base):
    """27/12/2026: o ajuste por relato usa o limiar do modelo (ESPERAR acima de 3)."""

    def _ajustar(self, risco, *conds):
        resp = mock.MagicMock()
        resp.read.return_value = json.dumps([{"condicao_encontrada": c} for c in conds]).encode()
        resp.__enter__.return_value = resp
        r = {"veredicto": {"texto": "DROP LIBERADO - Veja os alertas", "risco": risco, "motivo": ""},
             "aderencia": {"status": "GRIP PERFEITO"}}
        with mock.patch.object(mf.urllib.request, "urlopen", return_value=resp), \
                mock.patch.object(mf, "SUPABASE_KEY", "x"), mock.patch.object(mf, "SUPABASE_URL", "https://x.supabase.co"), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            texto = mf.ajustar_por_observacoes(r, {"supabase_id": "t1", "name": "T"})["veredicto"]["texto"]
        self.assertNotIn("erro ignorado", out.getvalue())
        return texto

    def test_escorregadio_com_risco_2_fica_em_alerta(self):
        self.assertEqual(self._ajustar(2, "baixa"), "DROP LIBERADO - Veja os alertas")

    def test_escorregadio_com_risco_3_vira_esperar(self):
        self.assertEqual(self._ajustar(3, "baixa"), "MELHOR ESPERAR")

    def test_lama_sempre_esperar(self):
        self.assertEqual(self._ajustar(0, "lama"), "MELHOR ESPERAR")
