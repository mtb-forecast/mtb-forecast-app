## Documentação — onde fica cada coisa (27/12/2026)

| Arquivo | Conteúdo | Atualizar quando |
|---|---|---|
| `README.md`, seção "Visão geral da arquitetura" | Mapa geral em 5 camadas, agenda do cron-job.org, cadeia de `workflow_run`, fontes com cada reserva, Hourly, scripts isolados, app no navegador | API, reserva, workflow, horário ou script novo/alterado |
| `.github/workflows/agenda.md` | Horários de cada workflow (seção própria do Hourly, com as horas do OWM e os passos do job) e conta da cota do OWM | Mudou o cron-job.org (e `lib/schedule.ts` junto) |
| `docs/fluxos.md` | Fluxos internos (pipeline por trilha, grupo de clima (2b), Hourly (2c), meia-vida, `acumulo_ef`, ENSO, e-mail, alertas) | Mudou a ordem ou a regra de um fluxo |
| `docs/formulas-modelo.md` | Fórmulas do modelo de solo, grupo de clima, detector de lag, aderência | Mudou cálculo, limiar ou fonte do modelo |
| `docs/veredicto.md` | Pesos, limiares, overrides e veredicto exibido | Mudou `veredicto_pesos`, override ou `mtb_regras_previsao.py` |
| `docs/supabase-tabelas.md` | Inventário das tabelas (58 em 27/12/2026), colunas, RLS e matriz de uso | Migration nova (conferir no banco, não só no código) |
| `docs/prompt-duet-dashboard.md` | Prompt do Duet (Gmail) para o dashboard de saúde: auditoria, check de APIs e report das trilhas | Mudou o formato de um desses e-mails |
| `CLAUDE.md` | Regras, lições e invariantes | Toda decisão ou incidente que não pode voltar |

Mudança que altera o comportamento atualiza o doc correspondente no mesmo PR. Os docs citam nomes de
função e constante: conferir no código antes de escrever.

---

## Histórico de chuva — arquitetura e lições (jun/2026)

### Bug original (resolvido)
Histórico de chuva divergia da realidade. Causa raiz tripla, confirmada em log de produção:
1. **Lag de assimilação do Open-Meteo**: o `past_days` do `/v1/forecast` usa análise de
   modelo (NWP), não pluviômetro. Chuva de madrugada só aparece no OM horas depois.
   Flagrado em 22 trilhas em 11/06/2026 (ex: Reserva Natural Park OW=9.1mm vs OM=0.2mm).
2. **Instabilidade de rede no runner do GitHub Actions**: chamadas individuais ao OM
   falhavam em massa (SSL handshake timeout / DNS resolution), zerando histórico
   silenciosamente.
3. **One Call 3.0 `/timemachine` retorna 1 ÚNICA hora por chamada** (diferente da API 2.5).
   As 3 chamadas (offsets 0/24/48h) amostravam 3 horas de 48 — NUNCA usar timemachine
   como fonte de precipitação acumulada.

### Arquitetura atual (não regredir)
- **Precipitação histórica**: Open-Meteo batch (primário, horário ERA5) + OpenWeather
  `/data/3.0/onecall/day_summary` hoje+ontem (detector de lag).
  Regra: se `ow_chuva_solo_mm > om_chuva_solo_48h_mm + 1.0mm` → lag detectado → soma a diferença ao
  efetivo com peso 0.9 (conservador, protege o rider de falso "solo seco"), **só se confirmado**
  (abaixo).
- **Lag do OWM só com confirmação (27/12/2026, `decidir_lag_owm` + `mtb_chuva_metar.py`)**. O
  `day_summary` do OWM NÃO é chuva medida: o "ontem" repete a previsão do dia mesmo quando a chuva
  não veio. Caso: Mobai Bike Park (SJC), 26/12. O OWM deu 17.7 mm como "hoje" e 16.1 mm como
  "ontem" no dia seguinte, e o METAR de SJC (9 km) não teve chuva. O app gravou "choveu 19.5mm",
  BAIXA ADERÊNCIA e MELHOR ESPERAR sob céu limpo. Na rodada de 27/12 06h, 20 de 25 "lags" tinham o
  Open-Meteo em 0.0 mm. Os 5 reais (Joinville, Florianópolis) tinham METAR com chuva. Ordem da
  decisão: (1) METAR "sem chuva" (aeroporto até 20 km, ≥ 75% das horas com boletim, sem TS/VCSH/CB)
  descarta; (2) METAR com chuva até 30 km confirma; (3) senão, o histórico horário (OM/ICON ou
  WeatherAPI) precisa ter ≥ 0.2 mm do céu na janela; (4) sem histórico horário (Supabase/nada), o
  OWM vale sozinho. Lag descartado = a chuva do OWM não entra em `acumulo_ef`, `chuva_solo_48h`,
  `chuva_bruta_mm` (texto) nem em "última chuva". O antigo `chuva-timing` (hora do dia / 2: "há 3h"
  às 06h em todas as trilhas com lag) foi removido; com lag confirmado, o horário vem do METAR ou
  fica em 2.0h. METARs: `prefetch_metar` (Data API da NOAA, aviationweather.gov, grátis e sem
  chave: 1 consulta de estações + lotes de 8 aeroportos, porque a API corta em 400 boletins).
  Falha = "sem_dado" e vale a regra (3). Auditoria em `dados_json.chuva_confirmacao` e no resumo
  `[chuva-conf]` no fim do log. Aeroporto pequeno fecha de madrugada (SBSJ, SBMT: ~70% das horas)
  e fica "incerto": não veta sozinho, mas a regra (3) ainda descarta se o modelo deu zero.
  Testes: `tests/test_chuva_metar.py` e `TestLagFalsoDoOpenWeather` em `tests/test_pipeline_cenarios.py`.
- **Garoa de modelo sob céu limpo (27/12/2026, `METAR_SECO_MAX_MM` / `_metar.horas_secas`)**: hora
  do histórico com menos de 1 mm no modelo e boletim seco no aeroporto mais perto (até 20 km, sem
  chuva nem convecção em nenhum aeroporto até 30 km naquela hora) vira 0: não entra no solo, na chuva
  de ontem e hoje nem em "última chuva". A partir de 1 mm/h o modelo vale (pancada pode cair na
  trilha e não no aeroporto). Caso: Mobai às 12h, OM e ICON com 0.4 mm e CAVOK em SJC, e o card
  dizia "última chuva agora há pouco". Boletim das HH:MM cai na hora do modelo que termina em seguida.
  Resumo `[chuva-conf] garoa` no fim do log.
