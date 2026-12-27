"""Testes de scripts/auditoria_diaria.py — sem rede."""

import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import auditoria_diaria as a  # noqa: E402

AGORA = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)   # 09h BRT


def cond(tid="t1", ad="GRIP PERFEITO", v="DROP LIBERADO", v12=None, texto="Trilha no ponto, bora.",
         horas=3, ultima=40.0, dj=None):
    ref = (AGORA - timedelta(hours=horas)).isoformat()
    return {"trilha_id": tid, "aderencia_status": ad, "veredicto": v, "veredicto_12h": v12,
            "texto_dinamico": texto, "ultima_chuva_h": ultima, "historico_atualizado_em": ref,
            "gerado_em": ref, "dados_json": dj}


def titulos(achados):
    return [x["titulo"] for x in achados]


class TestCondicoes(unittest.TestCase):
    def test_tudo_coerente(self):
        self.assertEqual(a.checar_condicoes([cond()], {"t1": "Mobai"}, AGORA), [])

    def test_veredicto_12h_em_sem_favorito(self):
        r = a.checar_condicoes([cond(ad="SEM FAVORITO", v12="MELHOR ESPERAR")], {"t1": "X"}, AGORA)
        self.assertEqual(r[0]["nivel"], a.VERMELHO)
        self.assertIn("SEM FAVORITO", r[0]["titulo"])

    def test_sem_favorito_com_texto_padrao_nao_conta(self):
        txt = "Favorite esta trilha para gerar as condições"
        self.assertEqual(a.checar_condicoes([cond(ad="SEM FAVORITO", v=txt, v12=txt)], {}, AGORA), [])

    def test_report_velho(self):
        r = a.checar_condicoes([cond(horas=30)], {}, AGORA)
        self.assertIn("Report do pipeline desatualizado", titulos(r))

    def test_texto_libera_com_esperar_no_12h(self):
        c = cond(v="DROP LIBERADO", v12="MELHOR ESPERAR", texto="Grip perfeito, drop liberado!")
        r = a.checar_condicoes([c], {}, AGORA)
        self.assertIn("Texto libera a trilha com veredicto de esperar", titulos(r))

    def test_umido_com_grip(self):
        r = a.checar_condicoes([cond(texto="Grip perfeito, levemente úmido.")], {}, AGORA)
        self.assertIn("Texto chama de úmido um solo seco/grip perfeito", titulos(r))

    def test_umidade_nao_conta(self):
        r = a.checar_condicoes([cond(texto="A umidade do ar está alta, mas o solo está no ponto.")], {}, AGORA)
        self.assertEqual(r, [])

    def test_umido_com_aderencia_umida_e_coerente(self):
        r = a.checar_condicoes([cond(ad="BOA ADERÊNCIA - ÚMIDO", texto="Solo úmido.")], {}, AGORA)
        self.assertEqual(r, [])

    def test_lag_aceito_sem_confirmacao(self):
        dj = json.dumps({"chuva_confirmacao": {"lag": "aceito", "ow_ceu_mm": 17.7, "om_ceu_mm": 0.0,
                                                "metar": {"estado": "sem_dado"}}})
        r = a.checar_condicoes([cond(dj=dj)], {}, AGORA)
        self.assertIn("Chuva do OWM aceita sem METAR e com o modelo em zero", titulos(r))

    def test_lag_aceito_com_metar_ok(self):
        dj = json.dumps({"chuva_confirmacao": {"lag": "aceito", "om_ceu_mm": 0.0, "metar": {"estado": "chuva"}}})
        self.assertEqual(a.checar_condicoes([cond(dj=dj)], {}, AGORA), [])

    def test_distribuicao_esperar(self):
        rows = [cond(tid=f"t{i}", ad="BAIXA ADERÊNCIA", v="MELHOR ESPERAR", texto="Melhor esperar secar.")
                for i in range(8)] + [cond(tid=f"u{i}") for i in range(4)]
        self.assertIn("Muitas trilhas em MELHOR ESPERAR", titulos(a.checar_condicoes(rows, {}, AGORA)))

    def test_distribuicao_ignora_poucas_trilhas(self):
        rows = [cond(tid=f"t{i}", ad="BAIXA ADERÊNCIA", v="MELHOR ESPERAR", texto="Melhor esperar.") for i in range(3)]
        self.assertEqual(a.checar_condicoes(rows, {}, AGORA), [])


