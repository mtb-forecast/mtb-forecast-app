"""Coerência do texto_dinamico com a aderência e o veredicto — sem rede.

Caso real (25/12/2026, e-Trilha do Paredão): veredicto gravado MELHOR ESPERAR e texto
"o grip tá perfeito e o drop tá liberado, pode descer tranquilo". Causas:
  1. a narrativa era gerada antes dos overrides (chuva futura, vento futuro, relato);
  2. o prompt dizia "NÃO — solo saturado" quando acumulo_ef >= limiar_descanso, outra escala
     que a da aderência (GRIP PERFEITO com 1.88mm, limiar 1.4, grip até 2.1).

Rodar:  python -m unittest discover -s tests -v
"""

import importlib.util
import inspect
import itertools
import sys
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
_spec = importlib.util.spec_from_file_location("mtb_forecast", RAIZ / "mtb-forecast.py")
mf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mf)

TEXTO_PAREDAO = (
    "Choveu 3.6mm entre ontem e hoje, mas a maior parte já escoou — no solo ainda tem uns "
    "1.88mm de umidade, e a última chuva foi há 9h. Essa mata fechada segura bem a umidade, "
    "então a trilha demora mais pra secar. Agora o grip tá perfeito e o drop tá liberado, "
    "pode descer tranquilo. Mas fica de olho: vem chuva por aí, com pico de 5.2mm nas próximas 48h"
)

STATUS = ["SECO", "GRIP PERFEITO", "BOA ADERÊNCIA - ÚMIDO", "BAIXA ADERÊNCIA"]
VEREDICTOS = ["DROP LIBERADO", "DROP LIBERADO - Veja os alertas", "MELHOR ESPERAR"]


def _r(status="GRIP PERFEITO", v48="DROP LIBERADO", v12="DROP LIBERADO", **kw):
    """Contexto da narrativa no formato do pipeline (dicts do veredicto())."""
    r = {
        "chuva_solo_48h": 3.6, "chuva_bruta_mm": 3.6, "acumulo_ef": 1.88,
        "ultima_chuva_h": 9, "meia_vida_h": 40, "limiar_descanso": 1.4, "pico_3h": 5.2,
        "trail_name": "Trilha Teste", "bioma": "Mata Atlântica", "estimativa_secagem": "já está em boa aderência agora",
        "aderencia": {"status": status},
        "aderencia_futura": {"status": status, "label": "24h"},
        "veredicto": {"texto": v48, "motivo": "aderência boa, tempestade prevista amanhã — rajadas de até 55 km/h"},
        "veredicto_12h": {"veredicto": {"texto": v12, "motivo": "aderência boa"}, "rain": 0},
        "fds": {},
    }
    r.update(kw)
    return r


class TestPrompt(unittest.TestCase):
    def test_grip_acima_do_limiar_de_descanso_nao_vira_saturado(self):
        """O caso que gerou a frase 'solo saturado' com GRIP PERFEITO."""
        p = mf._build_narrativa_prompt(_r())
        self.assertNotIn("NÃO — solo saturado", p)
        self.assertNotIn("Solo descansado", p)
        self.assertIn("grip ótimo", p)

    def test_veredicto_do_prompt_e_o_pior_entre_12h_e_48h(self):
        p = mf._build_narrativa_prompt(_r(v48="MELHOR ESPERAR", v12="DROP LIBERADO"))
        self.assertIn("VEREDICTO MOSTRADO NO APP: MELHOR ESPERAR", p)
        self.assertIn("recomende ESPERAR", p)
        self.assertNotIn("Veredicto 12h: DROP LIBERADO", p)
        p = mf._build_narrativa_prompt(_r(v48="DROP LIBERADO", v12="MELHOR ESPERAR"))
        self.assertIn("VEREDICTO MOSTRADO NO APP: MELHOR ESPERAR", p)

    def test_prompt_leva_o_motivo_do_veredicto(self):
        p = mf._build_narrativa_prompt(_r(v48="MELHOR ESPERAR"))
        self.assertIn("rajadas de até 55 km/h", p)

    def test_veredicto_exibido_igual_ao_frontend(self):
        """Mesma regra de selecionarVeredicto (lib/veredicto.ts)."""
        casos = [
            ("DROP LIBERADO", "DROP LIBERADO - Veja os alertas", "DROP LIBERADO - Veja os alertas"),
            ("MELHOR ESPERAR", "DROP LIBERADO", "MELHOR ESPERAR"),
            ("DROP LIBERADO", "", "DROP LIBERADO"),
            ("", "DROP LIBERADO - Veja os alertas", "DROP LIBERADO - Veja os alertas"),
        ]
        for v48, v12, esperado in casos:
            self.assertEqual(mf._veredicto_exibido(_r(v48=v48, v12=v12)), esperado, (v48, v12))


