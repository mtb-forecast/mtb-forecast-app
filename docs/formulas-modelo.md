# MTB Forecast — Documentação Completa do Modelo

> Gerado a partir de `mtb-forecast.py`. **Revisado em 27/12/2026**: o lag do OWM só entra no solo com
> confirmação (METAR ou histórico horário, teto de 4×), a previsão não mexe mais no solo de agora
> (`aderencia_status`), a regra de chuva e rajada das 12h fica num módulo só (`mtb_regras_previsao.py`), e o
> tempo é consultado no ponto do grupo de clima por distância (`mtb_grupo_clima.py`). As fórmulas da previsão
> que o Hourly recalcula a cada 4h estão na seção 2.
> Revisão de 26/12/2026: cascata de fontes com reserva no
> primeiro erro (a fusão 70/30 saiu), janela do histórico de anteontem 00h até agora, nowcast ICON
> com concordância, nomes atuais do bioma (`chuva_penetracao`, `sol_penetracao`, `vento_penetracao`,
> `tolerancia_bioma`), pesos de produção do veredicto e regra de recuperação atual.
> Os números vêm de `tests/fixtures/calibracao_modelo_25dez2026.json` (cópia da calibração de produção).

---

## 1. Fontes de dados

### APIs utilizadas (com reserva no primeiro erro)

| Dado | Cadeia |
|---|---|
| Previsão horária | OpenWeather One Call 3.0 → Open-Meteo `/v1/forecast` (batch) → WeatherAPI → MET Norway (resumo de 24/48h, sem rajada; `mtb_metno.resumo_48h`) |
| Histórico de chuva, clima e vento | Open-Meteo batch (`past_hours`) → Open-Meteo individual → WeatherAPI hora a hora → última condição gravada + secagem |
| Nowcast das últimas 6h | Open-Meteo `models=icon_seamless` (`past_hours=6&forecast_hours=1`) |
| Chuva de hoje/ontem (detector de lag) | OpenWeather `/data/3.0/onecall/day_summary` → WeatherAPI history |
| Confirmação do lag | METAR dos aeroportos (NOAA `aviationweather.gov`, grátis, sem chave; `prefetch_metar` em `mtb_chuva_metar.py`) → histórico horário (Open-Meteo/ICON ou WeatherAPI) |
| ENSO | NOAA CPC `oni.ascii.txt` |
| Narrativa (`texto_dinamico`) | DeepSeek → Claude Haiku → Gemini → Groq → texto local |
| Configuração | Supabase REST (16 tabelas do modelo + dados operacionais) |

Disjuntores: 429 do OpenWeather (`_OWM_COTA_ESGOTADA`) ou do Open-Meteo (`_OM_INDISPONIVEL`) desliga a
fonte no resto da execução. Retry só na última fonte da cadeia.

> **Removido em jun/2026:** OpenWeather Timemachine. O One Call 3.0 devolve 1 única hora por chamada:
> nunca usar como fonte de chuva acumulada nem de clima histórico.

### Grupo de clima por distância (`mtb_grupo_clima.py`, 27/12/2026)

As consultas de tempo não saem por trilha: saem uma vez por **grupo de clima** (`local_key`), no ponto de
previsão do grupo. Vale para OWM (onecall e `day_summary`), Open-Meteo (previsão, histórico e nowcast),
WeatherAPI e MET Norway, no pipeline, no Hourly, no `clima_sem_favorito` e no calor do `alertas_risco`.

```python
# distância entre trilhas: haversine, R = 6371 km
d = 2 * 6371 * asin(sqrt(sin²(Δφ/2) + cos φ1 · cos φ2 · sin²(Δλ/2)))

# 1. ligação simples (union-find), trilhas em ordem fixa (lat, lon, id)
if d(i, j) <= LIGACAO_KM (2.0):        mesmo grupo, encadeando
# 2. trava de tamanho
if diâmetro(grupo) > DIAMETRO_MAX_KM (6.0):
    dividir em pedaços de raio DIAMETRO_MAX_KM / 2 (3 km) a partir de sementes em ordem fixa
# 3. ponto de previsão = centro da caixa (não a média), arredondado a 4 casas
clima_lat = round((min(lat) + max(lat)) / 2, 4)
clima_lon = round((min(lon) + max(lon)) / 2, 4)
local_key = f"g{clima_lat:.4f},{clima_lon:.4f}"
```

- **Sempre com todas as trilhas aprovadas** (`aplicar(trilhas, todas)`): o pipeline só processa as favoritas,
  mas agrupa com todas, para dar os mesmos grupos dos outros scripts. Se a consulta das coordenadas falhar,
  agrupa só entre as carregadas e avisa no log. Trilha sem grupo usa a própria coordenada (`coord_clima`).
- **O que fica por trilha:** solo (`_lookup_solo`), bioma e `chuva_penetracao`, exposição, inclinação e o METAR
  (aeroporto mais próximo da trilha). Só o tempo vem do ponto do grupo. Duas trilhas do mesmo grupo recebem a
  mesma chuva do céu, mas podem ter acúmulo e aderência diferentes pela mata e pelo solo.
- **Efeito na cota:** o OWM é consultado por grupo com favorita (pipeline: × 3 + pump tracks; Hourly: × 6).
  Em 27/12/2026: 165 trilhas, 102 grupos, 33 com favorita, nenhuma trilha a mais de 1.9 km do ponto.
- **Por que mudou:** até 27/12/2026 o grupo era o nome do bairro, e o ponto, a coordenada da primeira trilha
  processada. "Boa Vista" juntava São Vicente e Mairiporã, a 72 km, com números idênticos; trilhas vizinhas em
  bairros diferentes tinham pontos diferentes (Hopi Hari em grip perfeito, Trilha dos Macacos 2026 a 770 m em
  baixa aderência).
- Nunca montar a chave à mão nem usar `trail["lat"]` numa URL de tempo. Testes: `tests/test_grupo_clima.py`.

### Arquitetura batch Open-Meteo

Três chamadas multi-coordenada cobrem todos os grupos de clima no pipeline completo (uma no Hourly). Cada
coordenada é o ponto de um grupo (`clima_lat`/`clima_lon`), não a de uma trilha:

