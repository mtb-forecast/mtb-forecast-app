"""Paridade do veredicto de 12h entre o pipeline completo e o Hourly — sem rede.

Os dois scripts gravam `veredicto_12h`: o pipeline (`_aplicar_override_chuva_futura`) e o
Hourly a cada 4h (`veredicto_12h_simples`, só piora). Até 27/12/2026 cada um tinha os seus
limiares (10.0 mm: alerta num, ESPERAR no outro; 7 mm em 3h só no Hourly), e a trilha mudava
de cor sem o tempo mudar. Este teste roda os DOIS com os mesmos números e falha se divergirem.

Rodar:  python -m unittest discover -s tests -v
"""

import importlib.util
import itertools
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))


def _carregar(nome, arquivo):
    spec = importlib.util.spec_from_file_location(nome, RAIZ / arquivo)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mf = _carregar("mtb_forecast", "mtb-forecast.py")
fo = _carregar("mtb_forecast_only", "mtb-forecast-only.py")
import mtb_regras_previsao as regras  # noqa: E402

GRAVIDADE = {"DROP LIBERADO": 0, "DROP LIBERADO - Veja os alertas": 1, "MELHOR ESPERAR": 2}

CHUVAS_12H = [0.0, 2.9, 3.0, 3.1, 6.0, 10.0, 10.1, 19.9, 20.0, 20.1, 30.0]
PICOS_3H   = [0.0, 2.9, 3.0, 7.0, 9.9, 10.0, 14.0]
RAJADAS    = [0.0, 39.9, 40.0, 49.9, 50.0, 70.0]
BLOCOS     = [[0.0, 0.0], [3.0, 0.0], [3.1, 0.0], [0.0, 3.5], [0.0, 0.0, 9.0]]


def _pipeline(rain, pico, rajada, blocos, status="GRIP PERFEITO", v="DROP LIBERADO"):
    r = {
        "aderencia": {"status": status},
        "previsao_24h": [{"rain_mm": b} for b in blocos],
        "veredicto": {"texto": v, "motivo": ""},
        "veredicto_12h": {"rain": rain, "pico_3h": pico, "rajada": rajada,
                          "veredicto": {"texto": v, "motivo": ""}},
    }
    mf._aplicar_override_chuva_futura(r)
    return r["veredicto_12h"]["veredicto"]["texto"], r["veredicto"]["texto"]


def _hourly(rain, pico, rajada, blocos):
    return fo.veredicto_12h_simples(rain, pico, rajada, blocos) or "DROP LIBERADO"


def _casos():
    for rain, pico, rajada, blocos in itertools.product(CHUVAS_12H, PICOS_3H, RAJADAS, BLOCOS):
        if pico > rain:          # 3h nunca soma mais que as 12h
            continue
        yield rain, pico, rajada, blocos


class TestParidade(unittest.TestCase):
    def test_pipeline_e_hourly_dao_o_mesmo_veredicto_de_12h(self):
        n = 0
        for rain, pico, rajada, blocos in _casos():
            v12_pipe, _ = _pipeline(rain, pico, rajada, blocos)
            self.assertEqual(v12_pipe, _hourly(rain, pico, rajada, blocos),
                             f"rain_12h={rain} pico_3h={pico} rajada={rajada} blocos={blocos}")
            n += 1
        self.assertGreater(n, 500)

    def test_hourly_nunca_rebaixa_o_que_o_pipeline_gravou(self):
        """Depois da rodada completa, o Hourly com o MESMO tempo não muda nada."""
        for rain, pico, rajada, blocos in _casos():
            for v in GRAVIDADE:
                v12_pipe, _ = _pipeline(rain, pico, rajada, blocos, v=v)
                novo = fo.veredicto_12h_simples(rain, pico, rajada, blocos)
                self.assertFalse(
                    fo.deve_gravar_veredicto_12h(novo, {"status": "GRIP PERFEITO", "v12h": v12_pipe}),
                    f"Hourly mudaria {v12_pipe!r} para {novo!r} com o mesmo tempo "
                    f"(rain={rain} pico={pico} rajada={rajada} blocos={blocos}, modelo={v!r})")

    def test_casos_que_divergiam(self):
        self.assertEqual(_pipeline(10.0, 0, 0, [5, 5])[0], "DROP LIBERADO - Veja os alertas")
        self.assertEqual(_hourly(10.0, 0, 0, [5, 5]), "DROP LIBERADO - Veja os alertas")
        self.assertEqual(_pipeline(12.0, 10.0, 0, [12, 0])[0], "MELHOR ESPERAR")
        self.assertEqual(_hourly(12.0, 10.0, 0, [12, 0]), "MELHOR ESPERAR")
        # 27/12/2026: Mobai, 10.6 mm e pancada de 9.9 mm em 3h → alerta nos dois
        self.assertEqual(_pipeline(10.6, 9.9, 26.5, [9.1, 1.5])[0], "DROP LIBERADO - Veja os alertas")
        self.assertEqual(_hourly(10.6, 9.9, 26.5, [9.1, 1.5]), "DROP LIBERADO - Veja os alertas")

    def test_48h_tambem_recebe_a_regra(self):
        self.assertEqual(_pipeline(22.0, 4.0, 0, [11, 11])[1], "MELHOR ESPERAR")
        self.assertEqual(_pipeline(0, 0, 52.0, [0, 0])[1], "MELHOR ESPERAR")
        self.assertEqual(_pipeline(4.0, 2.0, 0, [2, 2])[1], "DROP LIBERADO - Veja os alertas")

    def test_baixa_aderencia_nao_e_tocada(self):
        self.assertEqual(_pipeline(20.0, 8.0, 0, [10, 10], status="BAIXA ADERÊNCIA",
                                   v="MELHOR ESPERAR")[0], "MELHOR ESPERAR")


class TestMonotonia(unittest.TestCase):
    def test_mais_chuva_ou_rajada_nunca_melhora(self):
        def nivel(*a):
            return regras.nivel_previsao_12h(*a)[0]
        for pico, rajada, blocos in itertools.product(PICOS_3H, RAJADAS, BLOCOS):
            niveis = [nivel(r, pico, rajada, blocos) for r in CHUVAS_12H]
            self.assertEqual(niveis, sorted(niveis))
        for rain, pico, blocos in itertools.product(CHUVAS_12H, PICOS_3H, BLOCOS):
            niveis = [nivel(rain, pico, r, blocos) for r in RAJADAS]
            self.assertEqual(niveis, sorted(niveis))


if __name__ == "__main__":
    unittest.main()
