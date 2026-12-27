"""Testes do scripts/check_apis.py — sem rede.

Rodar:  python -m unittest discover -s tests -v
"""

import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("check_apis", RAIZ / "scripts" / "check_apis.py")
ca = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ca)


class Base(unittest.TestCase):
    def setUp(self):
        ca.results.clear()
        ca.avisos.clear()
        self.sleep = mock.patch.object(ca.time, "sleep").start()
        self.addCleanup(mock.patch.stopall)

    def fila(self, respostas):
        """Mocka _req_uma com uma fila de (status, body, ms, err)."""
        return mock.patch.object(ca, "_req_uma", side_effect=list(respostas)).start()

    def linha(self, nome):
        return next(r for r in ca.results if r["name"] == nome)


class TestRetry(Base):
    def test_5xx_repete_ate_3(self):
        m = self.fila([(502, None, 1, None)] * 3)
        sc, _, _, _, n = ca.req("https://x")
        self.assertEqual((sc, n, m.call_count), (502, 3, 3))
        self.assertEqual([c.args[0] for c in self.sleep.call_args_list], [3, 6])

    def test_timeout_recupera(self):
        self.fila([(None, None, 1, "TimeoutError: timed out"), (200, {"a": 1}, 1, None)])
        sc, body, _, _, n = ca.req("https://x")
        self.assertEqual((sc, body, n), (200, {"a": 1}, 2))

    def test_nao_repete_401_403_429(self):
        for code in (401, 403, 429, 404):
            m = self.fila([(code, None, 1, None)])
            sc, _, _, _, n = ca.req("https://x")
            self.assertEqual((sc, n, m.call_count), (code, 1, 1), code)


class TestOpenWeather(Base):
    def test_429_nos_dois_endpoints_e_cota_esgotada_e_falha(self):
        with mock.patch.dict(os.environ, {"OPENWEATHER_API_KEY": "chave-owm-secreta"}):
            m = self.fila([(429, None, 5, None), (429, None, 5, None)])
            ca.check_openweather()
        self.assertEqual(m.call_count, 2)             # sem retry
        for nome in ("OpenWeather One Call 3.0", "OpenWeather Day Summary"):
            r = self.linha(nome)
            self.assertEqual(r["emoji"], "🔴")
            self.assertFalse(r["ok"])
            self.assertIn("cota esgotada", r["detail"])
        _, fail = ca.montar_painel("agora")
        self.assertEqual(fail, 2)

    def test_ok(self):
        with mock.patch.dict(os.environ, {"OPENWEATHER_API_KEY": "chave-owm-secreta"}):
            self.fila([(200, {"hourly": [{"rain": {"1h": 1.0}, "wind_speed": 5}]}, 5, None),
                       (200, {"precipitation": {"total": 2.3}}, 5, None)])
            ca.check_openweather()
        self.assertEqual({r["emoji"] for r in ca.results}, {"🟢"})


class TestConsumo(Base):
    rows = [{"endpoint": "onecall_hourly", "chamadas": 570},
            {"endpoint": "onecall", "chamadas": 124},
            {"endpoint": "day_summary", "chamadas": 116}]

    def test_abaixo_de_80(self):
        ca.resultado_consumo("c", self.rows[:2], 1000)
        self.assertEqual(ca.results[0]["emoji"], "🟢")
        self.assertIn("694/1000", ca.results[0]["detail"])

    def test_80_avisa_sem_falhar(self):
        ca.resultado_consumo("c", self.rows, 1000)        # 810
        r = ca.results[0]
        self.assertEqual((r["emoji"], r["ok"]), ("🟡", True))
        self.assertIn("81%", r["detail"])
        self.assertTrue(ca.avisos)

    def test_100_falha(self):
        ca.resultado_consumo("c", self.rows + [{"endpoint": "onecall", "chamadas": 190}], 1000)
        self.assertEqual(ca.results[0]["emoji"], "🔴")

    def test_check_le_supabase(self):
        env = {"SUPABASE_URL": "https://sb", "SUPABASE_SERVICE_KEY": "sb-chave-secreta"}
        with mock.patch.dict(os.environ, env):
            m = self.fila([(200, [{"limite_chamadas": 1000}], 3, None), (200, self.rows, 3, None)])
            ca.check_consumo_owm()
        self.assertIn("api_name=eq.openweathermap&tipo=eq.diario", m.call_args_list[0].args[0])
        self.assertIn("criado_em=gte.", m.call_args_list[1].args[0])
        self.assertTrue(m.call_args_list[1].args[0].endswith("T00:00:00Z"))
        self.assertEqual(ca.results[0]["emoji"], "🟡")


