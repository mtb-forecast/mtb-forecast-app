"""Chave do grupo de clima (localidade + cidade) nos três scripts — sem rede.

Caso real de 27/12/2026: "Boa Vista" juntava a Asa Racing (São Vicente) com a DH42
(Mairiporã), a 72 km, e "Centro" juntava Serra Negra, Vinhedo e Extrema. O pipeline,
o Hourly e o clima das trilhas sem favorito usam a mesma chave (`mtb_grupo_clima`);
este teste carrega as trilhas pelos três e confere que agrupam igual.

Rodar:  python -m unittest discover -s tests -v
"""

import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "scripts"))

from mtb_grupo_clima import chave_grupo_clima  # noqa: E402


def _carregar(nome, arquivo):
    spec = importlib.util.spec_from_file_location(nome, RAIZ / arquivo)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mf = _carregar("mtb_forecast_grupo", "mtb-forecast.py")
fo = _carregar("mtb_forecast_only_grupo", "mtb-forecast-only.py")
csf = _carregar("clima_sem_favorito_grupo", "scripts/clima_sem_favorito.py")

# Trilhas reais (coordenadas arredondadas) com bairro de mesmo nome em cidades diferentes.
LINHAS = [
    {"id": "asa", "name": "Asa Racing", "lat": -23.964, "lon": -46.362,
     "localidades": {"cidade": "São Vicente", "localidade": "Boa Vista"}},
    {"id": "dh42-1", "name": "DH42 Line 1", "lat": -23.354, "lon": -46.585,
     "localidades": {"cidade": "Mairiporã", "localidade": "Boa Vista"}},
    {"id": "dh42-2", "name": "DH42 Line 2", "lat": -23.354, "lon": -46.585,
     "localidades": [{"cidade": "Mairiporã", "localidade": "Boa Vista"}]},
    {"id": "cristo", "name": "DH do Cristo", "lat": -22.604, "lon": -46.699,
     "localidades": {"cidade": "Serra Negra", "localidade": "Centro"}},
    {"id": "vinhedo", "name": "DH Vinhedo", "lat": -23.048, "lon": -46.982,
     "localidades": {"cidade": "Vinhedo", "localidade": "Centro"}},
    {"id": "jahpi", "name": "Jahpi", "lat": -23.28, "lon": -46.95,
     "localidades": {"cidade": "Jundiaí", "localidade": "Jundiaí"}},
    {"id": "sem-cidade", "name": "Paulo Lopes", "lat": -27.99, "lon": -48.83,
     "localidades": {"cidade": "", "localidade": "Paulo Lopes"}},
]
for _l in LINHAS:
    _l.update({"solo_type": "terra", "exposicao": "parcial", "altitude_m": 800,
               "trail_type": "natural", "regiao": "SP"})


class _Resp:
    def __init__(self, dados):
        self._b = json.dumps(dados).encode()

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _grupos(trilhas, campo_id):
    g = {}
    for t in trilhas:
        g.setdefault(t["local_key"], set()).add(t[campo_id])
    return g


class TestChave(unittest.TestCase):
    def test_bairro_e_cidade(self):
        self.assertEqual(chave_grupo_clima({"localidade": "Boa Vista", "cidade": "Mairiporã"}),
                         "Boa Vista (Mairiporã)")

    def test_mesmo_nome_em_cidades_diferentes_separa(self):
        a = chave_grupo_clima({"localidade": "Centro", "cidade": "Serra Negra"})
        b = chave_grupo_clima({"localidade": "Centro", "cidade": "Vinhedo"})
        self.assertNotEqual(a, b)

    def test_localidade_igual_a_cidade_nao_duplica(self):
        self.assertEqual(chave_grupo_clima({"localidade": "Jundiaí", "cidade": "Jundiaí"}), "Jundiaí")
        self.assertEqual(chave_grupo_clima({"localidade": "jundiaí", "cidade": "Jundiaí"}), "jundiaí")

    def test_so_um_dos_dois(self):
        self.assertEqual(chave_grupo_clima({"localidade": "Paulo Lopes", "cidade": ""}), "Paulo Lopes")
        self.assertEqual(chave_grupo_clima({"localidade": None, "cidade": "Itabirito"}), "Itabirito")

    def test_sem_localidade(self):
        self.assertIsNone(chave_grupo_clima(None))
        self.assertIsNone(chave_grupo_clima({}))
        self.assertIsNone(chave_grupo_clima({"localidade": " ", "cidade": None}))


class TestTresScriptsAgrupamIgual(unittest.TestCase):
    def setUp(self):
        with mock.patch.object(mf, "SUPABASE_KEY", "k"), \
             mock.patch.object(mf, "SUPABASE_URL", "https://x.supabase.co"), \
             mock.patch.object(mf.urllib.request, "urlopen", return_value=_Resp(LINHAS)):
            self.pipeline = mf._carregar_trilhas_supabase()
        with mock.patch.object(fo, "_sb_get", return_value=LINHAS):
            self.hourly = fo.load_trails()
        with mock.patch.object(csf, "_sb_get", return_value=LINHAS):
            self.sem_fav = csf.carregar_trilhas()

    def test_boa_vista_e_centro_separados_por_cidade(self):
        g = _grupos(self.pipeline, "supabase_id")
        self.assertEqual(g["Boa Vista (Mairiporã)"], {"dh42-1", "dh42-2"})
        self.assertEqual(g["Boa Vista (São Vicente)"], {"asa"})
        self.assertEqual(g["Centro (Serra Negra)"], {"cristo"})
        self.assertEqual(g["Centro (Vinhedo)"], {"vinhedo"})
        self.assertEqual(g["Jundiaí"], {"jahpi"})
        self.assertEqual(g["Paulo Lopes"], {"sem-cidade"})

    def test_hourly_igual_ao_pipeline(self):
        self.assertEqual(_grupos(self.hourly, "supabase_id"), _grupos(self.pipeline, "supabase_id"))

    def test_clima_sem_favorito_igual_ao_pipeline(self):
        self.assertEqual(_grupos(self.sem_fav, "id"), _grupos(self.pipeline, "supabase_id"))


if __name__ == "__main__":
    unittest.main()
