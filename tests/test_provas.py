"""Testes das provas de Enduro e DH (importar_provas.py e post_instagram_provas.py) — sem rede,
sem banco e sem Instagram. O CSV real do calendário 2027 está em tests/fixtures/provas_2027.csv.

Rodar:  python -m unittest discover -s tests -v
"""

import importlib.util
import os
import sys
import unittest
from datetime import date, timedelta
from unittest import mock

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "scripts"))


def _carregar(nome):
    spec = importlib.util.spec_from_file_location(nome, os.path.join(RAIZ, "scripts", f"{nome}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


imp = _carregar("importar_provas")
post = _carregar("post_instagram_provas")
CSV = open(os.path.join(RAIZ, "tests", "fixtures", "provas_2027.csv"), encoding="utf-8").read()


class TestLerCsv(unittest.TestCase):
    def setUp(self):
        self.provas, self.avisos = imp.ler_csv(CSV)
        self.por_nome = {p["nome"]: p for p in self.provas}

    def test_todas_as_linhas_entram(self):
        self.assertEqual(self.avisos, [])
        self.assertEqual(len(self.provas), 36)
        self.assertEqual(sum(1 for p in self.provas if p["data_inicio"]), 25)

    def test_chaves_unicas(self):
        chaves = [p["chave"] for p in self.provas]
        self.assertEqual(len(chaves), len(set(chaves)))

    def test_modalidades(self):
        self.assertEqual(self.por_nome["Corrida do Mendanha Downhill"]["modalidade"], "Downhill + Enduro")
        self.assertEqual(self.por_nome["Flowripa Enduro Fest — 10 anos"]["modalidade"], "Enduro")

    def test_varios_instagram_separados_por_ponto_e_virgula(self):
        uci = next(p for p in self.provas if p["nome"].startswith("UCI Continental"))
        self.assertEqual(uci["instagram"], ["copacimtb", "copaci_cycling", "uci_cycling"])

    def test_organizador_com_arroba_nao_vira_nome(self):
        self.assertIsNone(self.por_nome["Corrida do Mendanha Downhill"]["organizador"])
        self.assertEqual(self.por_nome["Corrida do Mendanha Downhill"]["instagram"], ["corridadomendanha"])

    def test_sem_data_fica_sem_data(self):
        p = self.por_nome["Copa RS de Downhill — 1ª etapa"]
        self.assertIsNone(p["data_inicio"])
        self.assertIsNone(p["data_fim"])
        self.assertEqual(p["data_texto"], "Junho 2027 · dia a confirmar")

    def test_uf_invalida_vira_nula(self):
        self.assertIsNone(self.por_nome["Liga Brasileira de Downhill — Etapa do Saracura (adiada)"]["uf"])

    def test_data_fim_antes_do_inicio_vira_aviso(self):
        cab = CSV.splitlines()[0]
        provas, avisos = imp.ler_csv(cab + "\nX;Downhill;2027-02-10;2027-02-09;;Lages;SC;;;;;;;;;;\n")
        self.assertEqual(provas[0]["data_fim"], "2027-02-10")
        self.assertEqual(len(avisos), 1)

    def test_modalidade_desconhecida_vira_aviso(self):
        cab = CSV.splitlines()[0]
        provas, avisos = imp.ler_csv(cab + "\nX;XCO;2027-02-10;2027-02-10;;Lages;SC;;;;;;;;;;\n")
        self.assertEqual(provas, [])
        self.assertIn("modalidade desconhecida", avisos[0])


class TestDesafioBrou(unittest.TestCase):
    """Etapas do Desafio Brou 2027 (modalidade Mountain Bike, calendário do @desafiobrou)."""

    def setUp(self):
        texto = open(os.path.join(RAIZ, "tests", "fixtures", "provas_desafio_brou_2027.csv"), encoding="utf-8").read()
        self.provas, self.avisos = imp.ler_csv(texto)

    def test_sete_etapas_mountain_bike(self):
        self.assertEqual(self.avisos, [])
        self.assertEqual(len(self.provas), 7)
        self.assertTrue(all(p["modalidade"] == "Mountain Bike" for p in self.provas))
        self.assertTrue(all(p["instagram"] == ["desafiobrou"] for p in self.provas))

    def test_chaves_nao_colidem_com_o_calendario(self):
        chaves = {p["chave"] for p in imp.ler_csv(CSV)[0]}
        self.assertFalse(chaves & {p["chave"] for p in self.provas})

    def test_local_a_definir_nao_geocodifica(self):
        sem_local = [p for p in self.provas if not imp.cidade_unica(p["cidade"] or "", p["uf"] or "")]
        self.assertEqual(len(sem_local), 2)

    def test_apelidos_da_modalidade(self):
        for nome in ("Mountain Bike", "MTB", "xcm"):
            self.assertEqual(imp.MODALIDADES[imp.sem_acento(nome)], "Mountain Bike")


class TestAuxiliares(unittest.TestCase):
    def test_usernames(self):
        self.assertEqual(imp.usernames("@a.b ; @c_d"), ["a.b", "c_d"])
        self.assertEqual(imp.usernames("@x ; @X"), ["x"])
        self.assertEqual(imp.usernames(""), [])
        self.assertEqual(imp.usernames("não é @conta-válida"), [])

    def test_cidade_unica(self):
        self.assertTrue(imp.cidade_unica("Três Coroas", "RS"))
        self.assertFalse(imp.cidade_unica("A definir", "SP"))
        self.assertFalse(imp.cidade_unica("SP · MG · RJ", "SP"))
        self.assertFalse(imp.cidade_unica("SP e MG (2026)", "SP"))
        self.assertFalse(imp.cidade_unica("Goiânia", "—"))

    def test_geocoding_escolhe_a_uf_certa(self):
        resultados = [
            {"name": "Cordeiro", "admin1": "Bahia", "latitude": -12.0, "longitude": -38.0},
            {"name": "Cordeiro", "admin1": "Rio de Janeiro", "latitude": -22.03, "longitude": -42.36},
        ]
        self.assertEqual(imp.escolher_resultado_om(resultados, "Cordeiro", "RJ"), (-22.03, -42.36))
        self.assertIsNone(imp.escolher_resultado_om(resultados, "Cordeiro", "SC"))


def prova(i, ini, fim=None, lat=-29.0, ativo=True):
    return {"id": f"p{i}", "nome": f"Prova {i}", "data_inicio": ini, "data_fim": fim or ini,
            "lat": lat, "lon": -51.0 if lat is not None else None, "instagram": ["org"], "ativo": ativo}


SEG = date(2027, 1, 4)  # segunda-feira


class TestPlanejar(unittest.TestCase):
    def tipos(self, plano):
        return [(s["prova"]["id"], s["tipo"], s["data_ref"]) for s in plano]

    def test_contagem_so_na_segunda_e_ate_6_semanas(self):
        provas = [prova(1, SEG + timedelta(days=42)), prova(2, SEG + timedelta(days=43)), prova(3, SEG + timedelta(days=10))]
        self.assertEqual(self.tipos(post.planejar(provas, SEG, set())),
                         [("p3", "semana", "2027-01-04"), ("p1", "semana", "2027-01-04")])
        self.assertEqual(post.planejar(provas, SEG + timedelta(days=1), set()), [])  # terça

    def test_semana_da_prova_e_do_clima_nao_da_contagem(self):
        # Prova na quinta: segunda está a 3 dias, já é janela de clima
        p = prova(1, SEG + timedelta(days=3))
        self.assertEqual(self.tipos(post.planejar([p], SEG, set())), [("p1", "clima", "2027-01-04")])

    def test_clima_um_por_dia_de_3_dias_antes_ate_o_ultimo_dia(self):
        ini = date(2027, 3, 6)
        p = prova(1, ini, ini + timedelta(days=1))
        dias = [ini + timedelta(days=n) for n in range(-5, 4)]
        com_clima = [d for d in dias if any(s["tipo"] == "clima" for s in post.planejar([p], d, set()))]
        self.assertEqual(com_clima, [ini + timedelta(days=n) for n in (-3, -2, -1, 0, 1)])

    def test_prova_sem_coordenada_nao_tem_clima_mas_tem_contagem(self):
        p = prova(1, SEG + timedelta(days=14), lat=None)
        self.assertEqual(self.tipos(post.planejar([p], SEG, set())), [("p1", "semana", "2027-01-04")])
        self.assertEqual(post.planejar([p], SEG + timedelta(days=12), set()), [])

    def test_nao_repete_o_que_ja_saiu(self):
        p = prova(1, SEG + timedelta(days=2))
        self.assertEqual(post.planejar([p], SEG, {("p1", "clima", "2027-01-04")}), [])

    def test_desligada_e_sem_data_nao_postam(self):
        provas = [prova(1, SEG + timedelta(days=2), ativo=False), {**prova(2, None), "data_inicio": None}]
        self.assertEqual(post.planejar(provas, SEG, set()), [])

    def test_prova_que_ja_passou_nao_posta(self):
        self.assertEqual(post.planejar([prova(1, SEG - timedelta(days=1))], SEG, set()), [])

    def test_clima_antes_da_contagem_e_teto_por_rodada(self):
        provas = [prova(i, SEG + timedelta(days=7 + i)) for i in range(20)] + [prova(99, SEG + timedelta(days=1))]
        plano = post.planejar(provas, SEG, set())
        self.assertEqual(plano[0]["tipo"], "clima")
        self.assertEqual(len(plano), post.MAX_POR_RODADA)

    def test_calendario_real_tem_no_maximo_6_contagens_por_segunda(self):
        provas, _ = imp.ler_csv(CSV)
        for i, p in enumerate(provas):
            p.update({"id": f"r{i}", "lat": -20.0, "lon": -45.0, "ativo": True})
        d, pior = date(2027, 1, 4), 0
        while d.year == 2027:
            pior = max(pior, sum(1 for s in post.planejar(provas, d, set()) if s["tipo"] == "semana"))
            d += timedelta(days=7)
        self.assertLessEqual(pior, 6)  # 6 na segunda 25/01/2027


class TestPostar(unittest.TestCase):
    def test_marcacao_recusada_publica_sem_marcar(self):
        with mock.patch.object(post.ig, "warmup", return_value=True), \
             mock.patch.object(post.ig, "publicar_imagem", side_effect=[None, "m1"]) as pub:
            self.assertEqual(post._postar("http://x", ["org"]), ("m1", []))
        self.assertEqual(pub.call_args_list[0].kwargs["user_tags"], ["org"])
        self.assertNotIn("user_tags", pub.call_args_list[1].kwargs)

    def test_marcacao_aceita(self):
        with mock.patch.object(post.ig, "warmup", return_value=True), \
             mock.patch.object(post.ig, "publicar_imagem", return_value="m2") as pub:
            self.assertEqual(post._postar("http://x", ["org"]), ("m2", ["org"]))
        self.assertEqual(pub.call_count, 1)

    def test_imagem_que_falha_nao_publica(self):
        with mock.patch.object(post.ig, "warmup", return_value=False), \
             mock.patch.object(post.ig, "publicar_imagem") as pub:
            self.assertEqual(post._postar("http://x", ["org"]), (None, []))
        pub.assert_not_called()

    def test_url_da_imagem(self):
        self.assertTrue(post.url_story("abc", "clima", date(2027, 3, 4)).endswith(
            "/api/og/instagram/prova?id=abc&tipo=clima&hoje=2027-03-04"))


if __name__ == "__main__":
    unittest.main()