class TestModelos(Base):
    def test_scan_do_repositorio(self):
        achados = ca.scan_modelos_em_uso()
        # Os modelos que o código usa hoje precisam ser encontrados pelo scan
        self.assertIn("claude-haiku-4-5-20251001", achados.get("anthropic", {}))
        self.assertIn("deepseek-flash", achados.get("deepseek", {}))
        self.assertNotIn("deepseek-chat", achados.get("deepseek", {}))
        # fallbacks declarados em constantes (_GEMINI_MODEL / _GROQ_MODEL)
        self.assertIn("gemini-3.6-flash", achados.get("gemini", {}))
        self.assertIn("openai/gpt-oss-120b", achados.get("groq", {}))
        self.assertNotIn("gemini-2.0-flash", achados.get("gemini", {}))   # só em comentário
        self.assertNotIn("gfs", json.dumps(achados))            # modelo do Windy não é LLM

    def test_provedor(self):
        self.assertEqual(ca.provedor_do_modelo("openai/gpt-oss-120b"), "groq")
        self.assertEqual(ca.provedor_do_modelo("gemini-3.6-flash"), "gemini")
        self.assertIsNone(ca.provedor_do_modelo("gfs"))

    def test_listado_verde_sem_sonda(self):
        sonda = mock.Mock()
        ca.verificar_modelos("P", {"m1": ["a.py"]}, {"m1", "m2"}, sonda, 2, 10)
        sonda.assert_not_called()
        self.assertEqual(ca.results[0]["emoji"], "🟢")

    def test_fora_da_lista_mas_responde_amarelo(self):
        sonda = mock.Mock(return_value=(True, "servido por `deepseek-flash`"))
        ca.verificar_modelos("DeepSeek", {"deepseek-chat": ["a.py"]}, {"deepseek-flash"}, sonda, 2, 10)
        r = ca.results[0]
        self.assertEqual((r["emoji"], r["ok"]), ("🟡", True))
        self.assertIn("nome legado", r["detail"])

    def test_inexistente_vermelho(self):
        sonda = mock.Mock(return_value=(False, "HTTP 404"))
        ca.verificar_modelos("Gemini", {"gemini-2.0-flash": ["mtb-forecast.py"]},
                             {"gemini-3.6-flash"}, sonda, 1, 10)
        r = ca.results[0]
        self.assertEqual((r["emoji"], r["ok"]), ("🔴", False))
        self.assertIn("não existe", r["detail"])
        self.assertIn("mtb-forecast.py", r["detail"])

    def test_gemini_paginado(self):
        p1 = {"models": [{"name": f"models/x-{i}"} for i in range(50)], "nextPageToken": "t2"}
        p2 = {"models": [{"name": "models/gemini-2.0-flash"}]}
        m = self.fila([(200, p1, 5, None), (200, p2, 5, None)])
        sc, nomes, _, _, _ = ca.listar_modelos_gemini("k")
        self.assertEqual(sc, 200)
        self.assertIn("gemini-2.0-flash", nomes)
        self.assertEqual(len(nomes), 51)
        self.assertIn("pageSize=1000", m.call_args_list[0].args[0])
        self.assertIn("pageToken=t2", m.call_args_list[1].args[0])

    def test_check_gemini_modelo_morto(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "gemini-chave-secreta"}):
            self.fila([(200, {"models": [{"name": "models/gemini-3.6-flash"}]}, 5, None),
                       (404, {"error": {}}, 5, None)])          # sonda generateContent
            ca.check_gemini({"gemini-2.0-flash": ["mtb-forecast.py"]})
        r = ca.results[0]
        self.assertEqual(r["emoji"], "🔴")
        self.assertNotIn("gemini-chave-secreta", r["detail"])


