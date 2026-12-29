"""Cenários de ponta a ponta do pipeline completo — sem rede, calibração de produção.

Cada teste descreve o tempo em volta de uma trilha (chuva passada, nowcast, previsão,
vento, falhas de API) e confere o que seria GRAVADO em condicoes / previsao_blocos /
condicoes_log. O caminho é o do loop principal (ver tests/simulador_pipeline.py).

Bugs que estes cenários pegaram (25/12/2026):
  - OWM fora: 12h, blocos de 24h, horários e aderência futura sem chuva nenhuma;
  - OWM fora: a chuva que já caiu hoje entrava como previsão (OM começa às 00h);
  - OM histórico fora: KeyError derrubava a trilha (condição ficava velha);
  - tempestade amanhã: card do dia mais leve que o veredicto de hoje;
  - chuva da tarde de D+2 sumia (OWM tem 48h e o meio dia era usado como dia inteiro);
  - relato de lama punha a aderência em BAIXA, mas o veredicto ficava em "Veja os alertas";
  - chuva PREVISTA entrava no solo sem a interceptação da mata (invariante 2): em mata
    fechada, 4 mm previstos davam BAIXA e os mesmos 4 mm já caídos davam BOA;
  - o day_summary do OWM de HOJE inclui a previsão do resto do dia: chuva prevista para a
    noite virava chuva já caída (Reserva Natural Park, 25/12, céu limpo, "choveu 6.3mm");
  - 0.1mm de garoa de modelo virava "última chuva há 1h".

Rodar:  python -m unittest discover -s tests -v
"""

import sys
import unittest
import unittest.mock
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from simulador_pipeline import BRT, Cenario, coef_bioma, mf, simular  # noqa: E402

ADER_SEV = {"SECO": 0, "GRIP PERFEITO": 1, "BOA ADERÊNCIA - ÚMIDO": 2, "BAIXA ADERÊNCIA": 3}


def sev_v(t):
    return mf._sev_veredicto(t)


def exibido(cond):
    return mf._veredicto_exibido({"veredicto": {"texto": cond["veredicto"]},
                                  "veredicto_12h": {"veredicto": {"texto": cond["veredicto_12h"]}}})


def horas_desde(k_horas_atras: int) -> float:
    """Horas entre agora e o início do slot horário de k horas atrás (como o pipeline mede)."""
    agora = datetime.now(BRT)
    slot = agora.replace(minute=0, second=0, microsecond=0) - timedelta(hours=k_horas_atras)
    return (agora - slot).total_seconds() / 3600


def ef_esperado(chuva_passada: dict, pen: float, meia_vida: float) -> float:
    return sum(mm * pen * 0.5 ** (horas_desde(k) / meia_vida) for k, mm in chuva_passada.items())


