"""Reserva da tabela `biomas` no código (`_BIOMAS_RESERVA`) — sem rede.

Confere que a reserva é igual à calibração de produção do fixture
(tests/fixtures/calibracao_modelo_25dez2026.json) e que, com o banco fora do ar,
o pipeline consulta o banco uma vez só e usa a reserva em todas as trilhas.

Rodar:  python -m unittest tests.test_biomas_reserva -v
"""

import contextlib
import importlib.util
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
_spec = importlib.util.spec_from_file_location("mtb_forecast_biomas", RAIZ / "mtb-forecast.py")
mf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mf)

FIXTURE = RAIZ / "tests" / "fixtures" / "calibracao_modelo_25dez2026.json"


def _chave(r):
    return (r["bioma"], r["exposicao"], r.get("altitude_min"), r.get("cidade"))


def _normalizar(r):
    return {c: (float(r[c]) if isinstance(r.get(c), (int, float)) and c not in (
        "altitude_min", "mes_sazonal_inicio", "mes_sazonal_fim") else r.get(c))
            for c in mf._BIOMAS_CAMPOS}


class TestReservaIgualAoFixture(unittest.TestCase):
    def test_mesmas_linhas_e_valores(self):
        fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))["biomas"]
        esperado = {_chave(r): _normalizar(r) for r in fixture}
        reserva = {_chave(r): _normalizar(r) for r in mf._BIOMAS_RESERVA}
        self.assertEqual(len(reserva), len(mf._BIOMAS_RESERVA), "linha repetida na reserva")
        self.assertEqual(set(reserva), set(esperado))
        for k in esperado:
            self.assertEqual(reserva[k], esperado[k], k)

    def test_cobre_todos_os_biomas(self):
        for b in ("Amazônia", "Caatinga", "Cerrado", "Mata Atlântica", "Pampa", "Pantanal"):
            for exp in ("aberta", "fechada"):
                self.assertTrue(any(r["bioma"] == b and r["exposicao"] == exp
                                    for r in mf._BIOMAS_RESERVA), (b, exp))


class TestBancoForaDoAr(unittest.TestCase):
    def setUp(self):
        self._cache = mf._CACHE_BIOMAS
        mf._CACHE_BIOMAS = None

    def tearDown(self):
        mf._CACHE_BIOMAS = self._cache

    def test_consulta_uma_vez_e_usa_a_reserva(self):
        trilhas = [
            {"bioma": "Cerrado", "exposicao": "fechada", "altitude_m": 1000},
            {"bioma": "Mata Atlântica", "exposicao": "fechada", "altitude_m": 780},
            {"bioma": "Mata Atlântica", "exposicao": "fechada", "altitude_m": 1600},
            {"bioma": "Mata Atlântica", "exposicao": "fechada", "altitude_m": 900, "cidade": "Jundiaí"},
            {"bioma": "Pampa", "exposicao": "aberta", "altitude_m": 100},
        ]
        with mock.patch.object(mf, "SUPABASE_URL", "https://exemplo.invalid"), \
                mock.patch.object(mf.urllib.request, "urlopen",
                                  side_effect=OSError("sem rede")) as urlopen, \
                contextlib.redirect_stdout(io.StringIO()):
            res = [mf._lookup_bioma(t, 12) for t in trilhas]
        self.assertEqual(urlopen.call_count, 1)
        # Cerrado fechado ≥ 900 m: dossel do banco, não "sem interceptação" (1.0)
        self.assertAlmostEqual(res[0]["chuva_penetracao"], 0.58)
        self.assertAlmostEqual(res[1]["tolerancia_bioma"], 0.70)
        self.assertAlmostEqual(res[2]["tolerancia_bioma"], 0.50)
        self.assertAlmostEqual(res[3]["chuva_penetracao"], 0.55)
        self.assertLess(res[4]["chuva_penetracao"], 1.0)


if __name__ == "__main__":
    unittest.main()