```
1. Previsão:  /v1/forecast?latitude=a,b,c&longitude=x,y,z&hourly=...&forecast_days=...
2. Histórico: /v1/forecast?...&past_hours={48 + hora_atual}&forecast_hours=1
              → de anteontem 00h até a hora corrente (_OM_JANELA_HIST / _om_past_hours_hist)
3. Nowcast:   /v1/forecast?...&past_hours=6&forecast_hours=1&models=icon_seamless

Resposta com 1 coord: objeto único {"hourly": {...}}
Resposta com N coords: array [{"hourly": {...}}, ...]
```

- Nunca `past_days=2&forecast_days=0`: termina ontem 23h e perde a chuva de hoje.
- Nunca janela móvel de 48h: corta a chuva de 48 a 69h atrás que o modelo já considerava.
- `forecast_hours=1` porque `past_hours` termina na hora anterior e a precipitação em T é a soma T-1→T.
- O forecast do OM começa hoje 00h: `resumo_openmeteo` corta na hora corrente (`_om_idx_hora_atual`).

**Campo canônico de precipitação:** `precipitation` (= rain + showers + snow).
- NUNCA usar apenas `rain` (perde pancadas convectivas)
- NUNCA somar `rain + precipitation` (dupla contagem)

### Nowcast com concordância (`_combinar_hora_recente`)

Nas últimas 6h, uma hora só conta como chuva se o OM e o ICON tiverem ≥ 0.2 mm. Se concordam, vale o
maior; se discordam, vale o menor. Sem ICON, fica o OM. Sempre `precips = list(precips)` antes do
overlay: nunca alterar o cache ERA5 no lugar.

### Detector de lag de assimilação

O `day_summary` do OWM **não é chuva medida**. O de **hoje** inclui a previsão do resto do dia:
`chuva_prevista_resto_de_hoje()` desconta a chuva prevista de agora até 24h antes da comparação. O de
**ontem** também não é dia fechado: repete a previsão do dia mesmo quando a chuva não veio (Mobai Bike Park,
26/12/2026: 17.7 mm "hoje" e 16.1 mm "ontem" com o METAR de SJC sem chuva). Por isso a diferença só entra no
solo depois de confirmada (`decidir_lag_owm`).

```python
ow_solo = (ow_hoje_sem_previsao + ow_ontem) * chuva_penetracao
om_solo = chuva_solo_48h_om                      # já com chuva_penetracao
if ow_solo > om_solo + 1.0:                       # LAG_LIMIAR_MM: lag candidato
    aceito, motivo, ow_solo = decidir_lag_owm(ow_solo, om_solo, om_ceu_48h, fonte_hist, metar)
    if aceito:
        acumulo_ef += (ow_solo - om_solo) * 0.9   # conservador: evita falso "solo seco"
```

**Ordem da confirmação** (o METAR é observação e vence os modelos):

| # | Condição | Resultado |
|---|---|---|
| 1 | METAR "sem chuva": aeroporto até 20 km (`RAIO_VETO_KM`), boletim em ≥ 75% das horas (`COBERTURA_MIN`), sem TS/VCSH/CB | descarta |
| 2 | METAR com chuva até 30 km (`RAIO_CONFIRMA_KM`) | confirma |
| 3 | Sem METAR conclusivo, histórico horário (OM/ICON ou WeatherAPI) com < 0.2 mm do céu na janela | descarta |
| 4 | Histórico horário viu chuva: o OWM vale no máximo 4× o que ele viu (`LAG_TETO_SO_MODELO`); se o teto não passa do limiar de 1 mm, descarta | confirma com teto |
| 5 | Sem histórico horário (Supabase ou nada) | o OWM vale sozinho |

Aeroporto pequeno que fecha de madrugada (SBSJ, SBMT: ~70% das horas com boletim) fica "incerto": não veta
sozinho, mas a regra 3 ainda descarta se o modelo deu zero. Lag descartado não entra em `acumulo_ef`,
`chuva_solo_48h`, `chuva_bruta_mm` (texto) nem em "última chuva". Com lag confirmado, o horário da última
chuva vem do METAR ou fica em 2.0h; nunca é estimado pela hora do dia. Auditoria em
`condicoes.dados_json.chuva_confirmacao` (`lag`, `motivo`, `ow_ceu_mm`, `om_ceu_mm`, `metar`) e no resumo
`[chuva-conf]` no fim do log. Falha da NOAA = `sem_dado`, e vale a regra 3.

**Regra crítica:** `chuva_penetracao` em AMBAS as fontes antes de qualquer comparação ou `max()`.

### Tabelas Supabase carregadas no startup

| Tabela | Loader Python | Crítica? |
|---|---|---|
| `tabela_solo` | `_carregar_tabela_solo()` | Sim — sem fallback |
| `threshold_sazonal` | `_carregar_threshold_sazonal()` | Sim — sem fallback |
| `meia_vida_secagem` | `_carregar_meia_vida()` | Sim — sem fallback |
| `enso_config` | `_carregar_enso_config()` | Com fallback inline |
| `enso_regional_mult` | `_carregar_enso_regional_mult()` | Com fallback (usa enso_config) |
| `aderencia_thresholds` | `_carregar_aderencia_thresholds()` | Com fallback inline |
| `veredicto_pesos` | `_carregar_veredicto_pesos()` | Com fallback inline |
| `veredicto_limiares` | `_carregar_veredicto_limiares()` | Com fallback inline |
| `meia_vida_clima_mult` | `_carregar_meia_vida_clima_mult()` | Com fallback inline |
| `biomas` | `_carregar_biomas()` | Com fallback inline |
| `trail_type_config` | `_carregar_trail_type_config()` | Com fallback inline |
| `solo_type_config` | `_carregar_solo_type_config()` | Com fallback inline |
| `inclinacao_config` | `_carregar_inclinacao_config()` | Com fallback inline |
| `aderencia_descricoes` | `_carregar_aderencia_descricoes()` | Com fallback inline |
| `configuracoes_sistema` | `_get_config(chave)` / `_carregar_score_config()` | Sem cache global |

### Previsão: cascata, não fusão

A fusão OWM 70% + OM 30% saiu. A previsão vem inteira de uma fonte por grupo, na ordem da cadeia.
Com o OWM fora, `om_forecast_para_hourly_ow()` monta o `hourly_oc` a partir do OM (m/s, pop 0–1), e o
resultado é o mesmo que com o OWM. Um dia futuro só usa o OWM se tiver as 24h dentro da janela do One Call
(agora → +47h); senão usa o OM (D+2 quase sempre).

---

## 2. Dados históricos vs. previsão futura

### Campos históricos

