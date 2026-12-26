"""Testes de scripts/funcionalidades.py — sem rede."""

import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import funcionalidades as ff  # noqa: E402

ENV = {"SUPABASE_URL": "https://x.supabase.co", "SUPABASE_SERVICE_KEY": "chave"}


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TestFuncionalidades(unittest.TestCase):
    def setUp(self):
        ff._cache = None

    def test_tabela_decide(self):
        linhas = [{"chave": "noticia_clima", "ligado": False}, {"chave": "alertas_risco", "ligado": True}]
        with mock.patch.dict(os.environ, ENV, clear=False), \
             mock.patch("urllib.request.urlopen", return_value=_Resp(json.dumps(linhas).encode())) as u:
            self.assertFalse(ff.ligado("noticia_clima"))
            self.assertTrue(ff.ligado("alertas_risco"))
            self.assertTrue(ff.ligado("chave_que_nao_existe"))  # linha ausente = ligado
            self.assertEqual(u.call_count, 1)  # uma consulta por execução

    def test_falha_de_leitura_deixa_ligado(self):
        with mock.patch.dict(os.environ, ENV, clear=False), \
             mock.patch("urllib.request.urlopen", side_effect=OSError("rede fora")):
            self.assertTrue(ff.ligado("noticia_clima"))

    def test_sem_credenciais_deixa_ligado(self):
        sem = {k: "" for k in ("SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_URL", "SUPABASE_SERVICE_KEY",
                               "SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_KEY")}
        with mock.patch.dict(os.environ, sem, clear=False), mock.patch("urllib.request.urlopen") as u:
            self.assertTrue(ff.ligado("noticia_clima"))
            u.assert_not_called()

    def test_variavel_antiga_ainda_desliga(self):
        with mock.patch.dict(os.environ, {**ENV, "ALERTAS_RISCO_ENABLED": "false"}, clear=False), \
             mock.patch("urllib.request.urlopen", return_value=_Resp(b"[]")):
            self.assertFalse(ff.ligado("alertas_risco", env="ALERTAS_RISCO_ENABLED"))


if __name__ == "__main__":
    unittest.main()
