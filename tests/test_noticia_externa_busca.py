"""Busca da notícia externa: Tavily e, no primeiro erro, a tool web_search do Claude — sem rede.

Regra do app (26/12/2026): toda API tem reserva acionada no primeiro erro. As fontes da reserva
saem só dos blocos web_search_tool_result (resultado real da busca), nunca do texto do modelo.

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


ne = _carregar("post_noticia_externa_busca", "scripts/post_noticia_externa.py")

RESPOSTA_BUSCA = {
    "content": [
        {"type": "server_tool_use", "id": "s1", "name": "web_search", "input": {"query": "clima extremo"}},
        {"type": "web_search_tool_result", "tool_use_id": "s1", "content": [
            {"type": "web_search_result", "url": "https://g1.globo.com/a", "title": "Temporal no RS", "encrypted_content": "x"},
            {"type": "web_search_result", "url": "https://metsul.com/b", "title": "Calor em SP", "encrypted_content": "y"},
        ]},
        {"type": "web_search_tool_result", "tool_use_id": "s2", "content": {"type": "web_search_tool_result_error", "error_code": "max_uses_exceeded"}},
        {"type": "text", "text": "Temporal no RS", "citations": [
            {"type": "web_search_result_location", "url": "https://g1.globo.com/a", "title": "Temporal no RS", "cited_text": "Chuva de 80 mm em Porto Alegre."},
            {"type": "web_search_result_location", "url": "https://inventado.com/z", "title": "X", "cited_text": "não veio da busca"},
        ]},
        {"type": "text", "text": "Veja também https://site-que-o-modelo-escreveu.com"},
    ],
    "usage": {"input_tokens": 10, "output_tokens": 5},
}


class _Resp:
    def __init__(self, status, corpo):
        self.status_code, self._corpo, self.ok, self.text = status, corpo, 200 <= status < 300, str(corpo)

    def json(self):
        return self._corpo


class TestFontesDaBusca(unittest.TestCase):
    def test_so_resultados_reais_com_trecho_das_citacoes(self):
        fontes = ne.fontes_da_resposta_busca(RESPOSTA_BUSCA)
        self.assertEqual([f["url"] for f in fontes], ["https://g1.globo.com/a", "https://metsul.com/b"])
        self.assertEqual(fontes[0]["resumo"], "Chuva de 80 mm em Porto Alegre.")
        self.assertEqual(fontes[1]["resumo"], "")
        self.assertEqual(fontes[0]["titulo"], "Temporal no RS")

    def test_sem_resultado(self):
        self.assertEqual(ne.fontes_da_resposta_busca({"content": [{"type": "text", "text": "nada"}]}), [])


@mock.patch.object(ne, "log_api", lambda *a, **k: None)
class TestReservaTavily(unittest.TestCase):
    def test_erro_da_tavily_vai_direto_para_o_claude(self):
        chamadas = []

        def post(url, **kw):
            chamadas.append(url)
            if "tavily" in url:
                return _Resp(432, {"detail": "limite"})
            return _Resp(200, RESPOSTA_BUSCA)

        with mock.patch.object(ne, "TAVILY_KEY", "t"), mock.patch.object(ne, "ANTHROPIC_KEY", "a"), \
                mock.patch.object(ne.requests, "post", side_effect=post):
            fontes = ne.buscar_fontes()
        self.assertEqual(len(fontes), 2)
        self.assertEqual(sum("tavily" in u for u in chamadas), 1)  # sem nova tentativa na Tavily
        self.assertEqual(sum("anthropic" in u for u in chamadas), 1)

    def test_sem_chave_tavily_usa_reserva(self):
        with mock.patch.object(ne, "TAVILY_KEY", ""), mock.patch.object(ne, "ANTHROPIC_KEY", "a"), \
                mock.patch.object(ne.requests, "post", return_value=_Resp(200, RESPOSTA_BUSCA)):
            self.assertEqual(len(ne.buscar_fontes()), 2)

    def test_tavily_vazia_nao_aciona_reserva(self):
        with mock.patch.object(ne, "TAVILY_KEY", "t"), mock.patch.object(ne, "ANTHROPIC_KEY", "a"), \
                mock.patch.object(ne.requests, "post", return_value=_Resp(200, {"results": []})) as post:
            self.assertEqual(ne.buscar_fontes(), [])
        self.assertTrue(all("tavily" in c.args[0] for c in post.call_args_list))

    def test_tool_web_search_e_max_tokens(self):
        with mock.patch.object(ne, "TAVILY_KEY", ""), mock.patch.object(ne, "ANTHROPIC_KEY", "a"), \
                mock.patch.object(ne.requests, "post", return_value=_Resp(200, RESPOSTA_BUSCA)) as post:
            ne.buscar_fontes()
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["tools"][0]["name"], "web_search")
        self.assertGreaterEqual(payload["max_tokens"], 2048)

    def test_as_duas_falham_levanta(self):
        with mock.patch.object(ne, "TAVILY_KEY", "t"), mock.patch.object(ne, "ANTHROPIC_KEY", "a"), \
                mock.patch.object(ne.time, "sleep", lambda s: None), \
                mock.patch.object(ne.requests, "post", return_value=_Resp(500, {})):
            with self.assertRaises(RuntimeError):
                ne.buscar_fontes()


if __name__ == "__main__":
    unittest.main()