| Campo (banco) | Janela | O que representa |
|---|---|---|
| `chuva_solo_48h` | **ontem 00h → agora** (24 a 48h) | Chuva que chegou ao solo (com `chuva_penetracao`). Rótulo na tela: "chuva de ontem e hoje" |
| `acumulo_ef` | anteontem 00h → agora, com decaimento + lag | Umidade retida no solo agora |
| `ultima_chuva_h` | anteontem 00h → agora | Horas desde a última hora com ≥ 0.2 mm (`_CHUVA_MIN_ULTIMA_MM`) |
| `alerta_vento_kmh` / `alerta_vento_nivel` | idem | Vento máximo histórico e nível 1–3 |
| `meia_vida_h` / `meia_vida_base_h` | — | Meia-vida final e antes dos multiplicadores (auditoria) |
| `cloud_pct`, `humidity_pct`, `temp_media_c` | idem | Clima médio do período (auditoria) |

O zero-rain shortcircuit foi removido em jun/2026 e não volta: previsão zero não prova ausência de
chuva passada. `historico_atualizado_em` ficou no banco sem uso.

### Campos de previsão futura

| Campo (banco) | Janela | O que representa |
|---|---|---|
| `rain_mm` / `rain_12h` | 24h / 12h | Chuva prevista (crua: sinal do tempo, não do solo) |
| `wind_ms` / `wind_12h` | 24h / 12h | Vento sustentado máximo (m/s) |
| `rajada_max_kmh` / `rajada_12h` | 24h / 12h | Rajada máxima (km/h). Os dois veredictos usam a de 12h desde 28/12/2026 |
| `pop_24h` / `pop_12h` | 24h / 12h | Probabilidade máxima de chuva (%) |
| `pico_3h` | 48h | Maior soma de 3h seguidas |
| `fds_d1..d3_*` | dias D+1 a D+3 | Veredicto, chuva, vento (m/s), rajada (km/h), temperaturas, pop |

A chuva **prevista** só vira acúmulo no solo multiplicada por `chuva_penetracao` (aderência futura,
`acumulo_ate`, `ef_pos_chuva` dos cards D+N, `estimar_horas_para_grip`).

### Previsão recalculada pelo Hourly (`mtb-forecast-only.py`, a cada 4h)

Entre as rodadas completas, o Hourly refaz só os campos de previsão da tabela acima, por grupo de clima (ordem
dos passos no fluxo 2c de [`docs/fluxos.md`](fluxos.md)). Não calcula solo, aderência, `acumulo_ef`, histórico,
score nem o veredicto de 48h. Todas as fórmulas partem de uma lista horária no formato `hourly` do OWM, a partir
da hora atual:

- **Fonte do grupo:** OWM só em grupo com favorita e nas horas de `OWM_HORAS_BRT` (padrão 2, 6, 10, 14, 18 e
  22h BRT); senão o batch do Open-Meteo, e nos grupos sem OM a WeatherAPI, já no formato do OM
  (`weatherapi_para_om`, `days=3`: hoje, D+1 e D+2; o D+3 vem do MET Norway). `om_para_hourly_owm()`
  converte os dois: corta as horas antes da hora atual (o OM começa hoje 00h BRT), usa `precipitation` (nunca só `rain`), vento e rajada de km/h para m/s (÷ 3.6) e pop de 0–100 para 0–1. Chuva,
  vento e pop nulos viram 0; temperatura nula fica de fora.
- **Métricas de 12h e 48h** (`compute_12h_metrics`), com `p` = chuva da hora:
  ```
  rain_12h   = Σ p(h), h = 0..11                       (mm)
  wind_12h   = max wind_speed(h), h = 0..11            (m/s)
  rajada_12h = max wind_gust(h), h = 0..11 × 3.6       (km/h)
  pop_12h    = max pop(h), h = 0..11 × 100             (%)
  pico_3h    = max Σ p(i..i+2), janelas de 3h em 0..47 (mm, gravado)
  pico_12h   = max Σ p(i..i+2), janelas de 3h em 0..11 (mm, só para a regra de 12h)
  ```
- **Blocos de 24h** (`compute_blocos_24h`): 4 blocos de 6h que começam em `agora` (rótulo `HHh→HHh`). Por
  bloco: chuva = soma, pop e vento = máximo, rajada = máximo × 3.6 (km/h), temperatura = média arredondada (0 sem
  temperatura).
- **`veredicto_12h`** (`veredicto_12h_simples`): `mtb_regras_previsao.nivel_previsao_12h(rain_12h, pico_12h,
  rajada_12h, chuva dos blocos)`, a mesma regra do override do pipeline (seção 9). ESPERAR → "MELHOR ESPERAR";
  ALERTA → "DROP LIBERADO - Veja os alertas"; nada disparou → não grava. Só grava se for mais grave que o atual
  (ESPERAR/EVITAR 2 > ALERTA 1 > resto 0, `deve_gravar_veredicto_12h`) e nunca em trilha `SEM FAVORITO`.
- **Cards D+1 a D+3** (`fds_d*_*`): D+1 e D+2 pelo OWM (`compute_fds_owm`) só quando ele é a fonte e o dia tem as
  24h; senão pelo OM ou pela WeatherAPI (`compute_fds_om`). Dia que nenhum dos dois cobre vem do MET Norway
  (`metno_para_dias`; chuva de 1h até ~+60h e depois em blocos de 6h, cada bloco dividido igualmente entre as
  horas que ainda não têm valor; só dia com as 24 horas). Por dia: chuva = soma, vento = máximo em m/s (o OM
  dividido por 3.6; o MET Norway já vem em m/s), rajada = máximo em km/h (OWM × 3.6; o OM já vem em km/h; o MET
  Norway não tem rajada no Brasil e grava nulo), pop = máximo em % (no MET Norway, que não tem pop no Brasil, a
  estimativa `mtb_metno.pop_estimado`: `min(90, max(20, pico_3h × 15))`, 0 sem chuva), temperaturas = máxima e
  mínima. Dia sem nenhuma fonte ou campo que a fonte não tem: nulo (`patch_fds`). O
  `fds_d*_veredicto` não é refeito: fica o do pipeline.

Unidades, campo de chuva e limiares são os do pipeline (checklist no `CLAUDE.md`, invariante 18). Como só piora o
`veredicto_12h`, um alerta que some da previsão só sai na próxima rodada completa.

---

## 3. Modelo regional (jun/2026)

### Mapeamento UF → macro-região