def k_antes_de_ontem(horas_antes: int = 5) -> int:
    """k (horas atrás) de um slot anterior a ontem 00h — fora da janela "ontem e hoje"."""
    h0 = datetime.now(BRT).replace(minute=0, second=0, microsecond=0)
    ontem_00 = h0.replace(hour=0) - timedelta(days=1)
    return int((h0 - ontem_00).total_seconds() // 3600) + horas_antes


def k_d2_as(hora: int) -> int:
    h0 = datetime.now(BRT).replace(minute=0, second=0, microsecond=0)
    return int(((h0.replace(hour=0) + timedelta(days=2, hours=hora)) - h0).total_seconds() // 3600)


class _Base(unittest.TestCase):
    def sim(self, **kw):
        r = simular(Cenario(**kw))
        self.assertIsNone(r.erro, f"pipeline quebrou: {r.erro!r}\n{r.saida[-2000:]}")
        self.assertTrue(r.condicoes, "nada foi gravado em condicoes")
        return r

    def assertTextoCoerente(self, r):
        texto = r.condicoes.get("texto_dinamico") or ""
        self.assertIn("pedalar", texto.lower())
        self.assertIsNone(mf._narrativa_contradiz(texto, r.dados), texto)


class TestDiaSeco(_Base):
    def test_dia_seco_grava_tudo_coerente(self):
        r = self.sim()
        c = r.condicoes
        self.assertEqual(c["aderencia_status"], "SECO")
        self.assertEqual(c["veredicto"], "DROP LIBERADO")
        self.assertEqual(c["veredicto_12h"], "DROP LIBERADO")
        self.assertEqual((c["chuva_solo_48h"], c["acumulo_ef"], c["rain_mm"], c["pico_3h"]), (0.0, 0.0, 0.0, 0.0))
        self.assertIsNone(c["ultima_chuva_h"])
        self.assertEqual(c["horarios_chuva"], "Sem chuva prevista nas próximas 48h")
        self.assertEqual(c["fonte"], "OpenWeather")
        self.assertEqual(len(r.blocos), 4)
        self.assertTrue(all(b["rain_mm"] == 0 for b in r.blocos))
        # colunas de auditoria (invariante 12) e log histórico
        for col in ("cloud_pct", "humidity_pct", "temp_media_c", "meia_vida_base_h", "meia_vida_h"):
            self.assertIsNotNone(c[col], col)
        self.assertEqual(r.log["veredicto"], c["veredicto"])
        self.assertEqual(r.log["acumulo_ef"], c["acumulo_ef"])
        # 27/12/2026: cor que o rider viu e o gatilho dela
        self.assertEqual(r.log["veredicto_12h"], c["veredicto_12h"])
        self.assertEqual(r.log["aderencia_status"], c["aderencia_status"])
        self.assertEqual(r.log["motivo_veredicto"], c["motivo_veredicto"])
        self.assertIsInstance(r.log["rajada_12h"], (int, float))
        self.assertTextoCoerente(r)


class TestHistoricoDeChuva(_Base):
    def test_chuva_de_hoje_entra_no_solo_com_dossel_e_decaimento(self):
        chuva = {6: 8.0}
        r = self.sim(chuva_passada=chuva)
        c = r.condicoes
        pen = coef_bioma(Cenario())["chuva_penetracao"]
        self.assertAlmostEqual(c["chuva_solo_48h"], round(8.0 * pen, 1), places=1)
        self.assertAlmostEqual(c["acumulo_ef"], ef_esperado(chuva, pen, c["meia_vida_h"]), delta=0.11)
        self.assertGreaterEqual(c["ultima_chuva_h"], 6.0)
        self.assertLessEqual(c["ultima_chuva_h"], 7.0)  # arredonda p/ 7.0 nos últimos min da hora
        self.assertTextoCoerente(r)

    def test_chuva_de_anteontem_decai_mas_fica_fora_de_ontem_e_hoje(self):
        k = k_antes_de_ontem()
        chuva = {k: 20.0}
        r = self.sim(chuva_passada=chuva)
        c = r.condicoes
        pen = coef_bioma(Cenario())["chuva_penetracao"]
        self.assertEqual(c["chuva_solo_48h"], 0.0)
        self.assertAlmostEqual(c["acumulo_ef"], ef_esperado(chuva, pen, c["meia_vida_h"]), delta=0.11)
        self.assertGreater(c["acumulo_ef"], 0)

    def test_mata_fechada_recebe_menos_chuva_que_aberta(self):
        chuva = {10: 10.0}
        f = self.sim(chuva_passada=chuva, exposicao="fechada").condicoes
        a = self.sim(chuva_passada=chuva, exposicao="aberta").condicoes
        pen_f = coef_bioma(Cenario(exposicao="fechada"))["chuva_penetracao"]
        pen_a = coef_bioma(Cenario(exposicao="aberta"))["chuva_penetracao"]
        self.assertLess(pen_f, pen_a)
        self.assertAlmostEqual(f["chuva_solo_48h"], round(10 * pen_f, 1), places=1)
        self.assertAlmostEqual(a["chuva_solo_48h"], round(10 * pen_a, 1), places=1)
        self.assertGreater(f["meia_vida_h"], a["meia_vida_h"])   # mata fechada seca mais devagar

    def test_nowcast_quando_os_dois_modelos_veem_chuva_vale_o_maior(self):
        r = self.sim(chuva_passada={2: 1.0}, nowcast={2: 6.0})
        c = r.condicoes
        pen = coef_bioma(Cenario())["chuva_penetracao"]
        self.assertAlmostEqual(c["acumulo_ef"], ef_esperado({2: 6.0}, pen, c["meia_vida_h"]), delta=0.11)
        times, precips = mf._CACHE_OM_CHUVA_RAW["sim:Trilha Simulada"]
        self.assertEqual(sum(precips), 1.0, "overlay do nowcast alterou o cache ERA5 (invariante 13)")

    def test_ultimas_6h_sem_concordancia_nao_contam_como_chuva(self):
        # Reserva Natural Park, 25/12: OM 0.4mm às 14h, ICON 0.0, céu limpo.
        so_om = self.sim(chuva_passada={2: 0.4}, nowcast={2: 0.0}).condicoes
        so_icon = self.sim(nowcast={2: 6.0}).condicoes
        for c in (so_om, so_icon):
            self.assertIsNone(c["ultima_chuva_h"])
            self.assertEqual(c["acumulo_ef"], 0.0)

    def test_chuva_antiga_nao_passa_pela_conferencia(self):
        c = self.sim(chuva_passada={10: 0.4}, nowcast={2: 0.0}).condicoes
        self.assertGreaterEqual(c["ultima_chuva_h"], 10.0)

    def test_lag_do_open_meteo_confirmado_pelo_metar_entra_no_solo(self):
        # Joinville, 26/12: SBJV com -TSRA e o OM vendo pouco. A chuva do OWM entra.
        r = self.sim(ow_hoje=10.0, metar="chuva", metar_chuva_h=(3,))
        c = r.condicoes
        pen = coef_bioma(Cenario())["chuva_penetracao"]
        self.assertAlmostEqual(c["acumulo_ef"], round(10.0 * pen * 0.9, 2), delta=0.06)
        self.assertAlmostEqual(c["ultima_chuva_h"], horas_desde(3), delta=0.11)   # horário do METAR
        self.assertIn("METAR SBSI", r.saida)

    def test_lag_sem_metar_mas_com_chuva_no_historico_entra(self):
        chuva = {k_antes_de_ontem(-20): 3.0}   # o modelo viu chuva ontem, menos que o OWM
        r = self.sim(chuva_passada=chuva, ow_hoje=10.0)
        self.assertIn("lag OM detectado", r.saida)
        self.assertGreater(r.condicoes["acumulo_ef"], 3.0)

    def test_traco_do_modelo_nao_confirma_lag_grande(self):
        # Asa Racing, 27/12: 0.3mm do modelo confirmavam 8.7mm do OWM. Teto de 4× sem METAR.
        r = self.sim(chuva_passada={k_antes_de_ontem(-20): 0.5}, ow_hoje=16.0)
        self.assertIn("lag OWM descartado", r.saida)
        self.assertIn("teto", r.saida)
        self.assertLess(r.condicoes["acumulo_ef"], 0.5)

    def test_lag_so_do_modelo_fica_limitado_ao_teto(self):
        pen = coef_bioma(Cenario())["chuva_penetracao"]
        r = self.sim(chuva_passada={k_antes_de_ontem(-20): 2.0}, ow_hoje=30.0)
        self.assertIn("OWM limitado", r.saida)
        self.assertLessEqual(r.condicoes["chuva_solo_48h"], round(2.0 * pen * 4, 1) + 0.1)

    def test_chuva_prevista_nao_molha_o_solo_de_agora(self):
        # Mobai, 27/12 09h56: 0.1mm no solo, 10.6mm previstos nas 12h → "Solo úmido" sob sol.
        r = self.sim(chuva_futura={1: 5.0, 2: 5.0, 7: 6.0})
        c = r.condicoes
        self.assertEqual(c["aderencia_status"], "SECO")
        self.assertEqual(c["veredicto"], "MELHOR ESPERAR")
        self.assertEqual(c["veredicto_12h"], "MELHOR ESPERAR")
        self.assertTextoCoerente(r)

    def test_sem_lag_quando_as_fontes_batem_com_dossel_nos_dois_lados(self):
        """Invariante 2: OW e OM comparados já interceptados — mesma chuva não vira lag."""
        chuva = {3: 10.0}
        # Até as 02h59 a chuva de 3h atrás é de ontem: o OWM a mostra no dia certo
        # (antes o teste falhava de madrugada, com os 10mm em "hoje" e o histórico vazio).
        ontem = datetime.now(BRT).hour < 3
        r = self.sim(chuva_passada=chuva, ow_hoje=0.0 if ontem else 10.0,
                     ow_ontem=10.0 if ontem else 0.0)
        c = r.condicoes
        pen = coef_bioma(Cenario())["chuva_penetracao"]
        self.assertAlmostEqual(c["acumulo_ef"], ef_esperado(chuva, pen, c["meia_vida_h"]), delta=0.11)
        self.assertNotIn("lag OM detectado", r.saida)


class TestLagFalsoDoOpenWeather(_Base):
    """Mobai Bike Park, 27/12/2026 06h: OWM "ontem" = 16.1mm (a previsão do temporal que não
    veio), "hoje" = 3.4mm depois de descontar a previsão; Open-Meteo e ICON em 0.0; METAR de
    SJC (9 km) sem chuva. O app gravou BAIXA ADERÊNCIA, MELHOR ESPERAR, "última chuva há 3h" e
    "choveu 19.5mm". 20 das 25 trilhas com lag naquela rodada tinham o OM em 0.0."""

    MOBAI = dict(nome="Mobai", trail_type="bikepark", exposicao="fechada", ow_ontem=16.1, ow_hoje=3.4)

    def assertSoloSeco(self, r):
        c = r.condicoes
        self.assertEqual(c["acumulo_ef"], 0.0)
        self.assertEqual(c["chuva_solo_48h"], 0.0)
        self.assertIsNone(c["ultima_chuva_h"])
        self.assertEqual(c["aderencia_status"], "SECO")
        self.assertEqual(c["veredicto"], "DROP LIBERADO")
        self.assertEqual(r.dados.get("chuva_bruta_mm"), 0.0)
        self.assertNotIn("lag OM detectado", r.saida)
        self.assertNotIn("[chuva-timing]", r.saida)
        self.assertTextoCoerente(r)

    def test_mobai_metar_sem_chuva_descarta_o_owm(self):
        r = self.sim(**self.MOBAI, metar="seco")
        self.assertSoloSeco(r)
        self.assertIn("lag OWM descartado", r.saida)
        self.assertIn("METAR SBSI a 9.0 km sem chuva", r.saida)
        conf = r.dados["chuva_confirmacao"]
        self.assertEqual(conf["lag"], "descartado")
        self.assertEqual(conf["metar"]["estado"], "sem_chuva")

    def test_garoa_de_modelo_com_aeroporto_seco_nao_vira_ultima_chuva(self):
        """Mobai, 27/12 12h: OM e ICON com 0.4mm na última hora, CAVOK em SJC. O card dizia
        "última chuva agora há pouco"."""
        r = self.sim(nome="Mobai", trail_type="bikepark", chuva_passada={0: 0.4, 1: 0.3},
                     nowcast={0: 0.4, 1: 0.3}, metar="seco")
        c = r.condicoes
        self.assertIsNone(c["ultima_chuva_h"])
        self.assertEqual(c["chuva_solo_48h"], 0.0)
        self.assertIn("garoa de modelo", r.saida)

    def test_pancada_do_modelo_vale_mesmo_com_aeroporto_seco(self):
        # 3 mm numa hora: pode ter caído na trilha e não no aeroporto
        r = self.sim(chuva_passada={1: 3.0}, nowcast={1: 3.0}, metar="seco")
        # 1h + os minutos da hora corrente (o pipeline mede do início do slot e arredonda em
        # 1 casa): nos minutos 57–59 dá 2.0, então nada de limite fixo "< 2.0".
        self.assertAlmostEqual(r.condicoes["ultima_chuva_h"], horas_desde(1), delta=0.11)
        self.assertNotIn("garoa de modelo", r.saida)

    def test_garoa_de_modelo_sem_aeroporto_continua_contando(self):
        r = self.sim(chuva_passada={0: 0.4}, nowcast={0: 0.4})
        self.assertIsNotNone(r.condicoes["ultima_chuva_h"])

    def test_mobai_sem_aeroporto_perto_tambem_descarta(self):
        # Sem observação: o OWM sozinho, com OM e ICON em zero, não cria chuva.
        self.assertSoloSeco(self.sim(**self.MOBAI))

    def test_metar_vence_o_modelo_que_viu_um_traco(self):
        r = self.sim(**self.MOBAI, chuva_passada={2: 0.0, 20: 0.4}, metar="seco")
        self.assertIn("lag OWM descartado", r.saida)
        self.assertLess(r.condicoes["acumulo_ef"], 0.5)

    def test_trovoada_perto_do_aeroporto_nao_vale_como_sem_chuva(self):
        # Taubaté, 26/12: TS/CB perto, a pancada pode ter caído na trilha. Sem chuva no
        # aeroporto nem no modelo, o OWM continua sem confirmação.
        r = self.sim(**self.MOBAI, metar="trovoada", metar_chuva_h=(12,))
        self.assertEqual(r.dados["chuva_confirmacao"]["metar"]["estado"], "incerto")
        self.assertNotIn("lag OM detectado", r.saida)

    def test_aeroporto_longe_nao_veta(self):
        r = self.sim(**self.MOBAI, chuva_passada={20: 5.0}, metar="seco", metar_dist_km=25.0)
        self.assertEqual(r.dados["chuva_confirmacao"]["metar"]["estado"], "incerto")
        self.assertIn("lag OM detectado", r.saida)   # o modelo viu chuva; o aeroporto está longe

    def test_sem_historico_horario_o_owm_vale_sozinho(self):
        # Open-Meteo e WeatherAPI fora, sem condição anterior: nada para conferir.
        r = self.sim(ow_hoje=10.0, om_hist_fora=True)
        self.assertIn("lag OM detectado", r.saida)
        self.assertGreater(r.condicoes["acumulo_ef"], 0)

    def test_confirmacao_vai_para_o_dados_json(self):
        import json
        r = self.sim(**self.MOBAI, metar="seco")
        dj = json.loads(r.condicoes["dados_json"])
        self.assertEqual(dj["chuva_confirmacao"]["lag"], "descartado")
        self.assertEqual(dj["chuva_ceu_48h"], 0.0)   # antes saía sempre nulo


class TestHojeDoOpenWeather(_Base):
    def _horas_restantes_hoje(self):
        h0 = datetime.now(BRT).replace(minute=0, second=0, microsecond=0)
        ks = [k for k in range(1, 24) if (h0 + timedelta(hours=k)).date() == h0.date()]
        if not ks:
            self.skipTest("sem hora inteira restante hoje")
        return ks

    def test_chuva_prevista_para_hoje_a_noite_nao_e_chuva_que_ja_caiu(self):
        ks = self._horas_restantes_hoje()
        prev = {k: 2.0 for k in ks[:3]}
        r = self.sim(chuva_futura=prev)          # day_summary de hoje = 0 caído + previsto
        c = r.condicoes
        self.assertNotIn("lag OM detectado", r.saida)
        self.assertEqual(c["acumulo_ef"], 0.0)
        self.assertIsNone(c["ultima_chuva_h"])
        self.assertTrue(r.dados.get("chuva_bruta_mm", 0) < 0.5, r.dados.get("chuva_bruta_mm"))
        self.assertTextoCoerente(r)

    def test_weatherapi_com_owm_fora_tambem_desconta_a_previsao(self):
        # Reserva, 25/12 16h20: OWM em 429, WeatherAPI "hoje=1.2mm" = chuva prevista da noite.
        ks = self._horas_restantes_hoje()
        r = self.sim(chuva_futura={k: 0.4 for k in ks[:3]}, owm_fora=True)
        c = r.condicoes
        self.assertNotIn("lag OM detectado", r.saida)
        self.assertNotIn("[chuva-timing]", r.saida)
        self.assertIsNone(c["ultima_chuva_h"])
        self.assertEqual(c["acumulo_ef"], 0.0)

    def test_lag_real_continua_detectado_descontando_a_previsao(self):
        ks = self._horas_restantes_hoje()
        prev = {ks[0]: 3.0}
        # 7mm já caíram, o OM não viu, o aeroporto viu
        r = self.sim(chuva_futura=prev, ow_hoje=10.0, metar="chuva", metar_chuva_h=(2,))
        c = r.condicoes
        pen = coef_bioma(Cenario())["chuva_penetracao"]
        self.assertIn("lag OM detectado", r.saida)
        self.assertAlmostEqual(c["acumulo_ef"], round(7.0 * pen * 0.9, 2), delta=0.06)

    def test_resto_de_hoje_owm_e_om(self):
        agora = datetime.now(BRT).replace(hour=15, minute=30, second=0, microsecond=0)
        h = lambda hh: agora.replace(hour=hh, minute=0)
        oc = {"hourly": [{"dt": int(h(15).timestamp()), "rain": {"1h": 2.0}},   # metade passou
                         {"dt": int(h(18).timestamp()), "rain": {"1h": 3.0}},
                         {"dt": int((h(0) + timedelta(days=1)).timestamp()), "rain": {"1h": 9.0}}]}
        self.assertEqual(mf.chuva_prevista_resto_de_hoje(oc, None, agora), (4.0, "owm"))
        om_times = [(h(0) + timedelta(hours=i)).strftime("%Y-%m-%dT%H:00") for i in range(30)]
        om_p = [0.0] * 30
        om_p[15] = 5.0   # 14h→15h: já passou
        om_p[19] = 1.5   # 18h→19h
        om = {"hourly": {"time": om_times, "precipitation": om_p}}
        with unittest.mock.patch.object(mf, "datetime", wraps=datetime) as dt:
            dt.now.return_value = agora
            self.assertEqual(mf.chuva_prevista_resto_de_hoje(None, om, agora), (1.5, "om"))


class TestUltimaChuva(_Base):
    def test_garoa_de_modelo_de_0_1mm_nao_e_ultima_chuva(self):
        c = self.sim(chuva_passada={1: 0.1}).condicoes
        self.assertIsNone(c["ultima_chuva_h"])

    def test_chuva_medivel_conta(self):
        c = self.sim(chuva_passada={1: 0.1, 2: 0.4}).condicoes
        self.assertGreaterEqual(c["ultima_chuva_h"], 2.0)
        self.assertLessEqual(c["ultima_chuva_h"], 3.0)  # idem


class TestFalhasDeApi(_Base):
    PREVISOES = [{}, {3: 6.0, 4: 6.0, 5: 4.0}, {8: 2.0, 20: 3.0, 30: 9.0}, {k: 1.5 for k in range(1, 40, 3)}]
    CAMPOS = ("veredicto", "veredicto_12h", "rain_mm", "rain_12h", "pico_3h", "aderencia_status",
              "aderencia_futura_status", "horarios_chuva", "fds_d1_rain", "fds_d2_rain", "fds_d3_rain",
              "fds_d1_veredicto", "fds_d2_veredicto")

    def test_owm_fora_da_o_mesmo_resultado_que_owm_ok(self):
        for prev in self.PREVISOES:
            ok = self.sim(chuva_futura=prev)
            fora = self.sim(chuva_futura=prev, owm_fora=True)
            for campo in self.CAMPOS:
                self.assertEqual(ok.condicoes[campo], fora.condicoes[campo], (prev, campo))
            self.assertEqual([b["rain_mm"] for b in ok.blocos], [b["rain_mm"] for b in fora.blocos], prev)
            self.assertIn("Open-Meteo", fora.condicoes["fonte"])

    def test_owm_fora_nao_conta_chuva_que_ja_caiu_como_previsao(self):
        c = self.sim(chuva_passada={5: 10.0}, owm_fora=True).condicoes
        self.assertEqual(c["rain_mm"], 0.0)
        self.assertEqual(c["pico_3h"], 0.0)

    def test_historico_open_meteo_fora_nao_derruba_a_trilha(self):
        r = self.sim(chuva_passada={6: 8.0}, om_hist_fora=True)
        self.assertGreater(r.condicoes["acumulo_ef"], 0, "day_summary do OWM deveria segurar a chuva de hoje")
        self.assertTextoCoerente(r)


class TestPrevisao(_Base):
    def test_chuva_forte_nas_proximas_horas_manda_esperar(self):
        r = self.sim(chuva_futura={3: 6.0, 4: 6.0, 5: 4.0})
        c = r.condicoes
        self.assertEqual(c["veredicto"], "MELHOR ESPERAR")
        self.assertAlmostEqual(r.blocos[0]["rain_mm"], 16.0, places=1)
        self.assertNotEqual(c["horarios_chuva"], "Sem chuva prevista nas próximas 48h")
        self.assertTextoCoerente(r)

    def test_tempestade_amanha_vale_so_para_o_card_de_amanha(self):
        # 28/12/2026 (regra do usuário): o veredicto de hoje vê só o vento das próximas 12h.
        # Amanhã às 12h está sempre a mais de 12h; antes isso punha hoje em MELHOR ESPERAR.
        h0 = datetime.now(BRT).replace(minute=0, second=0, microsecond=0)
        amanha_12h = h0.replace(hour=12) + timedelta(days=1)
        k = int((amanha_12h - h0).total_seconds() // 3600)
        r = self.sim(rajada_futura_por_hora={k + i: 17.0 for i in range(-2, 3)})
        c = r.condicoes
        self.assertEqual(c["veredicto"], "DROP LIBERADO")
        self.assertEqual(c["veredicto_12h"], "DROP LIBERADO")
        self.assertNotIn("rajada", c["motivo_veredicto"] or "")
        self.assertEqual(c["fds_d1_veredicto"], "MELHOR ESPERAR")
        self.assertAlmostEqual(c["fds_d1_rajada"], 61.2, places=1)
        self.assertAlmostEqual(c["fds_d1_wind"], 2.0, places=1)   # m/s, não km/h
        self.assertTextoCoerente(r)

    def test_tempestade_nas_proximas_12h_manda_esperar_hoje(self):
        for owm_fora in (False, True):
            c = self.sim(rajada_futura_por_hora={k: 17.0 for k in (5, 6, 7)}, owm_fora=owm_fora).condicoes
            self.assertEqual(c["veredicto"], "MELHOR ESPERAR", owm_fora)
            self.assertEqual(c["veredicto_12h"], "MELHOR ESPERAR", owm_fora)

    def test_rajada_entre_12h_e_24h_nao_pesa_hoje(self):
        # Antes o veredicto de 48h usava a rajada das 24h: 45 km/h às +18h tirava o verde.
        c = self.sim(rajada_futura_por_hora={k: 12.5 for k in (17, 18, 19)}).condicoes
        self.assertEqual(c["veredicto"], "DROP LIBERADO")

    def test_chuva_da_tarde_de_d2_entra_no_d2_e_no_d3(self):
        for owm_fora in (False, True):
            c = self.sim(chuva_futura={k_d2_as(18): 15.0}, owm_fora=owm_fora).condicoes
            self.assertEqual(c["fds_d2_rain"], 15.0, owm_fora)
            self.assertEqual(c["fds_d2_veredicto"], "MELHOR ESPERAR", owm_fora)
            self.assertNotEqual(c["fds_d3_veredicto"], "DROP LIBERADO", owm_fora)

    def test_blocos_de_24h_somam_a_chuva_prevista(self):
        prev = {k: 0.5 * k for k in range(2, 23)}
        r = self.sim(chuva_futura=prev)
        self.assertAlmostEqual(sum(b["rain_mm"] for b in r.blocos), sum(prev.values()), delta=0.25)

    def test_unidades_gravadas(self):
        c = self.sim(vento_futuro_ms=5.0, rajada_futura_ms=10.0, chuva_futura={3: 2.0},
                     rajada_hist_kmh=33.0).condicoes
        self.assertAlmostEqual(c["wind_ms"], 5.0, places=1)          # m/s
        self.assertAlmostEqual(c["rajada_max_kmh"], 36.0, places=1)  # km/h
        self.assertAlmostEqual(c["rajada_12h"], 36.0, places=1)      # km/h, alertas do app/e-mail
        self.assertAlmostEqual(c["fds_d1_wind"], 5.0, places=1)
        self.assertAlmostEqual(c["fds_d1_rajada"], 36.0, places=1)
        self.assertAlmostEqual(c["alerta_rajada_kmh"], 33.0, places=1)
        self.assertTrue(0 <= c["pop_24h"] <= 100)


class TestChuvaPrevistaNaMata(_Base):
    def test_chuva_prevista_passa_pela_mata_como_a_chuva_passada(self):
        pen = coef_bioma(Cenario(exposicao="fechada"))["chuva_penetracao"]
        self.assertLess(pen, 0.9)
        for mm in (2.0, 4.0, 6.0, 10.0):
            passada = self.sim(chuva_passada={1: mm}).condicoes
            futura = self.sim(chuva_futura={8: mm}).condicoes
            # a mesma chuva, ainda por cair, não pode deixar o solo pior do que já caída
            self.assertLessEqual(ADER_SEV[futura["aderencia_futura_status"]],
                                 ADER_SEV[passada["aderencia_status"]], mm)

    def test_fator_da_mata_vai_para_o_app(self):
        import json
        c = self.sim(chuva_futura={8: 4.0}).condicoes
        dados = json.loads(c["dados_json"])
        self.assertAlmostEqual(dados["chuva_penetracao"],
                               coef_bioma(Cenario())["chuva_penetracao"], places=3)

    def test_card_de_amanha_usa_a_chuva_que_chega_ao_solo(self):
        h0 = datetime.now(BRT).replace(minute=0, second=0, microsecond=0)
        k = int(((h0.replace(hour=10) + timedelta(days=1)) - h0).total_seconds() // 3600)
        f = self.sim(chuva_futura={k: 6.0}, exposicao="fechada").condicoes
        a = self.sim(chuva_futura={k: 6.0}, exposicao="aberta").condicoes
        self.assertEqual(f["fds_d1_rain"], a["fds_d1_rain"])        # chuva do céu igual
        self.assertLessEqual(sev_v(f["fds_d1_veredicto"]), sev_v(a["fds_d1_veredicto"]) + 1)


class TestRelatosDeRider(_Base):
    def _obs(self, *conds):
        agora = datetime.now(BRT)
        return [{"condicao_encontrada": c, "veredicto_sistema": "DROP LIBERADO",
                 "created_at": (agora - timedelta(hours=2)).isoformat()} for c in conds]

    def test_relato_de_lama_em_dia_seco_manda_esperar(self):
        r = self.sim(observacoes=self._obs("lama"))
        c = r.condicoes
        self.assertEqual(c["aderencia_status"], "BAIXA ADERÊNCIA")
        self.assertEqual(c["veredicto"], "MELHOR ESPERAR")
        self.assertIn("lama", (c["motivo_veredicto"] or "").lower())
        self.assertTextoCoerente(r)

    def test_relato_de_baixa_aderencia_nunca_deixa_liberado_limpo(self):
        c = self.sim(observacoes=self._obs("baixa")).condicoes
        self.assertEqual(c["aderencia_status"], "BAIXA ADERÊNCIA")
        self.assertNotEqual(c["veredicto"], "DROP LIBERADO")

    def test_relato_bom_nao_muda_nada(self):
        base = self.sim().condicoes
        c = self.sim(observacoes=self._obs("seco", "grip")).condicoes
        self.assertEqual((c["veredicto"], c["aderencia_status"]),
                         (base["veredicto"], base["aderencia_status"]))


class TestCondicoesEspeciais(_Base):
    def test_garoa_nunca_deixa_grip_perfeito(self):
        c = self.sim(chuva_passada={k: 0.3 for k in range(1, 9)}, umidade=95, nuvens=95,
                     weather_code_hist=53, dew_point=23.5, temp=24).condicoes
        self.assertNotIn(c["aderencia_status"], ("SECO", "GRIP PERFEITO"))
        self.assertNotEqual(c["veredicto"], "DROP LIBERADO")

    def test_vento_de_tempestade_nas_ultimas_48h_gera_alerta(self):
        c = self.sim(rajada_hist_kmh=58.0, vento_hist_kmh=30.0).condicoes
        self.assertEqual(c["alerta_vento_nivel"], 3)
        self.assertNotEqual(c["veredicto"], "DROP LIBERADO")
        # O motivo diz que o vento já passou: não pode parecer previsão.
        self.assertIn("vento de tempestade nas últimas 48h", c["motivo_veredicto"])


class TestGaroaDeModeloComAeroportoSeco(_Base):
    """Paredão e Travessão, 28/12/2026 06h: 0.3mm no solo, última chuva há 37h, código
    "drizzle/fog" no Open-Meteo e 87% de umidade de madrugada → ÚMIDO e MELHOR ESPERAR,
    com o METAR seco nas mesmas horas."""

    BASE = dict(chuva_passada={30: 2.0}, weather_code_hist=45, umidade=90, nuvens=50)

    def test_sem_aeroporto_o_modelo_vale(self):
        c = self.sim(**self.BASE).condicoes
        self.assertEqual(c["aderencia_status"], "BOA ADERÊNCIA - ÚMIDO")

    def test_aeroporto_seco_derruba_a_garoa_do_modelo(self):
        r = self.sim(metar="seco", **self.BASE)
        self.assertEqual(r.condicoes["aderencia_status"], "GRIP PERFEITO")
        self.assertIn("garoa do modelo nas últimas 4h descartada", r.saida)

    def test_aeroporto_com_chuva_mantem_a_garoa(self):
        c = self.sim(metar="chuva", metar_chuva_h=(0, 1, 2), **self.BASE).condicoes
        self.assertEqual(c["aderencia_status"], "BOA ADERÊNCIA - ÚMIDO")

    # Paredão e Travessão, 29/12/2026 06h: o METAR descartou 1.9mm de garoa do modelo no solo,
    # mas a "garoa persistente" contou as mesmas horas (6h/48h, 90% de umidade) → GRIP PERFEITO
    # das 00h virou BOA - ÚMIDO e MELHOR ESPERAR.
    PERSISTENTE = dict(chuva_passada={k: 0.3 for k in range(5, 13)}, umidade=90, nuvens=85)

    def test_garoa_persistente_sem_aeroporto_vale(self):
        r = self.sim(**self.PERSISTENTE)
        self.assertIn("persistente", r.saida)
        self.assertNotIn(r.condicoes["aderencia_status"], ("SECO", "GRIP PERFEITO"))

    def test_garoa_persistente_ignora_horas_que_o_metar_descartou(self):
        r = self.sim(metar="seco", **self.PERSISTENTE)
        self.assertIn("garoa de modelo", r.saida)
        self.assertNotIn("persistente", r.saida)
        self.assertIn(r.condicoes["aderencia_status"], ("SECO", "GRIP PERFEITO"))

    def test_garoa_persistente_com_chuva_no_aeroporto_vale(self):
        r = self.sim(metar="chuva", metar_chuva_h=tuple(range(5, 13)), **self.PERSISTENTE)
        self.assertIn("persistente", r.saida)
        self.assertNotIn(r.condicoes["aderencia_status"], ("SECO", "GRIP PERFEITO"))


class TestMonotonia(_Base):
    def test_mais_chuva_passada_nunca_melhora_nada(self):
        ant = None
        for mm in (0, 1, 2, 4, 6, 8, 12, 20, 40):
            c = self.sim(chuva_passada={6: float(mm)}).condicoes
            atual = (c["acumulo_ef"], ADER_SEV[c["aderencia_status"]], sev_v(exibido(c)),
                     sev_v(c["fds_d1_veredicto"]), sev_v(c["fds_d2_veredicto"]))
            if ant:
                for i, nome in enumerate(("acumulo", "aderência", "veredicto", "d1", "d2")):
                    self.assertGreaterEqual(atual[i], ant[i], (mm, nome, ant, atual))
            ant = atual

    def test_mais_chuva_prevista_nunca_melhora_o_veredicto(self):
        for hora in (1, 3, 8, 20):
            ant = -1
            for mm in (0, 1, 2, 4, 6, 8, 12, 20, 40):
                c = self.sim(chuva_futura={hora: float(mm)}).condicoes
                s = sev_v(exibido(c))
                self.assertGreaterEqual(s, ant, (hora, mm, c["veredicto"], c["veredicto_12h"]))
                ant = s

    def test_mais_rajada_prevista_nunca_melhora_o_veredicto(self):
        ant = -1
        for ms in (2, 6, 9, 11, 12, 14, 17, 22):
            c = self.sim(rajada_futura_ms=float(ms)).condicoes
            s = sev_v(exibido(c))
            self.assertGreaterEqual(s, ant, (ms, c["veredicto"]))
            ant = s


class TestTextoEmTodosOsCenarios(_Base):
    def test_texto_coerente(self):
        cenarios = [
            {}, {"chuva_passada": {6: 8.0}}, {"chuva_passada": {k_antes_de_ontem(): 20.0}},
            {"chuva_futura": {3: 6.0, 4: 6.0}}, {"ow_hoje": 10.0}, {"nowcast": {1: 5.0}},
            {"rajada_futura_ms": 15.0}, {"owm_fora": True, "chuva_futura": {2: 9.0}},
            {"trail_type": "bikepark", "chuva_passada": {6: 10.0}},
            {"chuva_passada": {k: 0.3 for k in range(1, 9)}, "umidade": 95, "nuvens": 95, "weather_code_hist": 53},
        ]
        for kw in cenarios:
            with self.subTest(**{k: str(v)[:40] for k, v in kw.items()}):
                self.assertTextoCoerente(self.sim(**kw))


if __name__ == "__main__":
    unittest.main()
