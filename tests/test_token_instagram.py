"""Renovação do token do Instagram e alerta por e-mail aos admins — sem rede.

Out–dez/2026: a "renovação" mensal devolvia um token com a mesma data de expiração, o
workflow ficava verde e o token expirou em 26/10 sem ninguém ver (o alerta ia para o
Telegram, já removido).

Rodar:  python -m unittest discover -s tests -v
"""

import importlib.util
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent


def _carregar(nome, caminho):
    spec = importlib.util.spec_from_file_location(nome, RAIZ / caminho)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


refresh = _carregar("refresh_ig", "scripts/refresh_instagram_token.py")
alerta = _carregar("alerta_admin", "scripts/alerta_admin.py")

DIA = 86400
T0 = 1_800_000_000


class AvaliarRenovacao(unittest.TestCase):
    def test_mesma_data_e_falha(self):
        # O caso real de 02/12/2026: atual e novo expiravam em 13/01/2027
        ok, msg = refresh.avaliar_renovacao(T0, T0)
        self.assertFalse(ok)
        self.assertIn("NÃO estendeu", msg)

    def test_ganho_menor_que_um_dia_e_falha(self):
        self.assertFalse(refresh.avaliar_renovacao(T0, T0 + 3600)[0])

    def test_prazo_estendido_ok(self):
        self.assertTrue(refresh.avaliar_renovacao(T0, T0 + 40 * DIA)[0])

    def test_novo_sem_expiracao_ok(self):
        self.assertTrue(refresh.avaliar_renovacao(T0, 0)[0])

    def test_nunca_troca_token_que_nao_expira_por_um_que_expira(self):
        self.assertFalse(refresh.avaliar_renovacao(0, T0)[0])


class MainRefresh(unittest.TestCase):
    ENV = {"META_APP_ID": "1", "META_APP_SECRET": "s", "INSTAGRAM_ACCESS_TOKEN": "tok"}

    def _rodar(self, debugs, troca=None):
        saida = io.StringIO()
        with mock.patch.dict(os.environ, self.ENV), \
             mock.patch.object(refresh, "debug_token", side_effect=debugs), \
             mock.patch.object(refresh.requests, "get", return_value=troca), \
             mock.patch("sys.stdout", new=saida):
            code = refresh.main()
        return code, saida.getvalue()

    def _troca(self, token="novo"):
        r = mock.Mock(ok=True)
        r.json.return_value = {"access_token": token}
        return r

    def test_token_de_pagina_nao_renova(self):
        code, out = self._rodar([{"is_valid": True, "expires_at": 0}])
        self.assertEqual(code, 0)
        self.assertIn("SEM_RENOVACAO=1", out)
        self.assertNotIn("NEW_TOKEN=", out)

    def test_renovacao_sem_efeito_falha_e_nao_publica_token(self):
        code, out = self._rodar([{"is_valid": True, "expires_at": T0}, {"expires_at": T0}], self._troca())
        self.assertEqual(code, 1)
        self.assertNotIn("NEW_TOKEN=", out)

    def test_renovacao_com_ganho_publica_token(self):
        code, out = self._rodar([{"is_valid": True, "expires_at": T0}, {"expires_at": T0 + 50 * DIA}], self._troca())
        self.assertEqual(code, 0)
        self.assertTrue(out.strip().endswith("NEW_TOKEN=novo"))

    def test_token_invalido_falha(self):
        code, _ = self._rodar([{"is_valid": False, "error": {"message": "Session has expired"}}])
        self.assertEqual(code, 1)


class AlertaAdmin(unittest.TestCase):
    ENV = {"SUPABASE_URL": "https://sb.test", "SUPABASE_SERVICE_KEY": "k", "SEND_EMAIL_SECRET": "seg"}

    def test_envia_para_todos_os_admins(self):
        chamadas = []

        def fake_req(url, headers=None, data=None, method="GET", timeout=20):
            chamadas.append((url, method, data, headers))
            if "profiles" in url:
                return [{"email": "a@x.com"}, {"email": "b@x.com"}, {"email": "a@x.com"}]
            return {"id": "ok"}

        with mock.patch.dict(os.environ, self.ENV), mock.patch.object(alerta, "_req", side_effect=fake_req), \
             mock.patch("sys.stdout", new=io.StringIO()):
            code = alerta.main(["--assunto", "Token", "--mensagem", "linha 1\nlinha 2", "--link", "https://gh/run/1"])
        self.assertEqual(code, 0)
        url, method, data, headers = chamadas[-1]
        self.assertTrue(url.endswith("/api/send-email"))
        self.assertEqual(method, "POST")
        self.assertEqual(data["to"], ["a@x.com", "b@x.com"])
        self.assertEqual(headers["Authorization"], "Bearer seg")
        self.assertIn("is_admin=eq.true", chamadas[0][0])
        self.assertIn("https://gh/run/1", data["text"])

    def test_sem_admin_falha(self):
        with mock.patch.dict(os.environ, self.ENV), mock.patch.object(alerta, "_req", return_value=[]), \
             mock.patch("sys.stdout", new=io.StringIO()):
            self.assertEqual(alerta.main(["--assunto", "x", "--mensagem", "y"]), 1)

    def test_sem_env_falha(self):
        with mock.patch.dict(os.environ, {"SUPABASE_URL": "", "SUPABASE_SERVICE_KEY": "", "SEND_EMAIL_SECRET": ""}), \
             mock.patch("sys.stdout", new=io.StringIO()):
            self.assertEqual(alerta.main(["--assunto", "x", "--mensagem", "y"]), 1)

    def test_html_escapa_conteudo(self):
        email = alerta.montar_email("<b>", "a < b", None)
        self.assertIn("&lt;b&gt;", email["html"])
        self.assertIn("a &lt; b", email["html"])

    def test_de_arquivo_usa_relatorio_do_check(self):
        import json, tempfile
        enviado = {}

        def fake_req(url, headers=None, data=None, method="GET", timeout=20):
            if "profiles" in url:
                return [{"email": "a@x.com"}]
            enviado.update(data)
            return {"id": "ok"}

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump({"icone": "🟢", "assunto": "🟢 Verificar APIs: tudo ok",
                       "mensagem": "Rodada de x.\n\n🟢 Funcionando (2): A, B"}, f, ensure_ascii=False)
        self.addCleanup(os.remove, f.name)
        with mock.patch.dict(os.environ, self.ENV), mock.patch.object(alerta, "_req", side_effect=fake_req), \
             mock.patch("sys.stdout", new=io.StringIO()):
            self.assertEqual(alerta.main(["--de-arquivo", f.name, "--link", "https://gh/run/2"]), 0)
        self.assertEqual(enviado["subject"], "[MTB Forecaster] 🟢 Verificar APIs: tudo ok")
        self.assertNotIn("⚠️", enviado["html"])
        self.assertEqual(enviado["html"].count("🟢 Verificar APIs"), 1)


if __name__ == "__main__":
    unittest.main()