```python
_UF_MACRO_REGIAO = {
    # NORTE
    "AC": "NORTE", "AM": "NORTE", "AP": "NORTE",
    "PA": "NORTE", "RO": "NORTE", "RR": "NORTE", "TO": "NORTE",
    # NORDESTE
    "AL": "NORDESTE", "BA": "NORDESTE", "CE": "NORDESTE",
    "MA": "NORDESTE", "PB": "NORDESTE", "PE": "NORDESTE",
    "PI": "NORDESTE", "RN": "NORDESTE", "SE": "NORDESTE",
    # CENTRO-OESTE
    "DF": "CENTRO-OESTE", "GO": "CENTRO-OESTE",
    "MS": "CENTRO-OESTE", "MT": "CENTRO-OESTE",
    # SUDESTE
    "ES": "SUDESTE", "MG": "SUDESTE", "RJ": "SUDESTE", "SP": "SUDESTE",
    # SUL
    "PR": "SUL", "RS": "SUL", "SC": "SUL",
}

def _macro_regiao(uf: str) -> str:
    return _UF_MACRO_REGIAO.get(uf.upper(), "SUDESTE")  # fallback SUDESTE
```

### Meia-vida regional (`meia_vida_secagem.regiao`)

O campo `regiao` aceita `DEFAULT` ou nome de macro-região. Cascata de lookup:
1. Busca por `(solo_type, exposicao, macro_regiao_exata)`
2. Se não encontrado: `(solo_type, exposicao, "DEFAULT")`

**Valores `terra/fechada` por macro-região:**

| regiao | meia_vida_h | Razão física |
|---|---|---|
| DEFAULT / SUDESTE | 36h | Referência calibrada para SP/MG/RJ/ES |
| SUL | 46h | Inverno com temperatura ≤ 10°C reduz evapotranspiração |
| NORTE | 56h | Umidade relativa ≥ 90% permanente — equilíbrio de solo praticamente constante |
| NORDESTE | 23h | Temperatura ≥ 30°C + umidade ≤ 50% na estação seca — secagem acelerada |
| CENTRO-OESTE | 31h | Cerrado: seco em abril–setembro, úmido em outubro–março |

### Cascata de thresholds sazonais (`_threshold_tabela`)

```python
def _threshold_tabela(regiao: str, mes: int) -> tuple:
    uf = regiao.upper()
    # 1. Busca por UF exata
    if uf in tabela and mes in tabela[uf]:
        return tabela[uf][mes]
    # 2. Busca pela macro-região
    macro = _macro_regiao(uf)
    if macro in tabela and mes in tabela[macro]:
        return tabela[macro][mes]
    # 3. DEFAULT
    if "DEFAULT" in tabela and mes in tabela["DEFAULT"]:
        return tabela["DEFAULT"][mes]
    return (5.0, 10.0)  # fallback hardcoded de emergência
```

UFs com entrada própria na tabela: SP, MG, RJ, SC, RS, PR.
Demais UFs: herdam da macro-região ou DEFAULT.

### ENSO regional (`_enso_mult_regional`)

```python
def _enso_mult_regional(enso: dict, uf: str) -> float:
    macro = _macro_regiao(uf)
    fase_raw = enso.get("fase_raw", "neutro")
    chave = (fase_raw, macro)
    return _CACHE_ENSO_REGIONAL.get(chave, enso.get("mult", 1.0))
```

**Lógica inversa NORTE/NORDESTE/CENTRO-OESTE:**
El Niño nessas regiões = padrão de SECA → threshold SOBE → modelo mais conservador (mult > 1.0).
Isso é o oposto do Sul/Sudeste, onde El Niño = mais chuva → threshold DESCE.

**Multiplicadores por macro-região e fase:**

| macro_regiao | el_nino_forte | el_nino | neutro | la_nina | la_nina_forte |
|---|---|---|---|---|---|
| SUDESTE | 0.72 | 0.82 | 1.00 | 1.18 | 1.28 |
| SUL | 0.69 | 0.79 | 1.00 | 1.22 | 1.37 |
| NORTE | 1.25 | 1.18 | 1.00 | 0.85 | 0.75 |
| NORDESTE | 1.35 | 1.25 | 1.00 | 0.80 | 0.70 |
| CENTRO-OESTE | 1.12 | 1.08 | 1.00 | 0.92 | 0.88 |

---

## 4. Modelo de solo — meia-vida de secagem

### Conceito

A umidade no solo decai exponencialmente. A meia-vida (`meia_vida_h`) é o tempo em horas necessário para que 50% da umidade retida seja dissipada.

### Pipeline de cálculo da meia_vida final

```
1. meia_vida_base = meia_vida_secagem[(solo_type, exposicao, regiao)]
   └─ cascata: regiao_exata → DEFAULT
   └─ gravado em condicoes.meia_vida_base_h (auditoria)

2. _ajustar_meia_vida_clima() — multiplicadores climáticos
   ├─ temperatura    (tabela meia_vida_clima_mult)
   ├─ vento          (ajustado por vento_penetracao do bioma)
   ├─ combo calor+vento
   ├─ nebulosidade   (ajustada por sol_penetracao do bioma)
   ├─ umidade
   └─ combo garoa    (umidade≥85% E nuvem≥70% → × 1.10 adicional)

3. _lookup_trail_type() — multiplicador trail_type × exposicao
   (tabela trail_type_config)

4. clamp final: max(meia_vida_min, min(meia_vida_max, meia_vida))
   Limites: 4h a 72h (configuracoes_sistema)
```

### Multiplicadores climáticos (`_ajustar_meia_vida_clima()`)

Baseados no clima do histórico (batch OM, anteontem 00h → agora). Carregados da tabela `meia_vida_clima_mult`.

**Coeficientes de dossel (tabela `biomas`, função `_lookup_bioma`):**

Antes de aplicar os multiplicadores climáticos, o agente lê `vento_penetracao` e `sol_penetracao` do bioma:

```python
bioma_cfg = _lookup_bioma(trail, mes)
vento_pct = bioma_cfg.get("vento_penetracao", 1.0)
sol_pct   = bioma_cfg.get("sol_penetracao",   1.0)

# Vento efetivo ao nível do solo (OM entrega em km/h — converter para m/s se necessário):
wind_kmh_efetivo = wind_kmh * vento_pct

# Nebulosidade efetiva (dossel bloqueia a radiação solar):
cloud_efetivo = 100.0 - (100.0 - cloud_pct) * sol_pct
# Mata Atlântica fechada baixa (sol_penetracao=0.015), 30% nuvens → cloud_efetivo ≈ 99% (sempre sombreado)
```

