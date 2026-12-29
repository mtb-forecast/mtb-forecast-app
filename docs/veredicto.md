# Mapa de Veredictos — MTB Forecaster

> Atualizado em 28/12/2026 (vento previsto só nas próximas 12h; override de vento de D+1..D+3 removido;
> garoa de modelo descartada com METAR seco). Antes, 27/12/2026 (regra única do 12h em `mtb_regras_previsao.py`; previsão não mexe na aderência;
> previsão conta no máximo 2 pontos; rajada de 40–50 km/h pesa 2, com pisos; relato usa o limiar do modelo;
> tempo no ponto do grupo de clima por distância)
> com a calibração de produção (`tests/fixtures/calibracao_modelo_25dez2026.json`)
> e o código de `veredicto()`, dos overrides e de `ajustar_por_observacoes()` em `mtb-forecast.py`.

## De onde vêm os dados

O veredicto junta duas coisas que vêm de lugares diferentes:

| Entrada | Vem de | Fatores |
|---|---|---|
| Tempo (previsto e passado) | **ponto do grupo de clima** (`mtb_grupo_clima`: trilhas a até 2 km no mesmo grupo, ponto no centro; ver [fluxos.md, fluxo 2b](fluxos.md#2b-grupo-de-clima-por-distância-mtb_grupo_clima)) | chuva prevista, pico de 3h, próximas 3h, vento e rajada previstos (12h), vento histórico, regra das 12h |
| Solo e trilha | **cada trilha** | aderência (pela mata e pelo solo da trilha, `chuva_penetracao`), inclinação, `trail_type`, exposição (limiar da rajada), confirmação do lag pelo METAR mais próximo da trilha, relatos |

Por isso duas trilhas do mesmo grupo recebem a mesma previsão, mas podem ter veredictos diferentes: a mata
fechada segura mais chuva, o solo seca em ritmos diferentes, e a inclinação e o tipo de trilha mudam o risco.
O Hourly busca a previsão uma vez por grupo e calcula o `veredicto_12h` de cada trilha a partir dela (grava só
nas que têm modelo de solo, nunca em `SEM FAVORITO`). Como a regra das 12h só olha o tempo, trilhas do mesmo grupo recebem o mesmo nível do Hourly, e cada uma
só grava se ele for mais grave que o 12h dela. Fluxo do Hourly em
[fluxos.md, fluxo 2c](fluxos.md#2c-hourly-mtb-forecast-onlypy--previsão-por-grupo-de-clima).

## Escala de risco

| Risco | Veredicto |
|-------|-----------|
| 0 – 1 | ✅ DROP LIBERADO |
| 2 – 3 | ⚠️ DROP LIBERADO - Veja os alertas |
| ≥ 4   | 🛑 MELHOR ESPERAR |

Os limiares ficam na tabela `veredicto_limiares` (`limiar_max` 1 e 3). Sem a tabela, o código usa 1 e 3.
O risco nunca fica negativo (`max(0, risco)`).

**A previsão conta uma vez só** (`_TETO_PONTOS_PREVISAO = 2`, 27/12/2026). Os fatores marcados com 🔮 nas
tabelas abaixo vêm só da previsão e somam, juntos, no máximo 2 pontos (a melhora prevista desconta dentro
dessa soma):

```python
risco = max(0, risco_solo_e_estrutura + min(risco_previsao, 2))
```

Antes, a mesma chuva prevista entrava 4 ou 5 vezes (`rain_alto`, pico de 3h, piora prevista, inclinada com
chuva...). Em 27/12, 6 trilhas com grip perfeito e céu limpo estavam em MELHOR ESPERAR (ZigZag com 9 mm
previstos, Trilha do cipó com 7.7 mm). Com o solo bom, a previsão sozinha leva no máximo a "Veja os alertas";
MELHOR ESPERAR por previsão vem só das regras fortes (override das 12h e pisos de rajada).

**Pisos de rajada prevista** (constantes de `mtb_regras_previsao.py`), aplicados depois da soma: rajada
≥ 40 km/h nunca sai DROP LIBERADO limpo (risco ≥ limiar 1 + 1) e ≥ 50 km/h sempre sai MELHOR ESPERAR
(risco ≥ limiar 2 + 1).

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
| 🔮 pico_3h_muito_alto | 3 | maior soma de 3h seguidas na previsão ≥ 15 mm |
| 🔮 pico_3h_alto | 1 | pico 3h ≥ 10 mm |
| 🔮 chuva_iminente_alta | 2 | soma das próximas 3h ≥ 10 mm |
| 🔮 chuva_iminente | 1 | soma das próximas 3h ≥ 5 mm |
| 🔮 rain_alto | 1 | chuva prevista ≥ 8 mm |

### Vento

| Fator | Peso | Condição |
|-------|------|----------|
| 🔮 vento_alto | 1 | vento sustentado previsto ≥ 12 m/s nas próximas 12h |
| rajada_tempestade | 2 | rajada prevista ≥ 40 km/h (era 3 até 27/12/2026, migration `20261227150000`; com 3, grip perfeito + 40 km/h em trilha natural dava MELHOR ESPERAR). Fora do teto da previsão, com os pisos acima |
| 🔮 rajada_prevista | 1 | rajada prevista ≥ 25 km/h (aberta) ou ≥ 30 km/h (fechada/mista), abaixo de 40 |
| vento_estrutural_alto | 2 | vento histórico nível 3 (tempestade) |
| vento_estrutural_med | 1 | vento histórico nível 2 (ventos fortes) |
| solo_encharcado | 1 | vento histórico nível 1 ou 2 com solo não descansado |

O vento histórico é o das 48h passadas, e o motivo diz isso (29/12/2026): "vento de tempestade nas
últimas 48h — risco de árvores caídas na trilha", "ventos fortes nas últimas 48h — atenção a galhos e
árvores na trilha", "vento moderado nas últimas 48h com solo encharcado — atenção a galhos". Antes, "vento
de tempestade — risco alto de queda de árvores" parecia previsão (Descida Bananal, com rajada prevista de 19 km/h).

### Terreno e tipo de trilha

| Fator | Peso | Condição |
|-------|------|----------|
| inclinacao_alta | 2 | inclinação > 30%, só com BOA - ÚMIDO ou BAIXA (antes bastava chuva prevista ou 0.1 mm no solo) |
| inclinacao_media | 1 | inclinação > 20%, mesma condição |
| trilha_natural_umida | 1 | `trail_type=natural` com BOA - ÚMIDO ou BAIXA |
| 🔮 trilha_natural_inclinada | 1 | natural, inclinação > 20% e chuva prevista (quando não pegou o anterior) |
| bikepark_saturado | 2 | bikepark com solo saturado |
| bikepark_reduz | −1 | bikepark fora de BAIXA ADERÊNCIA |

### Tendência (aderência prevista nos próximos blocos de 6h)

| Fator | Peso | Condição |
|-------|------|----------|
| 🔮 piora_prevista_severa | 2 | aderência futura vai para BAIXA |
| 🔮 piora_prevista | 1 | vai de SECO/GRIP para BOA - ÚMIDO |
| 🔮 melhora_prevista | −1 | aderência futura melhor que a atual |

A chuva prevista passa pela mata (`chuva_penetracao`) antes de virar acúmulo na aderência futura.

---

## Ajustes depois do modelo (nesta ordem, no loop principal)

1. **`_aplicar_override_chuva_futura`**: chuva e rajada das próximas 12h, aplicado ao veredicto de 48h
   **e ao de 12h**, pela regra única `nivel_previsao_12h` de `mtb_regras_previsao.py` (a mesma do Hourly):

   | Nível | Condição (qualquer uma) | Efeito |
   |---|---|---|
   | MELHOR ESPERAR | chuva em 12h > 20 mm · ≥ 10 mm em 3h dentro das 12h · rajada em 12h ≥ 50 km/h (eram 10 mm e 7 mm até 27/12/2026: o Mobai, com grip, céu limpo e 10.6 mm previstos, saía ESPERAR) | DROP LIBERADO (limpo ou com alertas) → MELHOR ESPERAR |
   | Alerta | chuva em 12h > 3 mm · um dos 2 primeiros blocos de 6h > 3 mm · ≥ 3 mm em 3h · rajada em 12h ≥ 40 km/h | DROP LIBERADO limpo → "Veja os alertas" |

   **Não mexe na aderência** (27/12/2026): ela é o solo de agora, e previsão não é chuva que caiu. Trilha em
   BAIXA ADERÊNCIA fica como está (já dá ESPERAR). Mudou um limiar: mudar só no módulo;
   `tests/test_regras_previsao.py` falha se o pipeline e o Hourly divergirem.
2. ~~`_aplicar_override_vento_futuro`~~ **removido em 28/12/2026** (regra do usuário): o vento de D+1 a
   D+3 punha hoje em MELHOR ESPERAR. O veredicto do dia vê só o vento das próximas 12h (os dois, 12h e 48h);
   tempestade num dia futuro deixa só o card daquele dia em MELHOR ESPERAR.
3. **`ajustar_por_observacoes`** (relatos de riders das últimas 24h): seco −1, grip/boa 0, baixa +1,
   lama +2, teto de +2. Só piora. Vira MELHOR ESPERAR com a mesma régua do `veredicto()`: risco acima de
   `veredicto_limiares[1]` (hoje 3); antes bastava risco ≥ 3. Relato de lama põe a aderência em BAIXA e o
   veredicto em MELHOR ESPERAR.
4. **`finalizar_narrativa`**: o texto é gerado só depois disso, com o veredicto exibido.

## Veredicto exibido

O app, o e-mail, o Story e o texto mostram o **pior entre o veredicto de 12h e o de 48h**
(`selecionarVeredicto` em `lib/veredicto.ts`, `_veredicto_exibido()` no Python). O status `fechada`
relatado por riders nos últimos 7 dias vence o modelo. O Hourly (`mtb-forecast-only.py`, a cada 4h)
recalcula o `veredicto_12h` com a mesma regra (`veredicto_12h_simples` → `nivel_previsao_12h`) e só grava se o
novo for mais grave (`deve_gravar_veredicto_12h`: ESPERAR/EVITAR > ALERTA > resto). Nunca melhora e nunca
grava em trilha sem favorito. Ele não refaz o veredicto de 48h nem o dos cards D+1 a D+3 (`fds_d*_veredicto`),
que ficam os da rodada completa; só os números desses cards mudam. Limitação: um alerta que some da previsão fica
até a próxima rodada completa, e o texto só é refeito na rodada completa. Trilha sem favorito não tem veredicto: o app mostra "Previsão climática" em azul claro
(`classificarVeredicto` → tom `azul`), só com o clima.

## Invariantes (testadas em `tests/test_modelo_veredicto.py` e `tests/test_pipeline_cenarios.py`)

- Mais chuva, passada ou prevista, ou mais rajada nunca melhora o veredicto.
- BAIXA ADERÊNCIA nunca sai como DROP LIBERADO limpo.
- Os overrides só pioram.
- Com SECO ou GRIP, a previsão sozinha (sem as regras fortes) não passa de "Veja os alertas".
- A previsão nunca muda a aderência de agora (`aderencia_status`, `acumulo_ef`).
- Pipeline e Hourly dão o mesmo nível para os mesmos números (`tests/test_regras_previsao.py`).