class TestOutras(unittest.TestCase):
    def test_falhas_api(self):
        rows = [{"api_name": "resend", "endpoint": "emails", "chamadas": 358, "falhas": 75},
                {"api_name": "openweathermap", "endpoint": "onecall", "chamadas": 416, "falhas": 2}]
        r = a.checar_falhas_api(rows)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]["exemplos"], ["resend/emails: 75 falhas em 358 chamadas (21%)"])

    def test_posts(self):
        hoje = (AGORA - timedelta(hours=2)).isoformat()
        self.assertEqual(a.checar_posts(hoje, hoje, AGORA), [])
        ontem = (AGORA - timedelta(days=1)).isoformat()
        velha = (AGORA - timedelta(days=4)).isoformat()
        self.assertEqual(len(a.checar_posts(ontem, velha, AGORA)), 2)

    def test_provas(self):
        rows = [{"nome": "DH A", "cidade": "X", "data_inicio": "2027-01-20", "lat": None, "lon": None},
                {"nome": "DH B", "cidade": "Y", "data_inicio": "2027-06-20", "lat": None, "lon": None},
                {"nome": "DH C", "cidade": "Z", "data_inicio": "2027-01-10", "lat": -23.0, "lon": -46.0}]
        r = a.checar_provas(rows, AGORA)
        self.assertEqual(r[0]["total_exemplos"], 1)

    def test_workflows(self):
        runs = [{"name": "Hourly", "conclusion": "failure"}, {"name": "Hourly", "conclusion": "failure"},
                {"name": "Agent", "conclusion": "success"}]
        self.assertEqual(a.checar_workflows(runs)[0]["exemplos"], ["Hourly: 2x"])


class TestRelatorio(unittest.TestCase):
    def test_verde(self):
        r = a.montar_relatorio([], None, AGORA, 30)
        self.assertTrue(r["assunto"].startswith("🟢"))
        self.assertIn("Status: 🟢 tudo coerente", r["mensagem"])
        self.assertIn("O que fazer:", r["mensagem"])

    def test_vermelho_usa_resumo_local_sem_claude(self):
        ach = [a.achado(a.AMARELO, "B", "aviso", "d"), a.achado(a.VERMELHO, "A", "grave", "d", ["x"] * 7)]
        r = a.montar_relatorio(ach, None, AGORA, 30)
        self.assertTrue(r["assunto"].startswith("🔴"))
        self.assertIn("1. grave (A)", r["mensagem"])
        self.assertIn("e mais 2", r["mensagem"])
        self.assertIn("lista automática", r["mensagem"])

    def test_texto_claude(self):
        resp = {"stop_reason": "end_turn", "content": [{"type": "thinking", "thinking": ""},
                                                       {"type": "text", "text": "1. Fazer X."}]}
        self.assertEqual(a.extrair_texto_claude(resp), "1. Fazer X.")
        self.assertIsNone(a.extrair_texto_claude({"stop_reason": "refusal", "content": []}))

    def test_sem_chave_nao_chama(self):
        self.assertEqual(a.resumir_com_claude([a.achado(a.AMARELO, "A", "t", "d")], ""),
                         (None, "ANTHROPIC_API_KEY ausente"))

    def test_motivo_sem_credito(self):
        corpo = (b'{"type":"error","error":{"type":"invalid_request_error","message":'
                 b'"Your credit balance is too low to access the Anthropic API."}}')
        self.assertIn("sem crédito", a.motivo_erro_claude(400, corpo))
        self.assertIn("inválida", a.motivo_erro_claude(401, b"{}"))
        self.assertIn("fora do ar", a.motivo_erro_claude(529, b"{}"))

    def test_relatorio_mostra_motivo(self):
        ach = [a.achado(a.AMARELO, "A", "t", "d")]
        r = a.montar_relatorio(ach, None, AGORA, 30, "sem crédito na API")
        self.assertIn("Claude indisponível: sem crédito na API", r["mensagem"])
        self.assertIn("Resumo feito por: Claude\n", a.montar_relatorio(ach, "1. X", AGORA, 30)["mensagem"])


if __name__ == "__main__":
    unittest.main()
