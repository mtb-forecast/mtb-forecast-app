# MTB Forecast — Inventário Completo de Tabelas Supabase

> Referência montada a partir de `mtb-forecast.py`, dos scripts, das migrations SQL e do código Next.js.
> **Atualizado em 27/12/2026** com a lista real do banco (58 tabelas no schema `public`, todas com RLS;
> entraram `provas` e `provas_instagram`).
> As tabelas do Strava pessoal (`trilhas_pessoais`, `strava_segmentos_config`, `strava_config_sugestoes`,
> `condicoes_strava`) e `trilhas_pendentes` não existem mais: trilha nova entra direto em `trilhas`
> (`aprovada = true`) pelo import de GPX em `/trilhas/cadastrar`.
> Valores de calibração do modelo: `tests/fixtures/calibracao_modelo_25dez2026.json` (sem segredos).

---

## Visão Geral por Grupo

| Grupo | Tabelas | Propósito |
|---|---|---|
| [Configuração do Modelo](#grupo-1--configuração-do-modelo) | 16 (+ legadas) | Dados de negócio que alimentam o algoritmo Python |
| [Trilhas e Condições](#grupo-2--trilhas-e-condições) | 7 | Cadastro de trilhas, resultados, blocos de previsão, histórico e trechos |
| [Usuários e social](#grupo-3--usuários-e-social) | 7 | Perfis, favoritas, seguidores, feed, bicicletas, assinaturas |
| [Interações](#grupo-4--interações) | 2 | Avaliações de riders e aprovações administrativas |
| [Seleções](#grupo-5--seleções) | 4 | Grupos de trilhas compartilhados entre riders |
| [Pump Tracks](#grupo-6--pump-tracks) | 4 | Locais pump track com previsão, fotos e avaliações |
| [Alertas de risco](#grupo-7--alertas-de-risco) | 2 | Calor e fogo perto das trilhas monitoradas |
| [Conteúdo e Instagram](#grupo-8--conteúdo-e-instagram) | 4 | Dicas, notícias climáticas e frases |
| [Operação](#grupo-9--operação) | 4 | Interruptores, consumo e limites de API, rodadas do pipeline |
| [Provas](#grupo-10--provas) | 2 | Calendário de provas de Enduro, DH e Mountain Bike e Stories já postados |

---

## Grupo 1 — Configuração do Modelo

Todas as tabelas deste grupo têm:
- **RLS ativa** com policy de leitura pública (`FOR SELECT USING (true)`)
- Campo `ativo boolean DEFAULT true` — apenas registros `ativo=true` são lidos pelo agente
- Carregadas **uma vez no startup** e mantidas em cache Python até o processo encerrar

---

### `configuracoes_sistema`

Chave-valor central do sistema. Absorveu `score_config` na Fase 5, categorizada por `grupo`.

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | serial PK | Auto-incremento |
| `chave` | text UNIQUE | Nome da configuração |
| `valor` | text | Valor (sempre string; conversão feita no Python) |
| `grupo` | text | Categoria: `sistema`, `secagem`, `aderencia`, `solo`, `scoring` |
| `ativo` | boolean DEFAULT true | Controle de ativação |

**Registros presentes:**

| Chave | Valor | Grupo | Uso no sistema |
|---|---|---|---|
| `meia_vida_min` | `4` | `secagem` | Clamp mínimo da meia_vida final (horas) |
| `meia_vida_max` | `72` | `secagem` | Clamp máximo da meia_vida final (horas) |
| `aderencia_recovery_mult` | `2.5` | `aderencia` | Multiplicador do fator de recuperação de aderência |
| `altitude_bonus_min` | `1200` | `solo` | Altitude de corte para bônus de absorção (metros) |
| `altitude_bonus` | `0.05` | `solo` | Valor somado ao fator_absorcao_base acima do corte |
| `coef_rain` | `0.6` | `scoring` | `impacto = rain_mm × 0.6` (solo descansado, pico < 10) |
| `coef_pico_descansado` | `0.7` | `scoring` | `impacto = pico_3h × 0.7` (solo descansado, pico ≥ 10) |
| `coef_pico_molhado` | `1.0` | `scoring` | `impacto = pico_3h × 1.0` (solo saturado, pico ≥ 10) |
| `coef_acumulo` | `0.3` | `scoring` | `impacto = rain + acumulo_ef × 0.3` (solo saturado, pico < 10) |
| `coef_base` | `10.0` | `scoring` | `score = impacto × 10.0` — escala 0–100 |
| `pico_threshold` | `10.0` | `scoring` | Limiar de ativação da lógica de pico (mm) |
| `bikepark_acumulo_threshold` | `5.0` | `scoring` | Gatilho de saturação para o desconto de score do bikepark |
| `bikepark_saturado_threshold` | `10.0` | `scoring` | Fallback de saturação quando `threshold_sazonal` indisponível |
| *(segredos)* | — | `sistema` | A tabela também guarda credenciais (e-mail, Stripe, Telegram legado). **Nunca exportá-la inteira**: o fixture de testes leva só os parâmetros numéricos |

**Usado em:**
- `mtb-forecast.py` → `_get_config(chave)` — busca lazy com fallback para `os.getenv()`
- `mtb-forecast.py` → `_carregar_score_config()` — filtra `grupo=eq.scoring`
- `mtb-forecast.py` → `fator_absorcao()` — lê `altitude_bonus_min` / `altitude_bonus`
- `mtb-forecast.py` → `_ajustar_meia_vida_clima()` — lê `meia_vida_min`/`meia_vida_max`
- `mtb-forecast.py` → `calcular_aderencia()` — lê `aderencia_recovery_mult`

---

### `tabela_solo`

Tabela mestra de composição do solo por tipo, bioma e região.

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | serial PK | Auto-incremento |
| `solo_type` | text | `terra`, `preto`, `misto`, `misto_mg`, `pedra`, `ferro` |
| `bioma` | text | Ex: `Mata Atlântica`, `Cerrado` — `NULL` = wildcard |
| `regiao` | text | Sigla do estado: `SP`, `MG` — `NULL` = wildcard |
| `clay_pct` | numeric | % de argila (0–100) |
| `sand_pct` | numeric | % de areia (0–100) |
| `texture_class` | text | Ex: `Franco-argiloso`, `Argiloso` |

**Prioridade de lookup (3 níveis):**
1. Match exato: `solo_type + bioma + regiao`
2. Match: `solo_type + bioma + regiao=NULL`
3. Fallback: `solo_type + bioma=NULL + regiao=NULL`

**Usado em:**
- `mtb-forecast.py` → `_carregar_tabela_solo()` / `_lookup_solo()` → `buscar_solo_openlandmap()`
- `app/(app)/admin/tabelas/page.tsx` → painel admin de edição com dupla aprovação

---

### `threshold_sazonal`

Thresholds mensais de saturação por região. **Atualizado em jun/2026**: adicionadas entradas para macro-regiões além de UFs específicos.

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | serial PK | Auto-incremento |
| `regiao` | text | Sigla do estado (`SP`, `MG`, `RJ`, `SC`, `RS`, `PR`) OU macro-região (`SUDESTE`, `SUL`, `NORTE`, `NORDESTE`, `CENTRO-OESTE`) OU `DEFAULT` |
| `mes` | integer | Mês (1–12) |
| `threshold_descansado` | numeric | mm de `acumulo_ef` acima do qual o solo está saturado |
| `threshold_saturado` | numeric | mm para considerar bikepark saturado |

**Cascata de lookup Python `_threshold_tabela(regiao, mes)`:**
1. Busca por UF exata (ex: `SP`)
2. Se não encontrado: busca pela macro-região (`_macro_regiao(uf)` → `SUDESTE`)
3. Se não encontrado: busca `DEFAULT`

**Entradas por macro-região (valores de referência — dados reais no Supabase):**

| regiao | jan | abr | jul | out |
|---|---|---|---|---|
| SUDESTE | 3.0mm / 7.0mm | 5.0mm / 10.0mm | 8.0mm / 15.0mm | 5.0mm / 10.0mm |
| SUL | 4.0mm / 9.0mm | 6.0mm / 12.0mm | 9.0mm / 17.0mm | 6.0mm / 12.0mm |
| NORTE | 1.5mm / 5.0mm | 1.5mm / 5.0mm | 3.0mm / 8.0mm | 2.0mm / 6.0mm |
| NORDESTE | 5.0mm / 11.0mm | 4.0mm / 10.0mm | 6.0mm / 13.0mm | 5.0mm / 11.0mm |
| CENTRO-OESTE | 2.5mm / 6.0mm | 4.5mm / 9.0mm | 8.0mm / 15.0mm | 4.0mm / 9.0mm |

**Formato:** `threshold_descansado / threshold_saturado`

**Usado em:**
- `mtb-forecast.py` → `_carregar_threshold_sazonal()` → `threshold_solo_descansado()`
- `mtb-forecast.py` → `threshold_bikepark_saturado()`
- `app/(app)/admin/tabelas/page.tsx` → painel admin de edição

---

### `meia_vida_secagem`

Taxa de secagem base por tipo de solo, exposição e região. **Atualizado em jun/2026**: adicionada coluna `regiao`.

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | serial PK | Auto-incremento |
| `solo_type` | text | `terra`, `preto`, `misto`, `misto_mg`, `pedra`, `ferro` |
| `exposicao` | text | `aberta` ou `fechada` |
| `regiao` | text | `DEFAULT` ou macro-região: `SUDESTE`, `SUL`, `NORTE`, `NORDESTE`, `CENTRO-OESTE` |
| `meia_vida_h` | numeric | Horas para perder 50% da umidade (base, antes de ajustes) |

**Cascata de lookup Python `_meia_vida(trail)`:**
1. Busca por `(solo_type, exposicao, macro_regiao_exata)`
2. Se não encontrado: busca por `(solo_type, exposicao, "DEFAULT")`
3. Se não encontrado: usa `24` com log `[ERRO CRÍTICO]`

**Valores regionais para `terra/fechada` (tipo mais comum):**

| regiao | meia_vida_h | Fator vs DEFAULT | Razão |
|---|---|---|---|
| DEFAULT / SUDESTE | 36h | × 1.00 | Referência calibrada para SP/MG/RJ/ES |
| SUL | 46h | × 1.28 | Inverno frio + alta umidade relativa |
| NORTE | 56h | × 1.55 | Umidade amazônica permanente — solo quase nunca seca |
| NORDESTE | 23h | × 0.64 | Clima seco e quente — secagem acelerada |
| CENTRO-OESTE | 31h | × 0.86 | Cerrado — seco na estiagem, úmido no verão |

**Valores DEFAULT (terra/misto) por exposição:**

| solo_type | aberta | fechada |
|---|---|---|
| `ferro` | 8h | 14h |
| `pedra` | 6h | 10h |
| `preto` | 14h | 24h |
| `misto_mg` | 12h | 18h |
| `misto` | 18h | 28h |
| `terra` | 24h | 36h |

**Usado em:**
- `mtb-forecast.py` → `_carregar_meia_vida()` → `_meia_vida(trail)`
- `mtb-forecast.py` → `calcular_acumulo_ef()` — `meia_vida_h` alimenta o peso exponencial
- `app/(app)/admin/tabelas/page.tsx` → painel admin de edição

---

### `enso_config`

Fases do ENSO (El Niño / La Niña) e multiplicadores genéricos (não-regionais). Usado como fallback quando `enso_regional_mult` não tem entrada para a região.

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | serial PK | Auto-incremento |
| `fase` | text | `el_nino_forte`, `el_nino`, `neutro`, `la_nina`, `la_nina_forte` |
| `oni_min` | numeric | Limite inferior do ONI (null = sem limite) |
| `oni_max` | numeric | Limite superior do ONI (null = sem limite) |
| `multiplicador` | numeric | Fator aplicado sobre o threshold sazonal (genérico, não-regional) |
| `emoji` | text | Emoji exibido no resultado |
| `ativo` | boolean | Controle de ativação |
| `created_at` | timestamptz | Timestamp de criação |

**Valores atuais:**

| fase | oni_min | oni_max | mult | emoji |
|---|---|---|---|---|
| `el_nino_forte` | 1.5 | — | 0.75 | 🔥 |
| `el_nino` | 0.5 | 1.5 | 0.85 | ☀️ |
| `neutro` | -0.5 | 0.5 | 1.00 | 🌤️ |
| `la_nina` | -1.5 | -0.5 | 1.15 | 🌧️ |
| `la_nina_forte` | — | -1.5 | 1.25 | ⛈️ |

**Nota:** `classificar_enso()` agora retorna `fase_raw` (`"el_nino"`, `"la_nina"`, `"neutro"` etc.) além dos campos existentes — usado como chave de lookup em `enso_regional_mult`.

**Fallback:** `[{"fase": "neutro", "multiplicador": 1.00, ...}]`

**Usado em:**
- `mtb-forecast.py` → `_carregar_enso_config()` → `classificar_enso(oni)`
- `mtb-forecast.py` → `threshold_solo_descansado()` — fallback quando `enso_regional_mult` não tem entrada

---

### `enso_regional_mult`

**NOVA tabela (jun/2026).** Multiplicadores ENSO específicos por fase × macro-região. NORTE e NORDESTE têm lógica **inversa** (El Niño = seca = threshold sobe = rider mais conservador).

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | serial PK | Auto-incremento |
| `fase_raw` | text | `el_nino_forte`, `el_nino`, `neutro`, `la_nina`, `la_nina_forte` |
| `macro_regiao` | text | `NORTE`, `NORDESTE`, `CENTRO-OESTE`, `SUDESTE`, `SUL` |
| `multiplicador` | numeric | Fator sobre o threshold sazonal. > 1.0 = mais conservador (seco); < 1.0 = mais permissivo (chuva) |
| `descricao` | text | Explicação da lógica climática regional |
| `ativo` | boolean DEFAULT true | Controle de ativação |

**Valores por macro-região:**

| macro_regiao | el_nino_forte | el_nino | neutro | la_nina | la_nina_forte |
|---|---|---|---|---|---|
| SUDESTE | 0.72 | 0.82 | 1.00 | 1.18 | 1.30 |
| SUL | 0.69 | 0.79 | 1.00 | 1.22 | 1.37 |
| NORTE | 1.25 | 1.18 | 1.00 | 0.82 | 0.75 |
| NORDESTE | 1.35 | 1.25 | 1.00 | 0.78 | 0.70 |
| CENTRO-OESTE | 0.90 | 0.94 | 1.00 | 1.06 | 1.12 |

**Lógica inversa NORTE/NORDESTE:**
- El Niño = padrão seco no Norte/Nordeste → threshold SOBE → modelo mais conservador (mult > 1.0)
- La Niña = padrão chuvoso no Norte/Nordeste → threshold DESCE → modelo mais permissivo (mult < 1.0)

**Função Python `_enso_mult_regional(enso, uf)`:**
```python
macro = _macro_regiao(uf)  # converte UF → macro-região
chave = (enso["fase_raw"], macro)
mult = _CACHE_ENSO_REGIONAL.get(chave, enso["mult"])  # fallback para enso_config
```

**Usado em:**
- `mtb-forecast.py` → `_enso_mult_regional()` → `threshold_solo_descansado()`
- `mtb-forecast.py` → `threshold_bikepark_saturado()`

---

### `aderencia_thresholds`

Faixas de `efetivo_combinado` que mapeiam para os status de aderência do rider.

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | serial PK | Auto-incremento |
| `status` | text | `SECO`, `GRIP PERFEITO`, `BOA ADERÊNCIA`, `BAIXA ADERÊNCIA` |
| `ef_min` | numeric | Limite inferior (null = desde 0) |
| `ef_max` | numeric | Limite superior (null = sem teto) |
| `ativo` | boolean | Controle de ativação |

**Valores atuais** (`efetivo_threshold = efetivo_combinado / fator_microclima`):

| status | ef_min | ef_max |
|---|---|---|
| SECO | — | 0.0 |
| GRIP PERFEITO | 0.0 | 3.0 |
| BOA ADERÊNCIA | 3.0 | 7.0 |
| BAIXA ADERÊNCIA | 7.0 | — |

**Thresholds efetivos por bioma** (após divisão por `fator_threshold`):

| Bioma / config | fator_threshold | GRIP→BOA | BOA→BAIXA |
|---|---|---|---|
| Outros (padrão) | 1.00 | 3.0 mm | 7.0 mm |
| Mata Atlântica geral | 0.90 | 2.7 mm | 6.3 mm |
| Mata Atlântica alta fechada | 0.50 | 1.5 mm | 3.5 mm |

**Fallback:** lista hardcoded com os valores acima.

**Usado em:**
- `mtb-forecast.py` → `_carregar_aderencia_thresholds()` → `calcular_aderencia()`

---

### `veredicto_pesos`

Pesos de risco do sistema de pontuação que gera o veredicto final.

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | serial PK | Auto-incremento |
| `fator` | text UNIQUE | Identificador do fator de risco |
| `peso` | integer | Pontos adicionados ao risco total |
| `ativo` | boolean | Controle de ativação |

**Registros atuais (12 linhas):**

| fator | condição de ativação | peso |
|---|---|---|
| `aderencia_baixa` | BAIXA ADERÊNCIA | +3 |
| `aderencia_boa` | BOA ADERÊNCIA | +2 |
| `aderencia_grip` | GRIP PERFEITO | +1 |
| `pico_3h_muito_alto` | pico_3h >= 15 | +2 |
| `pico_3h_alto` | pico_3h >= 10 | +1 |
| `rain_alto` | rain_mm >= 8 | +1 |
| `vento_alto` | wind_ms >= 12 | +1 |
| `inclinacao_alta` | inclinação > 30% | +2 |
| `inclinacao_media` | inclinação > 20% | +1 |
| `vento_estrutural_alto` | gust_max_kmh > 90 | +2 |
| `vento_estrutural_med` | gust_max_kmh > 65 | +1 |
| `solo_encharcado` | solo saturado + BAIXA ADERÊNCIA | +1 |

**Fallback:** lista hardcoded com os 12 registros acima.

**Usado em:**
- `mtb-forecast.py` → `_carregar_veredicto_pesos()` → `veredicto()`

---

### `veredicto_limiares`

Limiares de decisão que mapeiam o risco acumulado para o texto de veredicto.

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | serial PK | Auto-incremento |
| `limiar_max` | integer | Risco máximo para este veredicto |
| `texto_veredicto` | text | Texto exibido ao rider |
| `ordem` | integer | Ordem de avaliação (menor limiar primeiro) |
| `ativo` | boolean | Controle de ativação |

**Registros atuais:**

| ordem | limiar_max | texto_veredicto |
|---|---|---|
| 1 | 1 | DROP LIBERADO |
| 2 | 3 | DROP LIBERADO - Veja os alertas |
| — | > 3 | MELHOR ESPERAR (implícito) |

**Fallback:** `[{"limiar_max": 1, ...}, {"limiar_max": 3, ...}]`

**Usado em:**
- `mtb-forecast.py` → `_carregar_veredicto_limiares()` → `veredicto()`

---

### `meia_vida_clima_mult`

Multiplicadores climáticos que ajustam a meia-vida de secagem. **Atualizado em jun/2026**: valores de umidade e nebulosidade aumentados para capturar dias de garoa; nova linha `umidade_nebulosidade_combo`.

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | serial PK | Ordem de avaliação |
| `variavel` | text | `temperatura`, `vento`, `nebulosidade`, `umidade`, `combo`, `umidade_nebulosidade_combo`, `bikepark` |
| `valor_min` | numeric | Limite inferior (null = sem limite) |
| `valor_max` | numeric | Limite superior (null = sem limite) |
| `exposicao` | text | `aberta` / `fechada` — só relevante para `variavel=bikepark` |
| `multiplicador` | numeric | Fator multiplicado sobre a meia_vida atual |
| `ativo` | boolean | Controle de ativação |

**Registros ativos por variável (16 linhas após jun/2026):**

| variavel | valor_min | valor_max | mult | Observação |
|---|---|---|---|---|
| `temperatura` | 35 | — | 0.65 | Seca muito rápido |
| `temperatura` | 30 | 35 | 0.75 | |
| `temperatura` | 26 | 30 | 0.86 | |
| `temperatura` | — | 16 | 1.12 | Frio — seca devagar |
| `vento` | 40 | — | 0.75 | Vento forte |
| `vento` | 20 | 40 | 0.85 | |
| `vento` | 10.8 | 20 | 0.92 | |
| `vento` | — | 3.6 | 1.05 | Calmo |
| `combo` | — | — | 0.80 | Calor + vento simultâneos |
| `nebulosidade` | 90 | — | **1.20** | Atualizado (era 1.12) |
| `nebulosidade` | 70 | 90 | 1.06 | |
| `nebulosidade` | — | 25 | 0.94 | Céu limpo |
| `umidade` | 95 | — | **1.25** | Atualizado (era 1.15) |
| `umidade` | 85 | 95 | **1.18** | Atualizado (era 1.08) |
| `umidade` | — | 45 | 0.93 | Ar seco |
| `umidade_nebulosidade_combo` | — | — | **1.10** | **NOVA linha** — combo garoa |

**Linha `umidade_nebulosidade_combo`** — aplicação especial:
```python
# Avaliada APÓS os multiplicadores individuais
if humidity_pct >= 85 and cloud_pct >= 70:
    combo_garoa = next((r["multiplicador"] for r in registros
                        if r["variavel"] == "umidade_nebulosidade_combo"), None)
    if combo_garoa is not None:
        meia_vida *= combo_garoa  # × 1.10 adicional
```

**Efeito máximo empilhado em dia de garoa fria:**
`base × 1.25 (umidade≥95%) × 1.20 (nuvem≥90%) × 1.10 (combo) ≈ × 1.65`

**Nota:** Vento em km/h (`wind_ms × 3.6`). As linhas `variavel=bikepark` estão desativadas (`ativo=false`) — ver `trail_type_config`.

**Fallback:** lista hardcoded com os 16 registros ativos.

**Usado em:**
- `mtb-forecast.py` → `_carregar_meia_vida_clima_mult()` → `_ajustar_meia_vida_clima()`

---

### `biomas`

Fonte única de verdade para coeficientes físicos de dossel por bioma e exposição.

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | serial PK | Auto-incremento |
| `bioma` | text | `Mata Atlântica`, `Cerrado`, `Amazônia`, `Caatinga`, `Pantanal`, `Pampa` |
| `exposicao` | text | `aberta` ou `fechada` |
| `altitude_min` | int | NULL = qualquer altitude; preenchido quando há linha específica para altitude |
| `chuva_pct` | float | Fração da chuva que atravessa o dossel e chega ao solo (0–1). Deve ser aplicado a AMBAS as fontes de precipitação antes de qualquer comparação |
| `vento_pct` | float | Fração do vento medido na estação ao nível do solo (0–1) |
| `sol_pct` | float | Fração da radiação solar que chega ao solo (0–1) |
| `mes_sazonal_inicio` | int | Mês de início da sazonalidade |
| `mes_sazonal_fim` | int | Mês de fim da sazonalidade |
| `chuva_pct_sazonal` | float | Valor de `chuva_pct` durante a estação seca |
| `vento_pct_sazonal` | float | |
| `sol_pct_sazonal` | float | |
| `fator_threshold` | float DEFAULT 1.0 | Divisor do `efetivo_combinado` antes dos thresholds de aderência |
| `ativo` | boolean DEFAULT true | Controle de ativação |

**13 registros (6 abertas + 7 fechadas):**

| bioma | exposicao | altitude_min | chuva_pct | vento_pct | sol_pct | fator_threshold |
|---|---|---|---|---|---|---|
| Amazônia | aberta | — | 0.965 | 0.575 | 0.800 | 1.00 |
| Mata Atlântica | aberta | — | 0.965 | 0.600 | 0.775 | 0.90 |
| Cerrado | aberta | — | 0.990 | 0.850 | 0.925 | 1.00 |
| Caatinga | aberta | — | 0.995 | 0.900 | 0.975 | 1.00 |
| Pantanal | aberta | — | 0.990 | 0.800 | 0.900 | 1.00 |
| Pampa | aberta | — | 0.990 | 0.950 | 0.940 | 1.00 |
| Amazônia | fechada | — | 0.175 | 0.100 | 0.020 | 1.00 |
| Mata Atlântica | fechada | — | 0.550 | 0.125 | 0.015 | 0.70 |
| Mata Atlântica | fechada | 1200m (era 600m até 28/12/2026) | 0.500 | 0.100 | 0.025 | 0.50 |
| Mata Atlântica | fechada (cidade = Jundiaí) | — | 0.550 | 0.125 | 0.015 | 0.70 |
| Cerrado | fechada | — | 0.500 | 0.275 | 0.175 | 1.00 |
| Caatinga | fechada | — | 0.600 | 0.325 | 0.225 | 1.00 |
| Pantanal | fechada | — | 0.400 | 0.175 | 0.100 | 1.00 |
| Pampa | fechada | — | 0.450 | 0.225 | 0.140 | 1.00 |

**Regra crítica:** `chuva_pct` DEVE ser aplicado a AMBAS as fontes de precipitação (Open-Meteo e OWM) antes de qualquer comparação. Comparar chuva crua de uma fonte com chuva interceptada de outra infla o histórico em mata fechada.

**Usado em:**
- `mtb-forecast.py` → `_carregar_biomas()` / `_lookup_bioma()`
- `mtb-forecast.py` → `fetch_historico_chuva_om()` — aplica `chuva_pct`
- `mtb-forecast.py` → `_ajustar_meia_vida_clima()` — aplica `vento_pct` e `sol_pct`
- `app/(app)/admin/tabelas/page.tsx` → aba "Biomas"

---

### `microclima_config`

> **Esta tabela foi supersedida pela tabela `biomas`.** O Python não lê mais `microclima_config` — mantida no banco por conservadorismo. Não tem efeito no modelo.

---

### `trail_type_config`

Multiplicadores de meia-vida e de score por `trail_type` × `exposicao`.

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | serial PK | Auto-incremento |
| `trail_type` | text | `natural` ou `bikepark` |
| `exposicao` | text | `aberta`, `mista`, `fechada` — NULL = genérico para o trail_type |
| `meia_vida_mult` | float | Multiplicador sobre a meia_vida após ajustes climáticos |
| `score_mult` | float | Multiplicador sobre o impacto calculado no score |
| `descricao` | text | Explicação e exemplos numéricos |
| `ativo` | boolean DEFAULT true | Controle de ativação |

**Valores atuais (6 linhas):**

| trail_type | exposicao | meia_vida_mult | score_mult |
|---|---|---|---|
| `natural` | `aberta` | 1.08 | 1.00 |
| `natural` | `mista` | 1.15 | 1.00 |
| `natural` | `fechada` | 1.30 | 1.00 |
| `bikepark` | `aberta` | 0.35 | 0.90 |
| `bikepark` | `mista` | 0.48 | 0.90 |
| `bikepark` | `fechada` | 0.60 | 0.90 |

**Usado em:**
- `mtb-forecast.py` → `_carregar_trail_type_config()` / `_lookup_trail_type()`
- `app/(app)/admin/tabelas/page.tsx` → aba "Trail Type"

---

### `solo_type_config`

Parâmetros de absorção e multiplicadores de score por tipo de solo quando `clay_pct` não está disponível.

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | serial PK | Auto-incremento |
| `solo_type` | text | `terra`, `preto`, `misto`, `misto_mg`, `pedra`, `ferro` |
| `fator_absorcao_base` | numeric | Base do fator de absorção quando `clay_pct` ausente |
| `score_mult` | numeric | Multiplicador de impacto no score (apenas sem `clay_pct`) |
| `ativo` | boolean | Controle de ativação |

**Valores atuais:**

| solo_type | fator_absorcao_base | score_mult |
|---|---|---|
| `terra` | 0.80 | 1.05 |
| `preto` | 0.60 | 0.95 |
| `misto` | 0.55 | 1.00 |
| `misto_mg` | 0.45 | 0.92 |
| `pedra` | 0.25 | 0.80 |
| `ferro` | 0.30 | 0.85 |

**Usado em:**
- `mtb-forecast.py` → `_carregar_solo_type_config()` → `fator_absorcao()`
- `mtb-forecast.py` → `calcular_score_trilha()` — `score_mult` quando `clay_pct is None`

---

### `inclinacao_config`

Penalizadores do fator de absorção conforme a inclinação da trilha.

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | serial PK | Ordem de avaliação — menor id avaliado primeiro |
| `tipo` | text | `inclinacao` (graus %) ou `desnivel` (metros brutos, fallback) |
| `valor_min` | numeric | Limite inferior |
| `valor_max` | numeric | Limite superior (null = sem limite) |
| `delta_fator` | numeric | Valor subtraído da base (negativo = penalizador) |
| `ativo` | boolean | Controle de ativação |

**Valores atuais:**

| tipo | valor_min | valor_max | delta_fator |
|---|---|---|---|
| `inclinacao` | 30 | — | −0.22 |
| `inclinacao` | 20 | 30 | −0.15 |
| `inclinacao` | 10 | 20 | −0.08 |
| `desnivel` | 800 | — | −0.18 |
| `desnivel` | 500 | 800 | −0.10 |
| `desnivel` | 300 | 500 | −0.05 |

**Usado em:**
- `mtb-forecast.py` → `_carregar_inclinacao_config()` → `fator_absorcao()`

---

### `aderencia_descricoes`

Textos descritivos de condição de solo exibidos no card do rider.

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | serial PK | Auto-incremento |
| `status` | text | `SECO`, `GRIP PERFEITO`, `BOA ADERÊNCIA`, `BAIXA ADERÊNCIA`, `BIKEPARK_SATURADO` |
| `solo_type` | text | `terra`, `preto`, `misto`, `misto_mg`, `pedra`, `ferro`, `default` |
| `texto` | text | Descrição exibida ao rider |
| `ativo` | boolean | Controle de ativação |
| — | UNIQUE | `(status, solo_type)` |

**25 registros:** 4 status × 6 solo_types + 1 entrada `BIKEPARK_SATURADO/default`.

**Usado em:**
- `mtb-forecast.py` → `_carregar_aderencia_descricoes()` → `_descricao_aderencia()`

---

## Grupo 2 — Trilhas e Condições

---

### `mantenedores`

**NOVA tabela (jun/2026).** Entidades que mantêm e operam trilhas (bike parks, associações).

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | uuid PK | Gerado via `gen_random_uuid()` |
| `nome` | text | Nome completo da organização |
| `nome_primario` | text | Primeira parte do nome exibido (ex: "Reserva Natural") — cor_primaria |
| `nome_secundario` | text | Segunda parte do nome exibido (ex: "Park") — cor_secundaria |
| `cor_primaria` | text | Cor hex para `nome_primario` (ex: `#FFE000`) |
| `cor_secundaria` | text | Cor hex para `nome_secundario` (ex: `#FFFFFF`) |
| `logo_url` | text | URL pública da logo no bucket `logos` (Supabase Storage). Renderizar sempre com `<img>` nativo — NUNCA `next/image` |
| `site_url` | text | URL do site do mantenedor (exibida como link `↗` no contexto de página) |
| `ativo` | boolean DEFAULT true | Controle de visibilidade |
| `created_at` | timestamptz | Timestamp de criação |

**Regras:**
- `logo_url` pode ser NULL — exibe apenas o nome sem elemento gráfico
- `site_url` pode ser NULL — link `↗` não é exibido quando ausente
- Mantenedor sempre opcional em trilhas — `mantenedor_id = NULL` nunca quebra card

**Bucket Storage:** `logos` — público, aceita jpeg/png/webp. Upload via `POST /api/admin/upload-logo` (canvas comprime para WebP antes do envio).

**Usado em:**
- `app/(app)/trilhas/page.tsx` → `select('*, condicoes(*), localidades(*), mantenedores(*)')`
- `app/(app)/trilhas/[id]/page.tsx` → `LogoMantenedor` no header da trilha
- `app/(app)/mantenedores/[id]/page.tsx` → hero + grid de TrilhaCards
- `components/LogoMantenedor.tsx` → exibição com cores dinâmicas

---

### `trilhas`

Tabela principal de trilhas aprovadas e visíveis no app.

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | uuid PK | Gerado via `gen_random_uuid()` |
| `name` | text | Nome da trilha |
| `lat` | numeric | Latitude |
| `lon` | numeric | Longitude |
| `solo_type` | text | `terra`, `preto`, `misto`, `misto_mg`, `pedra`, `ferro` |
| `exposicao` | text | `aberta` ou `fechada` |
| `altitude_m` | integer | Altitude em metros |
| `trail_type` | text | `natural` ou `bikepark` |
| `regiao` | text | Sigla do estado (legado — usado como fallback) |
| `desnivel_m` | numeric | Desnível total (opcional) |
| `extensao_km` | numeric | Extensão em km (opcional) |
| `bioma` | text | Ex: `Mata Atlântica`, `Cerrado` (opcional) |
| `aprovada` | boolean | `true` = visível no app |
| `polyline` | text | Encoded polyline para exibição no mapa |
| `localidade_id` | uuid FK | Referência para `localidades.id` |
| `mantenedor_id` | uuid FK | Referência para `mantenedores.id` (opcional) |
| `created_at` | timestamptz | Timestamp de criação |

**Grupo de clima (27/12/2026):** `lat`/`lon` definem o grupo de clima da trilha (`mtb_grupo_clima.py`). Trilhas a
até 2 km uma da outra ficam no mesmo grupo, e um grupo com mais de 6 km de ponta a ponta é dividido. O grupo não é
gravado em tabela nenhuma. Ele é recalculado a cada execução, sempre com as coordenadas de todas as trilhas
aprovadas (`select=id,lat,lon&aprovada=eq.true`), mesmo quando o script processa só as favoritas. O tempo é
consultado no centro do grupo, e o solo, o bioma e o METAR pela coordenada da própria trilha. Mudar `lat`/`lon` de
uma trilha pode mudar o grupo dela e o das vizinhas, e com isso a conta da cota do OWM (ver
`.github/workflows/agenda.md`).

**Usado em:**
- `mtb-forecast.py` → `_carregar_trilhas_supabase()` — carrega trilhas aprovadas, mais as coordenadas de todas para
  montar os grupos de clima
- `mtb-forecast-only.py`, `scripts/clima_sem_favorito.py` e `scripts/alertas_risco.py` → mesmos grupos de clima
- `app/(app)/trilhas/page.tsx` — listagem com filtros
- `app/(app)/trilhas/[id]/page.tsx` — página de detalhe
- `app/(app)/mantenedores/[id]/page.tsx` — grid de trilhas do mantenedor

---

### `localidades`

Cache de geocodificação reversa (Nominatim / OpenStreetMap).

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | uuid PK | Gerado via `gen_random_uuid()` |
| `pais` | text DEFAULT `Brasil` | País |
| `estado` | text | Sigla UF (ISO 3166-2) |
| `cidade` | text DEFAULT `''` | Nome da cidade |
| `localidade` | text | Bairro, vila, subdistrito (opcional) |
| `created_at` | timestamptz | Timestamp de criação |
| — | UNIQUE INDEX | `(estado, cidade, COALESCE(localidade, ''))` |

Preenchida no cadastro da trilha (`getOrCreateLocalidade` em `/trilhas/cadastrar`), a partir da geocodificação reversa.

**Usado em:**
- `mtb-forecast.py` → JOIN em `_carregar_trilhas_supabase()` (`localidades!localidade_id(cidade,localidade)`): cidade e
  bairro da trilha, só para exibição e texto. Até 27/12/2026 o bairro era a chave do grupo de clima. Desde então o
  grupo é por distância (ver `trilhas`).

---

### `condicoes`

Resultado do processamento do agente Python por trilha. Uma linha por trilha (DELETE + INSERT a cada rodada completa; o Hourly atualiza só as colunas de previsão e piora o `veredicto_12h`). Colunas conferidas no banco em 27/12/2026.

**O que o Hourly grava aqui** (`mtb-forecast-only.py`, a cada 4h; fluxo 2c de `docs/fluxos.md`): um PATCH por
trilha aprovada, monitorada ou não, só com `rain_12h`, `wind_12h`, `rajada_12h`, `pop_12h`, `pico_3h` e
`fds_d1..d3_*` (`rain`, `wind` em m/s, `rajada` em km/h, `pop`, `temp`, `temp_min`). Campo sem valor fica fora do
PATCH e mantém o que já estava. Dia D+N que o OWM e o OM/WeatherAPI não cobrem vem do MET Norway; dia sem nenhuma fonte, ou campo que a fonte não tem (a rajada no MET Norway), grava os `fds_d*_*` numéricos como nulos (o app data os cards a partir de hoje). O `veredicto_12h` só é gravado quando `deve_gravar_veredicto_12h` permite: o novo
é mais grave que o atual e a trilha tem linha com modelo de solo (nunca `SEM FAVORITO`). Antes de calcular, ele lê
`trilha_id, aderencia_status, veredicto_12h` de todas as linhas para essa regra. Nunca toca em `aderencia_status`,
`acumulo_ef`, histórico de chuva, `texto_dinamico`, `veredicto`, `fds_d*_veredicto` nem `gerado_em`. Trilha sem
linha em `condicoes` não ganha uma: o PATCH não cria linhas.

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | uuid PK | Gerado pelo banco |
| `trilha_id` | uuid FK | Referência para `trilhas.id` |
| `gerado_em` | timestamptz | Quando o agente gerou este registro |
| `aderencia_status` | text | `SECO` / `GRIP PERFEITO` / `BOA ADERÊNCIA - ÚMIDO` / `BAIXA ADERÊNCIA` |
| `aderencia_score` | numeric | Score numérico 0–100 |
| `aderencia_desc` | text | Texto descritivo do status |
| `aderencia_futura_status` | text | Status do pior bloco futuro de 6h |
| `aderencia_futura_label` | text | Rótulo do bloco (ex: `12h→18h`) |
| `aderencia_futura_rain` | numeric | Chuva prevista no bloco futuro (mm) |
| `veredicto` | text | `DROP LIBERADO` / `DROP LIBERADO - Veja os alertas` / `MELHOR ESPERAR` |
| `veredicto_12h` | text | Veredicto para as próximas 12h |
| `texto_dinamico` | text | Análise por IA (3–5 frases, tom conversacional), gerada por último, só em trilha monitorada |
| `motivo_veredicto` | text | Fatores de risco que levaram ao veredicto |
| `rain_mm` | numeric | Chuva prevista 24h (mm), da cascata OWM → Open-Meteo → WeatherAPI → MET Norway |
| `rain_12h` | numeric | Chuva prevista 12h (mm) |
| `pico_3h` | numeric | Maior acumulado em janela deslizante de 3h nas próximas 48h (mm) |
| `chuva_solo_48h` | numeric | Chuva de **ontem 00h até agora** que chegou ao solo (já com `chuva_penetracao`). O "48h" ficou só no nome |
| `acumulo_ef` | numeric | Acúmulo efetivo com decaimento exponencial (mm) |
| `wind_ms` | numeric | Vento sustentado máximo previsto 24h (m/s) |
| `wind_12h` | numeric | Vento sustentado máximo previsto 12h (m/s) |
| `rajada_max_kmh` / `rajada_12h` | numeric | Rajada máxima prevista 24h / 12h (km/h) |
| `temp_max` | numeric | Temperatura máxima prevista (°C) |
| `pop_24h` | numeric | Probabilidade máxima de chuva 24h (%) |
| `pop_12h` | numeric | Probabilidade máxima de chuva 12h (%) |
| `janela` | text | Melhor janela para pedal calculada pelo agente |
| `horarios_chuva` | text | Blocos com chuva prevista (JSON) |
| `frase_secagem` | text | Frase descritiva do estado do solo (Claude AI) |
| `solo_descansado` | boolean | `true` se `acumulo_ef < threshold` |
| `limiar_descanso` | numeric | Threshold de solo descansado calculado (mm) |
| `meia_vida_h` | numeric | Meia-vida de secagem ajustada (horas) |
| `clay_pct` | numeric | Teor de argila via tabela_solo (%) |
| `sand_pct` | numeric | Teor de areia (%) |
| `texture_class` | text | Classificação textural USDA (ex: Argiloso) |
| `inclinacao` | numeric | Inclinação média calculada: `desnivel / (extensao × 1000) × 100` (%) |
| `ultima_chuva_h` | numeric | Horas desde a última hora com ≥ 0.2 mm (`_CHUVA_MIN_ULTIMA_MM`) |
| `enso_fase` | text | Fase ENSO atual |
| `enso_oni` | numeric | Anomalia ONI da NOAA |
| `fonte` | text | Fonte meteorológica usada na rodada |
| `alerta_vento_nivel` | integer | Nível histórico de vento 1 (55–65) / 2 (65–90) / 3 (> 90 km/h) |
| `alerta_vento_kmh` | numeric | Vento sustentado máximo histórico ERA5 (km/h) |
| `alerta_rajada_kmh` | numeric | Rajada máxima futura prevista (km/h) |
| `fds_d1_veredicto` / `_rain` / `_wind` (m/s) / `_rajada` (km/h) / `_temp` / `_temp_min` / `_pop` | text/numeric | Previsão D+1 |
| `fds_d2_*` | text/numeric | Previsão D+2 |
| `fds_d3_*` | text/numeric | Previsão D+3 |
| `temp_min` | numeric | Temperatura mínima prevista (°C) |
| `grip_threshold_ef` | numeric | Acúmulo em que o solo volta ao grip (usado na régua de solo) |
| `veredicto_origem_trecho` | text | Em trilha composta, o trecho que definiu o pior caso |
| `dados_json` | jsonb (string JSON) | Metadados do cálculo, inclusive `chuva_penetracao` (usado por `recalcularSolo` no app) e `chuva_ceu_48h` (chuva do céu, antes da mata). Desde 27/12/2026 também `chuva_confirmacao`: auditoria da confirmação do lag do OWM (`decidir_lag_owm`): `lag` (`aceito` / `descartado` / `sem_lag`), `motivo`, `ow_ceu_mm`, `om_ceu_mm` e `metar` (`estado` = `chuva` / `sem_chuva` / `incerto` / `sem_dado`, `estacao`, `dist_km` e o resumo dos boletins). Em trilha `SEM FAVORITO`: `{"clima": {origem: "regiao"\|"api", fonte, chuva_ontem_hoje_mm, referencia}}`, gravado por `scripts/clima_sem_favorito.py`; `regiao` = copiado do report de uma trilha monitorada do mesmo grupo de clima (`referencia` traz o nome dela e a hora do report) |
| **`cloud_pct`** | NUMERIC(5,1) | **NOVA (jun/2026)** — cobertura de nuvens média no período histórico (%) |
| **`humidity_pct`** | NUMERIC(5,1) | **NOVA (jun/2026)** — umidade relativa média no período histórico (%) |
| **`temp_media_c`** | NUMERIC(5,1) | **NOVA (jun/2026)** — temperatura média no período histórico (°C) |
| **`meia_vida_base_h`** | NUMERIC(5,1) | **NOVA (jun/2026)** — meia-vida base antes dos multiplicadores climáticos (auditoria) |

> **Remoção de referências obsoletas:**
> - `historico_atualizado_em` — hora em que o histórico foi calculado. Gravada pelo pipeline e por `scripts/clima_sem_favorito.py`; o script só copia o report de uma trilha monitorada se ela for de hoje. (O zero-rain shortcircuit que também a usava saiu em jun/2026.)
> - Trilha `SEM FAVORITO` (26/12/2026): solo, `acumulo_ef` e veredictos ficam nulos; o clima (`ultima_chuva_h`, `temp_*`, `humidity_pct`, `cloud_pct`, `rain_mm`, `pop_24h`, `wind_ms`, `fonte`) vem de `scripts/clima_sem_favorito.py`, e a previsão horária do Hourly.
> - Não há mais referência a OWM timemachine nesta tabela — histórico de clima vem exclusivamente do batch OM.

**Usado em:**
- `mtb-forecast.py` → `gravar_supabase()` — DELETE + INSERT a cada execução
- `mtb-forecast-only.py` (Hourly) → `load_status_atual()` (leitura) e PATCH das colunas de previsão (acima)
- `app/(app)/trilhas/[id]/page.tsx` → via join: `trilhas.select("*, condicoes(*)")`
- `components/CardTrilhaAgora.tsx` (`resumirTrilha`) → cards do Feed, `/favoritas`, `/trilhas`, mantenedor, popup do mapa

---

### `previsao_blocos`

Previsão das próximas 24h em 4 blocos de 6h por trilha, gravada pelo pipeline completo e atualizada pelo
Hourly. Não é coluna de `condicoes`: o app monta `previsao_24h` em runtime juntando essas linhas.

| Coluna | Tipo | Descrição |
|---|---|---|
| `trilha_id` | uuid | FK para `trilhas` |
| `bloco` | integer | 0 a 3 |
| `label` | text | Rótulo do bloco (ex: "Manhã") |
| `rain_mm` | numeric | Chuva prevista no bloco (crua, sem passar pela mata) |
| `wind_max` | numeric | Vento máximo (m/s) |
| `rajada_max` | numeric | Rajada máxima (km/h) |
| `pop_max` | integer | Probabilidade máxima de chuva (%) |
| `temp_med` | integer | Temperatura média (°C) |
| `gerado_em` | timestamptz | Quando foi calculado |

O Hourly troca as 4 linhas de cada trilha aprovada (DELETE por `trilha_id` + INSERT) a cada 4h, inclusive
nas trilhas sem favorito, que mostram a previsão climática. Os blocos saem da fonte do grupo de clima da trilha
(OWM só em grupo com favorita e nas horas de `OWM_HORAS_BRT`; senão Open-Meteo ou WeatherAPI). Sem blocos
calculados (grupo sem nenhuma fonte), as linhas antigas ficam.

**Usado em:** cards (chip "chuva em 24h"), `Previsao24h.tsx`, mapa, e-mail, Story de condição.

---

### `condicoes_log`

Histórico de cada rodada por trilha (a `condicoes` guarda só a última). Colunas: `trilha_id`, `gerado_em`,
`veredicto`, `pop_12h`, `pop_24h`, `pico_3h`, `rain_12h`, `chuva_solo_48h`, `acumulo_ef`, `ultima_chuva_h`,
`created_at` e, desde 27/12/2026 (migration `20261227143906_condicoes_log_colunas_veredicto.sql`),
`veredicto_12h`, `aderencia_status`, `motivo_veredicto` e `rajada_12h` (NUMERIC(5,1)). Com elas dá para ver o
veredicto que o rider viu (o pior entre 12h e 48h) e qual gatilho causou cada cor; as linhas anteriores ficam
com essas colunas nulas. Append-only (nunca apagado, ~1 MB/mês), uma linha por trilha monitorada a cada rodada
completa. O Hourly não grava aqui.
Usado para diagnóstico e calibração.

---

### `trilha_segmentos`

Junção trilha composta → trechos já cadastrados (`trilha_composta_id`, `trilha_componente_id`, `ordem`).
A condição da composta é o pior caso dos trechos, calculada por `scripts/agregar_trilhas_compostas.py`
(interruptores `trilhas_compostas` e `texto_composta`).

---

## Grupo 3 — Usuários e social

### `profiles`

Um por usuário do Supabase Auth. Campos principais: `nome`, `apelido`, `email` (NOT NULL, obrigatório no
cadastro), `regiao` (UF; abre `/trilhas` nesse estado), `cidade`, `avatar_url`, `is_admin`, `plano`,
`stripe_customer_id`, `strava_id`, `receber_email` (default true: report por e-mail com opt-out no card da
aba Conta), redes sociais e telefone. `telegram_*`, `email_trilhas_*`, `notif_dias`/`notif_horarios` ainda
existem no banco, mas não são mais usados (o Telegram saiu).

### `favoritos`

Trilhas monitoradas (`user_id`, `trilha_id`). **Limite de 10 por usuário** (`LIMITE_FAVORITAS` em
`lib/limites.ts` + trigger `favoritos_limite`). Só trilhas com favorito recebem o modelo de solo completo,
os alertas de risco e o `texto_dinamico`. O Hourly lê `select=trilha_id` para saber quais grupos de clima
têm favorita (`grupos_com_favorito`): só esses consultam o OWM. Se a leitura falhar, todos os grupos consultam.

### `seguidores`

`follower_id` → `following_id`. Alimenta o feed social.

### `feed_eventos`

Eventos do feed (`tipo`, `texto`, `veredicto`, `trilha_id`, `follower_id`, `following_id`, `selecao_id`,
`destinatario_id`). Tipos incluem mudança de condição, check-in, seguida, seleção, notícia climática e
`alerta_calor`/`alerta_incendio` (o nível do alerta vai em `veredicto`).

### `bicicletas`

Bike do rider para as dicas de setup (`tipo`, `marca`, `modelo`, `modalidade`, aros, curso de suspensão,
PSI, `peso_atleta_kg`, `ativa`). As dicas saem de regras fixas, sem IA.

### `assinaturas`

Assinaturas do Stripe (`stripe_customer_id`, `stripe_subscription_id`, `plano`, `status`, período),
gravadas pelo webhook `/api/stripe/webhook`.

---

## Grupo 4 — Interações

### `observacoes_trilha`

Avaliações e check-ins dos riders. Campos principais: `trilha_id`, `user_id`, `estrelas`, `texto`,
`veredicto_sistema` (veredicto do modelo na hora do relato),
`condicao_encontrada` (slugs `seco` · `grip` · `boa` · `baixa` · `lama`, rótulos em
`lib/condicaoEncontrada.ts`), `status_trilha` (até 2 entre `fechada`, `manutencao`, `sem_manutencao`,
`arvore_caida`, `incendio`; expiram em 7 dias), `strava_segment_id`, `created_at`.

**Efeito no modelo:** `ajustar_por_observacoes()` lê os relatos recentes (seco −1, grip/boa 0, baixa +1,
lama +2, teto +2; lama → MELHOR ESPERAR). `fechada` deixa a trilha vermelha no app.

### `admin_aprovacoes`

Registro de aprovações administrativas (mantida; hoje sem fluxo de dupla aprovação ativo).

---

## Grupo 5 — Seleções

Grupos de trilhas montados por um rider e compartilhados por convite (`/selecoes`).

| Tabela | Colunas |
|---|---|
| `selecoes_trilhas` | `id`, `nome`, `owner_id`, `data` |
| `selecao_trilhas_itens` | `selecao_id`, `trilha_id` |
| `selecao_membros` | `selecao_id`, `profile_id` |
| `selecao_convites` | `selecao_id`, `token`, `criado_por`, `usado_por`, `expira_em` |

---

## Grupo 6 — Pump Tracks

| Tabela | Conteúdo |
|---|---|
| `trilhas_pumptrack` | Cadastro (nome, cidade, UF, endereço, lat/lon, `tipo_superficie`, iluminação, estacionamento, `status_validacao`) |
| `condicoes_pumptrack` | Só previsão (sem modelo de solo), gravada pelo pipeline |
| `fotos_pumptrack` | Fotos enviadas por riders (bucket `pumptrack-photos`) |
| `observacoes_pumptrack` | Avaliações |

Página: `/pump-track/[id]`. Cards: `PumpTrackCard` (brilho roxo), pino roxo no mapa.

---

## Grupo 7 — Alertas de risco

### `alertas_trilha`

PK `(trilha_id, tipo)`, `tipo` = `calor` ou `incendio`. Colunas: `nivel`, `titulo`, `chip`, `texto`
(prontos, o mesmo texto em todo canal), `dados` (jsonb: focos, distâncias, horas de calor, `fonte` =
"INPE Queimadas" ou "NASA FIRMS" para fogo, "Open-Meteo" ou "WeatherAPI" para calor), `valido_ate`
(9h). RLS de leitura pública, escrita só com a chave de serviço. Escrito por `scripts/alertas_risco.py`.
O calor é calculado uma vez por grupo de clima (`pontos_de_calor`, no centro do grupo): trilhas do mesmo grupo
recebem o mesmo alerta de calor. O fogo é por trilha (distância dos focos até a coordenada dela).

### `alertas_instagram`

Um registro por evento de feed já tratado pelo `scripts/post_instagram_alertas.py` (`feed_evento_id`,
`tipo`, `trilha_id`, `media_id`, `motivo`, `postado_em`). RLS sem política: só a chave de serviço.

---

## Grupo 8 — Conteúdo e Instagram

| Tabela | Conteúdo | Escrita por |
|---|---|---|
| `instagram_dicas` | Dicas do post de Feed diário (`titulo`, `subtitulo`, `itens`, `caption`, `ultima_postagem`) | `post_instagram_dica.py` |
| `noticias_clima` | Notícia climática interna (`frase_destaque`, `bullets`) | `post_noticia_clima.py` |
| `noticias_externas` | Notícia de clima extremo com fontes (`frase_destaque`, `bullets`, `fontes`, `reels_postado_em`) | `post_noticia_externa.py`, `post_reels_clima_extremo.py` |
| `frases_motivacionais` | Frases exibidas no app | manual |

---

## Grupo 9 — Operação

### `funcionalidades`

Interruptores de `/admin/funcionalidades` (`chave`, `nome`, `descricao`, `grupo`, `onde_roda`, `ordem`,
`ligado`, `atualizado_por`, `atualizado_em`). Os scripts consultam via `scripts/funcionalidades.py`
(`ff.ligado("chave")`); falha de leitura ou linha ausente = ligado. Chaves: `alertas_risco`,
`alertas_instagram`, `instagram_story_condicao`, `instagram_mapa`, `instagram_dica`, `noticia_clima`,
`noticia_clima_instagram`, `noticia_externa`, `noticia_externa_instagram`, `trilhas_compostas`, `texto_composta`, `clima_sem_favorito`, `instagram_provas`.

### `api_usage_log` e `api_limits`

`api_usage_log`: uma linha por API/endpoint por execução (`execucao_id`, `api_name`, `endpoint`, `chamadas`,
`tokens_*`, `custo_usd`, `sucesso`, `falhas`), gravada por `mtb_api_logger.py`. `api_limits`: limites por API
(ex: One Call 3.0 = 1.000/dia UTC). O `check_apis.py` compara os dois todo dia (🟡 a partir de 80%).
O Hourly grava `openweathermap`/`onecall_hourly`, `open_meteo`/`forecast_only_batch` e
`weatherapi`/`forecast_only_reserva` e `met_norway`/`forecast_only_dias` (o pipeline grava `met_norway`/`locationforecast`); como o pipeline, no fim (`gravar_uso_api`) confere os limites e marca
`api_limits.ultimo_alerta_em` quando algum estoura.

### `pipeline_runs`

Uma linha por rodada do pipeline completo (`iniciado_em`, `concluido_em`, `trilhas_ok`, `trilhas_erro`,
`status`, `erro_msg`, `git_sha`).

---

## Grupo 10 — Provas

Stories de provas de Enduro, Downhill e Mountain Bike (migration `20261227120000_provas.sql`). Isolado do
pipeline: não lê nem grava `condicoes`.

### `provas`

Calendário montado pelo usuário (CSV) e carregado por `scripts/importar_provas.py`. Leitura pública
(`provas_select_public`); só admin altera pelo app (`provas_admin_update`, em `/admin/provas`).

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | uuid PK | |
| `chave` | text | Nome normalizado; chave do reimport (reimportar atualiza pela chave e preserva `ativo`) |
| `nome` | text | Nome da prova |
| `modalidade` | text | `Downhill`, `Enduro`, `Downhill + Enduro` ou `Mountain Bike` (define a cor do Story) |
| `data_inicio`, `data_fim` | date | Período; sem data, a prova não posta |
| `data_texto` | text | Data como veio no CSV |
| `cidade`, `uf`, `local` | text | Onde é a prova |
| `lat`, `lon` | double | Coordenadas da cidade (geocoding Open-Meteo → WeatherAPI); vazias quando a cidade não é única ("A definir") |
| `organizador` | text | Quem organiza |
| `instagram` | text[] | Usernames sem @, marcados nos Stories (`user_tags`) |
| `status` | text | Ex: "Em confirmação" (aviso amarelo no Story) |
| `fonte`, `fonte_url`, `observacoes` | text | Origem do dado |
| `ativo` | boolean | Liga/desliga a prova em `/admin/provas` |
| `foto_arquivo` | text | Arquivo do Wikimedia Commons escolhido à mão (só o nome do arquivo, nunca URL) |
| `foto_desligada` | boolean | Story sem foto da cidade |
| `criado_em`, `atualizado_em` | timestamptz | |

### `provas_instagram`

Um registro por Story já postado: `prova_id`, `tipo` (`semana` = contagem, `clima` = tempo no local),
`data_ref` (dia de referência), `media_id`, `marcados` (text[], quem foi marcado), `postado_em`. Post que falha
não é gravado e volta na execução seguinte. RLS sem política: só a chave de serviço.

**Usado em:** `scripts/post_instagram_provas.py`, `app/api/og/instagram/prova/route.tsx`,
`app/(app)/admin/provas`.

---

## Tabelas legadas (no banco, sem uso no código)

`microclima_config` (supersedida por `biomas`, não reativar), `solo_type_backup`, `solo_type`,
`solo_aderencia`, `solo_secagem`, `solo_bioma_regiao` (antecessoras de `solo_type_config`,
`aderencia_descricoes` e `meia_vida_secagem`), `exposicao` e `trail_type` (listas de valores válidos).

---

## Storage

| Bucket | Uso |
|---|---|
| `avatars` | Foto de perfil (`/api/profile/avatar`) |
| `logos` | Logo de mantenedor (`/api/admin/upload-logo`, WebP comprimido no navegador) |
| `pumptrack-photos` | Fotos de pump track (`/api/pump-track/foto`) |
| `reels` | Vídeos do Reels de clima extremo (Reels removido em 27/12/2026; bucket fica como histórico) |
| `instagram-bg` | Fundos antigos dos Stories (não usado desde 25/12/2026) |

---

## Resumo — Matriz de Uso por Arquivo

| Arquivo | Tabelas acessadas |
|---|---|
| `mtb-forecast.py` | todas do Grupo 1, `trilhas`, `localidades`, `favoritos`, `condicoes`, `condicoes_log`, `previsao_blocos`, `observacoes_trilha`, `trilhas_pumptrack`, `condicoes_pumptrack`, `feed_eventos`, `pipeline_runs`, `api_usage_log` |
| `mtb-forecast-only.py` (Hourly) | `trilhas` + `localidades` (join), `favoritos`, `condicoes` (só colunas de previsão), `previsao_blocos`, `api_usage_log`, `api_limits`. Não toca em pump track. Os passos seguintes do job (`clima_sem_favorito.py`, `alertas_risco.py`, `post_instagram_alertas.py`) estão nas linhas próprias |
| `mtb_email_html.py` | `profiles`, `favoritos`, `trilhas`, `condicoes`, `previsao_blocos`, `observacoes_trilha`, `alertas_trilha` |
| `scripts/alertas_risco.py` | `trilhas`, `favoritos`, `alertas_trilha`, `feed_eventos`, `funcionalidades` |
| `scripts/post_instagram*.py`, `post_noticia_*.py` | `condicoes`, `previsao_blocos`, `instagram_dicas`, `noticias_*`, `alertas_instagram`, `feed_eventos`, `funcionalidades` |
| `scripts/agregar_trilhas_compostas.py` | `trilha_segmentos`, `trilhas`, `condicoes`, `funcionalidades` |
| `scripts/clima_sem_favorito.py` | `trilhas`, `favoritos`, `condicoes`, `funcionalidades` |
| `scripts/check_apis.py` | `api_usage_log`, `api_limits` |
| `scripts/auditoria_diaria.py` (só leitura) | `condicoes`, `trilhas`, `api_usage_log`, `instagram_dicas`, `noticias_externas`, `provas`, `funcionalidades`, `profiles` (via `alerta_admin.py`) |
| `scripts/post_instagram_provas.py`, `scripts/importar_provas.py` | `provas`, `provas_instagram`, `funcionalidades` |
| `app/(app)/feed/page.tsx` + `components/SuasTrilhasAgora.tsx` | `feed_eventos`, `seguidores`, `favoritos`, `trilhas` + `condicoes` + `previsao_blocos`, `alertas_trilha` |
| `app/(app)/trilhas/page.tsx`, `favoritas`, `mantenedores/[id]` | `trilhas` + `condicoes`, `favoritos`, `profiles`, `localidades`, `trilhas_pumptrack`, `mantenedores`, `alertas_trilha` |
| `app/(app)/trilhas/[id]/page.tsx` | `trilhas` + `condicoes`, `previsao_blocos`, `favoritos`, `observacoes_trilha`, `trilha_segmentos`, `mantenedores`, `bicicletas`, `alertas_trilha` |
| `app/(app)/mapa/page.tsx` | `trilhas` + `condicoes` + `previsao_blocos`, `favoritos`, `trilhas_pumptrack`, `alertas_trilha` |
| `app/(app)/trilhas/cadastrar/page.tsx` | `trilhas`, `trilhas_pumptrack`, `localidades`, `mantenedores` |
| `app/(app)/perfil/page.tsx` | `profiles`, `favoritos`, `seguidores`, `bicicletas` |
| `app/(app)/selecoes/*` | `selecoes_trilhas`, `selecao_*` |
| `app/(app)/admin/*` | `profiles`, `trilhas`, `mantenedores`, `funcionalidades`, `trilha_segmentos`, `provas` |
| `app/api/og/instagram/prova/route.tsx` | `provas` |
| `app/page.tsx` (landing) | `condicoes` + `trilhas` + `previsao_blocos`, `alertas_trilha` |
| `app/api/stripe/webhook/route.ts` | `assinaturas`, `profiles` |