class TestContradicao(unittest.TestCase):
    def test_caso_real_paredao_e_barrado(self):
        motivo = mf._narrativa_contradiz(TEXTO_PAREDAO, _r(v48="MELHOR ESPERAR"))
        self.assertIsNotNone(motivo)
        self.assertIn("MELHOR ESPERAR", motivo)

    def test_saturado_com_grip_perfeito_e_barrado(self):
        t = "Choveu 3.6mm e o solo tá saturado, mas o grip segue bom."
        self.assertIsNotNone(mf._narrativa_contradiz(t, _r(status="GRIP PERFEITO")))
        self.assertIsNotNone(mf._narrativa_contradiz("Tem lama nas curvas.", _r(status="SECO")))

    def test_umido_com_grip_perfeito_ou_seco_e_barrado(self):
        """27/12/2026: 24 textos diziam "grip perfeito, levemente úmido". Grip perfeito é o ponto
        ideal; "úmido" faz o rider achar que a trilha não secou."""
        for t in ("O solo tá com grip perfeito, levemente úmido. Pode pedalar.",
                  "A trilha ainda está úmida em alguns trechos, mas o grip tá ótimo.",
                  "Chão um pouco molhado na mata. Pode pedalar."):
            for status in ("GRIP PERFEITO", "SECO"):
                motivo = mf._narrativa_contradiz(t, _r(status=status))
                self.assertIsNotNone(motivo, (t, status))
                self.assertIn("úmido", motivo)

    def test_umidade_e_negacao_nao_disparam_com_grip(self):
        """'umidade' (os mm no solo) não é 'úmido'; 'não está úmido' é coerente."""
        self.assertIsNone(mf._narrativa_contradiz(TEXTO_PAREDAO, _r(status="GRIP PERFEITO")))
        self.assertIsNone(mf._narrativa_contradiz(
            "Choveu 2mm, mas o solo não está úmido: grip perfeito. Pode pedalar.", _r(status="GRIP PERFEITO")))

    def test_umido_com_boa_umido_passa(self):
        self.assertIsNone(mf._narrativa_contradiz(
            "O solo ainda está úmido, atenção na tração. Dá pra pedalar, mas veja os alertas.",
            _r(status="BOA ADERÊNCIA - ÚMIDO", v48="DROP LIBERADO - Veja os alertas")))

    def test_texto_local_do_grip_nao_diz_umido(self):
        for v in VEREDICTOS:
            for bruto in (0.0, 3.6):
                r = _r(status="GRIP PERFEITO", v48=v, v12=v, chuva_bruta_mm=bruto, chuva_solo_48h=bruto)
                texto, _, _ = mf._resumo_secagem_local(r)
                self.assertIsNone(mf._narrativa_contradiz(texto, r), texto)
                self.assertNotIn("úmid", texto.lower())

    def test_prompt_do_grip_nao_chama_de_umido(self):
        p = mf._build_narrativa_prompt(_r(status="GRIP PERFEITO"))
        self.assertNotIn("levemente úmido", p)
        self.assertIn("ponto ideal", p)

    def test_grip_perfeito_com_baixa_aderencia_e_barrado(self):
        t = "Choveu bastante, mas o grip perfeito voltou."
        self.assertIsNotNone(mf._narrativa_contradiz(t, _r(status="BAIXA ADERÊNCIA", v48="MELHOR ESPERAR")))

    def test_aderencia_perfeita_com_boa_umido_e_barrado(self):
        """Caso real (Aranha/Reserva Natural Park): override de chuva rebaixou para BOA depois do texto."""
        t = "Agora a aderência tá perfeita e o drop tá liberado, pode ir tranquilo."
        self.assertIsNotNone(mf._narrativa_contradiz(
            t, _r(status="BOA ADERÊNCIA - ÚMIDO", v48="DROP LIBERADO - Veja os alertas")))

    def test_futuro_nao_dispara(self):
        """'Só deve voltar a dar boa aderência em 1 dia' com BAIXA é coerente."""
        t = ("A aderência está baixa e o veredicto é melhor esperar. A trilha só deve voltar a dar "
             "boa aderência em cerca de 1 dia e 11h.")
        self.assertIsNone(mf._narrativa_contradiz(t, _r(status="BAIXA ADERÊNCIA", v48="MELHOR ESPERAR")))

    def test_jargao_e_barrado(self):
        t = "A meia-vida de secagem desse solo é alta. Pode pedalar."
        self.assertIsNotNone(mf._narrativa_contradiz(t, _r()))

    def test_negacoes_nao_disparam(self):
        self.assertIsNone(mf._narrativa_contradiz("Sem lama nenhuma, solo firme. Pode pedalar.", _r(status="GRIP PERFEITO")))
        self.assertIsNone(mf._narrativa_contradiz(
            "O solo tá bom, mas não tá liberado hoje: melhor esperar a rajada passar.",
            _r(v48="MELHOR ESPERAR")))

    def test_textos_coerentes_passam(self):
        self.assertIsNone(mf._narrativa_contradiz(
            "Choveu 3.6mm, o grip tá ótimo, mas melhor esperar: amanhã vem rajada forte.",
            _r(v48="MELHOR ESPERAR")))
        self.assertIsNone(mf._narrativa_contradiz(
            "Choveu 30mm e ainda tem lama nos trechos baixos. Melhor esperar.",
            _r(status="BAIXA ADERÊNCIA", v48="MELHOR ESPERAR")))
        self.assertIsNone(mf._narrativa_contradiz(TEXTO_PAREDAO, _r(v48="DROP LIBERADO")))


