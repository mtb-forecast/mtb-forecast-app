"""Testes dos fallbacks da narrativa (Gemini e Groq) no mtb-forecast.py — sem rede.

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
sys.path.insert(0, str(RAIZ))
_spec = importlib.util.spec_from_file_location("mtb_forecast", RAIZ / "mtb-forecast.py")
mf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mf)

R = {"veredicto": "DROP LIBERADO", "aderencia_status": "GRIP"}


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _capturar(resposta):
    """Mocka urlopen, devolve (lista de payloads enviados, lista de URLs)."""
    enviados, urls = [], []

    def fake(req, timeout=None):
        urls.append(req.full_url)
        enviados.append(json.loads(req.data))
        if isinstance(resposta, Exception):
            raise resposta
        return _Resp(json.dumps(resposta).encode())
    return fake, enviados, urls


class TestGemini(unittest.TestCase):
    def setUp(self):
        mock.patch.object(mf, "GEMINI_KEY", "gem-chave").start()
        mock.patch.object(mf.time, "sleep").start()
        self.log = mock.patch.object(mf, "_log_api").start()
        self.addCleanup(mock.patch.stopall)

    def test_payload_modelo_e_raciocinio_minimo(self):
        resp = {"candidates": [{"content": {"parts": [{"text": "Trilha boa."}]},
                                "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 300, "candidatesTokenCount": 40,
                                  "thoughtsTokenCount": 12}}
        fake, enviados, urls = _capturar(resp)
        with mock.patch.object(mf.urllib.request, "urlopen", side_effect=fake):
            out = mf._narrativa_via_gemini("prompt", R)
        self.assertEqual(out[0], "Trilha boa.")
        self.assertIn("/models/gemini-3.6-flash:generateContent", urls[0])
        cfg = enviados[0]["generationConfig"]
        self.assertEqual(cfg["thinkingConfig"], {"thinkingLevel": "MINIMAL"})
        self.assertEqual(cfg["maxOutputTokens"], 1024)
        # raciocínio entra no custo de saída
        self.assertEqual(self.log.call_args.kwargs["tokens_out"], 52)

    def test_ignora_partes_de_raciocinio(self):
        data = {"candidates": [{"content": {"parts": [
            {"text": "pensando…", "thought": True},
            {"text": "Solo seco, "}, {"text": "pode ir."}]}}]}
        self.assertEqual(mf._extrair_texto_gemini(data), "Solo seco, pode ir.")

    def test_max_tokens_sem_texto_e_falha(self):
        data = {"candidates": [{"content": {"parts": [{"text": "x", "thought": True}]},
                                "finishReason": "MAX_TOKENS"}]}
        with self.assertRaises(ValueError) as ctx:
            mf._extrair_texto_gemini(data)
        self.assertIn("MAX_TOKENS", str(ctx.exception))

    def test_sem_texto_vira_none_para_cair_no_proximo(self):
        resp = {"candidates": [{"finishReason": "MAX_TOKENS"}]}
        fake, _, _ = _capturar(resp)
        with mock.patch.object(mf.urllib.request, "urlopen", side_effect=fake):
            self.assertIsNone(mf._narrativa_via_gemini("prompt", R))


class TestGroq(unittest.TestCase):
    def setUp(self):
        mock.patch.object(mf, "GROQ_KEY", "gsk_chave").start()
        mock.patch.object(mf.time, "sleep").start()
        mock.patch.object(mf, "_log_api").start()
        self.addCleanup(mock.patch.stopall)

    def test_payload_modelo_e_raciocinio(self):
        resp = {"choices": [{"message": {"role": "assistant", "content": " Trilha com lama. "},
                             "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 300, "completion_tokens": 80}}
        fake, enviados, _ = _capturar(resp)
        with mock.patch.object(mf.urllib.request, "urlopen", side_effect=fake):
            out = mf._narrativa_via_groq("prompt", R)
        self.assertEqual(out[0], "Trilha com lama.")
        p = enviados[0]
        self.assertEqual(p["model"], "openai/gpt-oss-120b")
        self.assertEqual(p["max_completion_tokens"], 1024)
        self.assertNotIn("max_tokens", p)
        self.assertEqual(p["reasoning_effort"], "low")
        self.assertIs(p["include_reasoning"], False)

    def test_raciocinio_nao_vira_texto(self):
        data = {"choices": [{"message": {"content": "Pode ir.", "reasoning": "o usuário…"}}]}
        self.assertEqual(mf._extrair_texto_groq(data), "Pode ir.")

    def test_content_vazio_e_falha(self):
        data = {"choices": [{"message": {"content": "", "reasoning": "…"},
                             "finish_reason": "length"}]}
        with self.assertRaises(ValueError):
            mf._extrair_texto_groq(data)
        fake, _, _ = _capturar(data)
        with mock.patch.object(mf.urllib.request, "urlopen", side_effect=fake):
            self.assertIsNone(mf._narrativa_via_groq("prompt", R))


class TestCadeia(unittest.TestCase):
    def test_ordem_deepseek_claude_gemini_groq_local(self):
        """Gemini e Groq continuam só como fallback, depois de DeepSeek e Claude."""
        chamadas = []
        with mock.patch.object(mf, "_narrativa_via_deepseek", side_effect=lambda p, r: chamadas.append("ds")), \
             mock.patch.object(mf, "ANTHROPIC_KEY", None), \
             mock.patch.object(mf, "_narrativa_via_gemini", side_effect=lambda p, r: chamadas.append("gem")), \
             mock.patch.object(mf, "_narrativa_via_groq", side_effect=lambda p, r: chamadas.append("groq") or ("ok", "c", "b")), \
             mock.patch.object(mf, "_build_narrativa_prompt", return_value="p"):
            out = mf._gerar_narrativa_claude(R)
        self.assertEqual(chamadas, ["ds", "gem", "groq"])
        self.assertEqual(out, ("ok", "c", "b"))


if __name__ == "__main__":
    unittest.main()
