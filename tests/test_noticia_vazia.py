"""Notícia externa sem conteúdo não é gravada nem postada (Stories e Reels) — sem rede.

Em 25/12/2026 o Stories publicou "Não há alerta de clima extremo relevante no Brasil
hoje..." com "FONTES" vazio: o resumo devolveu bullets=[] e o script postou assim mesmo.

Rodar:  python -m unittest discover -s tests -v
"""

import importlib.util
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ), str(RAIZ / "scripts")]


def _carregar(nome, caminho):
    # Mesmo cuidado de test_deepseek_flash: os scripts trocam stdout/stderr no import.
    spec = importlib.util.spec_from_file_location(nome, RAIZ / caminho)
    mod = importlib.util.module_from_spec(spec)
    orig_out, orig_err = sys.stdout, sys.stderr
    sys.stdout = io.TextIOWrapper(io.BytesIO())
    sys.stderr = io.TextIOWrapper(io.BytesIO())
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.stdout, sys.stderr = orig_out, orig_err
    return mod


externa = _carregar("externa_vazia", "scripts/post_noticia_externa.py")
reels = _carregar("reels_vazia", "scripts/post_reels_clima_extremo.py")

FONTE = {"titulo": "Defesa Civil alerta", "url": "https://g1.globo.com/x"}
SEM_ALERTA = {"frase_destaque": "Não há alerta de clima extremo relevante no Brasil hoje.", "bullets": []}
COM_ALERTA = {"frase_destaque": "Onda de calor em SP.", "bullets": [{"regiao": "SP", "texto": "Máximas de 39°C."}]}


class NoticiaTemConteudo(unittest.TestCase):
    def test_sem_bullets_nao_tem_conteudo(self):
        self.assertFalse(externa.noticia_tem_conteudo(SEM_ALERTA, [FONTE]))

    def test_sem_fonte_nao_tem_conteudo(self):
        self.assertFalse(externa.noticia_tem_conteudo(COM_ALERTA, []))

    def test_bullet_vazio_nao_conta(self):
        vazio = {"frase_destaque": "x", "bullets": [{"regiao": "SP", "texto": "  "}]}
        self.assertFalse(externa.noticia_tem_conteudo(vazio, [FONTE]))

    def test_com_bullet_e_fonte_tem_conteudo(self):
        self.assertTrue(externa.noticia_tem_conteudo(COM_ALERTA, [FONTE]))

    def test_manchete_sem_alerta_com_bullet_nao_tem_conteudo(self):
        # Caso real de 26/12/2026 (notícia 131): manchete "sem alerta" + 1 previsão comum.
        n = {"frase_destaque": "Sem alerta de clima extremo relevante no Brasil hoje; previsão indica "
                               "apenas pancadas de chuva no RS",
             "bullets": [{"regiao": "Rio Grande do Sul", "texto": "Restinga Seca (RS) tem pancadas à tarde."}]}
        self.assertFalse(externa.noticia_tem_conteudo(n, [FONTE]))

    def test_variacoes_de_manchete_sem_alerta(self):
        for f in ["Não há alerta de clima extremo hoje", "Nenhum evento extremo relevante no país",
                  "Brasil sem registros de clima extremo nesta sexta"]:
            self.assertTrue(externa.manchete_diz_sem_alerta(f), f)

    def test_manchete_com_alerta_passa(self):
        for f in ["Defesa Civil emite alerta de temporal no RS", "Onda de calor deixa SP com 39°C",
                  "Alerta vermelho para chuva forte em SC", "Seca sem precedentes no Pantanal"]:
            self.assertFalse(externa.manchete_diz_sem_alerta(f), f)

    def test_reels_ignora_manchete_sem_alerta(self):
        self.assertTrue(reels._MANCHETE_SEM_ALERTA.search("Sem alerta de clima extremo no Brasil hoje"))


class MainNaoGravaNemPosta(unittest.TestCase):
    def _rodar(self, noticia, fontes):
        with mock.patch.object(externa, "ENABLED", True), \
             mock.patch.object(externa, "DRY_RUN", False), \
             mock.patch.object(externa, "POST_INSTAGRAM", True), \
             mock.patch.object(externa, "SUPABASE_URL", "https://sb.test"), \
             mock.patch.object(externa, "SUPABASE_KEY", "k"), \
             mock.patch.object(externa, "buscar_e_resumir", return_value=(noticia, fontes)), \
             mock.patch.object(externa, "gravar_noticia", return_value=1) as gravar, \
             mock.patch.object(externa, "postar_instagram", return_value=True) as postar, \
             mock.patch("sys.stdout", new=io.StringIO()):
            externa._main()
        return gravar, postar

    def test_dia_sem_noticia_nao_grava_nem_posta(self):
        gravar, postar = self._rodar(SEM_ALERTA, [])
        gravar.assert_not_called()
        postar.assert_not_called()

    def test_dia_com_noticia_grava_e_posta(self):
        gravar, postar = self._rodar(COM_ALERTA, [FONTE])
        gravar.assert_called_once()
        postar.assert_called_once_with(1)


class ReelsIgnoraNoticiaVazia(unittest.TestCase):
    def _buscar(self, linha):
        resp = mock.Mock(ok=True)
        resp.json.return_value = [linha]
        with mock.patch.object(reels.requests, "get", return_value=resp), \
             mock.patch("sys.stdout", new=io.StringIO()):
            return reels.buscar_noticia_pendente()

    def test_linha_antiga_vazia_nao_vira_reels(self):
        self.assertIsNone(self._buscar({"id": 129, "frase_destaque": "x", "bullets": [], "fontes": [], "reels_postado_em": None}))

    def test_linha_com_conteudo_vira_reels(self):
        linha = {"id": 128, "frase_destaque": "x", "bullets": COM_ALERTA["bullets"], "fontes": [FONTE], "reels_postado_em": None}
        self.assertEqual(self._buscar(linha)["id"], 128)


if __name__ == "__main__":
    unittest.main()