- **O `day_summary` de HOJE inclui a previsão do resto do dia (25/12/2026)**. O One Call devolve o
  dia inteiro, e as horas que ainda não passaram vêm da previsão. `chuva_prevista_resto_de_hoje()`
  desconta a chuva prevista do agora até 24h, pelo One Call ou, sem ele, pelo Open-Meteo, antes do
  detector de lag e do `chuva_bruta_mm`. Ontem NÃO é dia fechado no OWM (ver "Lag do OWM só com
  confirmação"): o desconto resolve só o resto de hoje, a confirmação cobre os dois dias. Vale
  também para o WeatherAPI (fallback com o OWM em 429), que faz o mesmo. Na Reserva, às 16h20 de
  25/12, ele deu "hoje=1.2mm" com os 4 modelos em zero, e isso virou "última chuva há 8.2h". Caso: Reserva Natural Park, 25/12 às 15h50,
  com céu limpo. O OWM deu "hoje=6.2mm" por causa da chuva prevista para 17h–22h. O efeito foi lag
  falso, solo úmido e o texto "choveu 6.3mm". Provavelmente parte dos "lags" de 11/06 e 24/12 era isso.
- **"Última chuva" só a partir de 0.2 mm/h** (`_CHUVA_MIN_ULTIMA_MM`, resolução de pluviômetro).
  0.1 mm é traço de modelo: garoa de previsão curta virava "choveu há 1h" sob céu limpo. O acúmulo
  continua somando tudo.
- **`chuva_penetracao` (interceptação de dossel, via `_lookup_bioma`) DEVE ser aplicado a
  TODAS as fontes antes de qualquer comparação/max()**. Comparar chuva crua de uma
  fonte com chuva interceptada de outra infla o histórico em mata fechada.
- **Open-Meteo em batch**: 1 chamada de forecast + 1 de histórico (ERA5) + 1 de
  nowcast ICON seamless cobrem todos os grupos de clima (multi-coordenada:
  `latitude=a,b,c&longitude=x,y,z` → resposta vira array; com 1 coordenada é
  objeto único — tratar ambos). Fallback para chamadas individuais com retry se o
  batch falhar.
- **Janela do histórico OM (24/12/2026, `_OM_JANELA_HIST` / `_om_past_hours_hist`)**:
  `past_hours=48+hora_atual&forecast_hours=1` = de anteontem 00h até a hora corrente.
  Antes era `past_days=2&forecast_days=0`, que no OM termina **ontem 23h** (hoje é o dia 1 da
  previsão): a chuva de hoje nunca entrava em `efetivo`/`ultima_chuva_h`/`chuva_solo_48h` nem no
  vento e clima do histórico. Ela só chegava pelo detector de lag (×0.9, sem decaimento), que
  disparava em qualquer chuva de hoje. Nunca usar janela móvel de 48h, porque ela corta a chuva
  de 48 a 69h atrás que o modelo já considerava. Nunca voltar a `forecast_days=0`.
  `forecast_hours=1` é necessário porque `past_hours` termina na hora anterior, e a precipitação
  em T é a soma de T-1→T.
- **Nowcast bridge ICON seamless** (`_fetch_om_nowcast_bridge`): 3ª chamada batch,
  `past_hours=6&forecast_hours=1&models=icon_seamless` (7 entradas). Com `forecast_days=0`, a API
  ignorava o parâmetro e devolvia cerca de 390h. Até 24/12/2026 o overlay nunca casava com o
  histórico, porque o histórico parava ontem 23h. Corrige lag de 4–6h do ERA5
  para chuva convectiva recente. Overlay com concordância (25/12/2026, `_combinar_hora_recente`):
  para cada hora nas últimas 6h, se os dois modelos têm ≥ 0.2 mm, vale o maior; se discordam,
  vale o menor, que não vira "última chuva". Resultado cacheado em
  `_CACHE_OM_NOWCAST_RAW` por `local_key`. **Nunca modificar `precips` in-place**
  — fazer `precips = list(precips)` (cópia) antes do overlay para não corromper o
  cache ERA5 global.
- **Clima histórico (temp/vento/nuvens/umidade)**: vem do batch histórico do OM
  (anteontem 00h → hora corrente, corte em `agora`; o remendo de 13/12 com horas de hoje do
  batch de forecast virou rede de segurança). Timemachine OW foi REMOVIDO — suas
  3 amostras caíam sempre no mesmo horário do dia, enviesando temperatura média
  para baixo e inflando a meia-vida de secagem.
  Atenção: OM entrega vento em km/h; converter para m/s antes de
  `_ajustar_meia_vida_clima` quando necessário; verificar unidade no campo do endpoint.

### Regras invioláveis de chuva
- **`chuva_solo_48h` = chuva de ontem 00h até agora** (mesma janela do OW `day_summary`, commit
  6efc36e), não 48h cheias: entre 24h e 48h conforme a hora. O "48h" ficou só no nome da coluna.
  Na tela, no e-mail e na narrativa, o rótulo é "chuva de ontem e hoje" (25/12/2026).
- NUNCA reintroduzir timemachine como fonte de precipitação.
- NUNCA comparar acumulados de fontes sem normalizar `chuva_penetracao` em ambas.
- NUNCA deixar o `day_summary` do OWM criar chuva sozinho (sem METAR nem histórico horário que
  confirme) nem estimar "última chuva" pela hora do dia (27/12/2026, Mobai).
- O zero-rain shortcircuit foi REMOVIDO em jun/2026 (ver git history).
  Não recriar otimizações que pulem o histórico com base em forecast=0 —
  forecast zero não prova ausência de chuva passada. Com o batch OM a economia
  de chamadas é irrelevante. Se quota de API um dia exigir cortes, a condição
  segura olha o day_summary GRAVADO da execução anterior, nunca o forecast.
- `precipitation` (= rain + showers + snow) é o campo canônico no OM; nunca usar
  só `rain` (perde pancadas convectivas) nem somar rain + precipitation (dupla
  contagem).

### Grupo de clima por distância (27/12/2026, `mtb_grupo_clima`)
Trilhas do mesmo grupo (`local_key`) dividem as consultas de tempo (OWM, `day_summary`, Open-Meteo,
WeatherAPI, MET Norway) e usam o mesmo ponto de previsão: o centro do grupo (`clima_lat`/`clima_lon`;
`_clat`/`_clon` no pipeline, `coord_clima` nos outros). Solo e METAR continuam pela coordenada de cada trilha.
- **Regra**: duas trilhas a até 2 km (`LIGACAO_KM`) ficam sempre no mesmo grupo, encadeando. Grupo que
  passar de 6 km de ponta a ponta (`DIAMETRO_MAX_KM`) é dividido em pedaços de até 3 km de raio. Ordem
  fixa (latitude, longitude, id). Em 27/12/2026: 102 grupos, 33 com favorita, nenhuma trilha a mais
  de 1.9 km do ponto do grupo.
- **Sempre com todas as trilhas aprovadas**: o pipeline só processa as favoritas, mas busca as
  coordenadas de todas (`select=id,lat,lon`) para agrupar igual ao Hourly, ao `clima_sem_favorito`
  (o "mesmo grupo" de onde ele copia o report depende disso) e ao calor do `alertas_risco` (`pontos_de_calor`). Se essa consulta
  falhar, agrupa só entre as que carregou e avisa no log.
- **Por que**: até 27/12/2026 o grupo era o nome do bairro. "Boa Vista" juntava a Asa Racing (São
  Vicente, litoral) com a DH42 (Mairiporã, a 72 km), com números idênticos; e trilhas vizinhas em
  bairros diferentes tinham pontos diferentes (Hopi Hari em grip perfeito, Trilha dos Macacos 2026 a
  770 m em baixa aderência). Antes, o ponto era a coordenada da primeira trilha processada do grupo.
- Nunca montar a chave à mão nem usar `trail["lat"]` numa URL de tempo: usar o ponto do grupo.
  Testes: `tests/test_grupo_clima.py`.
- Mudou `LIGACAO_KM`, `DIAMETRO_MAX_KM` ou o cálculo do ponto: refazer a conta da cota do OWM (grupos com
  favorita mudam) e atualizar o fluxo 2b de `docs/fluxos.md`, a fórmula em `docs/formulas-modelo.md` e o
  parágrafo "Grupo de clima" do README.

### Quota de API OWM (27/12/2026: 165 trilhas, 102 grupos de clima, 33 com favorita)
Limite One Call 3.0: **1.000 chamadas/dia (dia UTC)**, cadastrado em `api_limits`. Acima disso o
OWM responde HTTP 429. Consumo medido no `api_usage_log` em 26 e 27/12/2026:
- **Pipeline completo** (`mtb-forecast.py`): por grupo com favorita, 1 onecall + 2 day_summary (hoje e
  ontem), ambos em cache por `local_key`; mais 1 onecall por pump track (o `trail_proxy` não tem
  `local_key`, então não há cache). Conta: **grupos com favorita × 3 + pump tracks**. Medido em 26 e
  27/12/2026 com 34 grupos: 53 onecall (34 + 19 pump tracks) + 68 day_summary = 121. Com o grupo por
  distância (33 grupos): 52 + 66 = **118 por rodada**. Rodadas: 06h todo dia + 12h sex–dom.
  Cada rodada manual extra soma mais 118 (a parcial não processa pump tracks: 3 × grupos do recorte).
- **Hourly** (`mtb-forecast-only.py`, a cada 4h): onecall **só nos grupos com trilha favoritada**
  (33 de 102, `grupos_com_favorito`; os outros usam o Open-Meteo) e **só nas horas BRT de
  `OWM_HORAS_BRT` (padrão 2,6,10,14,18,22 desde 27/12/2026)**: 33 × 6 = **198/dia** (medido 34 por
  rodada antes do grupo por distância). Se a leitura de favoritos falhar, volta a consultar os 102 grupos
  (612/dia). Hoje toda rodada cai num desses horários; se o job voltar a rodar de hora em hora, as
  outras horas usam o Open-Meteo e o consumo não sobe.
- **Check de APIs**: 1 onecall + 1 day_summary por dia.
- **Total ≈ 318/dia (seg–qui) e ≈ 436/dia (sex–dom)**; no pior caso (favoritos sem leitura)
  ≈ 732/850. Folga para ~5 rodadas manuais do pipeline num dia de semana.
  Grupo novo com favorita, rodada extra do pipeline ou mudança no cron-job.org exigem refazer a conta
  (grupos com favorita × nº de rodadas com OWM). Conferir com:
  `select endpoint, sum(chamadas) from api_usage_log where api_name='openweathermap' and criado_em >= now() - interval '24 hours' group by 1`.
- A rodada das 22h BRT cai às 01h UTC e conta no dia UTC seguinte. Ela fica perto da virada da
  cota (ver abaixo): se der 429, só essa rodada usa o Open-Meteo.
- Incidente 24/12/2026: depois da migração para o cron-job.org (commit 8578441), o Hourly passou
  a rodar 24x/dia com OWM em toda rodada (~2.400/dia). Deu 429 a partir de ~1.000 chamadas, e as
  colunas de previsão ficaram congeladas com o workflow verde.
- O retry antigo (`except URLError`) também repetia o 429 (`HTTPError` herda de `URLError`) e o
  logger registrava `chamadas=1`. Por isso o `api_usage_log` subconta as horas de falha. No Hourly,
  o 429 não é mais repetido e `chamadas` registra as requisições reais.
- **Pipeline completo com cota esgotada (25/12/2026, `_owm_get` / `_OWM_COTA_ESGOTADA`)**: o 429
  não é repetido e desliga o OWM no resto da execução. A previsão vem do Open-Meteo e a chuva
  diária do WeatherAPI. Desde 26/12/2026 nenhum erro do OWM é repetido: no primeiro, entra a reserva. Antes,
  cada 429 era tentado 3 vezes com espera, e as rodadas de 24/12 13h10 UTC e 25/12 00h05 UTC
  levaram cerca de 15 min, contra ~5 min normais (144 consultas × 3). Testes em
  `tests/test_pipeline_owm_cota.py`.
- A cota parece **não zerar exatamente às 00h UTC**: em 24/12 o 429 continuou às 00h15 UTC e
  sumiu às 01h15 UTC. Não agendar rodada com OWM logo depois da meia-noite UTC.
OM: **3 chamadas batch** no pipeline completo (forecast + histórico ERA5 + nowcast ICON) e 1 no Hourly.
METAR (NOAA, sem cota conhecida): 1 consulta de estações + 1 por lote de 8 aeroportos (hoje 1 lote) por rodada completa.
Testes da janela do histórico: `tests/test_om_historico_janela.py`, com respostas reais gravadas em
`tests/fixtures/om_historico_24dez2026.json`.

### Validação
- 11/06/2026: "lag" capturado em produção em 22 trilhas, números coerentes com CGE.
  **Revisão de 24/12/2026:** a maior parte disso era provavelmente o histórico sem as horas de
  hoje, não lag de assimilação. A consulta `past_days=2&forecast_days=0` (desde 24/05/2026)
  terminava ontem 23h. Em 24/12, 15 de 96 grupos tinham chuva hoje que o histórico não via
  (Passo do Sabão: 13.8 mm hoje, contra 1.4 mm na janela "hoje+ontem"). Depois do fix, o detector
  só dispara em lag real.

---

## Modelo regional (jun/2026)

### `_UF_MACRO_REGIAO` e `_macro_regiao(uf)`
- Dict mapeia todos os 27 UFs para 5 macro-regiões: NORTE, NORDESTE, CENTRO-OESTE, SUDESTE, SUL
- Função `_macro_regiao(uf)` converte UF → string macro-região. Fallback: "SUDESTE"

### `meia_vida_secagem` com coluna `regiao`
- Tabela agora tem coluna `regiao` com valores: `DEFAULT` + 5 macro-regiões
- Chave de lookup: `(solo_type, exposicao, regiao)`
- Cascata: exact match de regiao → DEFAULT
- **Valores `terra/fechada`**: DEFAULT=36h · SUL=46h · NORTE=56h · NORDESTE=23h · CENTRO-OESTE=31h

### `threshold_sazonal` com macro-regiões
- Tabela agora tem entradas por macro-região além de UF específico
- Cascata: UF específico → macro-região → DEFAULT
- UFs com entrada própria: SP, MG, RJ, SC, RS, PR

### `enso_regional_mult` (nova tabela)
- ENSO phase × macro-região → multiplicador
- NORTE, NORDESTE e CENTRO-OESTE têm **lógica INVERSA** ao SUL:
  - El Niño = seca (amazônica/nordestina/Cerrado) = threshold SOBE = modelo mais conservador (mult > 1.0)
  - La Niña = chuva = threshold DESCE = modelo mais permissivo (mult < 1.0)
- SUL: El Niño 0.69–0.79, La Niña 1.22–1.37
- SUDESTE: El Niño 0.72–0.82, La Niña 1.18–1.28 *(adicionada 14/11/2026 — antes caía no
  fallback genérico de `enso_config`, não tinha calibração regional própria; valores
  atenuados em relação ao Sul porque o sinal ENSO é historicamente mais forte e mais
  consistente no Sul do que no Sudeste)*
- NORTE: El Niño 1.18–1.25, La Niña 0.75–0.85
- NORDESTE: El Niño 1.25–1.35, La Niña 0.70–0.80
- CENTRO-OESTE: El Niño 1.08–1.12, La Niña 0.88–0.92 (efeito mais moderado que Norte/Nordeste,
  mas mesma direção — Cerrado também seca no El Niño)

### `_enso_mult_regional(enso, uf)`
- Substitui o `enso["mult"]` genérico de `enso_config`
- Consulta `enso_regional_mult` por `(fase_raw, macro_regiao)`
- Se não encontrado: fallback para `enso["mult"]` genérico da `enso_config`
- `classificar_enso()` agora retorna `fase_raw` (ex: "neutro", "el_nino", "la_nina")

### Regras invioláveis do modelo regional
- NUNCA usar o mult genérico de `enso_config` diretamente quando há `enso_regional_mult`
- NORTE/NORDESTE/CENTRO-OESTE têm lógica ENSO inversa — não "corrigir" esses multiplicadores para < 1.0 em El Niño
- A cascata de threshold (UF → macro → DEFAULT) é obrigatória — sem pular níveis

---

## Feature: Mantenedor (jun/2026)

### Estado atual (tudo implementado)
- Tabela `mantenedores`: nome, nome_primario, nome_secundario,
  cor_primaria, cor_secundaria, logo_url, site_url, ativo
  (`icone` foi REMOVIDO do código e do banco em 11/06/2026)
- FK mantenedor_id em trilhas, join nas queries
- Tipo Mantenedor em lib/types.ts (sem icone)
- Componente LogoMantenedor: exibe nome com cores dinâmicas
  · contexto='card': pill escuro #1e2018, nome_primario + nome_secundario
  · contexto='pagina': sem pill, sobre header escuro, com link ↗ site_url
- logo_url: `<img>` nativo (NÃO next/image — domínio Supabase fora de remotePatterns)
  · Na hero da página /mantenedores/[id]: exibe à esquerda do nome se preenchido
  · Se null: nome aparece sem elemento gráfico ao lado
- Upload de logo: API route app/api/admin/upload-logo/route.ts
  · UI do admin comprime canvas → WebP antes do upload
  · Bucket 'logos' no Supabase Storage
- Página pública /mantenedores/[id]: hero + grid de TrilhaCards (pública, sem auth)
- Select "Mantenedores / Bike Park" em /trilhas → navega para /mantenedores/[id]
- Card de dicas de mantenedores na área de onboarding de /trilhas
- Interface admin: cadastro/edição com preview ao vivo

### Regras
- Mantenedor sempre opcional — null nunca quebra card ou página
- Não alterar lógica de condições, veredicto, solo ou modelo meteorológico
- NUNCA usar next/image para logo_url — usar `<img>` nativo

---

## Modelo de secagem — garoa e dias frios/nublados (jun/2026)

### Multiplicadores em `meia_vida_clima_mult` (Supabase)
- `umidade` ≥ 95% → 1.25 (era 1.15)
- `umidade` 85–95% → 1.18 (era 1.08)
- `nebulosidade` ≥ 90% → 1.20 (era 1.12)
- `umidade_nebulosidade_combo` → 1.10 *(nova linha — combo garoa)*

### Lógica em `_ajustar_meia_vida_clima()`
Após aplicar umidade individualmente, verifica combo simultâneo:
- condição: `humidity_pct >= 85` **e** `cloud_pct >= 70`
- busca linha `umidade_nebulosidade_combo` e aplica `meia_vida *= combo_garoa`
- se a linha não existir na tabela, passa sem efeito (seguro)

Efeito máximo empilhado em dia de garoa fria: base × 1.25 × 1.20 × 1.10 ≈ **× 1.65**

### Motivação
Dias com garoa persistente não acumulam mm significativos mas mantêm solo úmido.
Os multiplicadores individuais de umidade e nebulosidade já existiam; o combo
captura a interação — céu fechado + ar saturado = secagem muito mais lenta.

---

## Histórico `condicoes_log` (desde 25/07/2026)

Snapshot append-only de cada trilha monitorada a cada rodada completa (~1 MB/mês).
**Limpo em 27/12/2026**: as 21.821 linhas até a rodada das 12h foram para
`condicoes_log_ate_27dez2026` (RLS sem política, só chave de serviço), porque estavam contaminadas
pelos bugs de chuva (de out a dez/2026, 85–99% das leituras em MELHOR ESPERAR e "choveu nas
últimas 12h" em até 99%). Não usar o arquivo para calibrar. O dado limpo começa em 27/12 12h.
Desde 27/12/2026 grava também `veredicto_12h`, `aderencia_status`, `motivo_veredicto` e
`rajada_12h` (migration `20261227143906`): o app mostra o pior entre 12h e 48h, e o motivo diz
qual gatilho causou cada cor. Antes disso, a análise de "quanto amarelo e por quê" só dá para
reconstruir pelos números de chuva. O Hourly não grava no log.

## Colunas de auditoria em `condicoes` (jun/2026)

Novas colunas adicionadas para facilitar diagnóstico e calibração:
- `cloud_pct` NUMERIC(5,1) — cobertura de nuvens (%) durante período histórico
- `humidity_pct` NUMERIC(5,1) — umidade relativa média (%)
- `temp_media_c` NUMERIC(5,1) — temperatura média (°C)
- `meia_vida_base_h` NUMERIC(5,1) — meia-vida base antes dos multiplicadores climáticos

Gravadas em toda execução de pipeline completo. Usadas para diagnóstico: comparar
`meia_vida_h / meia_vida_base_h` mostra o impacto total dos multiplicadores climáticos.

---

## Navegação enxuta (dez/2026)

BottomNav com 4 abas: **Feed · Trilhas · Mapa · Perfil**. `/dashboard` e `/gravar` foram
removidos em 23/12/2026 (redirects permanentes em `next.config.mjs`):
- Condição das favoritas vive no topo do Feed (`components/SuasTrilhasAgora.tsx`) — um
  bloco fixo em carrossel horizontal de cards (scroll-snap nativo; no desktop, setas ‹ › via
  `components/CarrosselTrilho.tsx`, só com `@media (hover:hover)`; até 10 cards +
  "+N ver todas"), cada card com status (ponto + DM Mono), nome em Barlow Condensed, brilho da cor do
  veredicto + curvas de nível no fundo (classe `.sta-topo`; no `<style>` usar `url()` sem aspas,
  o React escapa aspas), chips de solo e chuva prevista em 24h
  (≥1mm, soma dos 4 blocos de `previsao_blocos`); toque leva a `/trilhas/[id]`. Não virar
  um card de feed por favorita: condição é estado, não evento.
- O card é `components/CardTrilhaAgora.tsx` (`resumirTrilha` + `ordenarCards` + `CardTrilhaAgora`
  + `<CardTrilhaEstilos />` uma vez por página) — é o card de trilha do app inteiro: carrossel do
  Feed e, via `components/GridTrilhasAgora.tsx` (grid + estrela de favoritar no lugar da seta),
  `/favoritas`, `/trilhas` e `/mantenedores/[id]` (o antigo `DashboardTrailCard` foi removido em
  24/12/2026). O popup do `/mapa` segue o mesmo padrão (HTML do Leaflet montado com
  `resumirTrilha` + cores exportadas `COR`/`TEXTO_TOM`/`FUNDO_TOM`/`BRILHO`; nomes sempre escapados). Mudança de visual/regra de cor/ordem vale pra todos — não duplicar.
  `/trilhas` (24/12/2026) abre no estado do perfil (`profiles.regiao`) quando não há `?estado=`,
  mostra no hero uma tag de local (nome do estado por extenso), o resumo por cor (liberadas / com alerta / esperar, via `resumirTrilha`; tocar
  filtra o grid) e usa chips de filtro `FiltroChip` (ícone + rótulo + valor; com mouse abre popover próprio `position:fixed` com busca acima de 8 opções, no toque usa o `<select>` nativo transparente por cima; busca em cima). Pump tracks usam `PumpTrackCard` no mesmo padrão/grid do `CardTrilhaAgora` (brilho roxo, detalhes em `/pump-track/[id]`). `/trilhas` e mantenedor ordenam com `desempate="entrada"` (mantém o ranking por grip / nome
  dentro de cada cor); sem `onToggleFavorito` (visitante deslogado) a estrela some.
- **Chuva desde o último report nos cards (25/12/2026)**: `lib/chuvaRecente.ts` + `components/useChuvaRecente.ts`.
  Uma consulta em lote ao Open-Meteo por página (multi-coordenada, agrupada por ~1 km, lotes de 100)
  soma a chuva com horário > `gerado_em` e <= agora, a mesma regra do aviso da página da trilha.
  A partir de 0,5 mm, o card mostra o chip âmbar "+X mm desde o report" (prop `chuvaRecente` do
  `CardTrilhaAgora`). Só aparece em trilha monitorada e não fechada, com report de até 72h.
  É só aviso: não muda status, cor nem ordem. O solo só absorve essa chuva na próxima rodada
  completa. Vale para o Feed (`TrilhoSuasTrilhas`, client) e para o `GridTrilhasAgora`
  (`/favoritas`, `/trilhas`, `/mantenedores/[id]`), cujas queries agora trazem `lat, lon`.
  No popup do `/mapa` (25/12/2026), a consulta roda depois que o mapa abre e só reconstrói o
  popup das trilhas com aviso. Ainda não vale para a vitrine da landing.
- **Limite de 10 trilhas monitoradas (favoritas) por usuário, todos os planos (24/12/2026)**:
  `LIMITE_FAVORITAS` em `lib/limites.ts` + trigger `favoritos_limite` no banco (migration
  `20261224112835_favoritos_limite.sql`) — mudar os dois juntos. `favoritarTrilha()` retorna
  `{ ok: false, motivo: 'limite' }` e a tela mostra `<AvisoLimiteFavoritas />`; trechos de trilha
  composta contam no limite (se não couberem todos, a composta não entra). Quem já passava de 10
  mantém as suas, só não adiciona novas.
- **Landing `/` (24/12/2026)**: mesmo padrão (hero escuro com curvas de nível, cartões brancos). O topo mostra trilhas REAIS: `buscarVitrine()` em `app/page.tsx` pega as condições com `texto_dinamico` (só trilhas monitoradas têm), monta os cards com `resumirTrilha`, escolhe uma de cada cor + completa até 6, girando de hora em hora, e mostra a análise da primeira. Cards e link da análise apontam pra `/t/[id]` (pública; `/trilhas/[id]` exige login) via prop `href` do `CardTrilhaAgora`. `/t/[id]` (também usada nos links do WhatsApp, ISR 1h) tem o topo da página real + status atual, e a condição como esqueleto borrado (sem dado real) sob um convite pra criar conta; `?ref=trilha|whatsapp&trilha=<uuid>` no cadastro volta pra trilha depois. Falha na busca = topo sem vitrine, nunca quebra a página. Horários do report vêm de `REPORT_SCHEDULE`, limite de `LIMITE_FAVORITAS`.
- **Feed se atualiza sozinho (29/12/2026, `components/AtualizarAoVoltar.tsx`)**: `router.refresh()` só quando a
  última busca dos dados foi há 10 min ou mais, conferido quando o app volta para a tela, quando a página volta do
  cache do navegador (`pageshow` persisted) e a cada 30 min com a tela visível. Antes, o PWA congelado mostrava os
  cards de quando a página abriu. Não recarregar em todo "voltar": a primeira versão fazia isso e deixou a
  navegação lenta.
- Avisos (alertas desligados > perfil incompleto, um por vez) e `PWAInstallPrompt` no Feed;
  Seleções acessadas pelo Perfil.
- Trilhas novas entram por import de GPX em `/trilhas/cadastrar` (gravação GPS no PWA foi
  descartada: zero uso em 90 dias e perde pontos com tela bloqueada).

## Frontend — regras de source-of-truth (jun/2026)

### Cores e prioridade de veredicto (`TrilhaCard.tsx`, `CardTrilhaAgora.tsx`)

**A cor é a do pipeline, sem camada no app (28/12/2026, pedido do usuário).** `veredictoComAlerta` e
`possuiAlertaVisivel` (`lib/veredicto.ts`) foram removidos: eles transformavam DROP LIBERADO em
"com alerta" quando havia rajada prevista nas 24h, vento das últimas 48h, bloco de 6h com mais de 1 mm
ou piora do solo, sinais que o modelo já pesa. Esses sinais continuam na lista de alertas da página
(`AlertasSection`) e no e-mail, sem mudar a cor. A rajada prevista dos alertas é `rajada_12h` (próximas
12h, a mesma janela do veredicto do dia), não `rajada_max_kmh` (24h, só informativa). Não recriar
escalada de cor no frontend: regra de cor nova vai no pipeline.

As funções de cor de veredicto (`topBarColor()`/`verdictStyle()` no TrilhaCard, `classificar()` no
CardTrilhaAgora) devem aplicar prioridade:
**EVITAR > ALERTA > LIBERADO** (case-insensitive, usar `.toUpperCase()`)

```typescript
// CORRETO
if (v.toUpperCase().includes('ESPERAR') || v.toUpperCase().includes('EVITAR')) return 'red'
if (v.toUpperCase().includes('ALERTA')) return 'yellow'
if (v.toUpperCase().includes('LIBERADO')) return 'green'
```

Nunca usar comparação exata de string para veredicto — o texto pode conter sufixos.

### Estrutura do `CondicaoCard.tsx` (dividido em 23/12/2026)

Desde 24/12/2026 o veredicto, o solo e os indicadores (solo, última chuva com drift, chuva 24h,
temperatura) ficam no hero escuro da página, em `components/condicao/VeredictoHero.tsx` (client:
usa `recalcularSolo`, que depende do fuso do navegador; cor/rótulo via `classificarVeredicto` do
`CardTrilhaAgora`; status `fechada` dos riders vence o modelo; some quando a página mostra `?data=`).
`CondicaoCard.tsx` só orquestra (cabeçalho, análise, régua de solo); as seções vivem em
`components/condicao/`: `helpers.ts` (cálculo de solo com drift, cores, formatação),
`useClimaAoVivo.ts` (fetch Open-Meteo: sol, clima atual, chuva desde o report),
`Previsao24h.tsx` e `ProximosDias.tsx` em colunas (ícone sempre em `inline-flex`: o preflight do
Tailwind deixa `<svg>` como block e quebra a linha),
`AlertasSection.tsx` (+ `calcularAlertas`), `Previsao24h.tsx`, `ProximosDias.tsx`
(+ modal hora a hora) e `SolarArc.tsx`. `SolarArc`, `DiaDetalheModal` e `SetupDicaModal`
carregam via `next/dynamic` (não aparecem no primeiro paint).
- Desde 24/12/2026 a condição é uma pilha de cartões (`CARD` em `helpers.ts`): Condição agora
  (análise, régua, alertas) → Luz do dia → Próximas 24h → Próximos 3 dias (ordem de 26/12/2026).
  Calor e fogo entram na mesma lista "Alertas" (fogo perto e calor extremo no topo, focos na
  região e calor forte no fim), não numa seção própria. Ordem da página:
  hero → condição → trechos → mapa (`components/MapaTrilhaSecao.tsx`: Leaflet via `next/dynamic`;
  trilha sem polyline/perfil vira cartão compacto "Sem traçado ainda" com mapa sob demanda) →
  dica de setup (`components/condicao/DicaSetupBanner.tsx`; sem bike cadastrada, convite
  para cadastrar em `/perfil?aba=equipamento`) → avaliações (`TrailObservations` é o próprio cartão; formulário recolhido atrás de "Avaliar a
  trilha") → fontes. Estatística de mapa sem valor não aparece (nada de "Desnível —").
- **Condição encontrada pelo rider** (avaliação, check-in e feed): rótulos em `lib/condicaoEncontrada.ts`,
  iguais aos do card (`SOLO_CURTO`): Solo seco · Grip perfeito · Solo úmido · Escorregadio · Lama / barro
  (26/12/2026; antes eram "Boa Aderência"/"Baixa Aderência", outra língua que a do card). Os slugs
  (seco/grip/boa/baixa/lama) não mudam. A régua de solo usa os mesmos nomes.
- `isAlertaVeredicto` usa `.toUpperCase().includes('ALERTA')` (não match exato)
- O antigo `badgeSolo` era calculado mas nunca renderizado — removido na divisão. Se um
  badge de solo voltar, "Solo seco" só quando `aderencia_status === 'SECO'` ou acúmulo
  com drift < 0.3mm.

### `/perfil` e `/trilhas/cadastrar` (divididos em 23/12/2026)

As duas páginas mantêm **estado e ações** no `page.tsx`; as seções são componentes de
apresentação em `_components/` ao lado, que recebem valores e setters por props:
- `app/(app)/perfil/_components/`: `ContaTab` (+ `ReportEmailCard`), `PlanoTab`, `IntegracoesTab` (Agentes de IA + em breve),
  `PerfilHero` (hero escuro ponta a ponta no padrão da trilha, 24/12/2026: avatar, região, nome e
  blocos Monitoradas X de 10 / Cadastradas / Seguidores; as abas no `page.tsx` seguem o visual dos chips `FiltroChip` de `/trilhas`) e `ui.tsx` (tokens, `Toggle`, `InfoRow`, `ProfileSection`…).
- `app/(app)/trilhas/cadastrar/_components/`: `TipoSelector`, `LocalizacaoSection`,
  `TrilhaCampos`, `PumptrackCampos`, `SucessoCadastro`, `ui.tsx`, `mapsUrl.ts` e `gpx.ts`
  (`lerGpx()` — parser puro de GPX: centróide, distância, ganho, perfil de elevação ≤200 pts).
Campo novo no formulário: estado no `page.tsx`, input no componente da seção.

### Drift de acumulo_ef no frontend

`recalcularSolo()` em `components/condicao/helpers.ts` recalcula `acumulo_ef` com drift desde `gerado_em`:
```typescript
const efAgora = acumulo_ef * Math.pow(0.5, horasSince / meia_vida_h)
```
Nunca exibir o valor bruto de `condicoes.acumulo_ef` — sempre aplicar drift.

---

## Forecast-only horário (`mtb-forecast-only.py`) — alinhamento com o pipeline (dez/2026)

Job a cada 4 horas (02/06/10/14/18/22h BRT, cron-job.org `0 2,6,10,14,18,22 * * *` desde 27/12/2026; de 24 a 27/12 era 00/04/…/20h. `OWM_HORAS_BRT` tem que ser as mesmas horas do cron, senão nenhuma rodada usa o OWM; antes
era de hora em hora; o nome "Hourly" ficou) que só atualiza colunas de previsão e faz UPGRADE do `veredicto_12h`
(nunca rebaixa). Divergências corrigidas em 23/12/2026 — manter alinhado:
- **Onde está o fluxo (27/12/2026)**: diagrama no fluxo 2c de `docs/fluxos.md`, passo a passo na seção "Agente
  Python — Hourly" do README e horários/passos do job na seção do Hourly em `.github/workflows/agenda.md`. Ordem:
  `load_trails` (grupos de clima com todas as aprovadas) → um representante por `local_key` →
  `grupos_com_favorito` → OM batch no ponto de cada grupo → WeatherAPI nos grupos sem OM → `escolher_fontes`
  (OWM só em grupo com favorita e hora de `OWM_HORAS_BRT`) → por trilha, métricas de 12h, blocos, D+N e
  `veredicto_12h_simples` → PATCH só das colunas de previsão + `previsao_blocos`. Depois, no mesmo job:
  `clima_sem_favorito.py` → `alertas_risco.py` → `post_instagram_alertas.py`, cada passo com `if: !cancelled()`
  (roda mesmo se o anterior falhar; a falha deixa o job vermelho). Mudou a ordem, uma fonte ou uma coluna
  gravada: atualizar os três docs no mesmo PR.
- **Unidades iguais ao pipeline completo**: `fds_d*_wind` em **m/s** (OM entrega km/h →
  dividir por 3.6), `*_rajada` em km/h. Sem a conversão, 160/184 trilhas exibiam vento do
  D+3 3.6× maior (maior que a própria rajada).
- **Nunca gravar `veredicto_12h` em trilha `SEM FAVORITO`** (nem sem linha em `condicoes`):
  o frontend mostra o pior entre 12h e 48h, e 31 trilhas sem modelo de solo apareciam como
  "Melhor esperar"/"Veja os alertas".
- **Limiares de chuva e rajada = os do pipeline**, pelo mesmo módulo `mtb_regras_previsao.py`
  (27/12/2026). Nunca reimplementar limiar no `veredicto_12h_simples()`; o teste de paridade
  `tests/test_regras_previsao.py` barra divergência.
- Limitação conhecida: como só faz upgrade, um alerta que some da previsão fica até a próxima
  rodada completa (o job não sabe distinguir o 12h que ele gravou do que o pipeline gravou).
- **Cards D+N**: o Hourly refaz os números (`fds_d*_rain/wind/rajada/pop/temp*`), não a cor (`fds_d*_veredicto`
  fica a da rodada completa). Dia que o OWM e o OM/WeatherAPI não cobrem vai para o MET Norway (27/12/2026,
  `fetch_metno_dias`, Locationforecast 2.0 `compact`, grátis e sem chave, 1 consulta por grupo, o primeiro erro o
  desliga no resto da execução): com a WeatherAPI (`days=3`, plano grátis) falta o D+3, e com só o OWM falta o D+2.
  Dia sem nenhuma fonte, ou campo que a fonte não tem, grava nulo (`patch_fds` manda sempre as 6 colunas de cada
  dia): o app data os cards a partir de hoje, e os números antigos, depois da meia-noite, eram de outro dia.
  Fórmulas na seção 2 de `docs/formulas-modelo.md`.
- **MET Norway no Brasil (consulta real de 27/12/2026)**: só chuva (1h até ~+60h, depois blocos de 6h), vento médio
  em m/s e temperatura. Sem rajada (o card fica sem) e sem chance de chuva (estimada pelo pico de 3h, fica abaixo da
  real: 44% contra 100% do OM no mesmo dia). Chuva e temperatura bateram com o OM em SJC. Os termos exigem
  `User-Agent` com o app e um contato (`METNO_USER_AGENT`, padrão com o site) e coordenadas com até 4 casas.
  Escolhido no lugar do Windy, cuja chave de teste devolve dados embaralhados (a nossa não está na conta do usuário
  no Windy, então o plano não pôde ser conferido). Também é a última reserva da previsão no pipeline
  (`_fetch_metno_forecast`, depois de OWM, Open-Meteo e WeatherAPI): uma consulta por ponto do grupo (cache
  `_CACHE_METNO`), 2 tentativas por ser a última fonte, e a falha o desliga no resto da execução. Ali a rajada
  também fica de fora: com essa reserva o veredicto não vê rajada prevista, só o vento médio. Leitura da resposta
  num módulo só, `mtb_metno.py`, para o pipeline e o Hourly. O Windy saiu do código, dos workflows e do check de
  APIs em 27/12/2026; o secret `WINDY_API_KEY` ficou no GitHub, sem uso.
- **"Nunca rebaixa" compara gravidade** (24/12/2026, `deve_gravar_veredicto_12h`): só grava se o
  novo for mais grave que o `veredicto_12h` atual (ESPERAR/EVITAR > ALERTA > resto). Antes, um
  "Veja os alertas" do Hourly sobrescrevia um "MELHOR ESPERAR" do pipeline.
- **Fonte por grupo (24/12/2026)**: OWM só nas horas de `OWM_HORAS_BRT`. Nas outras horas, se o
  OWM falhar ou depois de um 429, as métricas de 12h, o pico de 48h, o `veredicto_12h` e os
  blocos de 24h saem do batch do Open-Meteo via `om_para_hourly_owm()`. A função converte para o
  formato `hourly` do OWM e reaproveita as mesmas funções de cálculo: vento e rajada de km/h para
  m/s, pop de 0–100 para 0–1, corte a partir da hora atual (horários do OM são BRT desde as 00h)
  e `precipitation`, nunca só `rain`. Um 429 não é repetido e desliga o OWM no resto da
  execução. Desde 26/12/2026 nenhum erro é repetido e a WeatherAPI é a 3ª fonte (grupos sem OM).
  O log mostra `[fonte] <grupo>: owm|om|weatherapi`. Grupo sem nenhuma das três → grava o resto e
  termina com exit 1.
- **Checklist ao mudar o pipeline principal (27/12/2026, pedido do usuário)**: (1) o Hourly calcula
  o mesmo número? (`veredicto_12h_simples` × `_aplicar_override_chuva_futura`;
  `compute_fds_*` × `resumo_dia_*`); (2) mesmas unidades e mesmo
  campo de chuva (`precipitation`); (3) o Hourly continua sem tocar em `aderencia_status`,
  `acumulo_ef`, histórico de chuva e `texto_dinamico`; (4) a cadeia de fontes é a mesma.
- Testes: `python -m unittest discover -s tests -v` (sem rede e sem banco).

## Testes no CI (`testes.yml`, 27/12/2026)

A suíte (`python -m unittest discover -s tests -v`, sem rede e sem banco) roda em cada PR e em cada push no
`develop`, com Python 3.11 (pipeline, e-mail, posts) e 3.12 (Hourly, check de APIs, auditoria). Antes nenhum
workflow rodava os testes, e o `test_clima_sem_favorito` ficou quebrado por depender da data sem ninguém ver.
- PR com o check vermelho não vai para a `main` sem explicar no PR por que a falha não é da mudança.
- Teste que depende de "hoje" fixa o relógio do módulo (`mock.patch.object(mod, "datetime", wraps=datetime)` +
  `now.return_value`), nunca a data real.
- Dependências: `requirements-lock.txt` + `requests`. Script novo com dependência nova entra no lock.

## Simulador de cenários do pipeline (25/12/2026)

`tests/simulador_pipeline.py` roda o caminho do loop principal para uma trilha, sem rede:
`processar_trilha` → overrides → `ajustar_por_observacoes` → `finalizar_narrativa` → `gravar_supabase`.
Ele devolve o que seria gravado em `condicoes`, `previsao_blocos` e `condicoes_log`.
- **Calibração de produção** em `tests/fixtures/calibracao_modelo_25dez2026.json`: 14 tabelas do
  modelo, servidas por um Supabase falso. O fixture traz só os parâmetros numéricos de
  `configuracoes_sistema`, porque essa tabela guarda segredos (senha de e-mail, Stripe, Telegram):
  nunca exportá-la inteira. Ao recalibrar o banco, atualizar o fixture.
- **O tempo** entra pelos caches do prefetch em batch (`_CACHE_OM_*`, `_CACHE_OW_*`), no formato real.
  `Cenario(...)` descreve chuva passada, nowcast, previsão, vento, falha do OWM ou do histórico OM e
  relatos de rider.
- **Cenários** em `tests/test_pipeline_cenarios.py`. Os valores esperados vêm da física (penetração da
  mata e meia-vida), não da saída do código. Cobrem monotonia: mais chuva, passada ou prevista, ou
  mais rajada nunca melhora nada.

Bugs que os cenários pegaram e que não podem voltar:
- **OWM fora (429/5xx) → previsão horária do OM.** `om_forecast_para_hourly_ow()` monta o
  `hourly_oc` a partir do OM, em m/s e com pop de 0 a 1. Antes, 12h, blocos de 24h, horários,
  aderência futura e override de chuva futura viam "sem chuva". Agora, OWM fora e OWM ok dão o mesmo
  resultado.
- **Forecast do OM começa hoje 00h.** `resumo_openmeteo` corta na hora corrente
  (`_om_idx_hora_atual`). Antes, a chuva que já caiu hoje entrava como previsão (`rain_mm`, `pico_3h`).
- **Fallback do histórico OM devolve as mesmas chaves do retorno normal** (`chuva_solo_48h_mm`,
  `chuva_ceu_48h_mm`). Antes dava `KeyError`, e a trilha ficava com a condição velha.
- **D+2 nunca vem inteiro do OWM.** O One Call cobre agora → +47h. Um dia só usa o OWM se tiver 24h;
  senão usa o OM. Vale no pipeline (`resumo_dia_oc`) e no Hourly (`compute_fds_owm`). A chuva acumulada
  até cada dia (`acumulo_ate`) usa a série OWM e, depois dela, o OM. Antes, a chuva da tarde de D+2
  sumia.
- **Tempestade no dia futuro.** Rajada ≥ 50 km/h no dia → card do dia em MELHOR ESPERAR
  (`RAJADA_ESPERAR_KMH`). Desde 28/12/2026 é só ali que o vento de amanhã em diante aparece: o
  veredicto de hoje não vê (ver "Vento do veredicto do dia").
- **Chuva prevista passa pela mata.** Ela só vira acúmulo no solo multiplicada por
  `chuva_penetracao`, como a chuva passada (invariante 2). Vale para `aderencia_futura`,
  `acumulo_ate`, `ef_pos_chuva` dos cards D+N e `estimar_horas_para_grip`. `rain`/`pico_3h` seguem
  crus, porque são sinais do tempo, não do solo. O fator vai em `condicoes.dados_json.chuva_penetracao`
  (string JSON). O app aplica esse fator na régua de solo (`recalcularSolo` → `chuvaPenetracao()` em
  `components/condicao/helpers.ts`, com 1 quando o dado falta). Antes, em mata fechada, 4 mm
  previstos davam BAIXA, e os mesmos 4 mm já caídos davam BOA.
- **"Hoje" do OWM sem a previsão do resto do dia** e **"última chuva" ≥ 0.2 mm**. Ver a seção do
  histórico de chuva. O simulador monta o `day_summary` como a API real, com observado + previsto.
- **Relato de lama → MELHOR ESPERAR** (`ajustar_por_observacoes`). O relato põe a aderência em BAIXA, e
  BAIXA sozinha já dá ESPERAR no modelo. Antes, o teto de +2 deixava "Veja os alertas" num dia seco.

## Nowcast bridge — regras de implementação (jun/2026)

- **3ª chamada batch OM**: `past_hours=6&forecast_hours=1&models=icon_seamless` — corrige lag ERA5 de 4–6h
- **Overlay com concordância (25/12/2026, `_combinar_hora_recente`)**: nas últimas 6h, uma hora só conta
  como chuva se o OM e o ICON tiverem ≥ 0.2 mm. Se concordam, vale o maior (pega a pancada que um assimilou
  antes). Se discordam, vale o menor. Antes era take-max puro, e 0.4 mm de garoa do OM sob céu limpo
  (Reserva Natural Park, 25/12, ICON 0.0) virava "última chuva há 2h". Chuva real que os dois perderem
  entra pelo detector de lag do `day_summary`. Na resposta real de 24/12 (Pindamonhangaba), a pancada
  continua sendo pega: das 14h às 17h os dois viram chuva, +14.9 mm. Sem ICON (falha), fica o OM.
- **NUNCA modificar o array do cache ERA5 in-place** — sempre `precips = list(precips)` antes do overlay
- Cache separado `_CACHE_OM_NOWCAST_RAW` por `local_key` — independente do cache ERA5
- Validado em 23/06/2026: capturou +14.3mm de chuva convectiva que o ERA5 ainda não tinha assimilado

---

## Biomas — calibração Mata Atlântica fechada (jun/2026)

### Split por altitude_min
A tabela `biomas` tem **duas linhas** para Mata Atlântica fechada:
- **id=9**: `altitude_min=1200`, `tolerancia_bioma=0.50`, `chuva_penetracao=0.50`, `sol_penetracao=0.025`
  (serra: Mantiqueira, Campos do Jordão, Vagalume/Gomeral — solo drena menos, mais conservador)
- **id=8**: `altitude_min=NULL` (abaixo de 1200 m), `tolerancia_bioma=0.70`, `chuva_penetracao=0.55`,
  `sol_penetracao=0.015` (litoral/baixada e planalto paulista)
- **id=17**: override de cidade (Jundiaí/Serra do Japi), mesmos valores do id=8; vence a altitude.

**Corte subiu de 600 para 1200 m em 28/12/2026** (migration `20261228174439`, decisão do usuário). Em 600 m
a faixa da serra pegava o planalto paulista inteiro (São Paulo a 780 m, Cantareira 800–1100 m, Atibaia,
Mogi, Bragança, SJC/Jacareí) e Nova Friburgo: 37 das 46 trilhas monitoradas de mata fechada. Com 0.50, a
BAIXA começava em 3.5 mm no solo (≈ 7 mm de chuva recente) e o vermelho durava ~2,5 dias depois de uma
pancada de 15 mm (com 0.70, ~1,5 dia). Na rodada de 28/12 06h a simulação não mudava nenhum vermelho (a
chuva de domingo foi forte, e a penetração de 0.55 põe ~10% a mais no solo): o efeito é a volta mais
rápida depois da chuva. A `sensibilidade` por trilha (0.7–0.8 em 6 trilhas de Mairiporã/São Paulo) NÃO
foi mexida. Acompanhar pelo `condicoes_log` e pelos relatos antes de qualquer outro ajuste.

`_lookup_bioma()` ordena `ORDER BY altitude_min DESC NULLS LAST` → altitude-específico vence.

### Regras invioláveis do bioma
- NUNCA aumentar `tolerancia_bioma` do id=8 acima de 0.70 sem benchmarking real
- NUNCA aumentar `sol_penetracao` do id=8 acima de 0.020 — dossel fecha quase 100% da luz
- O corte altitude_min=1200 (28/12/2026) não muda de novo sem dados de campo (relatos ou `condicoes_log`)
- **Reserva no código (`_BIOMAS_RESERVA`, 28/12/2026)**: se a consulta a `biomas` falhar, o pipeline usa a cópia
  das 17 linhas ativas, guardada no cache (o banco é consultado uma vez por rodada, não por trilha). Antes a
  reserva tinha só 3 linhas de Mata Atlântica com a calibração antiga, e Cerrado, Caatinga etc. ficavam sem
  dossel. Mudou a tabela: mudar a reserva e o fixture de calibração juntos (`tests/test_biomas_reserva.py`
  compara os dois).

---

## Veredicto — fatores de chuva iminente (jun/2026)

`veredicto()` agora aceita `pico_proximas_3h: float = 0.0` (soma das primeiras 3h do OWM forecast):

| Condição | Fator | Peso |
|---|---|---|
| `pico_proximas_3h >= 10.0` | `chuva_iminente_alta` | +2 |
| `pico_proximas_3h >= 5.0` | `chuva_iminente` | +1 |

Override pós-modelo `_aplicar_override_chuva_futura()` escalona DROP LIBERADO, no veredicto de
48h **e no de 12h** (27/12/2026: o de 12h ficava de fora; Mobai com 10.6 mm em 12h e "12h: DROP
LIBERADO"; mesmos limiares do `veredicto_12h_simples` do Hourly):
- **Regra única em `mtb_regras_previsao.py` (`nivel_previsao_12h`, 27/12/2026)**, usada pelo pipeline
  e pelo Hourly (`veredicto_12h_simples`). Antes divergiam: 10.0 mm era alerta num e ESPERAR no
  outro, e 7 mm em 3h só pesava no Hourly. A trilha mudava de cor sem o tempo mudar.
  - MELHOR ESPERAR: chuva em 12h > 20 mm, ou ≥ 10 mm em 3h, ou rajada em 12h ≥ 50 km/h (eram 10 mm e
    7 mm até 27/12/2026: o Mobai, com grip, céu limpo e 10.6 mm previstos, saía ESPERAR)
  - tira o DROP LIBERADO limpo: chuva em 12h > 3 mm, ou um dos 2 primeiros blocos de 6h > 3 mm, ou
    ≥ 3 mm em 3h, ou rajada em 12h ≥ 40 km/h
  - `tests/test_regras_previsao.py` roda os dois scripts com os mesmos números e falha se divergirem.
    Mudou limiar: mudar só no módulo.

**A previsão conta uma vez só (27/12/2026, `_TETO_PONTOS_PREVISAO = 2`).** No `veredicto()`, os
pontos que vêm só da previsão (pico de 3h, chuva iminente, `rain_alto`, `vento_alto`, inclinada
com chuva prevista, rajada prevista < 40, piora/melhora prevista do solo) somam no máximo 2. A
mesma chuva prevista entrava 4–5 vezes: em 27/12, 6 trilhas com grip perfeito e céu limpo estavam
em MELHOR ESPERAR (ZigZag com 9 mm previstos, Trilha do cipó com 7.7 mm). Com solo bom, a previsão
sozinha leva no máximo a "Veja os alertas". ESPERAR por previsão vem só das regras fortes
(`mtb_regras_previsao` e pisos de rajada). A inclinação só pesa com o solo úmido ou em baixa
aderência (antes bastava chuva prevista ou 0.1 mm no solo).

**Rajada e relato com a mesma régua (27/12/2026).** Rajada prevista de 40–50 km/h soma 2 pontos
(`rajada_tempestade` em `veredicto_pesos`, era 3; migration `20261227150000`, aplicada em produção em 27/12), e o `veredicto()` tem
pisos: ≥ 40 km/h nunca sai DROP LIBERADO limpo, ≥ 50 km/h sempre MELHOR ESPERAR (constantes de
`mtb_regras_previsao`). Com peso 3, grip perfeito + 40 km/h em trilha natural dava MELHOR ESPERAR.
O ajuste por relato (`ajustar_por_observacoes`) usa o limiar do modelo (ESPERAR acima de
`veredicto_limiares[1]`, hoje 3); antes era ≥ 3. "Lama" continua forçando ESPERAR.

**Previsão não mexe no solo de agora (27/12/2026).** `aderencia_status` (o chip "Solo seco/úmido"
do card, o bloco "Solo" do topo da página, o solo descrito no texto) vem só da chuva que caiu
(`acumulo_ef`) e de sinais observados (garoa, umidade e nuvens). Antes, o override trocava SECO ou
GRIP por "BOA ADERÊNCIA - ÚMIDO" quando havia chuva prevista, e o `calcular_aderencia` segurava
BAIXA com mais de 3 mm previstos. Resultado em 27/12 às 10h: 41 de 56 cards com "Solo úmido" numa
manhã de sol, com a régua dizendo seco e o texto "a trilha ainda está úmida" (Mobai, última chuva
há 40h). A chuva prevista aparece no veredicto, no chip "chuva 24h", na `aderencia_futura` e nos
cards D+N. O score continua usando a previsão, porque ele alimenta só o veredicto.

**Vento do veredicto do dia = só as próximas 12h (28/12/2026, regra do usuário).** O veredicto de 48h
usa a rajada e o vento sustentado das 12h (`rajada_vered_kmh`/`wind_vered` em `processar_trilha`, a
mesma janela do de 12h); antes usava as 24h. O `_aplicar_override_vento_futuro`, que olhava a rajada de
D+1 a D+3 e punha hoje em MELHOR ESPERAR (≥ 50 km/h) ou tirava o verde (40–50), foi REMOVIDO: na rodada de
28/12 06h, 5 trilhas estavam em ESPERAR por rajada prevista para daqui a 3 dias e o motivo citava vento
de 2–3 dias em 20 de 56. O vento dos dias seguintes fica no card de cada dia. Fonte sem série horária
(WeatherAPI/MET Norway) fica com o resumo de 24h. O vento HISTÓRICO (48h passadas, `vento_hist`) continua.
Não recriar override de vento de dias futuros no veredicto de hoje.

**Garoa de modelo com aeroporto seco (28/12/2026).** O sinal de garoa do código WMO do Open-Meteo e do
`current` do OWM (modelo) é descartado quando o METAR mais perto (até 20 km, `_horas_secas_metar`) está
seco em pelo menos 3 das últimas 4 horas. Paredão e Travessão às 06h: 0.3 mm no solo, última chuva há 37h,
"drizzle/fog" no OM e 87% de umidade de madrugada viravam ÚMIDO e MELHOR ESPERAR, com o aeroporto mais perto seco.
Sem aeroporto perto (ou fechado de madrugada), vale o modelo. Log: `[METAR] ... garoa do modelo nas últimas
4h descartada`.

**Teto do lag sem METAR (27/12/2026, `LAG_TETO_SO_MODELO`)**: quando só o histórico horário
confirma o OWM, o OWM vale no máximo 4× o que o histórico viu. Se nem isso passa do limiar de
1 mm, o lag é descartado (Asa Racing: 0.3 mm do modelo confirmavam 8.7 mm do OWM).

---

## `texto_dinamico` — tom conversacional (ago/2026)

`condicoes.texto_dinamico` é a análise por trilha gerada por IA (3–5 frases, exibida no
`CondicaoCard.tsx` e usada como imagem dos Stories de condição no Instagram). Gerada em
`_build_narrativa_prompt()` / `_gerar_narrativa_claude()` (`mtb-forecast.py`).

### Regra de estilo (16/08/2026)
Tom conversacional — "como avisar um amigo antes de ele sair pra pedalar" — nunca
relatório técnico. Vocabulário de hidrologia/solo é proibido no texto final; traduzir
pra linguagem natural:
- meia-vida alta / drenagem lenta → "esse tipo de mata segura a umidade por mais tempo"
- meia-vida baixa / drenagem rápida → "esse solo seca rápido"
- dossel fechado → "a mata fechada não deixa o sol bater direito no chão"

Números de chuva (mm) e tempo (horas/dias) continuam aparecendo — só o jargão técnico
("meia-vida de secagem", "dossel", "acúmulo efetivo") deve ser evitado. O fallback local
sem LLM (`_resumo_secagem_local()`) segue o mesmo princípio.

### Coerência com o veredicto (25/12/2026)
Em 25/12, 6 de 57 textos contradiziam os dados. Em 4 deles o veredicto era MELHOR ESPERAR e o
texto dizia "drop liberado". Em 2, a aderência era BOA - ÚMIDO e o texto dizia "aderência
perfeita". Houve ainda um "solo saturado" com GRIP PERFEITO em 24/12. Regras:
- **O texto é gerado por último.** `finalizar_narrativa()` roda no loop principal depois de
  `_aplicar_override_chuva_futura` e `ajustar_por_observacoes`,
  e antes de `gravar_supabase`. `processar_trilha` só guarda os dados fixos em `_narrativa_ctx`.
  Nunca voltar a gerar dentro de `processar_trilha`: os overrides mudam veredicto e aderência
  depois dela.
- **Um veredicto só no prompt.** `_veredicto_exibido()` é o pior entre 12h e 48h, a mesma regra
  de `selecionarVeredicto` em `lib/veredicto.ts`. Ele vai junto com o motivo.
- **O solo é descrito só pela aderência** (`_SOLO_POR_ADERENCIA`). A antiga linha "Solo descansado:
  NÃO, solo saturado" comparava `acumulo_ef` com o limiar sazonal, outra escala, e dava
  "saturado" com GRIP PERFEITO. Não reintroduzir.
- **Grip perfeito não é "úmido" (27/12/2026).** Grip perfeito é o solo no ponto ideal. O prompt
  dizia "levemente úmido, com grip ótimo", e 24 de 56 textos saíram "grip perfeito, levemente
  úmido": o rider lia que a trilha ainda não tinha secado. Agora o prompt diz "no ponto ideal",
  e com SECO ou GRIP PERFEITO o texto não pode dizer úmido/molhado (`_PADROES_SOLO_UMIDO`;
  "umidade", os mm no solo, não conta).
- **Conferência final:** `_narrativa_contradiz()` barra três casos: texto que libera com
  ESPERAR, texto que descreve o solo pior ou melhor que a aderência (inclui "úmido" com SECO ou
  GRIP PERFEITO), e jargão. Se barrar, entra o
  `_resumo_secagem_local()`, que é coerente por construção. O descarte aparece no log como
  `[Narrativa] ... descartada` e no `api_usage_log` como `narrativa/coerencia`. Ao mudar
  rótulos de veredicto ou de aderência, atualizar os padrões.
- **Fecho "Avalie as condições antes de pedalar." (`_com_sufixo_pedalar`, 27/12/2026)**: entra só
  quando o texto não fala em pedalar e o veredicto exibido não é de esperar, como frase própria.
  Antes era colado com travessão em qualquer texto: "chuva chegando! — avalie as condições antes de
  pedalar" num MELHOR ESPERAR (Mobai).
- Testes: `tests/test_narrativa_coerencia.py`. As invariantes do modelo (mais chuva ou vento
  nunca melhora o veredicto, BAIXA nunca sai DROP LIBERADO limpo, os overrides só pioram) estão
  em `tests/test_modelo_veredicto.py`, com a calibração de produção em
  `tests/fixtures/calibracao_modelo_25dez2026.json`.
- Limitação conhecida: o Hourly pode piorar o `veredicto_12h` depois da rodada, e o texto só é
  refeito na próxima rodada completa.

### Cadeia de providers da narrativa (24/12/2026)
DeepSeek (`deepseek-flash`) → Claude Haiku → Gemini (`_GEMINI_MODEL = "gemini-3.6-flash"`) →
Groq (`_GROQ_MODEL = "openai/gpt-oss-120b"`) → texto local.
- **Por que trocou:** os antigos foram desligados (`gemini-2.0-flash` em 01/06/2026,
  `llama-3.3-70b-versatile` em 16/08/2026). Entre essas datas e esta troca, os dois fallbacks
  falharam em silêncio.
- **Os modelos novos raciocinam antes de responder, e o raciocínio conta no limite de saída.**
  Por isso:
  - Gemini usa `thinkingConfig.thinkingLevel: "MINIMAL"`; Groq usa `reasoning_effort: "low"` e
    `include_reasoning: false`;
  - o limite é `_FALLBACK_MAX_TOKENS = 1024` (era 250);
  - o texto sai de `_extrair_texto_gemini` / `_extrair_texto_groq`, que ignoram as partes de
    raciocínio e tratam resposta vazia como falha do provider.
- **Groq:** `max_tokens` está obsoleto; o campo atual é `max_completion_tokens`.
- **Trocar modelo:** mudar a constante. O check de APIs lê constantes `*MODEL* = "..."`.
- **DeepSeek (24/12/2026):** `deepseek-chat` (nome legado, descontinuado em 24/07/2026) foi
  trocado por `deepseek-flash` no pipeline e nos scripts (composta, notícia clima, notícia
  externa). **O `deepseek-flash` raciocina por padrão.** Toda chamada manda
  `"thinking": {"type": "disabled"}`, que é o modo do antigo `deepseek-chat`. Sem isso, o
  raciocínio come o `max_tokens` e a `temperature` é ignorada. Chamada nova ao DeepSeek deve
  fazer o mesmo.

---

## Publicação no Instagram — arquitetura e robustez (ago/2026)

### O que é postado e como
| Origem | Script | Formato IG | Frequência |
|---|---|---|---|
| Condição de trilha | `scripts/post_instagram.py` | Stories (sem caption) | após cada rodada do pipeline (07h/13h BRT) |
| Dica do dia | `scripts/post_instagram_dica.py` | **Feed** (com caption real) | 1 por dia, no fim do pipeline (06h BRT) |
| Notícia climática (interna) | `scripts/post_noticia_clima.py` | Stories (sem caption) | após cada rodada do pipeline |
| Notícia externa (busca web) | `scripts/post_noticia_externa.py` | Stories (sem caption) | 1 por dia, no fim do pipeline (06h BRT) |
| Alerta de calor e fogo | `scripts/post_instagram_alertas.py` | Stories (sem caption) | no Hourly (a cada 4h), só com alerta novo |
| Provas de Enduro, DH e Mountain Bike | `scripts/post_instagram_provas.py` | Stories (sem caption), marca os organizadores | diário 08h BRT: contagem às segundas, tempo de 3 dias antes até o fim da prova |

Stories não aceita `caption` na Graph API — todo texto vai renderizado dentro da imagem
OG 1080x1920 (`/api/og/instagram/...`). Só a Dica do Dia é post de Feed de verdade.
A Graph API também **não publica stickers** (link, enquete, local): figurinha de link só
manualmente no app do Instagram.

### Visual dos templates (25/12/2026)
- Peças comuns em `app/api/og/instagram/_comum/og.tsx`: fontes (Barlow Condensed nos títulos,
  DM Sans no texto; **DM Mono saiu**, o usuário não gosta dela no rodapé), paleta, `FundoTopo`
  (brilho radial da cor de destaque + curvas de nível recoloridas), `Marca`, `Selo`, `Rodape`,
  `cortar`/`primeirasFrases`. Mudança visual vale para os 4 templates: editar aqui.
- **Fundos alternados (26/12/2026)**: 8 temas. Escuros: verde-floresta e noite. Claros: bege,
  off-white, lilás, sálvia, névoa e argila (`TEMAS`, `escolherTema`; `ORDEM_TEMAS` intercala escuro e claro). Pedido do usuário: os posts não podem parecer todos iguais. Só o fundo
  muda: nos claros o texto fica escuro e as cores de destaque passam pelo `acento()`, que troca
  o tom claro pelo tom forte da mesma cor (verde #15803d, âmbar #b45309, vermelho #b91c1c…).
  A escolha gira pelo dia e pelo bloco de 6h (BRT), deslocada por tipo de post (`TIPO_POST`): no
  mesmo dia, dica, notícia, trilha e panorama saem em fundos diferentes, e no dia seguinte tudo
  anda uma cor. `?tema=<nome>` força o tema (prévia). Story com foto de
  fundo (provas) fica sempre no escuro, porque o texto claro depende do véu. Cor nova num
  template: usar `t.texto`/`t.texto70`/`t.cartao`… do tema, nunca `AREIA` fixo.
- **Sem cache nas imagens (26/12/2026)**: toda rota de `/api/og/instagram/*` responde com
  `headers: SEM_CACHE` (`no-store`). O padrão do `ImageResponse` é `immutable, max-age=1 ano`, e a CDN
  da Vercel guardava a URL até o próximo deploy (`X-Vercel-Cache: HIT`): a mesma trilha sorteada de
  novo saía com o status antigo, e a mesma dica repetia o fundo. Rota nova de imagem usa o mesmo.
- **Mapa das trilhas por região (26/12/2026)**: `/api/og/instagram/mapa?regiao=<chave>`, postado por
  `scripts/post_instagram_mapa.py` no `instagram-post.yml`, depois do Story de condição (após cada rodada do
  pipeline). Regiões em `public/geo/regioes-mapa.json` (nome, bbox, cidades de referência), lidas pela rota e
  pelo script: mudar só ali. O script sorteia uma região entre as que têm trilha monitorada. Contorno dos
  estados pela malha do IBGE em `public/geo/ufs-br.json`. Cor de cada ponto via `resumirTrilha` (a mesma do
  pino do `/mapa`, com `previsao_blocos`): sem favorito = azul ("com previsão climática"), pump track = roxo. **Só fundos claros**
  (pedido do usuário, 26/12/2026): `escolherTema(..., soClaros=true)` gira entre os 6 claros, deslocado pela posição da região
  no `regioes-mapa.json` (no mesmo bloco de 6h, regiões diferentes saem em cores diferentes; até 6 regiões). Interruptor
  `instagram_mapa` (ou `INSTAGRAM_MAPA_ENABLED=false`); `REGIAO=bh` força. Testes em
  `tests/test_post_instagram_mapa.py`. Fora das regiões hoje: Capitólio, Gov. Valadares e Simão Pereira (MG),
  Vitória/Serra (ES) e Viamão (RS), todas sem trilha monitorada.
- **Story da trilha** não usa mais foto: o bucket `instagram-bg` tinha 1 das 35 fotos sorteadas e
  quase todo post saía preto. Cor = veredicto exibido (pior entre 12h e 48h, `selecionarVeredicto`;
  relato "fechada" dos últimos 7 dias vence). Números: última chuva, chuva prevista 24h (soma de
  `previsao_blocos`), vento em km/h, máxima. Não mostrar `chuva_solo_48h` ao lado do
  `texto_dinamico`: o texto cita a chuva do céu, a coluna é a que passou pela mata.
- **Dica em 1080×1350 (4:5)**: o grid do perfil mostra miniaturas 3:4 e cortava as laterais do
  quadrado. Margem lateral ≥ 96px. Cor de destaque por `id`.
- Zonas seguras do Stories: ~200px no topo e ~230px na base ficam sob a UI do Instagram.
- O Satori quebra linha depois de "/" ("km/" + "h"): `cortar` troca por barra de fração (U+2044).
- **Notícia externa vazia não sai** (`noticia_tem_conteudo`): sem bullet ou sem fonte, o script
  termina sem gravar nem postar. Manchete que diz que não há
  alerta ("Sem alerta de clima extremo...", "Não há...", "Nenhum evento...") também não sai, mesmo
  com bullet e fonte (26/12/2026: saiu um Story com 1 previsão comum de Restinga Seca, RS). Testes em
  `tests/test_noticia_vazia.py`.

### Token do Instagram (25/12/2026)
- `fb_exchange_token` aplicado a um token de longa duração **não estende a expiração**. A renovação
  mensal "deu certo" por meses sem mudar a data (o token de 02/12 venceria em 13/01/2027). O certo é um
  **token de Página** (`expires_at=0`), gerado à mão no Graph API Explorer e salvo em `INSTAGRAM_ACCESS_TOKEN`.
- `refresh-instagram-token.yml` (semanal) usa `scripts/refresh_instagram_token.py`: token que não expira
  não é trocado; se a troca não aumentar a validade em 24h ou mais, o job falha. Falha avisa os admins
  (`profiles.is_admin`) por e-mail via `scripts/alerta_admin.py` → `/api/send-email`. O Telegram não existe mais.
- Testes: `tests/test_token_instagram.py`.

### Graph API centralizada em `scripts/instagram_comum.py` (23/12/2026)
Todas as chamadas ao Instagram (`check_token`, `warmup`, `publicar_imagem` p/ Feed/Stories)
ficam nesse módulo — script novo de post deve
importá-lo (`import instagram_comum as ig`), nunca copiar as chamadas HTTP. As funções retornam
None/False em falha (nunca levantam nem engolem); quem chama propaga com `raise SystemExit`.

### Falhas de publicação devem ser visíveis (fix 16/08/2026, commit `bc0a74c`)
Todo script que primeiro grava no banco e depois tenta postar no Instagram deve
**propagar falha da etapa de Instagram** (`raise SystemExit`) em vez de engolir com
`return` silencioso — mesmo que a gravação anterior já tenha funcionado. Um erro engolido
faz o workflow do GitHub Actions terminar verde sem nada ter sido postado, e o problema só
é percebido dias depois (foi exatamente o que aconteceu com notícia clima/externa antes
desse fix — só o Story de condição de trilha estava postando).

### Dica e notícia externa encadeadas no pipeline (27/12/2026)
O schedule nativo do GitHub atrasava as duas em ~6h (a dica das 06h30 saía entre 13h e 14h BRT).
Agora elas rodam por `workflow_run` no fim do pipeline completo, e o schedule nativo ficou como
reserva. Como o pipeline roda 2 vezes de sexta a domingo, mais a reserva, os scripts conferem se já
postaram hoje (`ig.ja_postou_hoje`, a partir das 00h BRT, em `instagram_dicas.ultima_postagem` e
`noticias_externas.created_at`). Só execução automática (`GITHUB_EVENT_NAME` schedule/workflow_run)
passa pela conferência: disparo manual sempre posta. Falha na consulta = posta. Dia sem notícia gravada
(busca vazia ou barrada) tenta de novo na rodada seguinte. `concurrency` impede duas execuções em
paralelo. Testes em `tests/test_ja_postou_hoje.py`.

### Input booleano nas rodadas automáticas (fix 26/12/2026)
Em `schedule` e `workflow_run` os `inputs` vêm vazios, e na expressão do Actions vazio == false é
verdadeiro. `${{ inputs.instagram == false && '0' || '1' }}` dava '0' em toda rodada automática:
notícia climática, notícia externa e Reels (este já removido) **nunca postaram sozinhos** desde que foram criados
(jul e set/2026; o workflow ficava verde com "pulando post no Instagram"). Comparação com `false` deve
vir com `github.event_name == 'workflow_dispatch' &&` antes. `tests/test_workflows_inputs.py` barra o padrão.

### Parsing de resposta do Claude com `web_search` (fix 16/08/2026, commit `d2aa268`)
`post_noticia_externa.py` usa a tool `web_search` do Claude; a resposta pode conter um
bloco de texto final **vazio** (truncamento por `max_tokens` baixo). Nunca assumir que o
último bloco de texto é sempre o JSON final ou que a string inteira é JSON puro:
- Filtrar blocos de texto vazios antes de escolher o "último"
- Extrair o objeto JSON do primeiro `{` ao último `}` (tolera texto residual ao redor)
- `max_tokens` mínimo 2048 quando `web_search` está no payload

---

## Reels de clima extremo: REMOVIDO (27/12/2026)

Existiu de set/2026 a 27/12/2026 (`post_reels_clima_extremo.py` + `reels-clima-extremo.yml`): vídeo
slideshow da notícia externa com fundos do Pollinations. Removido a pedido do usuário ("não precisamos
disso"), depois que o encadeamento no pipeline publicou o Reels da notícia do dia anterior. Saíram o
script, o workflow, os testes, `publicar_reels`, os parâmetros `bgPrompt`/`bgSeed` da rota
`/api/og/instagram/noticia-externa`, a linha do Pollinations no check de APIs e os interruptores
`reels_clima_extremo`/`reels_instagram` (migration `20261227180000_remover_reels_noticias.sql`).
Ficaram só como histórico a coluna `noticias_externas.reels_postado_em` e o bucket `reels`. O segredo
`POLLINATIONS_API_KEY` continua no GitHub, sem uso, por decisão do usuário (pode servir no futuro;
endpoint pago `gen.pollinations.ai/image/`, chave só no cabeçalho `Authorization`). Não recriar o Reels sem pedido.
- **Regra que continua valendo (SSRF, CodeQL CWE-918)**: rota pública nunca recebe URL pronta para
  `fetch()`; recebe só texto/número e monta o endereço a partir de host fixo (é o que a rota `prova` faz
  com o Wikimedia).

---

## Report por e-mail (`mtb_email_html.py`) — reescrito em 24/12/2026

Lido por pessoas e por agentes de IA (Claude Duet, Muse, Dots, Gemini Agent — ver `/agentes`). Regras:
- **Mesma regra de exibição do app**, portada em Python: pior entre 12h/48h, sem escalada
  (desde 28/12/2026 nenhum sinal transforma DROP LIBERADO em "com alerta"; os sinais vão só na
  linha "Alertas:", com a rajada prevista das próximas 12h, `rajada_12h`), status `fechada` dos
  riders vence, solo com drift (`recalcularSolo`), vento em km/h. Mudou a regra no app → mudar
  aqui junto. O campo "Rajada máxima prevista 24h:" continua (rótulo fixo dos prompts), só informativo.
- **HTML + texto puro**: `/api/send-email` aceita `text` opcional. O texto tem uma ficha por
  trilha com rótulos FIXOS ("Status:", "Solo agora:", "Solo bom:", "Chuva de ontem e hoje:"…) que
  os prompts dos agentes usam, junto com o cabeçalho "=== TRILHA i/N: <nome> ===", o assunto
  "Suas trilhas DD/MM HHh:" e o remetente `noreply@mtbforecaster.com.br`. São dois lugares:
  - **Usuário final**: `lib/promptsAgentes.ts` (página `/agentes`, 28/12/2026), um prompt de painel de
    trilhas por agente, com o mesmo núcleo (`FONTE` + `PAINEL`) e só abertura e fecho diferentes.
    A página tem a tabela de qual e-mail cada agente lê (`COMPAT` em `app/(app)/agentes/page.tsx`: Gmail em
    todos; Outlook/Hotmail certo só no Muse; iCloud oficial só no Dots) e a dica de encaminhar o report do
    Outlook/iCloud para um Gmail. Por isso a `FONTE` aceita o report encaminhado ("Fwd:", "FW:", "ENC:"
    antes de "Suas trilhas"). Os conectores mudam rápido: revisar a tabela de tempos em tempos.
  - **Admin**: `docs/prompt-duet-dashboard.md`, o dashboard de saúde do Duet (fonte 3 = este e-mail).
  Mudou rótulo, cabeçalho, assunto ou remetente: atualizar os dois no mesmo PR e avisar o usuário para
  colar de novo no Duet. Quem já colou um prompt antigo no seu agente continua com ele: mudar rótulo
  quebra o painel desses usuários, então só renomear com motivo forte.
- **Dica do app no report (28/12/2026)**: pedido do usuário, para os agentes de IA ajudarem a usar o app.
  No fim do e-mail (depois das fichas), a dica do dia de `instagram_dicas`: a postada hoje (`ultima_postagem`
  desde 00h BRT) ou, se o e-mail sair antes do post (os dois rodam em paralelo depois do pipeline), a próxima
  do rodízio, a mesma que `post_instagram_dica.py` vai postar. Texto em bloco fixo "=== DICA DO APP ===" com
  "Dica:", "Sobre:", itens "- " e "Nota:" (`_dica_texto`); cartão "Dica do app" no HTML. Vai dentro do report,
  não em e-mail próprio: não gasta cota do Resend (200/dia). Uma consulta por rodada; falha = e-mail sem a dica.
  Interruptor `dica_no_report` (grupo Conteúdo). Os prompts de `/agentes` e do Duet sabem ler o bloco.
  Testes: `tests/test_email_dica.py`.
- **Tamanho**: Gmail corta acima de ~102 KB. Estilos em classes no `<style>`; 25 trilhas ≈ 80 KB.
- **Report ligado por padrão, com opt-out (24/12/2026)**: `receber_email` default true (todos
  os perfis foram marcados true); o script envia a `receber_email=eq.true` com e-mail em TODA
  rodada do pipeline (quem não tem favoritas é pulado). Não há mais escolha de dias/janelas:
  `notif_dias`/`notif_horarios` ficam no banco mas não filtram. A aba Alertas do `/perfil` saiu:
  o report é o card `_components/ReportEmailCard.tsx` na aba Conta, com o quadro "Quando chega"
  (lido de `lib/schedule.ts` `REPORT_SCHEDULE`, que espelha o cron-job.org) e o botão
  "Desativar/Reativar report por e-mail", que salva na hora. O rodapé do e-mail linka
  `/perfil?aba=report` (abre a Conta rolada até o card). Os agentes ficam em Integrações; a página
  `/agentes` ("Agentes de IA · Painel de trilhas", 28/12/2026) vive em `app/(app)/agentes` (BackButton,
  hero escuro + cartões brancos, seletor dos 4 agentes com passos e prompt; `?agente=` ou `#id` abre um
  deles). Substituiu o `/muse`, que redireciona para `/agentes?agente=muse` (`next.config.mjs`). E-mail é
  obrigatório no cadastro e `profiles.email` é NOT NULL (migration
  `20261224113832_email_report_obrigatorio.sql`). Não remover o opt-out (LGPD + reputação do
  domínio no Resend).
- Teste: `--preview pasta/` (não envia) e `--somente email` (só esse destinatário).
- O workflow `mtb-email.yml` faz checkout do `main`: mudança no e-mail só vale após o merge.

## Alertas de calor e incêndio (`scripts/alertas_risco.py`, 26/12/2026)

Aviso de calor extremo e de fogo perto das trilhas **monitoradas (com favorito)**. É só aviso, como
o chip de chuva desde o report: não muda status, cor, ordem nem o modelo.
- **Isolado**: passo próprio no fim do `mtb-forecast-workflow.yml` e do `mtb-forecast-hourly.yml`
  (a cada 4h, porque fogo muda rápido). Não lê nem grava `condicoes`. Desligar: interruptor
  `alertas_risco` em `/admin/funcionalidades`. Os alertas gravados somem sozinhos em 9h (`valido_ate`).
  Só biblioteca padrão, porque o Hourly não instala dependências. `--dry-run` calcula sem gravar.
- **Tabela `alertas_trilha`** (PK `trilha_id, tipo`; RLS de leitura pública; escrita só pela chave
  de serviço). `chip`, `titulo` e `texto` vêm prontos do script e são o mesmo texto em todo lugar:
  `CardTrilhaAgora` (prop `alertas`, via `components/useAlertasRisco.ts` no Feed, `/favoritas`,
  `/trilhas` e mantenedor; server-side na vitrine da landing), popup do `/mapa`, página da trilha
  (`components/condicao/AlertasRisco.tsx`: mapa de distância dos focos, sensação por hora),
  feed (`alerta_calor`/`alerta_incendio`, `kind: 'alerta_risco'`), e-mail (`_buscar_alertas_risco`,
  bloco colorido + linha "Alertas:" do texto) e Story do Instagram. Cores e ordem em
  `lib/alertasRisco.ts` (`ESTILO_ALERTA`). Mudou regra ou texto: muda no script, vale pra tudo.
- **Fogo**: focos de satélite do INPE Queimadas, CSV diário do Brasil (hoje e ontem, data UTC;
  atualizado ao longo do dia com ~1h30 de atraso; focos recentes vêm sem `risco_fogo`). Últimas 24h,
  focos a menos de 1 km entre si contam como um. **Fogo perto** ≤ 5 km, **focos na região** 5–7 km (era 5–15 km até 29/12/2026, pedido do usuário).
  A API do Sisfogo/Ibama (gov.br) NÃO serve: só publica ocorrências finalizadas, dias depois
  (o incêndio de 14/12 em Parintins entrou em 22/12).
- **Calor**: Open-Meteo, sensação térmica e máxima por hora, hoje/amanhã/depois, só das 6h às 20h e,
  hoje, só das próximas horas. **Extremo**: sensação ≥ 40°C ou máxima ≥ 37°C. **Forte**: sensação
  ≥ 37°C ou máxima ≥ 34°C (era 35°C até 26/12/2026, quando disparou em 33 de 56 trilhas). Vale o
  pior dia (empate: o mais próximo). O texto sugere a janela com sensação < 30°C. O chip diz qual
  número é: "Calor forte · sensação 37°C" quando a sensação disparou, "Calor extremo · máxima 38°C"
  quando só a temperatura do ar disparou. O número é o que deu o nível: máxima de 37°C com sensação de 38°C é "Calor extremo · máxima 37°C" (a sensação sozinha seria forte); "amanhã"/dia da semana no fim, "hoje" fica implícito.
- **Relato do rider "Incêndio Florestal"** (`status_trilha = 'incendio'`, 26/12/2026) é outra coisa: é
  o que o rider viu na avaliação, expira em 7 dias como os outros status e aparece como aviso no card
  (antes de "sem manutenção"/"árvore caída") e no e-mail. Não deixa a trilha vermelha como "fechada".
- **Trilhas vizinhas, mesmo ponto de previsão (27/12/2026, `pontos_de_calor`)**: o ponto de calor é o
  centro do grupo de clima (`mtb_grupo_clima`, o mesmo do pipeline): trilhas do mesmo grupo dividem um
  ponto do Open-Meteo e, por isso, o mesmo alerta de calor. Antes cada uma usava a
  coordenada arredondada em 2 casas, e as linhas 1 e 2 da DH42 (34 m de distância) caíram em -46.59 e
  -46.58: só uma mostrava "Calor forte".
- **Classificação pelo número mostrado**: o nível sai dos valores arredondados (`_arred`), os mesmos
  do texto. Antes, máxima de 36.6°C virava "máxima de 37°C" num alerta "forte".
- **Feed**: evento quando o alerta é novo (1 por trilha e tipo a cada 20h) ou piora. **Calor forte
  não vai para o feed**: em 26/12 disparou em 13 de 22 trilhas e viraria post diário por favorita.
  `feed_eventos.veredicto` guarda o nível (`tituloEventoAlerta`).
- **Stories no Instagram** (`scripts/post_instagram_alertas.py`, passo do Hourly logo depois deste,
  26/12/2026): o gatilho são os eventos de feed `alerta_incendio`/`alerta_calor` das últimas 24h.
  Fogo (perto ou região) = 1 Story por trilha (`/api/og/instagram/alerta?tipo=fogo&trilha_id=`, mapa
  dos focos), até 5 por rodada. Calor extremo = 1 Story por dia BRT com a lista das trilhas em
  extremo agora (`?tipo=calor&ids=`, até 5 linhas por causa da zona segura). Pode postar de madrugada
  (escolha do usuário). Cada evento é tratado uma vez (tabela `alertas_instagram`, RLS sem política:
  só a chave de serviço); alerta expirado é pulado com `motivo`. Post que falha não é marcado, tenta
  de novo na próxima rodada, e o job fica vermelho. Desligar: interruptor
  `alertas_instagram` (desligar `alertas_risco` desliga os dois). Testes: `tests/test_post_instagram_alertas.py`.
- Falha de fonte (INPE ou Open-Meteo): grava o que deu, não apaga os alertas da fonte que falhou
  e termina com exit 1. Calor: Open-Meteo e, no primeiro erro dele, WeatherAPI
  (`buscar_calor_com_fallback`; `dados.fonte` diz qual veio; o `feelslike_c` da WeatherAPI é o
  índice de calor, os limiares são os mesmos). Ponto que a WeatherAPI não respondeu não apaga o
  alerta dele. Só é falha se as duas caírem. No pipeline completo o passo tem `continue-on-error`:
  a notícia climática só roda com o pipeline verde e caiu por causa dele em 26/12/2026. No Hourly
  a falha continua deixando o job vermelho. O check diário de APIs tem a linha "INPE Queimadas (alertas de fogo)".
- Testes: `tests/test_alertas_risco.py`.

## Provas de Enduro e Downhill no Instagram (27/12/2026)

Stories com o calendário de provas que o usuário monta (CSV do painel dele). **Só Stories**, isolado do
pipeline (não lê nem grava `condicoes`, não gasta OWM). Decisões do usuário:
- **Contagem regressiva** toda **segunda**, de **6 semanas antes** até a semana da prova (faltam 4 a 42 dias).
- **Tempo no local**: **um Story por dia**, de 3 dias antes até o último dia da prova. Prova de 2 dias = 5 Stories.
- Prova "Em confirmação" entra com aviso amarelo; festival sem cronômetro (Flowripa) entra.
- Cada Story **marca o Instagram dos organizadores** (`user_tags`, aceito em Stories pela Graph API desde
  07/2025). Se o Instagram recusar o container com a marcação, publica sem ela e avisa no log.

Peças:
- **Tabela `provas`** (migration `20261227003401_provas.sql`): chave = nome normalizado; `instagram` = usernames
  sem @; `lat/lon` da cidade; `ativo` (liga/desliga a prova em `/admin/provas`). Leitura pública.
  **`provas_instagram`**: (prova, tipo, dia de referência) já postado; post que falha não é gravado e volta
  na execução seguinte.
- **Carga**: `python scripts/importar_provas.py <csv> [--dry-run]`. Reimportar atualiza pela chave e preserva
  `ativo`; prova fora do CSV não é apagada (só listada). Coordenadas pelo geocoding do Open-Meteo e, no
  primeiro erro, WeatherAPI. Cidade que não é única ("A definir", "SP · MG · RJ") fica sem coordenada:
  sai a contagem, não o Story de clima. Linha sem data não posta.
- **Imagem**: `/api/og/instagram/prova?id=&tipo=semana|clima&hoje=` (padrão `_comum/og.tsx`, cor por
  modalidade: DH laranja, Enduro azul, DH + Enduro lilás, Mountain Bike verde-água). O tempo é buscado pela rota: Open-Meteo hora a
  hora (`precipitation`, 3 dias atrás a 16 à frente, somado por dia BRT) e, no primeiro erro, WeatherAPI
  (`weatherapiComoOM`; só 3 dias, o dia fora do alcance sai como "Previsão ainda não disponível"). Status
  do dia com os limiares do pipeline: chuva ≥ 10 mm ou rajada ≥ 50 km/h vermelho; ≥ 1 mm, chance ≥ 50% ou
  rajada ≥ 40 amarelo. "Nos 3 dias antes" = chuva de D-3 a D-1 (caída + prevista). Sem fonte: 503 e o
  script não posta. Fora de produção, `?exemplo=mendanha|dinossauros|flowripa|aovivo` (prévia).
- **Script** `scripts/post_instagram_provas.py` (`planejar` é puro e testado), workflow
  `provas-instagram.yml` (cron-job.org 08h BRT; schedule nativo 08h10 como reserva). `--dry-run`,
  `HOJE=AAAA-MM-DD` simula a data. Teto de 12 Stories por execução. No calendário 2027: no máximo 6
  contagens numa segunda e ~270 Stories no ano.
- Desligar: interruptor `instagram_provas`; prova a prova em `/admin/provas` (com link para ver cada Story).
- **Foto da cidade no fundo (27/12/2026)**, pedido do usuário: foto oficial do município no Wikidata (P18, Wikimedia
  Commons), baixada com 120 px (`FOTO_LARGURA`) e esticada até 1080×1920, que é o desfoque (o Satori não tem filtro de
  blur). Com foto, o fundo é sempre o escuro (texto claro sobre o véu do `FundoTopo`); sem foto, nada muda. Colagem é
  descartada pelo nome do arquivo (`COLAGEM`; a foto de Goiânia é uma). Crédito do autor e da licença numa linha
  pequena acima do rodapé (exigência das licenças CC). Em `/admin/provas`, cada prova tem "trocar" (cola o link de
  outra imagem do Commons; vira `provas.foto_arquivo`, só o nome do arquivo) e "sem foto" (`foto_desligada`). A rota
  monta os endereços com hosts fixos (query.wikidata.org, commons.wikimedia.org e as miniaturas em
  upload/thumb.wikimedia.org) e nunca recebe URL pronta, pela regra do SSRF (ver a seção do Reels removido). Falha na busca = Story sem foto.
- **Mountain Bike (27/12/2026)**: modalidade nova para maratonas fora de Enduro/DH, pedido do usuário. Primeiro
  caso: as 7 etapas do Desafio Brou 2027 (@desafiobrou), em `tests/fixtures/provas_desafio_brou_2027.csv`, fora do
  CSV do Muse (reimportar o CSV do Muse não as apaga). Etapa "local a definir" fica sem coordenada até o local sair:
  aí, atualizar `cidade`/`uf`/`lat`/`lon` da linha (sem mudar o nome, que é a chave).
- Testes: `tests/test_provas.py` (CSV real em `tests/fixtures/provas_2027.csv`).

## Clima das trilhas sem favorito (`scripts/clima_sem_favorito.py`, 26/12/2026)

Trilha que ninguém favoritou não passa pelo modelo de solo (continua `SEM FAVORITO`), mas mostra
o clima. Pedido do usuário: as que estão na região de uma monitorada usam o que o pipeline já
calculou; as outras, uma API gratuita. Ao ser favoritada, a trilha entra no pipeline na rodada seguinte.
- **Previsão horária** (12h, `previsao_blocos`, D+1 a D+3): o Hourly já calcula para todas as trilhas
  por grupo de clima. O OWM só é consultado nos grupos com favorita (`grupos_com_favorito`); os outros
  usam o Open-Meteo. `gravar_sem_favorito_bulk` não apaga mais essas colunas
  (`_CONDICOES_PREVISAO_HOURLY`); o resto (solo, veredictos, histórico) continua nulo.
- **Histórico e previsão de 24h** (`ultima_chuva_h`, `temp_media_c`, `humidity_pct`, `cloud_pct`,
  `temp_max/min`, `rain_mm`, `pop_24h`, `wind_ms`, `fonte`, `dados_json.clima`): o script, depois do
  pipeline (`continue-on-error`) e no Hourly (a cada 4h).
  - **Mesmo grupo de clima** (`local_key` de `mtb_grupo_clima`, trilhas a até 2 km, com trilha favoritada e report do pipeline de HOJE): copia o report
    dela e soma a chuva do Open-Meteo que caiu depois do report. A chuva copiada é a do céu
    (`dados_json.chuva_ceu_48h`, gravado pelo pipeline desde 26/12/2026), nunca `chuva_solo_48h`, que
    já passou pela mata da outra trilha (invariante 2). Report sem o campo: `chuva_solo_48h / chuva_penetracao`.
  - **Fora de grupo com favorita**: Open-Meteo em lote (1 consulta, mesma janela do pipeline + 24h), reserva
    WeatherAPI no primeiro erro (history de ontem + forecast). Sem fonte: não grava e sai com exit 1.
  - `dados_json` = `{"clima": {origem: "regiao"|"api", fonte, chuva_ontem_hoje_mm, referencia}}`.
    `chuva_solo_48h`, `acumulo_ef` e veredictos nunca são tocados.
  - O PATCH filtra `aderencia_status=eq.SEM FAVORITO`: nunca sobrescreve uma trilha modelada. Trilha
    sem linha em `condicoes` ganha uma linha `SEM FAVORITO` (insert que ignora duplicata).
  - `gerado_em` = hora do script: o app soma ao `ultima_chuva_h` as horas desde `gerado_em`.
- **Custo**: nenhum crédito pago (OWM fora; o Hourly até economiza ~250 consultas/dia). O Open-Meteo
  tem limite por IP no runner do GitHub, por isso o script roda depois do pipeline, em passo próprio.
- **App**: `lib/climaSemFavorito.ts` (`semMonitoramento`, `lerClima`). Em `/trilhas/[id]`, trilha sem
  favorito mostra `ClimaHero` (Previsão climática: última chuva, chuva de ontem e hoje, chuva prevista,
  temperatura) e `ClimaSemMonitoramento` (de onde vem o clima, convite para favoritar, luz do dia,
  próximas 24h, `ProximosDias soClima` sem veredicto) no lugar do `VeredictoHero`/`CondicaoCard`; sem
  dica de setup. `classificarVeredicto` rotula "Favorite esta trilha…" como **"Previsão climática"**
  (`ROTULO_SO_CLIMA`) no tom **`azul`** (azul claro #7CB3E8, 26/12/2026, pedido do usuário). O tom `cinza` ficou só
  para "Aguardando dados". Vale para cards, pino, popup e legenda do `/mapa` (trilha sem favorito e não fechada)
  e para o hero da página. O convite para favoritar ("detalhes do solo, previsão e histórico detalhado") fica só
  dentro da página da trilha, não no card. Vitrine da landing e `/t/[id]` tratam `azul` como não monitorada.
  O mapa do Instagram também: ponto azul menor (#5b9bd5, mais forte por causa dos fundos claros) e legenda
  "X com previsão climática".
- Desligar: interruptor `clima_sem_favorito` (migration `20261226165340_funcionalidade_clima_sem_favorito.sql`).
  `--dry-run` calcula sem gravar. Testes: `tests/test_clima_sem_favorito.py` e `tests/test_forecast_only.py`.

## Interruptores de funcionalidades (`/admin/funcionalidades`, 26/12/2026)

Liga e desliga as funcionalidades isoladas sem commit nem deploy. Substituiu as variáveis do
repositório (`ALERTAS_*_ENABLED`) e os `*_ENABLED` de ambiente, que nenhum workflow passava (na
prática não dava para desligar notícia, Reels (removido em 27/12/2026) nem trilhas compostas).
- **Tabela `funcionalidades`** (chave, nome, descrição, grupo, onde roda, ligado, quem mudou e quando).
  RLS: só admin lê e altera pelo app; os scripts leem com a chave de serviço. Migration
  `20261226142908_funcionalidades.sql` com as 12 linhas (+ `clima_sem_favorito` em migration própria): alertas_risco, alertas_instagram,
  instagram_story_condicao, instagram_dica, noticia_clima(_instagram), noticia_externa(_instagram),
  reels_clima_extremo, reels_instagram (removidas em 27/12/2026), trilhas_compostas, texto_composta.
- **Scripts** perguntam a `scripts/funcionalidades.py` (`ff.ligado("chave")`): uma consulta por
  execução, só biblioteca padrão. **Falha de leitura ou linha ausente = ligado** (nunca desliga nada
  por acidente). A variável de ambiente antiga ainda desliga, para teste local.
- **Funcionalidade nova isolada**: inserir a linha na tabela (migration) e checar `ff.ligado` no
  início do script. Não usar `vars.` no workflow.
- Dependências na tela: `alertas_instagram` não roda sem `alertas_risco`, `texto_composta` sem
  `trilhas_compostas`.
- Testes: `tests/test_funcionalidades.py`.
- `/admin` (26/12/2026) segue o padrão novo (`app/(app)/admin/_components/ui.tsx`: hero escuro com
  números, `BotaoAdmin` no molde das abas do perfil). Os botões "Consumo de APIs" e "Corrigir
  localidades" saíram com as rotas `/api/admin/api-usage`, `/api/admin/api-limits` e
  `/api/admin/backfill-localidades`; `/api/admin/planos-stats` (sem uso) também. A tabela `api_limits` continua, lida pelo check de APIs.

## Reservas de API: fallback no primeiro erro (26/12/2026)

Regra do usuário: **toda consulta a API tem reserva e passa para ela no primeiro erro; não
podemos ficar sem informação.** Nova tentativa só na última fonte da cadeia (onde não há reserva).
Motivo: na rodada de 26/12/2026 12h o Open-Meteo deu 429 em tudo (limite por IP, runner do GitHub
com IP compartilhado), o pipeline insistiu trilha por trilha (233 respostas 429, 18 min em vez de 5)
e o histórico ficou sem chuva hora a hora e sem clima.

| Dado | Cadeia |
|---|---|
| Previsão (pipeline) | OWM → Open-Meteo → WeatherAPI → MET Norway (sem rajada) |
| Histórico de chuva, clima e vento (pipeline) | OM batch → OM individual → WeatherAPI hora a hora (`_weatherapi_hist_horario`, 1 consulta por grupo, cacheada) → última condição gravada + secagem |
| Chuva de hoje/ontem (detector de lag) | OWM day_summary → WeatherAPI history; só entra no solo com confirmação: METAR (NOAA) → histórico horário ≥ 0.2 mm |
| Previsão (Hourly) | OWM → OM batch → WeatherAPI por grupo (`weatherapi_para_om`, mesmo formato do batch do OM); dias D+1..D+3 que faltarem → MET Norway (`fetch_metno_dias`) |
| Calor (alertas) | OM → WeatherAPI |
| Fogo (alertas) | INPE Queimadas → NASA FIRMS (`buscar_focos_com_fallback`) |
| Narrativa | DeepSeek → Claude → Gemini → Groq → texto local |
| Texto composta / notícias | DeepSeek → Claude (→ texto local na composta) |
| Tempo no navegador (chuva desde o report, clima ao vivo, modal hora a hora) | Open-Meteo direto do navegador → `/api/clima` (WeatherAPI no formato do OM) |
| Previsão estendida das seleções (servidor) | Open-Meteo → WeatherAPI no formato do OM (só 3 dias) |
| Busca da notícia externa | Tavily → tool `web_search` do Claude (fontes só dos `web_search_tool_result`) |
| Tempo das provas e geocoding das cidades | Open-Meteo → WeatherAPI (rota `prova`, `importar_provas.py`) |
| E-mail | Resend → Brevo (`lib/email.ts`, usado por `/api/send-email` e pelas notificações de seleção e de trilha aprovada; só 400/422 não vão para o Brevo) |

- **Disjuntores** (o primeiro sinal de "fora" desliga a fonte no resto da execução): OWM no 429
  (`_OWM_COTA_ESGOTADA` / `OWMCotaEsgotada`), Open-Meteo no 429 (`_OM_INDISPONIVEL` em
  `_om_urlopen`, levanta `OMIndisponivel`), IA com 2 falhas seguidas (`_LLM_FALHAS_SEGUIDAS`), MET Norway
  depois de 2 tentativas no pipeline (`_METNO_FORA`) e no primeiro erro no Hourly.
- A WeatherAPI hora a hora corta as horas de hoje que ainda não passaram (o history.json de hoje
  traz a previsão do resto do dia). Horário sempre pelo `time_epoch` (o `time` é no fuso do local).
- O Hourly e o passo de alertas recebem `WEATHERAPI_KEY` no workflow.
- **Open-Meteo do app (26/12/2026)**: `lib/clima/openMeteo.ts` (`buscarOpenMeteo`) chama o OM direto
  do navegador (cada usuário com o seu IP; passar tudo pelo servidor concentraria as consultas nos IPs
  da Vercel) e, no primeiro erro, `/api/clima` com os mesmos parâmetros. A rota monta a resposta da
  WeatherAPI no formato do OM (`lib/clima/weatherapiComoOM.ts`): horário por `time_epoch` em BRT, dias
  passados pelo history.json, janela `past_hours`/`forecast_hours`/`forecast_days` igual à do OM,
  multi-coordenada (1 → objeto, várias → array), nascer/pôr do sol convertidos do fuso do local para
  BRT, `fonte: "weatherapi"` no corpo. Precisa de `WEATHERAPI_KEY` na Vercel (sem ela, 503 e o card
  fica sem o dado, como antes). Consulta nova ao OM no app usa `buscarOpenMeteo`, nunca `fetch` direto.
- **Notícia externa**: Tavily sem resultado é dia sem notícia, não aciona a reserva. Testes em
  `tests/test_noticia_externa_busca.py`.
- **Fogo (26/12/2026)**: INPE com uma tentativa e, no primeiro erro, NASA FIRMS (`FIRMS_MAP_KEY`,
  secret do GitHub; chave grátis em firms.modaps.eosdis.nasa.gov/api/map_key). Área do Brasil inteiro,
  3 satélites VIIRS (SNPP, NOAA-20, NOAA-21), últimos 2 dias, detecção de confiança baixa fora. Satélite
  que falhar é pulado; erro só se os três falharem. O FIRMS não tem risco de fogo nem dias sem chuva
  (ficam vazios). `dados.fonte` = "INPE Queimadas" ou "NASA FIRMS" e aparece no rodapé do alerta na
  página e no Story. Erro do FIRMS pode vir em texto ("Invalid MAP_KEY."): `ler_focos_firms` exige
  o cabeçalho do CSV. O check diário tem a linha "NASA FIRMS (reserva do fogo)" (🟡 sem chave).
- Instagram e Strava não têm alternativa.
- Testes: `tests/test_pipeline_fallback_om.py`, `tests/test_forecast_only.py` (WeatherAPI),
  `tests/test_alertas_risco.py` (calor), `tests/test_pipeline_owm_cota.py`.

## Verificar APIs (`check-apis.yml` → `scripts/check_apis.py`, 24/12/2026)

- **Lógica em `scripts/check_apis.py`**, não inline no YAML. Testes em `tests/test_check_apis.py`.
- **Retry:** até 3 tentativas com espera para timeout e 5xx. 401, 403, 429 e outros 4xx não são
  repetidos.
- **429 do OpenWeather** (One Call e Day Summary) = "cota esgotada" 🔴 e falha o job. Antes o One
  Call 429 virava 🟡 verde.
- **Modelos de LLM lidos do código** (`"model": "..."`, `models/<id>:generateContent` e constantes `*MODEL* = "..."`,
  provedor pelo prefixo em `provedor_do_modelo`). São conferidos na lista do provedor; a do
  Gemini é paginada (padrão de 50 por página). Fora da lista → sonda de 1 token: respondeu = 🟡
  (nome legado), não respondeu = 🔴. Provedor novo → acrescentar o prefixo.
- **Consumo OWM do dia UTC** (`api_usage_log` × `api_limits`): 🟡 + anotação `::warning::` a partir
  de 80%, 🔴 a partir de 100%.
- **Uma vez por dia, às 06h BRT** (era a cada 6h até 25/12/2026): só o cron-job.org (`workflow_dispatch`). O schedule nativo foi removido em
  25/12/2026 porque atrasava ou descartava os ticks.
- Segredos nunca vão para o painel (`_mascarar`).
- **METAR** (`check_metar`, 27/12/2026): linha "METAR aviationweather.gov (confirmação de chuva)".
  Fora do ar = 🟡 (não falha o job): o pipeline confere o OWM só pelo Open-Meteo.
- **MET Norway** (`check_metno`, 27/12/2026): linha "MET Norway (última reserva da previsão)". Fora do ar = 🟡:
  com o Open-Meteo no ar ninguém o consulta. Substituiu a linha do Windy.
- **Consumo do Resend** (`check_consumo_resend`, 25/12/2026): lista os e-mails pela API e conta os
  destinatários das últimas 24h contra `RESEND_LIMITE_DIA` (200, o ponto em que o 429
  `daily_quota_exceeded` apareceu em 25/12, depois de 5 rodadas do report). 🟡 a partir de 80%, 🔴 em 100%.
- **Fallback de e-mail: Brevo** (25/12/2026). `app/api/send-email/route.ts` tenta o Resend e, em 429,
  5xx ou sem resposta, manda o mesmo e-mail pelo Brevo (`BREVO_API_KEY` na Vercel; mesmo remetente
  `noreply@mtbforecaster.com.br`, que precisa estar verificado no Brevo). Outros 4xx não vão para o
  Brevo. Sem a chave, nada muda. A resposta traz `provedor`. O check mostra `Brevo (fallback de e-mail)`:
  🟡 sem chave (não falha o job), 🟢 com os créditos, 🔴 chave inválida.
  **Pegadinha:** no limite, o Resend às vezes responde 200 e descarta o e-mail depois ("failed").
  O cabeçalho `x-resend-daily-quota` traz o uso do dia; acima de `RESEND_LIMITE_DIA` (200) o e-mail
  vai também pelo Brevo (pode duplicar, não some).
- **E-mail de status em toda rodada (25/12/2026)**: o passo `if: always()` manda aos admins o
  `resumo_status()` (assunto 🟢 tudo ok / 🟡 N avisos / 🔴 N falhas; falhas e avisos detalhados, 🟢 só pelo
  nome) via `alerta_admin.py --de-arquivo`. Pedido do usuário: quer saber como estão os serviços mesmo sem
  falha. Se o script quebrar antes do painel, sai um e-mail 🔴 "o check não rodou".
  **O Duet (agente no Gmail) lê esse e-mail** para o dashboard de saúde (28/12/2026): assunto
  "Verificar APIs: tudo ok / N aviso(s) / N falha(s) / o check não rodou", linha "Rodada de DD/MM/AAAA HH:MM BRT.",
  blocos "🔴 Falhas:", "🟡 Avisos:" (linhas "- <API>: <detalhe>") e "🟢 Funcionando (N): ...". Os nomes das
  APIs são a chave do histórico: renomear uma API quebra a série dela no dashboard. O prompt está em
  `docs/prompt-duet-dashboard.md`: mudou `resumo_status()`, atualizar o arquivo e avisar o usuário para colar de novo no Duet.
- **Crédito da Anthropic** (`check_credito_anthropic`, 27/12/2026): listar modelos funciona sem saldo, então a
  linha da Anthropic ficava 🟢 com a conta zerada (a auditoria caiu com "credit balance is too low"). Agora uma
  chamada de 1 token ao Haiku em uso (`modelo_sonda_credito`) gera a linha "Anthropic (crédito)": 🔴 sem crédito
  (falha o job), 🟡 em 429.
- **Token do Instagram** (`check_instagram_token`, 25/12/2026): `debug_token` com o app token. 🟡 a menos de
  21 dias da expiração, 🔴 a menos de 7 ou token inválido, 🟢 se não expira (token de Página).

## Auditoria diária (`auditoria-diaria.yml` → `scripts/auditoria_diaria.py`, 27/12/2026)

Pedido do usuário: um agente que roda todo dia, procura incoerências e manda um resumo do que precisa ser
feito, para ser lido pelo Duet (agente de IA no Gmail). **Só lê**: não grava em tabela nem corrige nada
(o agente de correção automática foi descartado em 24/12/2026).
- **Checagens determinísticas** (funções `checar_*`, puras e testadas): `veredicto_12h` de verdade em trilha
  `SEM FAVORITO` (o texto "Favorite esta trilha..." é gravado de propósito e não conta); trilha monitorada sem
  rodada completa há mais de 26h; texto que libera com veredicto exibido de esperar; "úmido/molhado" com SECO
  ou GRIP PERFEITO; monitorada sem `texto_dinamico`; lag do OWM `aceito` com METAR sem chuva e modelo < 0.2 mm
  (invariante 16); mais de 50% em MELHOR ESPERAR ou mais de 80% com última chuva < 12h (com 10+ trilhas);
  API com ≥ 10% e ≥ 3 falhas em 24h (`api_usage_log`); dica do dia não postada hoje; 3+ dias sem notícia
  externa; prova ativa nas próximas 6 semanas sem lat/lon; workflows que falharam em 24h (API do GitHub com o
  `GITHUB_TOKEN`, `actions: read`). Checagem que não roda vira 🔴 (nunca um e-mail amarelo que não conferiu nada).
  Mudou uma regra do app (rótulo de veredicto/aderência, limiar, horário do pipeline): revisar os limiares no topo do script.
- **Resumo pelo Claude, não pelo DeepSeek** (decisão do usuário): `CLAUDE_MODEL = "claude-opus-5-5"`, effort
  `medium`, `fallbacks: "default"` (beta `server-side-fallback-2026-07-01`). Falha ou recusa = lista dos
  achados montada pelo script (`resumo_local`), e o e-mail diz qual dos dois escreveu e por que o Claude
  falhou (`motivo_erro_claude`: sem crédito, chave inválida, 429, fora do ar).
- **E-mail** pelo `alerta_admin.py --de-arquivo`, assunto 🟢/🟡/🔴. Rótulos fixos que o prompt do Duet usa:
  "Status:", "O que fazer:", "Achados:". Não renomear sem atualizar o prompt. O dashboard de saúde do Duet
  (28/12/2026) também usa a 1ª linha "AUDITORIA DIÁRIA MTB FORECASTER · DD/MM/AAAA", "Resumo feito por:" e o
  formato de cada achado "<🔴|🟡> [<área>] <título>: <detalhe>": título + área identificam o achado entre dias,
  então mudar um título em `checar_*` quebra a série dele. O prompt está em `docs/prompt-duet-dashboard.md`.
- 09h BRT pelo cron-job.org, sem schedule nativo de reserva (mandaria dois e-mails). Interruptor
  `auditoria_diaria` (grupo "Operação"). `--dry-run` imprime sem chamar o Claude.
- Testes: `tests/test_auditoria_diaria.py`.

## Migrations: nome do arquivo = versão do banco (28/12/2026)

O check "Supabase Preview" falhava em todo push na `main` ("Remote migration versions not found in local
migrations directory"): 23 migrations aplicadas pelo MCP (`apply_migration`) tinham sido gravadas no banco com
o horário da aplicação, e o arquivo no repositório com outro número. Em 28/12/2026 os arquivos foram
renomeados para a versão do banco (o SQL não mudou). Regra: depois de `apply_migration`, conferir a versão com
`list_migrations` e dar esse número ao arquivo.
- 42 arquivos antigos (de 20260520 a 20261227) tinham sido aplicados por SQL direto, sem registro no
  histórico. Em 28/12/2026 foram registrados como aplicados em `supabase_migrations.schema_migrations`
  (versão e nome, `statements` vazio, como o `supabase migration repair`), com confirmação do usuário.
  Banco e repositório ficaram com as mesmas 116 versões. Migration aplicada por SQL direto também precisa
  desse registro.

## INVARIANTES DO SISTEMA — nunca regredir

1. **NUNCA reintroduzir timemachine como fonte de precipitação**
2. **NUNCA comparar acumulados de fontes sem normalizar `chuva_penetracao` em ambas**
3. **NUNCA usar só `rain` no OM** — sempre `precipitation` (= rain + showers + snow)
4. **NUNCA somar `rain + precipitation`** — dupla contagem
5. **NUNCA criar zero-rain shortcircuit** que pule histórico com base em forecast=0
6. **Mantenedor sempre opcional** — null nunca quebra card
7. **NUNCA usar next/image para logo_url** — usar `<img>` nativo
8. **Todas as alterações no branch `develop`**, nunca direto em `main`
9. **Não usar `createClient` no nível de módulo** em Next.js — causa crash se env var ausente no Vercel
10. **NORTE/NORDESTE/CENTRO-OESTE têm lógica ENSO inversa** — não "corrigir" multiplicadores > 1.0 em El Niño
11. **Não recriar microclima_config como fonte ativa** — foi supersedida por `biomas`
12. **Colunas de auditoria** (`cloud_pct`, `humidity_pct`, `temp_media_c`, `meia_vida_base_h`) devem ser gravadas em todo pipeline completo
13. **NUNCA modificar o array ERA5 in-place no nowcast overlay** — sempre copiar com `list()` antes
14. **`texto_dinamico` nunca usa jargão técnico de solo/hidrologia** (meia-vida, dossel, acúmulo efetivo) — tom conversacional, números continuam
15. **Etapas de publicação externa (Instagram, etc.) nunca engolem erro em silêncio** — sempre propagar pra falhar o workflow visivelmente, mesmo com a gravação no banco já feita
16. **Chuva só do OWM (`day_summary`) nunca entra no solo sem confirmação** (METAR ou histórico horário ≥ 0.2 mm, `decidir_lag_owm`), e "última chuva" nunca é estimada pela hora do dia
17. **Previsão nunca muda o solo de agora** (`aderencia_status`, `acumulo_ef`): previsão não é confirmação. Ela entra no veredicto, na `aderencia_futura` e nos cards D+N
18. **Mudou o pipeline principal (`mtb-forecast.py`), validar o `mtb-forecast-only.py` no mesmo PR**: limiares de chuva e rajada do veredicto de 12h, unidades, fontes e fallbacks, colunas gravadas e o que nunca pode tocar (solo, texto). Dizer no PR o que foi conferido, mesmo quando nada mudou no Hourly
19. **Tempo sempre pelo ponto do grupo de clima** (`mtb_grupo_clima`, agrupado com todas as trilhas aprovadas): nunca agrupar por nome de bairro nem consultar tempo pela coordenada da trilha. Solo, bioma e METAR seguem por trilha
20. **Vento previsto no veredicto do dia só nas próximas 12h**: vento de amanhã em diante fica no card do dia, nunca muda a cor de hoje
