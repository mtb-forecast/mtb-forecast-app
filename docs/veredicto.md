# Mapa de Veredictos — MTB Forecaster

> Atualizado em 27/12/2026 (regra única do 12h em `mtb_regras_previsao.py`; previsão não mexe na aderência)
> com a calibração de produção (`tests/fixtures/calibracao_modelo_25dez2026.json`)
> e o código de `veredicto()`, dos overrides e de `ajustar_por_observacoes()` em `mtb-forecast.py`.

## Escala de risco

| Risco | Veredicto |
|-------|-----------|
| 0 – 1 | ✅ DROP LIBERADO |
| 2 – 3 | ⚠️ DROP LIBERADO - Veja os alertas |
| ≥ 4   | 🛑 MELHOR ESPERAR |

Os limiares ficam na tabela `veredicto_limiares` (`limiar_max` 1 e 3). Sem a tabela, o código usa 1 e 3.
O risco nunca fica negativo (`max(0, risco)`).

---

## Fatores e pesos — tabela `veredicto_pesos`

### Aderência (base do risco)

| Fator | Peso | Quando ocorre |
|-------|------|---------------|
| aderencia_baixa | 4 | aderência BAIXA ADERÊNCIA (`ef_normalizado` ≥ 7) |
| aderencia_boa_umido | 2 | BOA ADERÊNCIA - ÚMIDO (3 a 7), ou garoa ativa, que rebaixa GRIP para BOA |
| aderencia_grip | 1 | GRIP PERFEITO (0 a 3) |
| *(SECO)* | *0* | *`ef_normalizado` ≤ 0* |

### Chuva

| Fator | Peso | Condição |
|-------|------|----------|
| pico_3h_muito_alto | 3 | maior soma de 3h seguidas na previsão ≥ 15 mm |
| pico_3h_alto | 1 | pico 3h ≥ 10 mm |
| chuva_iminente_alta | 2 | soma das próximas 3h ≥ 10 mm |
| chuva_iminente | 1 | soma das próximas 3h ≥ 5 mm |
| rain_alto | 1 | chuva prevista ≥ 8 mm |

### Vento

| Fator | Peso | Condição |
|-------|------|----------|
| vento_alto | 1 | vento sustentado previsto ≥ 12 m/s |
| rajada_tempestade | 3 | rajada prevista ≥ 40 km/h |
| rajada_prevista | 1 | rajada prevista ≥ 25 km/h (aberta) ou ≥ 30 km/h (fechada/mista), abaixo de 40 |
| vento_estrutural_alto | 2 | vento histórico nível 3 (tempestade) |
| vento_estrutural_med | 1 | vento histórico nível 2 (ventos fortes) |
| solo_encharcado | 1 | vento histórico nível 1 ou 2 com solo não descansado |

### Terreno e tipo de trilha

| Fator | Peso | Condição |
|-------|------|----------|
| inclinacao_alta | 2 | inclinação > 30%, só com solo úmido ou chuva prevista |
| inclinacao_media | 1 | inclinação > 20%, mesma condição |
| trilha_natural_umida | 1 | `trail_type=natural` com BOA - ÚMIDO ou BAIXA |
| trilha_natural_inclinada | 1 | natural, inclinação > 20% e chuva prevista (quando não pegou o anterior) |
| bikepark_saturado | 2 | bikepark com solo saturado |
| bikepark_reduz | −1 | bikepark fora de BAIXA ADERÊNCIA |

### Tendência (aderência prevista nos próximos blocos de 6h)

| Fator | Peso | Condição |
|-------|------|----------|
| piora_prevista_severa | 2 | aderência futura vai para BAIXA |
| piora_prevista | 1 | vai de SECO/GRIP para BOA - ÚMIDO |
| melhora_prevista | −1 | aderência futura melhor que a atual |

A chuva prevista passa pela mata (`chuva_penetracao`) antes de virar acúmulo na aderência futura.

---

## Ajustes depois do modelo (nesta ordem, no loop principal)

1. **`_aplicar_override_chuva_futura`**: chuva e rajada das próximas 12h, aplicado ao veredicto de 48h
   **e ao de 12h**, pela regra única `nivel_previsao_12h` de `mtb_regras_previsao.py` (a mesma do Hourly):

   | Nível | Condição (qualquer uma) | Efeito |
   |---|---|---|
   | MELHOR ESPERAR | chuva em 12h > 10 mm · ≥ 7 mm em 3h dentro das 12h · rajada em 12h ≥ 50 km/h | DROP LIBERADO (limpo ou com alertas) → MELHOR ESPERAR |
   | Alerta | chuva em 12h > 3 mm · um dos 2 primeiros blocos de 6h > 3 mm · ≥ 3 mm em 3h · rajada em 12h ≥ 40 km/h | DROP LIBERADO limpo → "Veja os alertas" |

   **Não mexe na aderência** (27/12/2026): ela é o solo de agora, e previsão não é chuva que caiu. Trilha em
   BAIXA ADERÊNCIA fica como está (já dá ESPERAR). Mudou um limiar: mudar só no módulo;
   `tests/test_regras_previsao.py` falha se o pipeline e o Hourly divergirem.
2. **`_aplicar_override_vento_futuro`**: rajada nos dias D+1 a D+3 ≥ 50 km/h → MELHOR ESPERAR;
   de 40 a 50 km/h → "Veja os alertas". Os overrides só pioram o veredicto.
3. **`ajustar_por_observacoes`** (relatos de riders): seco −1, grip/boa 0, baixa +1, lama +2,
   teto de +2. Relato de lama põe a aderência em BAIXA e o veredicto em MELHOR ESPERAR.
4. **`finalizar_narrativa`**: o texto é gerado só depois disso, com o veredicto exibido.

## Veredicto exibido

O app, o e-mail, o Story e o texto mostram o **pior entre o veredicto de 12h e o de 48h**
(`selecionarVeredicto` em `lib/veredicto.ts`, `_veredicto_exibido()` no Python). O status `fechada`
relatado por riders nos últimos 7 dias vence o modelo. O Hourly (`mtb-forecast-only.py`, a cada 4h)
recalcula o `veredicto_12h` com a mesma regra (`veredicto_12h_simples` → `nivel_previsao_12h`) e só grava se o
novo for mais grave (`deve_gravar_veredicto_12h`: ESPERAR/EVITAR > ALERTA > resto). Nunca melhora e nunca
grava em trilha sem favorito. Limitação: um alerta que some da previsão fica até a próxima rodada completa. Trilha sem favorito não tem veredicto: o app mostra "Previsão climática" em azul claro
(`classificarVeredicto` → tom `azul`), só com o clima.

## Invariantes (testadas em `tests/test_modelo_veredicto.py` e `tests/test_pipeline_cenarios.py`)

- Mais chuva, passada ou prevista, ou mais rajada nunca melhora o veredicto.
- BAIXA ADERÊNCIA nunca sai como DROP LIBERADO limpo.
- Os overrides só pioram.
- A previsão nunca muda a aderência de agora (`aderencia_status`, `acumulo_ef`).
- Pipeline e Hourly dão o mesmo nível para os mesmos números (`tests/test_regras_previsao.py`).