**Temperatura (variavel=`temperatura`):**

| Condição | Multiplicador |
|---|---|
| temp >= 35°C | × 0.65 |
| 30 <= temp < 35°C | × 0.75 |
| 26 <= temp < 30°C | × 0.86 |
| temp <= 16°C | × 1.12 |

**Vento (variavel=`vento`, unidade: km/h × `vento_penetracao` do bioma):**

| Condição | Multiplicador |
|---|---|
| wind_kmh >= 40 | × 0.75 |
| 20 <= wind_kmh < 40 | × 0.85 |
| 10.8 <= wind_kmh < 20 | × 0.92 |
| wind_kmh <= 3.6 | × 1.05 |

**Combo calor + vento (variavel=`combo`):**

```python
if temp_c >= 30 and wind_kmh >= 20:
    combo = next((r["multiplicador"] for r in registros if r["variavel"] == "combo"), None)
    if combo is not None:
        meia_vida *= combo   # × 0.80 adicional
```

**Nebulosidade (variavel=`nebulosidade`, usando `cloud_efetivo`):**

| Condição | Multiplicador | (atualizado jun/2026) |
|---|---|---|
| cloud_pct >= 90% | × 1.20 | era × 1.12 |
| 70 <= cloud_pct < 90% | × 1.06 | sem alteração |
| cloud_pct <= 25% | × 0.94 | sem alteração |

**Umidade relativa (variavel=`umidade`):**

| Condição | Multiplicador | (atualizado jun/2026) |
|---|---|---|
| humidity_pct >= 95% | × 1.25 | era × 1.15 |
| 85 <= humidity_pct < 95% | × 1.18 | era × 1.08 |
| humidity_pct <= 45% | × 0.93 | sem alteração |

**Combo garoa (variavel=`umidade_nebulosidade_combo`) — NOVO jun/2026:**

Aplicado APÓS os multiplicadores individuais, captura a interação específica entre céu fechado e ar saturado (condição de garoa persistente):

```python
if humidity_pct >= 85 and cloud_pct >= 70:
    combo_garoa = next((r["multiplicador"] for r in registros
                        if r["variavel"] == "umidade_nebulosidade_combo"), None)
    if combo_garoa is not None:
        meia_vida *= combo_garoa  # × 1.10 adicional
    # se a linha não existir na tabela: passa sem efeito (seguro)
```

**Efeito máximo empilhado em dia de garoa fria:**
`base × 1.25 (umidade≥95%) × 1.20 (nuvem≥90%) × 1.10 (combo) ≈ × 1.65`

**Motivação:** dias com garoa persistente não acumulam mm significativos mas mantêm solo úmido. Os multiplicadores individuais existiam; o combo captura a interação — céu fechado + ar saturado = secagem muito mais lenta.

### Multiplicador trail_type × exposição (`trail_type_config`)

Aplicado após todos os multiplicadores climáticos, antes do clamp:

| trail_type | exposicao | meia_vida_mult |
|---|---|---|
| `natural` | aberta | × 1.10 |
| `natural` | mista | × 1.20 |
| `natural` | fechada | × 1.30 |
| `bikepark` | aberta | × 0.60 |
| `bikepark` | mista | × 0.80 |
| `bikepark` | fechada | × 1.00 |

`score_mult`: bikepark 0.9, natural 1.0.

### Clamp final

```python
mv_min = float(_get_config("meia_vida_min") or 4.0)   # 4h
mv_max = float(_get_config("meia_vida_max") or 72.0)  # 72h
return round(max(mv_min, min(mv_max, meia_vida)), 1)
```

---

## 5. Cálculo do `acumulo_ef`

### Fonte dos dados

Open-Meteo batch — `precipitation` hora a hora de anteontem 00h até a hora corrente, com as últimas 6h
combinadas com o ICON (`_combinar_hora_recente`).
**Sempre usar o campo `precipitation`** (= rain + showers + snow), nunca apenas `rain`.

### Interceptação pela mata (`chuva_penetracao`)

```python
mes       = datetime.now(BRT).month
chuva_penetracao = _lookup_bioma(trail, mes).get("chuva_penetracao", 1.0)

p_bruto = float(precips[i] or 0.0)
p       = p_bruto * chuva_penetracao   # interceptação pela mata

# ultima_chuva_h usa p_bruto >= 0.2 mm/h (_CHUVA_MIN_ULTIMA_MM): 0.1 mm é traço de modelo
```

O fator vai também em `condicoes.dados_json.chuva_penetracao`, que o app usa na régua de solo.

### Fórmula

```python
peso     = 0.5 ** (horas_atras / meia_vida)
efetivo += p_i * peso  # p_i já com chuva_penetracao aplicado
```

Em notação matemática:

```
acumulo_ef = Σ (p_bruto_i × chuva_penetracao) × 0.5^(t_i / τ)
```

Onde `τ = meia_vida_h`, `t_i` é a quantidade de horas atrás que a chuva ocorreu.

### Aplicação do lag OWM (detector de assimilação)

Após calcular `acumulo_ef` via OM, o detector de lag adiciona a diferença ponderada, só se a chuva do OWM
for confirmada (ver "Detector de lag de assimilação" na seção 1), com a previsão do resto de hoje já
descontada do `day_summary`:

```python
if bruto_ow_ef > bruto_om_ef + 1.0:
    aceito, _, bruto_ow_ef = decidir_lag_owm(...)   # METAR → histórico horário, teto de 4×
    if aceito:
        acumulo_ef += (bruto_ow_ef - bruto_om_ef) * 0.9
```

O peso 0.9 é conservador: protege o rider de falso "solo seco" sem inflar excessivamente o acúmulo.

---

## 6. `fator_absorcao`

Representa o quanto a chuva impacta o solo.

### Cálculo base

**Com `clay_pct` disponível** (tabela `tabela_solo`):

```python
base = 0.20 + (clay_pct / 100) * 1.60
base = max(0.25, min(0.90, base))
```

**Sem `clay_pct`** — fallback por `solo_type` (`solo_type_config.fator_absorcao_base`):

| solo_type | fator_absorcao_base |
|---|---|
| `terra` | 0.80 |
| `preto` | 0.60 |
| `misto` | 0.55 |
| `misto_mg` | 0.45 |
| `ferro` | 0.30 |
| `pedra` | 0.25 |

