"""Testes do Story 'Mapa das trilhas' (scripts/post_instagram_mapa.py). Sem rede e sem banco."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import post_instagram_mapa as pm  # noqa: E402


class TestRegioes(unittest.TestCase):
    def test_arquivo_de_regioes_valido(self):
        regioes = pm.carregar_regioes()
        self.assertGreaterEqual(len(regioes), 5)
        for chave, r in regioes.items():
            oeste, sul, leste, norte = r["bbox"]
            self.assertLess(oeste, leste, chave)
            self.assertLess(sul, norte, chave)
            self.assertTrue(r["nome"] and r["subtitulo"], chave)
            for nome, lat, lon in r["cidades"]:
                self.assertTrue(pm.dentro(r["bbox"], lat, lon), f"{chave}: {nome} fora do quadro")

    def test_no_maximo_6_regioes(self):
        # A rota do mapa desloca o fundo pela posição da região entre os 6 temas claros: com mais de 6,
        # duas regiões voltariam a sair na mesma cor no mesmo bloco de 6h.
        self.assertLessEqual(len(pm.carregar_regioes()), 6)

    def test_so_regiao_com_trilha_monitorada_e_elegivel(self):
        regioes = {
            "a": {"bbox": [-48, -24, -45, -22]},
            "b": {"bbox": [-44, -21, -43, -19]},
            "c": {"bbox": [-50, -28, -48, -25]},
        }
        trilhas = [
            {"id": "t1", "lat": -23.0, "lon": -46.0},   # em a, monitorada
            {"id": "t2", "lat": -20.0, "lon": -43.5},   # em b, sem favorito
            {"id": "t3", "lat": None, "lon": None},
        ]
        self.assertEqual(pm.regioes_elegiveis(regioes, trilhas, {"t1", "t3"}), ["a"])

    def test_sorteio(self):
        self.assertIsNone(pm.escolher_regiao([]))
        self.assertEqual(pm.escolher_regiao(["a", "b"], forcada="b"), "b")
        sorteadas = {pm.escolher_regiao(["a", "b", "c"], rng=random.Random(s)) for s in range(40)}
        self.assertEqual(sorteadas, {"a", "b", "c"})


if __name__ == "__main__":
    unittest.main()
