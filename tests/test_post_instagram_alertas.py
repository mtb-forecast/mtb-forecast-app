"""Testes de scripts/post_instagram_alertas.py — sem rede, sem banco e sem Instagram."""

import importlib.util
import os
import sys
import unittest
from datetime import datetime, timezone

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "scripts"))
_spec = importlib.util.spec_from_file_location("post_instagram_alertas", os.path.join(RAIZ, "scripts", "post_instagram_alertas.py"))
pia = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pia)

T1, T2, T3 = "11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222", "33333333-3333-3333-3333-333333333333"


def ev(i, tipo, trilha):
    return {"id": i, "tipo": f"alerta_{tipo}", "trilha_id": trilha}


class TestPlanejar(unittest.TestCase):
    def test_fogo_um_story_por_trilha_e_expirado_e_pulado(self):
        pend = [ev(1, "incendio", T1), ev(2, "incendio", T1), ev(3, "incendio", T2)]
        ativos = [{"trilha_id": T1, "tipo": "incendio", "nivel": "perto"}]
        p = pia.planejar(pend, ativos, calor_postado_hoje=False)
        self.assertEqual(p["fogo"], [(T1, [1, 2])])
        self.assertEqual(p["pular"], [(3, "incendio", T2, "alerta_expirou")])
        self.assertIsNone(p["calor"])

    def test_limite_de_fogo_por_rodada(self):
        trilhas = [f"{i:08d}-0000-0000-0000-000000000000" for i in range(8)]
        pend = [ev(i, "incendio", t) for i, t in enumerate(trilhas)]
        ativos = [{"trilha_id": t, "tipo": "incendio", "nivel": "regiao"} for t in trilhas]
        p = pia.planejar(pend, ativos, False)
        self.assertEqual(len(p["fogo"]), pia.MAX_FOGO_POR_RODADA)
        self.assertEqual(p["pular"], [])  # o resto fica pendente para a próxima rodada

    def test_calor_um_story_com_todas_as_trilhas_em_extremo(self):
        pend = [ev(5, "calor", T1)]
        ativos = [{"trilha_id": T1, "tipo": "calor", "nivel": "extremo"},
                  {"trilha_id": T2, "tipo": "calor", "nivel": "extremo"},
                  {"trilha_id": T3, "tipo": "calor", "nivel": "forte"}]
        p = pia.planejar(pend, ativos, False)
        self.assertEqual(p["calor"], ([T1, T2], [5]))  # calor forte fica fora da lista

    def test_calor_so_uma_vez_por_dia(self):
        pend = [ev(6, "calor", T1)]
        ativos = [{"trilha_id": T1, "tipo": "calor", "nivel": "extremo"}]
        p = pia.planejar(pend, ativos, calor_postado_hoje=True)
        self.assertIsNone(p["calor"])
        self.assertEqual(p["pular"], [(6, "calor", T1, "calor_ja_postado_hoje")])

    def test_calor_que_baixou_para_forte_nao_posta(self):
        pend = [ev(7, "calor", T1)]
        ativos = [{"trilha_id": T1, "tipo": "calor", "nivel": "forte"}]
        p = pia.planejar(pend, ativos, False)
        self.assertIsNone(p["calor"])
        self.assertEqual(p["pular"], [(7, "calor", T1, "alerta_expirou")])


class TestDia(unittest.TestCase):
    def test_inicio_do_dia_em_brasilia(self):
        # 02h UTC de 27/12 ainda é 26/12 em Brasília
        d = pia.inicio_do_dia_brt(datetime(2026, 12, 27, 2, 0, tzinfo=timezone.utc))
        self.assertEqual(d.astimezone(timezone.utc), datetime(2026, 12, 26, 3, 0, tzinfo=timezone.utc))


class TestKillSwitch(unittest.TestCase):
    def test_desligado(self):
        os.environ["ALERTAS_INSTAGRAM_ENABLED"] = "false"
        try:
            self.assertEqual(pia.main([]), 0)
        finally:
            del os.environ["ALERTAS_INSTAGRAM_ENABLED"]


if __name__ == "__main__":
    unittest.main()
