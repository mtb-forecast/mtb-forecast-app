"""Dica do app no report por e-mail (mtb_email_html.py, 28/12/2026). Sem rede e sem banco."""

import os
import sys
import unittest
from datetime import datetime
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import mtb_email_html as em  # noqa: E402

DICA = {
    "id": 27,
    "titulo": "Cadastre sua bike e receba dicas de setup",
    "subtitulo": "PSI e suspensão calibrados pra condição da trilha",
    "itens": [{"emoji": "🚵", "texto": "Cadastre sua bike no perfil"}, {"emoji": "🔧", "texto": "Dica de setup no card"}],
    "rodape": "Acesse Perfil → Equipamento",
    "ultima_postagem": "2026-12-28T09:10:00+00:00",
}


class TestBlocoTexto(unittest.TestCase):
    def test_rotulos_fixos(self):
        linhas = em._dica_texto(DICA)
        self.assertEqual(linhas[0], "=== DICA DO APP ===")
        self.assertIn("Dica: Cadastre sua bike e receba dicas de setup", linhas)
        self.assertIn("Sobre: PSI e suspensão calibrados pra condição da trilha", linhas)
        self.assertIn("- Cadastre sua bike no perfil", linhas)
        self.assertIn("- Dica de setup no card", linhas)
        self.assertIn("Nota: Acesse Perfil → Equipamento", linhas)

    def test_sem_dica_nao_gera_bloco(self):
        self.assertEqual(em._dica_texto(None), [])
        self.assertEqual(em._dica_texto({"titulo": "  "}), [])
        self.assertEqual(em._dica_html(None), "")

    def test_itens_jsonb_serializado_e_campos_vazios(self):
        d = {"titulo": "T", "subtitulo": "", "itens": '[{"texto":"um"},{"texto":""}]', "rodape": None}
        self.assertEqual(em._dica_texto(d), ["=== DICA DO APP ===", "Dica: T", "- um", ""])

    def test_html_escapa(self):
        html = em._dica_html({**DICA, "titulo": "<b>x</b>"})
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", html)
        self.assertNotIn("<b>x</b>", html)


class TestNoEmail(unittest.TestCase):
    def _montar(self, dica):
        agora = datetime(2026, 12, 28, 7, 0, tzinfo=em.BRT)
        row = {"trilha_id": "t1", "gerado_em": "2026-12-28T09:00:00+00:00", "veredicto": "DROP LIBERADO",
               "aderencia_status": "SECO", "trilhas": {"name": "Trilha X"}}
        return em.montar_email("Rider", [row], {}, {}, agora, {}, dica)

    def test_dica_vai_no_fim_do_texto_e_no_html(self):
        _, html, texto = self._montar(DICA)
        self.assertIn("=== DICA DO APP ===", texto)
        self.assertLess(texto.index("=== TRILHA 1/1"), texto.index("=== DICA DO APP ==="))
        self.assertLess(texto.index("=== DICA DO APP ==="), texto.index("App: "))
        self.assertIn("Dica do app", html)

    def test_sem_dica_email_igual_ao_de_antes(self):
        _, html, texto = self._montar(None)
        self.assertNotIn("DICA DO APP", texto)
        self.assertNotIn("Dica do app", html)


class TestEscolhaDaDica(unittest.TestCase):
    def test_usa_a_postada_hoje(self):
        with mock.patch.object(em, "_get", side_effect=[[DICA]]) as get:
            self.assertEqual(em._buscar_dica_do_dia(datetime(2026, 12, 28, 7, 0, tzinfo=em.BRT)), DICA)
        url = get.call_args_list[0].args[0]
        self.assertIn("ultima_postagem=gte.2026-12-28T03%3A00%3A00%2B00%3A00", url)  # 00h BRT em UTC

    def test_sem_post_hoje_usa_a_proxima_do_rodizio(self):
        proxima = {**DICA, "id": 3, "ultima_postagem": None}
        with mock.patch.object(em, "_get", side_effect=[[], [proxima]]) as get:
            self.assertEqual(em._buscar_dica_do_dia(datetime(2026, 12, 28, 7, 0, tzinfo=em.BRT)), proxima)
        self.assertIn("order=ultima_postagem.asc.nullsfirst", get.call_args_list[1].args[0])

    def test_nenhuma_ativa(self):
        with mock.patch.object(em, "_get", side_effect=[[], []]):
            self.assertIsNone(em._buscar_dica_do_dia(datetime(2026, 12, 28, 7, 0, tzinfo=em.BRT)))


if __name__ == "__main__":
    unittest.main()