class TestGeracao(unittest.TestCase):
    def setUp(self):
        mock.patch.object(mf, "_log_api").start()
        self.addCleanup(mock.patch.stopall)

    def test_texto_contraditorio_da_llm_vira_texto_local_coerente(self):
        r = _r(v48="MELHOR ESPERAR")
        with mock.patch.object(mf, "_narrativa_providers", return_value=(TEXTO_PAREDAO, "#16a34a", "#f0fdf4")):
            texto, cor, _ = mf._gerar_narrativa_claude(r)
        self.assertNotEqual(texto, TEXTO_PAREDAO)
        self.assertIsNone(mf._narrativa_contradiz(texto, r))
        self.assertIn("esperar", texto.lower())
        self.assertEqual(cor, "#dc2626")

    def test_texto_coerente_da_llm_e_mantido(self):
        r = _r(v48="DROP LIBERADO", v12="DROP LIBERADO")
        with mock.patch.object(mf, "_narrativa_providers", return_value=(TEXTO_PAREDAO, "c", "b")):
            self.assertEqual(mf._gerar_narrativa_claude(r), (TEXTO_PAREDAO, "c", "b"))


class TestTextoLocal(unittest.TestCase):
    def test_texto_local_nunca_contradiz_os_dados(self):
        """Todas as combinações de aderência × veredicto × chuva × previsão."""
        for status, v48, bruto, ef, pico in itertools.product(
                STATUS, VEREDICTOS, (0.0, 0.3, 5.0, 31.4), (0.0, 1.88, 9.0), (0.0, 5.2)):
            r = _r(status=status, v48=v48, v12="DROP LIBERADO", chuva_bruta_mm=bruto,
                   chuva_solo_48h=bruto, acumulo_ef=ef, pico_3h=pico)
            texto, cor, _ = mf._resumo_secagem_local(r)
            caso = (status, v48, bruto, ef, pico, texto)
            self.assertIsNone(mf._narrativa_contradiz(texto, r), caso)
            self.assertIn("pedalar", texto.lower(), caso)
            if "ESPERAR" in v48:
                self.assertEqual(cor, "#dc2626", caso)
                self.assertIn("esperar", texto.lower(), caso)
            else:
                self.assertNotEqual(cor, "#dc2626", caso)

    def test_sem_chuva_nao_diz_condicao_ideal_com_veredicto_de_espera(self):
        r = _r(status="SECO", v48="MELHOR ESPERAR", chuva_bruta_mm=0.0, chuva_solo_48h=0.0, pico_3h=0)
        texto, _, _ = mf._resumo_secagem_local(r)
        self.assertNotIn("ideal", texto)
        self.assertIn("melhor esperar", texto)