### Ajuste por altitude

```python
if trail["altitude_m"] > altitude_bonus_min:   # 1200m
    base += altitude_bonus                       # +0.05
```

### Ajuste por inclinação

Tipo `inclinacao` (prioritário quando `extensao_km` disponível):
```python
inclinacao = desnivel_m / (extensao_km * 1000) * 100
```

| tipo | valor_min | valor_max | delta_fator |
|---|---|---|---|
| `inclinacao` | 30% | — | −0.22 |
| `inclinacao` | 20% | 30% | −0.15 |
| `inclinacao` | 10% | 20% | −0.08 |
| `desnivel` | 800m | — | −0.18 |
| `desnivel` | 500m | 800m | −0.10 |
| `desnivel` | 300m | 500m | −0.05 |

### Clamp final

```python
return max(0.05, min(1.0, base))
```

---

## 7. `calcular_score_trilha()`

Produz um score numérico 0–100 que representa o impacto da chuva no solo.

### Fórmula completa

```python
thresh = threshold_solo_descansado(mes, enso, trail)
fator  = fator_absorcao(trail)
solo_descansado = acumulo_ef < thresh

if pico_3h >= pico_thr:   # pico_thr = 10.0
    impacto = pico_3h * (coef_pico_desc if solo_descansado else coef_pico_mol)
    # coef_pico_desc = 0.7  |  coef_pico_mol = 1.0
else:
    if solo_descansado:
        impacto = rain_mm * coef_rain              # coef_rain = 0.6
    else:
        impacto = rain_mm + acumulo_ef * coef_acumulo  # coef_acumulo = 0.3

impacto *= fator   # fator de absorção do solo

if clay_pct is None:
    impacto *= solo_type_config[solo_type]["score_mult"]  # material do solo

if trail_type == "bikepark" and acumulo_ef < bk_acumulo_thr:   # bk_acumulo_thr = 5.0
    impacto *= trail_type_config[trail_type][exposicao]["score_mult"]  # 0.90

score = max(0.0, min(100.0, impacto * coef_base))  # coef_base = 10.0
```

---

## 8. `calcular_aderencia()` — status do rider

### Thresholds carregados de `aderencia_thresholds`

| status | ef_min | ef_max |
|---|---|---|
| SECO | — | 0.0 |
| GRIP PERFEITO | 0.0 | 3.0 |
| BOA ADERÊNCIA - ÚMIDO | 3.0 | 7.0 |
| BAIXA ADERÊNCIA | 7.0 | — |

A aderência reflete o solo **agora**: só a chuva que caiu (`acumulo_ef`) e sinais observados (garoa,
umidade, nuvens). **A previsão não mexe no solo de agora** (27/12/2026, invariante 17): ela entra no
veredicto (score e overrides), no chip "chuva 24h", na `aderencia_futura` e nos cards D+N. Antes, o override
de chuva futura trocava SECO/GRIP por BOA - ÚMIDO e a recuperação segurava BAIXA com mais de 3 mm previstos:
em 27/12 às 10h, 41 de 56 cards diziam "Solo úmido" numa manhã de sol.

### Tolerância do local (`fator_tolerancia`)

```python
fator_tol      = _lookup_bioma(trail)["tolerancia_bioma"] * trail.get("sensibilidade", 1.0)
ef_normalizado = acumulo_ef / fator_tol

status = "BAIXA ADERÊNCIA"  # default seguro
for thr in _carregar_aderencia_thresholds():
    if ef_min <= ef_normalizado < ef_max:   # SECO inclusivo no topo (captura 0)
        status = thr["status"]; break
```

**Limiares efetivos resultantes (sensibilidade 1.0):**

| Trilha | tolerancia_bioma | GRIP → BOA | BOA → BAIXA |
|---|---|---|---|
| Mata Atlântica fechada ≥ 1200 m (id=9) | 0.50 | > 1.5 mm | > 3.5 mm |
| Mata Atlântica fechada < 1200 m e Jundiaí (id=8/17) | 0.70 | > 2.1 mm | > 4.9 mm |
| Mata Atlântica aberta | 0.90 | > 2.7 mm | > 6.3 mm |
| Outros biomas abertos | 1.00 | > 3.0 mm | > 7.0 mm |

`grip_threshold_ef = 3.0 × fator_tol` é gravado em `condicoes` e usado pela régua de solo do app.

### Fator de recuperação

```python
limiar_descanso = threshold_solo_descansado(mes, enso, trail)
if (status == "BAIXA ADERÊNCIA"
        and acumulo_ef < limiar_descanso * 1.5
        and not saturado
        and not secagem_bloqueada):        # atmosfera saturada
    # a chuva PREVISTA não entra aqui (27/12/2026): previsão não é chuva que caiu
    status = "BOA ADERÊNCIA - ÚMIDO"
```

### Garoa ativa

Com `acumulo_ef < 2.0` e sinal de garoa (OWM, código WMO ou última chuva ≤ 4h, confirmado por ar
saturado ou umidade ≥ 85%) ou garoa persistente nas 48h, GRIP PERFEITO vira BOA ADERÊNCIA - ÚMIDO:
raízes, pedras e folhas ficam molhadas mesmo com pouco acúmulo. Desde 28/12/2026, o código WMO e o
`current` do OWM (modelo) não contam quando o METAR mais perto (até 20 km) está seco em 3 das últimas 4
horas (Paredão e Travessão: "drizzle/fog" do OM de madrugada com aeroporto seco). Desde 29/12/2026, a
garoa persistente (≥ 6 horas nas 48h com umidade ≥ 85%, nuvens ≥ 70% e mais de 0.05 mm no modelo) não conta
as horas que o METAR já descartou no histórico de chuva (menos de `METAR_SECO_MAX_MM` com o aeroporto seco
naquela hora). Antes, as mesmas horas saíam do solo e entravam na garoa: Paredão e Travessão, com 1.9 mm
descartados, foram de GRIP PERFEITO para ÚMIDO e MELHOR ESPERAR. A janela do METAR começa ontem 00h; as horas
de anteontem continuam contando pelo modelo.

### Regras especiais bikepark

```python
if trail_type == "bikepark":
    if saturado:
        pass   # BAIXA ADERÊNCIA permitida
    else:
        if status == "BAIXA ADERÊNCIA":
            status = "BOA ADERÊNCIA - ÚMIDO"   # teto quando não saturado
    if acumulo_ef >= 2.0 and status == "SECO":
        status = "GRIP PERFEITO"       # nunca SECO com umidade real
```

