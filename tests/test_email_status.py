"""Status e alertas do report por e-mail (mtb_email_html.py). Sem rede e sem banco.

28/12/2026: o status é o do pipeline (pior entre 12h e 48h), sem a escalada do app que
transformava DROP LIBERADO em "com alerta" por sinal visível. A rajada prevista dos alertas é a
das próximas 12h (rajada_12h), não a das 24h.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import mtb_email_html as em  # noqa: E402

CHUVA = [{"rain_mm": 4.0, "bloco": 1, "label": "12h→18h"}]


def _row(**kw):
    r = {"veredicto": "DROP LIBERADO", "veredicto_12h": "DROP LIBERADO", "aderencia_status": "GRIP PERFEITO"}
    r.update(kw)
    return r


class TestStatus(unittest.TestCase):
    def test_liberado_com_sinais_na_tela_continua_liberado(self):
        row = _row(alerta_vento_nivel=1, rajada_12h=35.0, rajada_max_kmh=45.0,
                   aderencia_futura_status="BOA ADERÊNCIA - ÚMIDO", aderencia_futura_label="úmido amanhã")
        self.assertEqual(em._veredicto_exibido(row, CHUVA, "fechada", []), ("verde", "Liberado"))

    def test_pior_entre_12h_e_48h(self):
        row = _row(veredicto="DROP LIBERADO - Veja os alertas")
        self.assertEqual(em._veredicto_exibido(row, [], "fechada", []), ("amarelo", "Com alerta"))
        row = _row(veredicto_12h="MELHOR ESPERAR")
        self.assertEqual(em._veredicto_exibido(row, [], "fechada", []), ("vermelho", "Melhor esperar"))

    def test_fechada_vence(self):
        self.assertEqual(em._veredicto_exibido(_row(), [], "fechada", ["fechada"]), ("vermelho", "Trilha fechada"))


class TestAlertas(unittest.TestCase):
    def test_rajada_das_24h_nao_vira_alerta(self):
        alertas = em._alertas(_row(rajada_max_kmh=45.0, rajada_12h=10.0), [], "fechada")
        self.assertFalse([a for a in alertas if "Rajada" in a or "Tempestade" in a], alertas)

    def test_rajada_das_12h_vira_alerta(self):
        self.assertIn("Rajada prevista nas próximas 12h: até 33 km/h",
                      em._alertas(_row(rajada_12h=33.0), [], "fechada"))
        alertas = em._alertas(_row(rajada_12h=52.0), [], "aberta")
        self.assertTrue(any(a.startswith("Tempestade prevista nas próximas 12h") for a in alertas), alertas)

    def test_sinais_continuam_na_lista(self):
        alertas = em._alertas(_row(alerta_vento_nivel=1), CHUVA, "fechada")
        self.assertTrue(any(a.startswith("Chuva prevista") for a in alertas), alertas)
        self.assertIn("Vento moderado a forte nas últimas 48h", alertas)


if __name__ == "__main__":
    unittest.main()