class TestMascara(Base):
    def test_segredo_nunca_aparece(self):
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "gsk_segredo123"}):
            ca.add("X", "🔴", None, 0, "erro em https://x?key=gsk_segredo123", False)
        self.assertNotIn("gsk_segredo123", ca.results[0]["detail"])
        self.assertIn("***", ca.results[0]["detail"])


class TestPainel(Base):
    def test_exit_1_so_com_vermelho(self):
        ca.add("A", "🟢", 200, 1, "", True)
        ca.add("B", "🟡", 200, 1, "", True)
        self.assertEqual(ca.montar_painel("t")[1], 0)
        ca.add("C", "🔴", 500, 1, "", False)
        painel, fail = ca.montar_painel("t")
        self.assertEqual(fail, 1)
        self.assertIn("🚨", painel)


class TestTokenInstagram(Base):
    AGORA = ca.datetime(2026, 12, 25, 12, 0, tzinfo=ca.timezone.utc)
    NOME = "Instagram (token)"

    def _ts(self, dias):
        return int((self.AGORA + ca.timedelta(days=dias)).timestamp())

    def test_situacao_de_25_12_2026_fica_amarela(self):
        # Token real em 25/12/2026: expira 13/01/2027 (19 dias)
        ca.resultado_token_instagram(self.NOME, {"is_valid": True, "expires_at": self._ts(19)}, self.AGORA)
        r = self.linha(self.NOME)
        self.assertEqual(r["emoji"], "🟡")
        self.assertTrue(r["ok"])
        self.assertIn("19 dia", r["detail"])
        self.assertEqual(len(ca.avisos), 1)

    def test_menos_de_7_dias_falha(self):
        ca.resultado_token_instagram(self.NOME, {"is_valid": True, "expires_at": self._ts(5)}, self.AGORA)
        r = self.linha(self.NOME)
        self.assertEqual((r["emoji"], r["ok"]), ("🔴", False))

    def test_folga_grande_verde(self):
        ca.resultado_token_instagram(self.NOME, {"is_valid": True, "expires_at": self._ts(45)}, self.AGORA)
        self.assertEqual(self.linha(self.NOME)["emoji"], "🟢")
        self.assertEqual(ca.avisos, [])

    def test_token_de_pagina_nao_expira(self):
        ca.resultado_token_instagram(
            self.NOME, {"is_valid": True, "expires_at": 0, "data_access_expires_at": self._ts(80)}, self.AGORA)
        r = self.linha(self.NOME)
        self.assertEqual(r["emoji"], "🟢")
        self.assertIn("não expira", r["detail"])

    def test_invalido_falha(self):
        ca.resultado_token_instagram(
            self.NOME, {"is_valid": False, "error": {"message": "Session has expired"}}, self.AGORA)
        r = self.linha(self.NOME)
        self.assertEqual((r["emoji"], r["ok"]), ("🔴", False))
        self.assertIn("Session has expired", r["detail"])

    def test_sem_secrets_fica_ausente(self):
        with mock.patch.dict(os.environ, {"INSTAGRAM_ACCESS_TOKEN": "", "META_APP_ID": "", "META_APP_SECRET": ""}):
            ca.check_instagram_token()
        self.assertEqual(self.linha(self.NOME)["emoji"], "⚠️")

    def test_token_nunca_aparece_no_painel(self):
        segredo = "EAAGtokensecreto123"
        with mock.patch.dict(os.environ, {"INSTAGRAM_ACCESS_TOKEN": segredo, "META_APP_ID": "1",
                                          "META_APP_SECRET": "appsecret99"}):
            self.fila([(None, None, 1, f"URLError: https://graph.facebook.com/debug_token?input_token={segredo}")] * 3)
            ca.check_instagram_token()
        detalhe = self.linha(self.NOME)["detail"]
        self.assertNotIn(segredo, detalhe)
        self.assertIn("***", detalhe)


