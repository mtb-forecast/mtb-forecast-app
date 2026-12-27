"""Regra única de chuva e rajada nas próximas 12h, usada pelos dois scripts que gravam o
veredicto de 12h (27/12/2026):

  · mtb-forecast.py (pipeline completo): `_aplicar_override_chuva_futura`, nos veredictos de
    12h e de 48h;
  · mtb-forecast-only.py (Hourly, a cada 4h): `veredicto_12h_simples`, que só piora o
    veredicto de 12h gravado.

Antes cada script tinha os seus limiares, e eles divergiam: 10.0 mm em 12h davam
"Veja os alertas" no pipeline (> 10) e "Melhor esperar" no Hourly (>= 10), e 7 mm em 3h só
forçavam ESPERAR no Hourly. A trilha mudava de cor na rodada seguinte do Hourly sem o tempo
ter mudado. `tests/test_regras_previsao.py` roda os dois scripts com os mesmos números e
falha se eles divergirem.

Só biblioteca padrão (o Hourly não instala dependências).
"""

# 27/12/2026: eram 10 mm e 7 mm. Com o solo bom, 10.6 mm previstos e céu limpo davam
# MELHOR ESPERAR no Mobai; a previsão sozinha agora só força ESPERAR em chuva forte de verdade.
CHUVA_12H_ESPERAR_MM = 20.0   # total nas 12h, estritamente acima
PICO_3H_ESPERAR_MM   = 10.0   # maior soma de 3h seguidas dentro das 12h
RAJADA_ESPERAR_KMH   = 50.0   # tempestade (mesmo limiar de _aplicar_override_vento_futuro)

CHUVA_12H_ALERTA_MM  = 3.0    # total nas 12h, estritamente acima
BLOCO_6H_ALERTA_MM   = 3.0    # um dos 2 primeiros blocos de 6h, estritamente acima
PICO_3H_ALERTA_MM    = 3.0
RAJADA_ALERTA_KMH    = 40.0

ESPERAR = 2
ALERTA  = 1
NADA    = 0


def nivel_previsao_12h(rain_12h: float, pico_3h_12h: float = 0.0, rajada_12h: float = 0.0,
                       blocos_6h_mm: list | None = None) -> tuple[int, list[str]]:
    """(nível, motivos). Nível 2 = MELHOR ESPERAR, 1 = no mínimo "Veja os alertas", 0 = nada.

    rain_12h: chuva prevista nas próximas 12h (mm). pico_3h_12h: maior soma de 3h seguidas
    dentro dessas 12h. rajada_12h: maior rajada nas 12h (km/h). blocos_6h_mm: chuva dos
    blocos de 6h a partir de agora (só os 2 primeiros contam).
    """
    rain   = rain_12h or 0.0
    pico   = pico_3h_12h or 0.0
    rajada = rajada_12h or 0.0
    bloco  = max((b or 0.0 for b in (blocos_6h_mm or [])[:2]), default=0.0)

    if rain > CHUVA_12H_ESPERAR_MM or pico >= PICO_3H_ESPERAR_MM or rajada >= RAJADA_ESPERAR_KMH:
        motivos = []
        if rain > CHUVA_12H_ESPERAR_MM:
            motivos.append(f"chuva intensa prevista nas próximas 12h ({rain:.0f}mm) — aguarde condições melhores")
        if pico >= PICO_3H_ESPERAR_MM:
            motivos.append(f"pancada forte prevista nas próximas 12h ({pico:.0f}mm em 3h)")
        if rajada >= RAJADA_ESPERAR_KMH:
            motivos.append(f"rajadas de tempestade nas próximas 12h ({rajada:.0f} km/h)")
        return ESPERAR, motivos

    motivos = []
    if rain > CHUVA_12H_ALERTA_MM or bloco > BLOCO_6H_ALERTA_MM or pico >= PICO_3H_ALERTA_MM:
        motivos.append("chuva prevista nas próximas 12h — avalie as condições antes de pedalar")
    if rajada >= RAJADA_ALERTA_KMH:
        motivos.append(f"ventos fortes nas próximas 12h — rajadas de até {rajada:.0f} km/h")
    return (ALERTA if motivos else NADA), motivos
