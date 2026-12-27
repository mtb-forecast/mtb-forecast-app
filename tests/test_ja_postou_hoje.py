"""Conferência de "já postou hoje" da dica, da notícia externa e do Reels (27/12/2026).

Os três rodam no fim de cada rodada do pipeline (até 2 por dia) e no schedule de
reserva do GitHub: só a primeira execução automática do dia posta. Sem rede.
"""

import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
sys.path.insert(0, str(RAIZ))

import requests  # noqa: E402

import instagram_comum as ig  # noqa: E402


class _Resp:
    def __init__(self, ok=True, status=200, corpo=None):
        self.ok, self.status_code, self._corpo = ok, status, corpo or []

    def json(self):
        return self._corpo


class TestInicioDoDiaBrt(unittest.TestCase):
    def test_manha_utc_ainda_e_ontem_em_brt(self):
        # 02h UTC de 27/12 = 23h BRT de 26/12
        agora = datetime(2026, 12, 27, 2, 0, tzinfo=timezone.utc)
        self.assertEqual(ig.inicio_do_dia_brt(agora), "2026-12-26T03:00:00Z")

    def test_depois_das_03h_utc_e_hoje(self):
        agora = datetime(2026, 12, 27, 13, 10, tzinfo=timezone.utc)
        self.assertEqual(ig.inicio_do_dia_brt(agora), "2026-12-27T03:00:00Z")


class TestExecucaoAutomatica(unittest.TestCase):
    def test_eventos(self):
        for evento, esperado in [("workflow_run", True), ("schedule", True),
                                 ("workflow_dispatch", False), ("", False)]:
            with mock.patch.dict(os.environ, {"GITHUB_EVENT_NAME": evento}):
                self.assertEqual(ig.execucao_automatica(), esperado, evento)

    def test_local_sem_variavel(self):
        env = {k: v for k, v in os.environ.items() if k != "GITHUB_EVENT_NAME"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertFalse(ig.execucao_automatica())


class TestJaPostouHoje(unittest.TestCase):
    AGORA = datetime(2026, 12, 27, 13, 0, tzinfo=timezone.utc)

    def _chamar(self, resposta=None, erro=None):
        with mock.patch.object(ig.requests, "get", return_value=resposta, side_effect=erro) as g, \
             mock.patch("sys.stdout"):
            r = ig.ja_postou_hoje("https://x.supabase.co", {}, "instagram_dicas",
                                  "ultima_postagem", agora=self.AGORA)
        return r, g

    def test_com_linha_hoje(self):
        r, g = self._chamar(_Resp(corpo=[{"id": 30}]))
        self.assertTrue(r)
        url = g.call_args[0][0]
        self.assertIn("/rest/v1/instagram_dicas?", url)
        self.assertIn("ultima_postagem=gte.2026-12-27T03:00:00Z", url)

    def test_sem_linha_hoje(self):
        self.assertFalse(self._chamar(_Resp(corpo=[]))[0])

    def test_erro_http_posta(self):
        self.assertFalse(self._chamar(_Resp(ok=False, status=500))[0])

    def test_erro_de_rede_posta(self):
        self.assertFalse(self._chamar(erro=requests.ConnectionError("dns"))[0])


class TestWorkflowsEncadeados(unittest.TestCase):
    def _ler(self, nome):
        return (RAIZ / ".github" / "workflows" / nome).read_text(encoding="utf-8")

    def test_dica_e_noticia_no_fim_do_pipeline(self):
        for nome in ("instagram-dica.yml", "noticia-externa.yml"):
            s = self._ler(nome)
            self.assertIn("workflow_run:", s, nome)
            self.assertIn('workflows: ["Agent MTB Forecaster"]', s, nome)
            self.assertIn("schedule:", s, nome)  # reserva
            self.assertIn("concurrency:", s, nome)

    def test_reels_depois_da_noticia_externa(self):
        s = self._ler("reels-clima-extremo.yml")
        nome_noticia = next(l for l in self._ler("noticia-externa.yml").splitlines()
                            if l.startswith("name:")).split(":", 1)[1].strip()
        self.assertIn(f'workflows: ["{nome_noticia}"]', s)
        self.assertIn("concurrency:", s)

    def test_scripts_usam_a_conferencia(self):
        for script, tabela in [("post_instagram_dica.py", '"instagram_dicas", "ultima_postagem"'),
                               ("post_noticia_externa.py", '"noticias_externas", "created_at"'),
                               ("post_reels_clima_extremo.py", '"noticias_externas", "reels_postado_em"')]:
            s = (RAIZ / "scripts" / script).read_text(encoding="utf-8")
            self.assertIn("ig.execucao_automatica()", s, script)
            self.assertIn(tabela, s, script)


if __name__ == "__main__":
    unittest.main()