if __name__ == "__main__":
    unittest.main()


class TestResumoStatus(Base):
    def test_falha_vai_no_assunto_e_detalhada(self):
        ca.add("OpenWeather One Call 3.0", "🔴", 429, 10, "**Cota esgotada** (`HTTP 429`)", False)
        ca.add("Groq", "🟡", 200, 10, "nome legado", True)
        ca.add("Supabase", "🟢", 200, 10, "ok", True)
        r = ca.resumo_status("25/12/2026 18:00 BRT")
        self.assertEqual(r["assunto"], "🔴 Verificar APIs: 1 falha")
        self.assertIn("- OpenWeather One Call 3.0: Cota esgotada (HTTP 429)", r["mensagem"])
        self.assertIn("- Groq: nome legado", r["mensagem"])
        self.assertIn("🟢 Funcionando (1): Supabase", r["mensagem"])

    def test_tudo_verde_tambem_gera_email(self):
        ca.add("Supabase", "🟢", 200, 10, "ok", True)
        ca.add("Resend", "🟢", 200, 10, "ok", True)
        r = ca.resumo_status("25/12/2026 18:00 BRT")
        self.assertEqual((r["icone"], r["assunto"]), ("🟢", "🟢 Verificar APIs: tudo ok"))
        self.assertNotIn("Falhas", r["mensagem"])

    def test_aviso_extra_conta_como_amarelo(self):
        ca.add("Instagram token", "🟢", 200, 10, "ok", True)
        ca.avisos.append("Instagram: acesso a dados vence em 3 dias")
        r = ca.resumo_status("x")
        self.assertEqual(r["assunto"], "🟡 Verificar APIs: 1 aviso")

    def test_nao_vaza_segredo(self):
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "gsk_segredo_123456"}):
            ca.add("Groq", "🔴", 401, 10, "falhou com gsk_segredo_123456", False)
            self.assertNotIn("gsk_segredo_123456", ca.resumo_status("x")["mensagem"])


class TestConsumoResend(Base):
    AGORA = ca.datetime(2026, 12, 25, 21, 0, tzinfo=ca.timezone.utc)

    def emails(self, n, horas_atras=1, to=1, evento="delivered"):
        d = (self.AGORA - ca.timedelta(hours=horas_atras)).strftime("%Y-%m-%d %H:%M:%S.000000+00")
        return [{"id": f"e{i}", "created_at": d, "to": [f"u{j}@x" for j in range(to)],
                 "last_event": evento} for i in range(n)]

    def test_fora_da_janela_nao_conta(self):
        ca.resultado_consumo_resend(self.emails(50) + self.emails(300, horas_atras=30), self.AGORA, 200)
        r = self.linha("Consumo Resend (últimas 24h)")
        self.assertEqual(r["emoji"], "🟢")
        self.assertIn("50/200", r["detail"])

    def test_conta_destinatarios_e_amarela_em_80(self):
        ca.resultado_consumo_resend(self.emails(80, to=2), self.AGORA, 200)
        r = self.linha("Consumo Resend (últimas 24h)")
        self.assertEqual(r["emoji"], "🟡")
        self.assertIn("160/200", r["detail"])
        self.assertTrue(ca.avisos)

    def test_limite_atingido_vermelho_com_falhas(self):
        ca.resultado_consumo_resend(self.emails(199) + self.emails(1, to=2, evento="failed"), self.AGORA, 200)
        r = self.linha("Consumo Resend (últimas 24h)")
        self.assertEqual(r["emoji"], "🔴")
        self.assertIn("1 com falha", r["detail"])

    def test_pagina_ate_sair_da_janela(self):
        self.AGORA = ca.datetime.now(ca.timezone.utc)  # o check usa o relógio real
        p1 = {"has_more": True, "data": self.emails(100)}
        p2 = {"has_more": True, "data": self.emails(100, horas_atras=25)}
        m = self.fila([(200, p1, 5, None), (200, p2, 5, None)])
        with mock.patch.dict(os.environ, {"RESEND_API_KEY": "re_x"}):
            ca.check_consumo_resend()
        self.assertEqual(m.call_count, 2)
        self.assertIn("after=e99", m.call_args_list[1].args[0])