---

## 9. Veredicto

A tabela completa de fatores, pesos de produção, limiares e ajustes pós-modelo está em
[`docs/veredicto.md`](veredicto.md). Resumo:

- Base pela aderência: BAIXA 4 · BOA - ÚMIDO 2 · GRIP 1 · SECO 0.
- Chuva: pico 3h ≥ 15 mm +3, ≥ 10 mm +1; próximas 3h ≥ 10 mm +2, ≥ 5 mm +1; chuva prevista ≥ 8 mm +1.
- Vento (previsto só nas próximas 12h, também no veredicto de 48h, desde 28/12/2026): sustentado ≥ 12 m/s +1; rajada prevista ≥ 40 km/h +2 (pisos: ≥ 40 nunca DROP LIBERADO limpo, ≥ 50 sempre
  MELHOR ESPERAR), ≥ 25 km/h (aberta) / 30 km/h (fechada) +1;
  vento histórico nível 3 +2, nível 2 +1 (+1 com solo encharcado), nível 1 com solo encharcado +1.
- Terreno: inclinação > 30% +2, > 20% +1 (só com BOA - ÚMIDO ou BAIXA); natural úmida +1; bikepark −1 (+2 se saturado).
- Tendência: piora para BAIXA +2, para BOA +1, melhora −1.
- **Teto da previsão** (`_TETO_PONTOS_PREVISAO = 2`): pico de 3h, chuva iminente, `rain_alto`, `vento_alto`,
  rajada prevista < 40 km/h, natural inclinada com chuva prevista e piora/melhora prevista somam no máximo 2.
- Classificação: ≤ 1 DROP LIBERADO · ≤ 3 Veja os alertas · ≥ 4 MELHOR ESPERAR.
- Depois: override de chuva e rajada das próximas 12h, nos veredictos de 12h e de 48h, pela regra única
  `mtb_regras_previsao.nivel_previsao_12h` (a mesma do Hourly): chuva em 12h > 20 mm, ≥ 10 mm em 3h ou rajada
  ≥ 50 km/h → MELHOR ESPERAR; chuva em 12h > 3 mm, um dos 2 primeiros blocos de 6h > 3 mm, ≥ 3 mm em 3h ou
  rajada ≥ 40 km/h → tira o DROP LIBERADO limpo. Não mexe na aderência. O vento de D+1 a D+3 não mexe no
  veredicto de hoje (override removido em 28/12/2026), só no card de cada dia. Depois, relatos de riders das últimas 24h (mesmo limiar do modelo;
  lama → MELHOR ESPERAR),
  e só então a narrativa.

---

## 10. ENSO (El Niño / La Niña)

### Fonte

NOAA CPC — arquivo `oni.ascii.txt`. Lido uma vez por execução, com cache em `_CACHE_ONI`.

### Classificação

```python
# classificar_enso(oni) retorna:
{
    "fase": "El Niño Forte",  # texto exibível
    "fase_raw": "el_nino_forte",  # chave para enso_regional_mult
    "mult": 0.75,             # multiplicador genérico (fallback)
    "emoji": "🔥",
    "oni": 1.8
}
```

**Fases:**
```
oni >= 1.5:           fase_raw="el_nino_forte"
0.5 <= oni < 1.5:     fase_raw="el_nino"
-0.5 < oni < 0.5:     fase_raw="neutro"
-1.5 < oni <= -0.5:   fase_raw="la_nina"
oni <= -1.5:          fase_raw="la_nina_forte"
```

**Validação do arquivo NOAA (3 camadas):**
1. Header != 4 colunas → aviso + fallback neutro
2. partes[2] (SST absoluta) fora de 20–32°C → aviso (indica mudança de formato)
3. partes[3] (ANOM) fora de -4..+4 → aviso + fallback neutro

### Aplicação no threshold

```python
enso_mult = _enso_mult_regional(enso, trail["regiao"])
thresh = base_sazonal * enso_mult * fator_tolerancia(trail)   # tolerancia_bioma × sensibilidade
```

Onde `base_sazonal` vem de `_threshold_tabela(regiao, mes)` com cascata UF → macro-região → DEFAULT.

---

## 11. Coeficientes de dossel e microclima (tabela `biomas`)

### Função `_lookup_bioma(trail, mes)`

1. Filtra por bioma + exposicao
2. Prioriza linha com `altitude_min` preenchido quando `trail.altitude_m >= altitude_min`
3. Se mês atual está no intervalo sazonal, sobrescreve coeficientes pelos valores sazonais
4. Fallback: `{chuva_penetracao: 1.0, vento_penetracao: 1.0, sol_penetracao: 1.0, tolerancia_bioma: 1.0}` (neutro)
5. Ordem `altitude_min DESC NULLS LAST`: a linha específica de altitude vence (ex: Mata Atlântica fechada id=9 ≥ 1200 m desde 28/12/2026, id=8 abaixo; override de cidade vence os dois)

### Efeitos no modelo

| Coeficiente | Onde aplicado | Efeito |
|---|---|---|
| `chuva_penetracao` | histórico, lag, chuva prevista no solo | Fração da chuva que chega ao solo (em todas as fontes antes de comparar) |
| `tolerancia_bioma` | `fator_tolerancia()` → thresholds e aderência | Quanto menor, mais cedo o solo sai do grip |
| `vento_penetracao` | `_ajustar_meia_vida_clima()` | Reduz o vento efetivo sob a mata |
| `sol_penetracao` | `_ajustar_meia_vida_clima()` | Aumenta a nebulosidade efetiva (a mata fecha a luz) |

### `fator_tolerancia(trail)`

```python
def fator_tolerancia(trail: dict) -> float:
    base = _lookup_bioma(trail).get("tolerancia_bioma", 1.0)
    sens = float(trail.get("sensibilidade") or 1.0)
    return base * sens
```

Usado em:
- `threshold_solo_descansado()` e `threshold_bikepark_saturado()`: `valor = base × enso_mult × fator_tolerancia`
- `calcular_aderencia()`: `ef_normalizado = acumulo_ef / fator_tolerancia`

> `microclima_config` / `fator_microclima` foram supersedidos por `biomas`: não reativar.

---

## 12. Thresholds sazonais

### Fonte

Carregado do Supabase (`threshold_sazonal`). Sem fallback hardcoded — se Supabase falhar: `[ERRO CRÍTICO]`.

### Estrutura do cache

