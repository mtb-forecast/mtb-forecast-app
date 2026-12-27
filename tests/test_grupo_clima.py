"""Grupos de clima por distância (mtb_grupo_clima) nos quatro scripts — sem rede.

Casos reais de 27/12/2026:
- "Boa Vista" juntava a Asa Racing (São Vicente) com a DH42 (Mairiporã), a 72 km, porque o
  grupo era o nome do bairro.
- Na Cantareira, trilhas a menos de 1 km em bairros diferentes tinham pontos de previsão
  diferentes: Hopi Hari em grip perfeito e Trilha dos Macacos 2026 (770 m) em baixa aderência.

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

import mtb_grupo_clima as gc  # noqa: E402


def _carregar(nome, arquivo):
    spec = importlib.util.spec_from_file_location(nome, RAIZ / arquivo)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mf = _carregar("mtb_forecast_grupo", "mtb-forecast.py")
fo = _carregar("mtb_forecast_only_grupo", "mtb-forecast-only.py")
csf = _carregar("clima_sem_favorito_grupo", "scripts/clima_sem_favorito.py")
ar = _carregar("alertas_risco_grupo", "scripts/alertas_risco.py")

# Coordenadas reais (27/12/2026) da Cantareira, de São Vicente e de Jundiaí/Cabreúva.
CANTAREIRA = {
    "hopi-hari":   (-23.396619, -46.600911),
    "macacos-26":  (-23.399212, -46.607863),
    "narnia":      (-23.403046, -46.61165),
    "macacos":     (-23.41284, -46.621071),
    "volta":       (-23.425267, -46.619775),
    "vaca":        (-23.373024, -46.599271),
    "rali":        (-23.372777, -46.614021),
    "pinheirinho": (-23.359267, -46.623793),
    "dh42-1":      (-23.354024, -46.58533),
    "dh42-2":      (-23.354019, -46.58496),
}
OUTRAS = {
    "asa":       (-23.96417, -46.362148),   # São Vicente, litoral (era "Boa Vista" com a DH42)
    "jahpi":     (-23.279646, -46.954417),  # Jundiaí
    "pe-grande": (-23.271564, -46.958223),  # Cabreúva, a ~1 km
}
TODAS = [{"id": k, "lat": v[0], "lon": v[1]} for k, v in {**CANTAREIRA, **OUTRAS}.items()]


def _grupos(trilhas, campo_id="id"):
    g = {}
    for t in trilhas:
        g.setdefault(t["local_key"], set()).add(t[campo_id])
    return sorted(sorted(x) for x in g.values())


class TestAgrupar(unittest.TestCase):
    def setUp(self):
        self.g = gc.agrupar(TODAS)

    def test_vizinhas_da_cantareira_juntas(self):
        for a, b in [("hopi-hari", "macacos-26"), ("macacos-26", "narnia"), ("dh42-1", "dh42-2"),
                     ("vaca", "rali"), ("rali", "pinheirinho"), ("macacos", "volta")]:
            self.assertEqual(self.g[a]["chave"], self.g[b]["chave"], (a, b))

    def test_dh42_e_trilha_da_vaca_separadas(self):
        """2.5 km: acima da ligação de 2 km."""
        self.assertNotEqual(self.g["dh42-1"]["chave"], self.g["vaca"]["chave"])

    def test_cidades_diferentes_vizinhas_juntas(self):
        self.assertEqual(self.g["jahpi"]["chave"], self.g["pe-grande"]["chave"])

    def test_asa_racing_longe_da_dh42(self):
        self.assertNotEqual(self.g["asa"]["chave"], self.g["dh42-1"]["chave"])
        self.assertEqual((self.g["asa"]["lat"], self.g["asa"]["lon"]), (-23.9642, -46.3621))

    def test_toda_trilha_a_ate_2_km_de_outra_fica_no_mesmo_grupo(self):
        for a in TODAS:
            for b in TODAS:
                if gc.distancia_km(a["lat"], a["lon"], b["lat"], b["lon"]) <= gc.LIGACAO_KM:
                    self.assertEqual(self.g[a["id"]]["chave"], self.g[b["id"]]["chave"])

    def test_ponto_perto_de_toda_trilha_do_grupo(self):
        for t in TODAS:
            g = self.g[t["id"]]
            self.assertLessEqual(gc.distancia_km(t["lat"], t["lon"], g["lat"], g["lon"]), 3.0, t["id"])

    def test_nao_depende_da_ordem(self):
        self.assertEqual(gc.agrupar(TODAS), gc.agrupar(list(reversed(TODAS))))

    def test_trava_divide_fileira_longa(self):
        """Fileira de trilhas a cada 1.5 km encadearia sem fim; a trava corta em até 6 km."""
        fileira = [{"id": str(i), "lat": -23.0 - i * 1.5 / 111.2, "lon": -46.0} for i in range(20)]
        g = gc.agrupar(fileira)
        for chave in {x["chave"] for x in g.values()}:
            membros = [t for t in fileira if g[t["id"]]["chave"] == chave]
            for a in membros:
                for b in membros:
                    self.assertLessEqual(gc.distancia_km(a["lat"], a["lon"], b["lat"], b["lon"]),
                                         gc.DIAMETRO_MAX_KM + 1e-6)
        self.assertGreater(len({x["chave"] for x in g.values()}), 1)

    def test_sem_coordenada_fica_de_fora(self):
        self.assertEqual(gc.agrupar([{"id": "x", "lat": None, "lon": None}]), {})


class TestAplicar(unittest.TestCase):
    def test_agrupa_com_todas_mesmo_processando_poucas(self):
        """O pipeline processa só as favoritas, mas o grupo sai igual ao do Hourly."""
        favs = [{"supabase_id": "hopi-hari", "lat": CANTAREIRA["hopi-hari"][0], "lon": CANTAREIRA["hopi-hari"][1]},
                {"supabase_id": "volta", "lat": CANTAREIRA["volta"][0], "lon": CANTAREIRA["volta"][1]}]
        gc.aplicar(favs, TODAS, campo_id="supabase_id")
        g = gc.agrupar(TODAS)
        self.assertEqual(favs[0]["local_key"], g["hopi-hari"]["chave"])
        self.assertEqual(favs[0]["local_key"], favs[1]["local_key"])  # ligadas via Narnia e Macacos
        self.assertEqual((favs[0]["clima_lat"], favs[0]["clima_lon"]), (g["hopi-hari"]["lat"], g["hopi-hari"]["lon"]))

    def test_trilha_fora_de_todas_ganha_grupo_proprio(self):
        nova = [{"id": "nova", "lat": -10.0, "lon": -50.0}]
        gc.aplicar(nova, TODAS)
        self.assertEqual((nova[0]["clima_lat"], nova[0]["clima_lon"]), (-10.0, -50.0))

    def test_coord_clima_sem_grupo_usa_a_propria(self):
        self.assertEqual(gc.coord_clima({"lat": -1.0, "lon": -2.0}), (-1.0, -2.0))


class _Resp:
    def __init__(self, dados):
        self._b = json.dumps(dados).encode()

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


LINHAS = [{"id": t["id"], "name": t["id"], "lat": t["lat"], "lon": t["lon"],
           "solo_type": "terra", "exposicao": "parcial", "altitude_m": 800, "trail_type": "natural",
           "regiao": "SP", "localidades": {"cidade": "X", "localidade": "Y"}} for t in TODAS]


class TestQuatroScriptsAgrupamIgual(unittest.TestCase):
    def test_pipeline_hourly_sem_favorito_e_calor(self):
        favs = {"hopi-hari", "vaca", "asa", "jahpi"}

        def fake_urlopen(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else req
            if "select=id,lat,lon" in url:
                return _Resp([{"id": t["id"], "lat": t["lat"], "lon": t["lon"]} for t in TODAS])
            return _Resp([l for l in LINHAS if l["id"] in favs])

        with mock.patch.object(mf, "SUPABASE_KEY", "k"), \
             mock.patch.object(mf, "SUPABASE_URL", "https://x.supabase.co"), \
             mock.patch.object(mf.urllib.request, "urlopen", side_effect=fake_urlopen):
            pipeline = mf._carregar_trilhas_supabase(ids=favs)
        with mock.patch.object(fo, "_sb_get", return_value=LINHAS):
            hourly = fo.load_trails()
        with mock.patch.object(csf, "_sb_get", return_value=LINHAS):
            sem_fav = csf.carregar_trilhas()

        chave_h = {t["supabase_id"]: t["local_key"] for t in hourly}
        chave_s = {t["id"]: t["local_key"] for t in sem_fav}
        ponto_h = {t["supabase_id"]: (t["clima_lat"], t["clima_lon"]) for t in hourly}
        for t in pipeline:
            self.assertEqual(t["local_key"], chave_h[t["supabase_id"]])
            self.assertEqual((t["clima_lat"], t["clima_lon"]), ponto_h[t["supabase_id"]])
        self.assertEqual(chave_s, chave_h)
        self.assertEqual(_grupos(hourly, "supabase_id"), _grupos(sem_fav))

        calor = ar.pontos_de_calor([t for t in TODAS if t["id"] in favs], TODAS)
        for tid, ponto in calor.items():
            self.assertEqual(ponto, tuple(round(x, 3) for x in ponto_h[tid]))

    def test_pipeline_sem_lista_de_todas_agrupa_as_favoritas(self):
        def fake_urlopen(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else req
            if "select=id,lat,lon" in url:
                raise OSError("fora do ar")
            return _Resp(LINHAS[:2])

        with mock.patch.object(mf, "SUPABASE_KEY", "k"), \
             mock.patch.object(mf, "SUPABASE_URL", "https://x.supabase.co"), \
             mock.patch.object(mf.urllib.request, "urlopen", side_effect=fake_urlopen):
            trilhas = mf._carregar_trilhas_supabase(ids={"hopi-hari", "macacos-26"})
        self.assertTrue(all(t["local_key"] for t in trilhas))


class TestUrlsUsamOPontoDoGrupo(unittest.TestCase):
    def test_onecall_e_open_meteo_no_ponto_do_grupo(self):
        trail = {"name": "T", "lat": -23.0, "lon": -46.0, "local_key": None,
                 "clima_lat": -23.0123, "clima_lon": -46.0456}
        urls = []

        def fake(req, timeout=None, **kw):
            urls.append(req.full_url if hasattr(req, "full_url") else req)
            raise OSError("sem rede")

        with mock.patch.object(mf.urllib.request, "urlopen", side_effect=fake), \
             mock.patch.object(mf, "OPENWEATHER_KEY", "k"), \
             mock.patch.object(mf, "_OM_INDISPONIVEL", False):
            try:
                mf.fetch_openmeteo(trail)
            except Exception:
                pass
        self.assertTrue(urls)
        self.assertTrue(all("-23.0123" in u and "-46.0456" in u for u in urls), urls)


if __name__ == "__main__":
    unittest.main()