class TestBrevo(Base):
    def test_sem_chave_e_amarelo_sem_falhar(self):
        with mock.patch.dict(os.environ, {"BREVO_API_KEY": ""}):
            ca.check_brevo()
        r = self.linha("Brevo (fallback de e-mail)")
        self.assertEqual((r["emoji"], r["ok"]), ("🟡", True))

    def test_mostra_creditos_sem_dados_da_conta(self):
        body = {"email": "dono@x.com", "plan": [{"type": "free", "credits": 287, "creditsType": "sendLimit"}]}
        ca.resultado_brevo(200, body, 10, None)
        r = self.linha("Brevo (fallback de e-mail)")
        self.assertEqual(r["emoji"], "🟢")
        self.assertIn("287", r["detail"])
        self.assertNotIn("dono@x.com", r["detail"])

    def test_chave_invalida_vermelho(self):
        ca.resultado_brevo(401, None, 10, None)
        self.assertEqual(self.linha("Brevo (fallback de e-mail)")["emoji"], "🔴")


class TestMetNorway(Base):
    NOME = "MET Norway (reserva dos cards D+1..D+3)"

    def test_ok(self):
        self.fila([(200, {"properties": {"timeseries": [{}, {}]}}, 50, None)])
        ca.check_metno()
        r = self.linha(self.NOME)
        self.assertEqual((r["emoji"], r["ok"]), ("🟢", True))

    def test_fora_do_ar_e_amarelo_sem_falhar(self):
        self.fila([(403, None, 50, None)])
        ca.check_metno()
        r = self.linha(self.NOME)
        self.assertEqual((r["emoji"], r["ok"]), ("🟡", True))


class TestCreditoAnthropic(Base):
    def test_sem_credito_vermelho(self):
        body = {"type": "error", "error": {"type": "invalid_request_error",
                "message": "Your credit balance is too low to access the Anthropic API."}}
        ca.resultado_credito_anthropic("Anthropic (crédito)", 400, body, 10, None)
        r = self.linha("Anthropic (crédito)")
        self.assertEqual(r["emoji"], "🔴")
        self.assertIn("Sem crédito", r["detail"])

    def test_ok_verde(self):
        ca.resultado_credito_anthropic("Anthropic (crédito)", 200, {"model": "x"}, 10, None, modelo="claude-haiku-5-5")
        self.assertEqual(self.linha("Anthropic (crédito)")["emoji"], "🟢")

    def test_modelo_da_sonda_prefere_haiku(self):
        self.assertEqual(ca.modelo_sonda_credito({"claude-opus-5-5": [], "claude-haiku-4-5-20251001": []}),
                         "claude-haiku-4-5-20251001")
        self.assertEqual(ca.modelo_sonda_credito({}), "claude-haiku-5-5")

    def test_check_anthropic_faz_a_sonda(self):
        lista = {"data": [{"id": "claude-haiku-5-5"}]}
        sem = {"error": {"message": "Your credit balance is too low"}}
        self.fila([(200, lista, 5, None), (400, sem, 5, None)])
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k"}):
            ca.check_anthropic({"claude-haiku-5-5": ["a.py"]})
        self.assertEqual(self.linha("Anthropic API (Claude)")["emoji"], "🟢")
        self.assertEqual(self.linha("Anthropic (crédito)")["emoji"], "🔴")