```python
tabela[regiao][mes] = (threshold_descansado, threshold_saturado)
# regiao pode ser: "SP", "MG", "RJ", "SC", "RS", "PR",
#                  "SUDESTE", "SUL", "NORTE", "NORDESTE", "CENTRO-OESTE",
#                  "DEFAULT"
```

### Uso no modelo

**`threshold_descansado`** → `threshold_solo_descansado()`:
```python
(base, _sat) = _threshold_tabela(regiao, mes)
thresh = base * _enso_mult_regional(enso, regiao) * fator_tolerancia(trail)
```

**`threshold_saturado`** → `threshold_bikepark_saturado()`:
```python
(_desc, sat) = _threshold_tabela(regiao, mes)
limite = sat * _enso_mult_regional(enso, regiao) * fator_tolerancia(trail)
saturado = (trail_type == "bikepark" and acumulo_ef > limite)
```

---

## 13. Campos de auditoria gravados em `condicoes` (jun/2026)

Quatro novas colunas adicionadas para facilitar diagnóstico e calibração do modelo:

| Campo | Tipo | Quando gravado | Uso |
|---|---|---|---|
| `cloud_pct` | NUMERIC(5,1) | Sempre (pipeline completo) | Cobertura de nuvens média histórica — diagnóstico do multiplicador de nebulosidade |
| `humidity_pct` | NUMERIC(5,1) | Sempre | Umidade relativa média histórica — diagnóstico do multiplicador de umidade e combo garoa |
| `temp_media_c` | NUMERIC(5,1) | Sempre | Temperatura média histórica — diagnóstico do multiplicador de temperatura |
| `meia_vida_base_h` | NUMERIC(5,1) | Sempre | Meia-vida base antes dos multiplicadores climáticos — diagnóstico do impacto dos multiplicadores |

**Exemplo de uso em diagnóstico:**
```
condicoes.meia_vida_h = 52h
condicoes.meia_vida_base_h = 36h (terra/fechada/DEFAULT)
Razão: 52/36 = 1.44 → multiplicadores climáticos elevaram 44%
condicoes.humidity_pct = 92% → × 1.18 (umidade 85–95%)
condicoes.cloud_pct = 88% → × 1.06 (nebulosidade 70–90%)
condicoes.temp_media_c = 15°C → × 1.12 (temp ≤ 16°C)
combo garoa: humidity=92% ≥ 85% E cloud=88% ≥ 70% → × 1.10
1.18 × 1.06 × 1.12 × 1.10 = 1.545 (×trail_type_config natural/fechada=1.30 → total=2.01 → clamped para 72h)
```

---

## 14. Campos exibidos no card do rider

### UMIDADE RETIDA (`acumulo_ef`)

Umidade ainda presente no solo agora. Recalculada no front-end com drift desde o `gerado_em`:
```javascript
const horasSince = (Date.now() - geradoEm) / 3600000
const efAgora = acumulo_ef * Math.pow(0.5, horasSince / meia_vida_h)
```

`recalcularSolo()` em `components/condicao/helpers.ts` também soma a chuva caída desde o report
(multiplicada por `chuvaPenetracao()`, lido de `dados_json`). Nunca exibir `acumulo_ef` cru.

### TRILHA SECA EM (derivado)

```javascript
const horasAteGrip = meia_vida_h * Math.log2(efAgora / GRIP_THRESHOLD)
// GRIP_THRESHOLD = condicoes.grip_threshold_ef (3.0 × fator_tolerancia)
```

### PICO PREV. 3H (`pico_3h`)

```python
max(sum(precip[i:i+3]) for i in range(len(precip)-2))
```

Janela de 48h (intencional — captura picos extremos futuros).

### JANELA DE PEDAL (`janela`)

Maior bloco contínuo de horas nas próximas 48h com:
- `pop < 30%`
- `precipitação < 1mm/h`
- `wind_speed < 15 m/s`

---

## 15. Invariantes do modelo — não regredir

1. **NUNCA reintroduzir OWM timemachine como fonte de precipitação** — retorna 1 hora por chamada, enviasa para o mesmo horário do dia
2. **NUNCA comparar acumulados de fontes sem normalizar `chuva_penetracao` em ambas** — infla histórico em mata fechada
3. **NUNCA usar só o campo `rain` do OM** — perde eventos convectivos (showers). Sempre usar `precipitation`
4. **NUNCA somar `rain + precipitation` do OM** — dupla contagem
5. **NUNCA criar zero-rain shortcircuit** — forecast zero não prova ausência de chuva passada; com batch OM a economia é irrelevante
6. **Modelo regional:** `_enso_mult_regional()` substitui `enso["mult"]` genérico — cada UF tem sua lógica climática
7. **NORTE/NORDESTE/CENTRO-OESTE têm lógica ENSO inversa** — El Niño = seca nessas regiões → multiplicador > 1.0
8. **Combo garoa:** verificar existência da linha `umidade_nebulosidade_combo` antes de aplicar (seguro se ausente)
9. **Auditoria:** `meia_vida_base_h`, `cloud_pct`, `humidity_pct`, `temp_media_c` devem ser gravados em toda execução de pipeline completo
10. **Janela do histórico OM:** `past_hours=48+hora_atual&forecast_hours=1`; nunca `forecast_days=0` nem janela móvel de 48h
11. **Nowcast:** nunca alterar o array do cache no lugar (`precips = list(precips)`); concordância OM+ICON nas últimas 6h
12. **"Última chuva" só a partir de 0.2 mm/h**; o acúmulo soma tudo
13. **`day_summary` de hoje sem a previsão do resto do dia** antes do detector de lag
14. **Chuva só do OWM nunca entra no solo sem confirmação** (METAR ou histórico horário ≥ 0.2 mm, `decidir_lag_owm`), e "última chuva" nunca é estimada pela hora do dia
15. **Previsão nunca muda o solo de agora** (`aderencia_status`, `acumulo_ef`): entra no veredicto, na `aderencia_futura` e nos cards D+N
16. **Limiares de chuva e rajada do veredicto de 12h só em `mtb_regras_previsao.py`**, usado pelo pipeline e pelo Hourly (`tests/test_regras_previsao.py`)
17. **Tempo sempre no ponto do grupo de clima** (`mtb_grupo_clima`, agrupando com todas as trilhas aprovadas); nunca a coordenada da trilha numa URL de tempo nem chave montada à mão. Solo, bioma e METAR continuam por trilha
