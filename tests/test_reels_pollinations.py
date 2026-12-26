"""Reels: cenas do Pollinations respeitam o limite gratuito (1 imagem a cada 45 s) — sem rede.

Em 26/12/2026 as 3 cenas extras eram pedidas em sequência e 2 voltavam HTTP 402 FREE_LIMIT.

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
    # Os scripts trocam stdout/stderr no import (mesmo cuidado de test_noticia_vazia).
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


reels = _carregar("reels_pollinations", "scripts/post_reels_clima_extremo.py")

MSG_402 = ("Free limit reached: 1 image every 45 seconds per network. Retry after 41s, "
           "or get unlimited images with a Pollinations API key")


def _resp(status, corpo=None, tipo="image/jpeg"):
    r = mock.Mock()
    r.status_code = status
    r.ok = 200 <= status < 300
    r.headers = {"content-type": tipo if r.ok else "application/json"}
    r.json = mock.Mock(return_value=corpo or {})
    r.content = b"img"
    return r


R402 = _resp(402, {"status": 402, "error": {"code": "FREE_LIMIT", "message": MSG_402}})


class Relogio:
    def __init__(self):
        self.t = 1000.0
        self.esperas = []

    def agora(self):
        return self.t

    def dormir(self, s):
        self.esperas.append(round(s))
        self.t += s


class EsperaFreeLimit(unittest.TestCase):
    def test_le_o_tempo_da_mensagem(self):
        self.assertEqual(reels._espera_free_limit(R402), 43)

    def test_outro_402_nao_e_free_limit(self):
        self.assertIsNone(reels._espera_free_limit(_resp(402, {"error": {"code": "OUTRO"}})))

    def test_500_nao_espera(self):
        self.assertIsNone(reels._espera_free_limit(_resp(500)))

    def test_espera_tem_teto(self):
        r = _resp(402, {"error": {"code": "FREE_LIMIT", "message": "Retry after 300s"}})
        self.assertEqual(reels._espera_free_limit(r), reels.POLLINATIONS_ESPERA_MAX_S)


class PedirPollinations(unittest.TestCase):
    def setUp(self):
        reels._ultimo_pedido_pollinations = None
        self.rel = Relogio()

    def _pedir(self):
        return reels._pedir_pollinations("u", relogio=self.rel.agora, dormir=self.rel.dormir)

    def test_segundo_pedido_espera_o_intervalo(self):
        with mock.patch.object(reels.requests, "get", return_value=_resp(200)):
            self._pedir()
            self.rel.t += 10
            self._pedir()
        self.assertEqual(self.rel.esperas, [36])

    def test_pedido_depois_do_intervalo_nao_espera(self):
        with mock.patch.object(reels.requests, "get", return_value=_resp(200)):
            self._pedir()
            self.rel.t += 50
            self._pedir()
        self.assertEqual(self.rel.esperas, [])

    def test_402_free_limit_espera_e_tenta_de_novo(self):
        with mock.patch.object(reels.requests, "get", side_effect=[R402, _resp(200)]) as get:
            r = self._pedir()
        self.assertTrue(r.ok)
        self.assertEqual(get.call_count, 2)
        self.assertEqual(self.rel.esperas, [43])

    def test_402_de_novo_desiste_sem_terceira_tentativa(self):
        with mock.patch.object(reels.requests, "get", side_effect=[R402, R402]) as get:
            r = self._pedir()
        self.assertFalse(r.ok)
        self.assertEqual(get.call_count, 2)

    def test_tres_cenas_seguidas_saem_todas(self):
        # Simula o servidor: 402 se o pedido vier antes de 45 s do anterior que passou.
        ultimo = [None]

        def servidor(url, timeout):
            if ultimo[0] is not None and self.rel.t - ultimo[0] < 45:
                return R402
            ultimo[0] = self.rel.t
            return _resp(200)

        with mock.patch.object(reels.requests, "get", side_effect=servidor):
            resultados = [self._pedir().ok for _ in range(3)]
        self.assertEqual(resultados, [True, True, True])


class ComChave(unittest.TestCase):
    def setUp(self):
        reels._ultimo_pedido_pollinations = None

    def _baixar(self, chave, respostas):
        import tempfile, os
        with tempfile.TemporaryDirectory() as d, \
             mock.patch.object(reels, "POLLINATIONS_API_KEY", chave), \
             mock.patch.object(reels.requests, "get", side_effect=respostas) as get, \
             mock.patch("sys.stdout", io.StringIO()):
            ok = reels.baixar_imagem_pollinations("chuva forte", 7, os.path.join(d, "c.jpg"))
        return ok, get

    def test_com_chave_usa_endpoint_pago_com_cabecalho(self):
        ok, get = self._baixar("sk_teste", [_resp(200)])
        self.assertTrue(ok)
        url = get.call_args.args[0]
        self.assertTrue(url.startswith(reels.POLLINATIONS_GEN_API))
        self.assertNotIn("sk_teste", url)  # a chave nunca vai na URL
        self.assertEqual(get.call_args.kwargs["headers"]["Authorization"], "Bearer sk_teste")

    def test_chave_recusada_cai_no_gratuito(self):
        r401 = _resp(401, {"error": "invalid key"})
        r401.text = "invalid key"
        ok, get = self._baixar("sk_ruim", [r401, _resp(200)])
        self.assertTrue(ok)
        self.assertEqual(get.call_count, 2)
        self.assertTrue(get.call_args.args[0].startswith(reels.POLLINATIONS_API))

    def test_sem_chave_vai_direto_no_gratuito(self):
        ok, get = self._baixar("", [_resp(200)])
        self.assertTrue(ok)
        self.assertEqual(get.call_count, 1)
        self.assertTrue(get.call_args.args[0].startswith(reels.POLLINATIONS_API))


class NoticiaRecente(unittest.TestCase):
    def test_busca_so_das_ultimas_24h(self):
        from datetime import datetime, timezone
        r = _resp(200)
        r.json = mock.Mock(return_value=[])
        with mock.patch.object(reels.requests, "get", return_value=r) as get, \
             mock.patch("sys.stdout", io.StringIO()):
            res = reels.buscar_noticia_pendente(datetime(2026, 12, 27, 10, 20, tzinfo=timezone.utc))
        self.assertIsNone(res)
        self.assertIn("created_at=gte.2026-12-26T10:20:00Z", get.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