class TestOrdemNoPipeline(unittest.TestCase):
    """A narrativa tem de ver o veredicto/aderência FINAIS (depois dos overrides)."""

    def setUp(self):
        mock.patch.object(mf, "_log_api").start()
        self.capturado = {}

        def fake_providers(r):
            self.capturado.update(r)
            return ("Agora o grip tá perfeito e o drop tá liberado, pode descer tranquilo.", "c", "b")
        mock.patch.object(mf, "_narrativa_providers", side_effect=fake_providers).start()
        self.addCleanup(mock.patch.stopall)

    def _dados(self, **kw):
        d = {
            "name": "Trilha Teste",
            "_narrativa_ctx": {k: v for k, v in _r().items()
                               if k not in ("aderencia", "aderencia_futura", "veredicto", "veredicto_12h", "fds")},
            "aderencia": {"status": "GRIP PERFEITO", "desc": ""},
            "aderencia_futura": None,
            "veredicto": {"texto": "DROP LIBERADO", "motivo": "aderência boa", "risco": 1},
            "veredicto_12h": {"veredicto": {"texto": "DROP LIBERADO"}, "rain": 0},
            "previsao_24h": [],
            "fds": {"d1": {"rajada": 0}, "d2": {"rajada": 0}, "d3": {"rajada": 0}},
            "solo_type_raw": "terra", "trail_type": "natural",
        }
        d.update(kw)
        return d

    def test_esperar_por_chuva_nas_12h_chega_na_narrativa(self):
        d = self._dados(veredicto_12h={"veredicto": {"texto": "DROP LIBERADO"}, "rain": 25.0})
        d = mf._aplicar_override_chuva_futura(d)
        d = mf.finalizar_narrativa(d)
        self.assertEqual(self.capturado["veredicto"]["texto"], "MELHOR ESPERAR")
        texto = d["veredicto"]["texto_dinamico"]
        self.assertNotIn("liberado", texto.lower())
        self.assertIn("esperar", texto.lower())
        self.assertEqual(d["resumo_secagem_frase"], texto)
        self.assertNotIn("_narrativa_ctx", d)

    def test_override_de_chuva_chega_no_texto_sem_mudar_o_solo(self):
        # 27/12/2026: chuva prevista pesa no veredicto, mas não molha o solo de agora.
        d = self._dados(previsao_24h=[{"rain_mm": 5.0}, {"rain_mm": 0}],
                        veredicto_12h={"veredicto": {"texto": "DROP LIBERADO"}, "rain": 5.0})
        status_antes = d["aderencia"]["status"]
        d = mf._aplicar_override_chuva_futura(d)
        mf.finalizar_narrativa(d)
        self.assertEqual(self.capturado["aderencia"]["status"], status_antes)
        self.assertEqual(self.capturado["veredicto"]["texto"], "DROP LIBERADO - Veja os alertas")

    def test_sufixo_nao_entra_com_esperar(self):
        """27/12/2026, Mobai: "chuva chegando! — avalie as condições antes de pedalar"."""
        t = "Agora o grip tá ótimo, mas o app pede pra esperar. Segura a ansiedade — chuva chegando!"
        self.assertEqual(mf._com_sufixo_pedalar(t, 2), t)

    def test_sufixo_vira_frase_propria(self):
        self.assertEqual(mf._com_sufixo_pedalar("Grip ótimo, veja os alertas de vento!", 1),
                         "Grip ótimo, veja os alertas de vento! Avalie as condições antes de pedalar.")
        self.assertEqual(mf._com_sufixo_pedalar("Grip ótimo, veja os alertas", 1),
                         "Grip ótimo, veja os alertas. Avalie as condições antes de pedalar.")
        self.assertEqual(mf._com_sufixo_pedalar("Grip ótimo. Pode pedalar.", 0), "Grip ótimo. Pode pedalar.")
        self.assertEqual(mf._com_sufixo_pedalar("", 0), "")

    def test_loop_principal_gera_texto_depois_dos_overrides_e_antes_de_gravar(self):
        src = inspect.getsource(mf)
        i_obs = src.index("dados = ajustar_por_observacoes(dados, trail)")
        i_nar = src.index("dados = finalizar_narrativa(dados)")
        i_grv = src.index('trilha_id = gravar_supabase(trail["name"], dados)')
        self.assertLess(i_obs, i_nar)
        self.assertLess(i_nar, i_grv)

    def test_processar_trilha_nao_gera_narrativa(self):
        self.assertNotIn("_gerar_narrativa_claude(", inspect.getsource(mf.processar_trilha))


if __name__ == "__main__":
    unittest.main()
