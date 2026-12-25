"""Todas as chamadas ao DeepSeek usam deepseek-flash SEM raciocínio — sem rede.

deepseek-flash raciocina por padrão; "thinking": {"type": "disabled"} é o modo do antigo
deepseek-chat (descontinuado). Sem isso o raciocínio come o max_tokens.

Rodar:  python -m unittest discover -s tests -v
"""

import importlib.util
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ), str(RAIZ / "scripts")]


def _carregar(nome, caminho):
    """Os scripts trocam sys.stdout/stderr por um TextIOWrapper no import; com vários
    scripts no mesmo processo o wrapper antigo é coletado e fecha o buffer real. Importa
    com stdout/stderr descartáveis e restaura os originais."""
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


mf = _carregar("mtb_forecast_ds", "mtb-forecast.py")
composta = _carregar("composta_ds", "scripts/agregar_trilhas_compostas.py")
clima = _carregar("clima_ds", "scripts/post_noticia_clima.py")
externa = _carregar("externa_ds", "scripts/post_noticia_externa.py")
reels = _carregar("reels_ds", "scripts/post_reels_clima_extremo.py")


def _resp_chat(content):
    return {"choices": [{"message": {"role": "assistant", "content": content},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5}}


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _RequestsResp:
    def __init__(self, body):
        self.ok, self.status_code, self._body = True, 200, body
        self.text = json.dumps(body)

    def json(self):
        return self._body


class Base(unittest.TestCase):
    def setUp(self):
        self.addCleanup(mock.patch.stopall)

    def assert_flash_sem_raciocinio(self, payload):
        self.assertEqual(payload["model"], "deepseek-flash")
        self.assertEqual(payload["thinking"], {"type": "disabled"})
        self.assertIn("max_tokens", payload)


class TestPipeline(Base):
    def setUp(self):
        super().setUp()
        mock.patch.object(mf, "DEEPSEEK_KEY", "ds-chave").start()
        mock.patch.object(mf, "_log_api").start()
        mock.patch.object(mf.time, "sleep").start()
        self.enviados = []

    def _rodar(self, body):
        def fake(req, timeout=None):
            self.enviados.append(json.loads(req.data))
            return _Resp(json.dumps(body).encode())
        with mock.patch.object(mf.urllib.request, "urlopen", side_effect=fake):
            return mf._narrativa_via_deepseek("prompt", {"veredicto": "DROP LIBERADO"})

    def test_payload(self):
        out = self._rodar(_resp_chat(" Trilha seca. "))
        self.assertEqual(out[0], "Trilha seca.")
        self.assert_flash_sem_raciocinio(self.enviados[0])

    def test_texto_vazio_cai_no_proximo(self):
        self.assertIsNone(self._rodar(_resp_chat("")))


class TestComposta(Base):
    def test_payload_e_vazio(self):
        mock.patch.object(composta, "DEEPSEEK_KEY", "ds-chave").start()
        mock.patch.object(composta, "log_api").start()
        enviados = []

        def fake_http(url, headers, method="GET", data=None, timeout=None):
            enviados.append(json.loads(data))
            return _resp_chat(fake_http.content)

        with mock.patch.object(composta, "_http_json", side_effect=fake_http):
            fake_http.content = "Texto da composta."
            self.assertEqual(composta._gerar_texto_composta_deepseek("p"), "Texto da composta.")
            fake_http.content = ""
            self.assertIsNone(composta._gerar_texto_composta_deepseek("p"))
        self.assert_flash_sem_raciocinio(enviados[0])


class TestScriptsRequests(Base):
    def _post(self, modulo, body):
        enviados = []

        def fake_post(url, json=None, headers=None, timeout=None):
            enviados.append(json)
            return _RequestsResp(body)
        mock.patch.object(modulo.requests, "post", side_effect=fake_post).start()
        mock.patch.object(modulo, "log_api").start()
        mock.patch.object(modulo.time, "sleep").start()
        return enviados

    def test_noticia_clima(self):
        mock.patch.object(clima, "DEEPSEEK_KEY", "ds-chave").start()
        mock.patch.object(clima, "_build_prompt", return_value="p").start()
        enviados = self._post(clima, _resp_chat('{"titulo": "x"}'))
        self.assertEqual(clima._gerar_texto_deepseek({}), {"titulo": "x"})
        self.assert_flash_sem_raciocinio(enviados[0])

    def test_noticia_externa(self):
        mock.patch.object(externa, "DEEPSEEK_KEY", "ds-chave").start()
        mock.patch.object(externa, "_build_prompt_resumo", return_value="p").start()
        enviados = self._post(externa, _resp_chat('{"frase_destaque": "Calor", "bullets": []}'))
        out = externa._resumo_via_deepseek([{"titulo": "t", "url": "u"}])
        self.assertEqual(out["frase_destaque"], "Calor")
        self.assert_flash_sem_raciocinio(enviados[0])

    def test_reels(self):
        mock.patch.object(reels, "DEEPSEEK_KEY", "ds-chave").start()
        enviados = self._post(reels, _resp_chat('"heavy rain over Brazilian city"'))
        self.assertEqual(reels._prompt_via_deepseek("chuva forte"), "heavy rain over Brazilian city")
        self.assert_flash_sem_raciocinio(enviados[0])


class TestNenhumDeepseekChat(unittest.TestCase):
    def test_codigo_nao_usa_mais_nome_legado(self):
        for arq in ["mtb-forecast.py", "scripts/agregar_trilhas_compostas.py",
                    "scripts/post_noticia_clima.py", "scripts/post_noticia_externa.py",
                    "scripts/post_reels_clima_extremo.py"]:
            texto = (RAIZ / arq).read_text(encoding="utf-8")
            self.assertNotIn('"model": "deepseek-chat"', texto, arq)
            self.assertEqual(texto.count('"model": "deepseek-flash"'),
                             texto.count('"thinking": {"type": "disabled"}'), arq)


if __name__ == "__main__":
    unittest.main()
