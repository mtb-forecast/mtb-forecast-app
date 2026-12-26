# MTB Forecaster — Web App + Agente Python

Plataforma de monitoramento climático para **trilhas MTB (DH, Enduro, XCC e XCM) e pump tracks** no Brasil.
Diz se a trilha está boa para pedalar agora e nos próximos dias, a partir de chuva passada, previsão,
vento, tipo de solo, mata e relatos dos riders.

Composta por dois sistemas integrados:

- **Web App**: Next.js 15 (App Router) na Vercel, com login por e-mail ou Google (`@supabase/ssr`), feed social,
  trilhas monitoradas, avaliações e check-ins, mapa, seleções compartilhadas, cadastro de trilha por GPX,
  pump tracks, planos (Stripe) e PWA.
- **Agente Python**: roda no GitHub Actions, disparado pelo **cron-job.org**. O pipeline completo roda às
  06h todo dia e às 12h de sexta a domingo (BRT); o Hourly roda a cada 4h e só atualiza a previsão. Cada
  consulta de API tem reserva acionada no primeiro erro. O modelo de solo usa 16 tabelas de configuração no
  Supabase e roda só nas trilhas favoritadas. As outras recebem só o clima (histórico e previsão), com o
  rótulo "Previsão climática" em azul claro. Pump tracks recebem só previsão.

> Detalhes do modelo: [docs/formulas-modelo.md](docs/formulas-modelo.md) · veredicto:
> [docs/veredicto.md](docs/veredicto.md) · fluxos: [docs/fluxos.md](docs/fluxos.md) · tabelas:
> [docs/supabase-tabelas.md](docs/supabase-tabelas.md) · agenda: [.github/workflows/agenda.md](.github/workflows/agenda.md).
> Regras e lições de cada parte: [CLAUDE.md](CLAUDE.md).

---

## Autores

| Rider | Papel |
|---|---|
| **Guilherme Leal** | MTB Rider · Criador do projeto |
| **Douglas Santos** | MTB Rider · Co-criador do projeto |

---

## Sumário

- [Visão geral da arquitetura](#visão-geral-da-arquitetura)
- [Web App — Páginas](#web-app--páginas)
- [Web App — API Routes](#web-app--api-routes)
- [Web App — Componentes principais](#web-app--componentes-principais)
- [Agente Python — Pipeline completo](#agente-python--pipeline-completo)
- [Agente Python — Hourly](#agente-python--hourly)
- [Reservas de API](#reservas-de-api)
- [Modelo de solo e veredicto](#modelo-de-solo-e-veredicto)
- [Funcionalidades isoladas](#funcionalidades-isoladas)
- [Report por e-mail](#report-por-e-mail)
- [Instagram](#instagram)
- [GitHub Actions — Workflows](#github-actions--workflows)
- [Banco de dados — Supabase](#banco-de-dados--supabase)
- [Configuração — Secrets e variáveis de ambiente](#configuração--secrets-e-variáveis-de-ambiente)
- [Desenvolvimento local e testes](#desenvolvimento-local-e-testes)
- [Campos da trilha](#campos-da-trilha)
- [APIs utilizadas](#apis-utilizadas)
- [Dependências](#dependências)
- [Notas de versão](#notas-de-versão)

---

## Visão geral da arquitetura

```
┌──────────────────────────────────────────────────────────────────────────┐
│  cron-job.org ──workflow_dispatch──► GitHub Actions                       │
│                                                                            │
│  mtb-forecast.py       pipeline completo (06h diário · 12h sex–dom)        │
│  mtb-forecast-only.py  Hourly (a cada 4h): previsão + piora do 12h         │
│  alertas_risco.py      calor e fogo nas trilhas monitoradas                │
│  clima_sem_favorito.py clima das trilhas sem favorito                      │
│  mtb_email_html.py     report por e-mail                                   │
│  scripts/post_*.py     Instagram (Stories, Feed, Reels) e notícias         │
│  check_apis.py         saúde das APIs + e-mail de status aos admins        │
│                                                                            │
│  Fontes: OpenWeather · Open-Meteo (batch) · WeatherAPI · Windy · NOAA ONI  │
│          INPE Queimadas · NASA FIRMS · DeepSeek/Claude/Gemini/Groq         │
└──────────────────────────────────┬───────────────────────────────────────┘
                                   ▼
┌──────────────────────────────────────────────────────────────────────────┐
│              Supabase (PostgreSQL + Auth + Storage + RLS)                  │
│  trilhas · condicoes · previsao_blocos · condicoes_log · favoritos         │
│  profiles · observacoes_trilha · feed_eventos · seguidores · selecoes_*    │
│  alertas_trilha · funcionalidades · api_usage_log · 16 tabelas do modelo   │
└──────────────────────────────────┬───────────────────────────────────────┘
                                   ▼
┌──────────────────────────────────────────────────────────────────────────┐
│                  Web App (Next.js 15 App Router / Vercel)                  │
│  Nav inferior: Feed · Trilhas · Mapa · Perfil                              │
│  Server Components leem o Supabase · o navegador recalcula o solo (drift)  │
│  e busca o tempo ao vivo no Open-Meteo (reserva: /api/clima → WeatherAPI)  │
└──────────────────────────────────────────────────────────────────────────┘
```

### Middleware de autenticação

`middleware.ts` usa `createServerClient` do `@supabase/ssr` (cookies `getAll`/`setAll`) e
`supabase.auth.getUser()` (JWT verificado no servidor). Sem as variáveis do Supabase, deixa passar em vez
de derrubar o site.

**Rotas públicas:** `/` · `/login` · `/cadastro` · `/auth/callback` · `/auth/nova-senha` · `/t/` · `/planos` ·
`/selecoes/convite/` · `/manifest.json` · `/sw.js` · `/icons/`. O matcher exclui `/api`, `_next` e arquivos
estáticos. Qualquer outra rota sem sessão vai para `/login`.

---

## Web App — Páginas

| Rota | O que é |
|---|---|
| `/` | Landing pública: hero com curvas de nível e vitrine de trilhas reais (uma de cada cor, gira de hora em hora) |
| `/login`, `/cadastro`, `/auth/callback`, `/auth/nova-senha` | E-mail + Google OAuth; `?ref=trilha&trilha=<id>` volta à trilha após o cadastro |
| `/feed` | Início: carrossel "Suas trilhas agora" (favoritas) + feed social (seguidas, check-ins, alertas, notícias) |
| `/favoritas` | Grid das trilhas monitoradas (limite de 10) |
| `/trilhas` | Catálogo por estado (abre no estado do perfil), resumo por cor, chips de filtro, pump tracks |
| `/trilhas/[id]` | Hero com veredicto e solo, condição agora, luz do dia, próximas 24h, próximos 3 dias, trechos, mapa, dica de setup, avaliações. Sem favorito: hero "Previsão climática" (última chuva, chuva de ontem e hoje, chuva prevista, temperatura), clima e convite para favoritar |
| `/trilhas/cadastrar` | Cadastro por import de GPX (trilha) ou formulário (pump track); entra publicada |
| `/trilhas/editar/[id]`, `/editar-aprovada/[id]`, `/editar-pumptrack/[id]` | Edição |
| `/t/[id]` | Página pública da trilha (links do WhatsApp e da landing), condição borrada sob convite para criar conta |
| `/mapa` | Leaflet com pinos coloridos pelo veredicto, azul claro nas trilhas sem favorito ("Previsão climática"), pump tracks em roxo, popup no padrão do card |
| `/pump-track/[id]` | Previsão, fotos e avaliações do pump track |
| `/mantenedores/[id]` | Página pública do mantenedor/bike park com as trilhas dele |
| `/perfil`, `/perfil/[id]`, `/perfil/minhas-trilhas` | Conta (report por e-mail), equipamento, plano, integrações; perfil público; trilhas cadastradas |
| `/selecoes`, `/selecoes/nova`, `/selecoes/[id]`, `/selecoes/convite/[token]` | Grupos de trilhas compartilhados por convite |
| `/muse` | Como ligar o report por e-mail a agentes de IA (Muse, Duet) |
| `/planos` | Planos de assinatura (Stripe) |
| `/admin`, `/admin/funcionalidades`, `/admin/trilhas`, `/admin/mantenedores`, `/admin/importar-strava` | Painel administrativo |

`/dashboard` e `/gravar` foram removidos em 23/12/2026 (redirects permanentes em `next.config.mjs`).

---

## Web App — API Routes

| Rota | Uso |
|---|---|
| `GET /api/clima` | Reserva do Open-Meteo para o navegador: WeatherAPI no formato do OM (mesmos parâmetros, 1 ponto → objeto, vários → array, `fonte: "weatherapi"`); cache de 10 min na CDN; 503 sem `WEATHERAPI_KEY` |
| `POST /api/send-email` | E-mail transacional e report: Resend → Brevo (`lib/email.ts`), protegido por `SEND_EMAIL_SECRET` |
| `GET /api/og/instagram/{stories,dica,noticia,noticia-externa,mapa,alerta}` | Imagens dos posts (Satori / `next/og`), sem cache (`SEM_CACHE`) |
| `/api/feed`, `/api/delete-item` | Feed social e remoção de itens próprios |
| `/api/selecoes/*` | CRUD de seleções, membros e convites |
| `/api/stripe/{checkout,portal,webhook}` | Assinaturas |
| `/api/strava/{auth,callback,segments,disconnect}` | OAuth do Strava (uso administrativo) |
| `/api/admin/{editar-trilha,mantenedores,strava-routes,strava-segment,trilha-segmentos,upload-logo}` | Ferramentas de admin |
| `/api/profile/avatar`, `/api/pump-track/foto` | Upload para o Storage |
| `/api/notificacoes/trilha-aprovada`, `/api/promo/resgatar`, `/api/public/preview` | Notificação, cupom e preview público |
| `/api/openlandmap`, `/api/resolve-maps-url` | Solo por coordenada e resolução de links curtos do Google Maps |

Chaves de API nunca vão para o navegador: o que precisa de chave passa por uma rota.

---

## Web App — Componentes principais

| Componente | Papel |
|---|---|
| `CardTrilhaAgora` (`resumirTrilha`, `ordenarCards`, `classificarVeredicto`) | Card de trilha do app inteiro: Feed, `/favoritas`, `/trilhas`, mantenedor, popup do mapa, landing. Mudou o visual ou a regra de cor, vale para todos |
| `GridTrilhasAgora` | Grid de cards com estrela de favoritar |
| `SuasTrilhasAgora` + `CarrosselTrilho` | Carrossel de favoritas no topo do Feed |
| `CondicaoCard` + `components/condicao/*` | Página da trilha: `VeredictoHero`, `AlertasSection`, `Previsao24h`, `ProximosDias`, `SolarArc`, `AlertasRisco`, `DicaSetupBanner` |
| `FiltroChip` | Chips de filtro com popover (mouse) ou `<select>` nativo (toque) |
| `TrailObservations` | Avaliações e check-ins (condição encontrada + status da trilha) |
| `LogoMantenedor` | Nome/logo do mantenedor (`<img>` nativo, nunca `next/image`) |
| `MapaTrilhaSecao` | Mapa da trilha (Leaflet via `next/dynamic`) |
| `PWAInstallPrompt` | Convite para instalar o PWA |

Regras que valem para toda a tela:
- **Veredicto exibido** = pior entre 12h e 48h (`selecionarVeredicto` em `lib/veredicto.ts`), prioridade
  ESPERAR/EVITAR > ALERTA > LIBERADO, sempre com `.toUpperCase().includes()`. Relato `fechada` dos riders vence.
- **Solo com drift**: `recalcularSolo()` em `components/condicao/helpers.ts` aplica a secagem desde o
  `gerado_em` e soma a chuva caída desde o report (× `chuva_penetracao`). Nunca exibir `acumulo_ef` cru.
- **Tempo ao vivo**: toda consulta ao Open-Meteo no app usa `buscarOpenMeteo` (`lib/clima/openMeteo.ts`),
  que cai em `/api/clima` no primeiro erro.
- **Chuva desde o report** (`lib/chuvaRecente.ts`): chip âmbar a partir de 0,5 mm; é só aviso.

---

## Agente Python — Pipeline completo

`mtb-forecast.py`, só biblioteca padrão do Python 3.11.

1. Carrega as tabelas do modelo do Supabase e o ONI da NOAA (fase ENSO).
2. Carrega as trilhas aprovadas; o modelo de solo completo roda só nas que têm favorito.
3. Prefetch em batch por grupo de clima (~95 grupos): Open-Meteo previsão + histórico (`past_hours=48+hora_atual`,
   de anteontem 00h até agora) + nowcast ICON (últimas 6h), OpenWeather One Call e `day_summary`.
4. Para cada trilha: `processar_trilha` → `_aplicar_override_chuva_futura` → `_aplicar_override_vento_futuro`
   → `ajustar_por_observacoes` → `finalizar_narrativa` (texto gerado por último) → `gravar_supabase`
   (`condicoes`, `previsao_blocos`, `condicoes_log`).
5. Pump tracks (só previsão), disparo do `mtb-email.yml`, registro em `pipeline_runs` e `api_usage_log`.
6. Passos seguintes do workflow: `agregar_trilhas_compostas.py`, `alertas_risco.py` e `clima_sem_favorito.py`.

Ao terminar, `instagram-post.yml` (Story de condição + mapa) e `noticia-clima.yml` rodam por `workflow_run`.

**Simulador:** `tests/simulador_pipeline.py` roda o caminho do loop principal para uma trilha sem rede, com a
calibração de produção (`tests/fixtures/calibracao_modelo_25dez2026.json`). Cenários em
`tests/test_pipeline_cenarios.py`.

---

## Agente Python — Hourly

`mtb-forecast-only.py`, a cada 4h (00/04/08/12/16/20h BRT). Atualiza só as colunas de previsão
(`previsao_blocos`, `fds_d*`, métricas de 12h) de **todas** as trilhas, com ou sem favorito, e **só piora** o
`veredicto_12h` (nunca rebaixa a gravidade, nunca grava em trilha sem favorito). Fonte por grupo: OWM (só nas
horas de `OWM_HORAS_BRT` e só nos grupos com trilha favoritada) → Open-Meteo batch → WeatherAPI. O log mostra
`[fonte] <grupo>: owm|om|weatherapi`. Unidades iguais às do pipeline: vento em m/s, rajada em km/h. No fim roda
`clima_sem_favorito.py`, `alertas_risco.py` e `post_instagram_alertas.py`.

---

## Reservas de API

Regra: **toda consulta tem reserva e passa para ela no primeiro erro.** Nova tentativa só na última fonte.

| Dado | Cadeia |
|---|---|
| Previsão (pipeline) | OpenWeather → Open-Meteo → WeatherAPI → Windy |
| Histórico de chuva, clima e vento | Open-Meteo batch → Open-Meteo individual → WeatherAPI hora a hora → última condição + secagem |
| Chuva de hoje/ontem (detector de lag) | OpenWeather `day_summary` → WeatherAPI history |
| Previsão (Hourly) | OpenWeather → Open-Meteo batch → WeatherAPI |
| Clima das trilhas sem favorito | report da trilha monitorada da mesma região (+ chuva do Open-Meteo depois dele) · fora da região: Open-Meteo batch → WeatherAPI |
| Calor (alertas) | Open-Meteo → WeatherAPI |
| Fogo (alertas) | INPE Queimadas → NASA FIRMS |
| Narrativa | DeepSeek → Claude → Gemini → Groq → texto local |
| Texto de composta / notícias | DeepSeek → Claude (→ texto local na composta) |
| Busca da notícia externa | Tavily → Claude com `web_search` |
| Tempo no navegador | Open-Meteo direto → `/api/clima` (WeatherAPI) |
| Previsão estendida das seleções | Open-Meteo → WeatherAPI |
| E-mail | Resend → Brevo |

**Disjuntores:** 429 do OpenWeather ou do Open-Meteo desliga a fonte no resto da execução; a IA sai depois de
2 falhas seguidas. Instagram e Strava não têm alternativa.

**Cota do OpenWeather:** 1.000 chamadas/dia UTC. Pipeline ≈ 124 por rodada; Hourly ≈ 54 por rodada nas horas
com OWM (só grupos com favorita), ≈ 325/dia. Total ≈ 450/dia (seg–qui) e ≈ 570/dia (sex–dom). Se a leitura dos
favoritos falhar, o Hourly consulta todos os grupos (≈ 694/818).

---

## Modelo de solo e veredicto

Resumo (detalhes em [docs/formulas-modelo.md](docs/formulas-modelo.md)):

1. **Chuva no solo**: `precipitation` hora a hora × `chuva_penetracao` do bioma (a mata segura parte da chuva).
   Vale para todas as fontes antes de qualquer comparação.
2. **Secagem**: meia-vida por solo × exposição × macro-região (`meia_vida_secagem`), ajustada por temperatura,
   vento, nuvens, umidade (com o combo garoa) e tipo de trilha; limite de 4 a 72h.
3. **Acúmulo efetivo**: `acumulo_ef = Σ chuva_no_solo × 0.5^(horas_atrás / meia_vida)` + correção do detector
   de lag (`day_summary` sem a previsão do resto de hoje).
4. **Aderência**: `ef_normalizado = acumulo_ef / (tolerancia_bioma × sensibilidade)` → SECO (≤ 0) · GRIP
   PERFEITO (0–3) · BOA ADERÊNCIA - ÚMIDO (3–7) · BAIXA ADERÊNCIA (≥ 7), com recuperação e garoa ativa.
5. **Limiares sazonais**: `threshold_sazonal` (UF → macro-região → DEFAULT) × ENSO regional
   (`enso_regional_mult`; Norte, Nordeste e Centro-Oeste com lógica inversa).
6. **Veredicto**: soma de riscos (`veredicto_pesos`) → ≤ 1 DROP LIBERADO · ≤ 3 Veja os alertas · ≥ 4 MELHOR
   ESPERAR; depois os overrides de chuva e vento futuros e os relatos dos riders. Tabela em
   [docs/veredicto.md](docs/veredicto.md).
7. **Texto** (`texto_dinamico`): 3–5 frases em tom de conversa, sem jargão, geradas por último e conferidas
   contra o veredicto e a aderência (`_narrativa_contradiz`).

---

## Funcionalidades isoladas

Features novas ficam fora do pipeline principal: script, tabela e interruptor próprios. Os interruptores ficam em
`/admin/funcionalidades` (tabela `funcionalidades`); os scripts consultam `ff.ligado("chave")`
(`scripts/funcionalidades.py`). Falha de leitura = ligado.

| Funcionalidade | Script |
|---|---|
| Alertas de calor e fogo (`alertas_risco`) e Stories dos alertas (`alertas_instagram`) | `scripts/alertas_risco.py`, `scripts/post_instagram_alertas.py` |
| Trilhas compostas por trechos (`trilhas_compostas`, `texto_composta`) | `scripts/agregar_trilhas_compostas.py` |
| Notícia climática interna e externa (+ Instagram) | `scripts/post_noticia_clima.py`, `scripts/post_noticia_externa.py` |
| Reels de clima extremo | `scripts/post_reels_clima_extremo.py` |
| Clima das trilhas sem favorito (`clima_sem_favorito`) | `scripts/clima_sem_favorito.py` |
| Story de condição, Story do mapa, Dica do dia | `scripts/post_instagram.py`, `post_instagram_mapa.py`, `post_instagram_dica.py` |

Os **alertas de risco** cobrem só as trilhas monitoradas: fogo por focos de satélite (≤ 5 km perto, 5–15 km na
região) e calor (sensação ≥ 40°C ou máxima ≥ 37°C extremo; ≥ 37°C / ≥ 34°C forte). São só aviso: não mudam
status, cor nem ordem. O mesmo texto aparece no card, no mapa, na página, no feed, no e-mail e no Story.

As **trilhas sem favorito** não passam pelo modelo de solo (`aderencia_status = 'SEM FAVORITO'`), mas mostram o
clima: última chuva, chuva de ontem e hoje, temperatura e previsão (24h e próximos 3 dias). Se uma trilha
monitorada da mesma região (`local_key`) tem report de hoje, o script copia o report dela (a chuva do céu,
`dados_json.chuva_ceu_48h`, nunca a que passou pela mata dela) e soma a chuva que caiu depois. Fora disso, usa o
Open-Meteo, com reserva na WeatherAPI. Não usa crédito pago. No app elas aparecem em azul claro com o rótulo
"Previsão climática" (tom `azul` do `CardTrilhaAgora`), também no Story do mapa. Detalhes, solo e veredicto só
depois de favoritar: a trilha entra no pipeline na rodada seguinte.

---

## Report por e-mail

`mtb_email_html.py` manda o report para todo perfil com `receber_email = true` (padrão) que tenha favoritas, a
cada rodada do pipeline. Usa a mesma regra de exibição do app (pior entre 12h/48h, `fechada` vence, solo com
drift, vento em km/h) e manda HTML + texto puro com rótulos fixos, lido também por agentes de IA (`/muse`).
Envio por `/api/send-email` (Resend → Brevo). Opt-out no card da aba Conta do `/perfil`.
Teste local: `python mtb_email_html.py --preview pasta/` (não envia) ou `--somente <email>`.

---

## Instagram

Toda chamada à Graph API passa por `scripts/instagram_comum.py`. Falha de publicação nunca é engolida: o job fica
vermelho.

| Post | Script | Formato | Quando |
|---|---|---|---|
| Condição de trilha | `post_instagram.py` | Story | depois de cada rodada do pipeline |
| Mapa das trilhas por região | `post_instagram_mapa.py` | Story (só fundos claros) | depois do Story de condição |
| Dica do dia | `post_instagram_dica.py` | Feed 1080×1350 com legenda | 06h30 BRT |
| Notícia climática | `post_noticia_clima.py` | Story | depois do pipeline |
| Notícia externa | `post_noticia_externa.py` | Story | 07h BRT |
| Reels de clima extremo | `post_reels_clima_extremo.py` | Reels com legenda | 07h20 BRT |
| Alertas de calor e fogo | `post_instagram_alertas.py` | Story | no Hourly, só com alerta novo |

As imagens vêm de `/api/og/instagram/*` (peças comuns em `app/api/og/instagram/_comum/og.tsx`: Barlow
Condensed + DM Sans, 8 temas de fundo alternados por dia e tipo de post, `?tema=` força um tema). O token é de
Página e não expira; `refresh-instagram-token.yml` confere toda segunda e avisa os admins por e-mail se algo
estiver errado.

---

## GitHub Actions — Workflows

| Workflow | Quando | O que faz |
|---|---|---|
| `mtb-forecast-workflow.yml` | 06h diário + 12h sex–dom (cron-job.org) | Pipeline completo, compostas, alertas, clima sem favorito |
| `mtb-forecast-hourly.yml` | a cada 4h (cron-job.org) | Previsão, clima sem favorito, alertas e Stories de alerta |
| `mtb-forecast-parcial.yml` | manual | Rodada parcial |
| `mtb-email.yml` | disparado pelo pipeline | Report por e-mail |
| `instagram-post.yml` | `workflow_run` do pipeline (ou manual, `so_mapa`/região) | Story de condição + mapa |
| `noticia-clima.yml` | `workflow_run` do pipeline verde | Notícia climática |
| `noticia-externa.yml` | 07h BRT | Notícia externa |
| `reels-clima-extremo.yml` | 07h20 BRT | Reels |
| `instagram-dica.yml` | 06h30 BRT | Dica do dia |
| `check-apis.yml` | 06h BRT (cron-job.org) | Saúde das APIs, cotas, modelos de IA, token do Instagram; e-mail de status |
| `refresh-instagram-token.yml` | segunda 07h BRT | Confere/renova o token do Instagram |

O schedule nativo do GitHub descartava ~80% dos ticks; por isso os principais rodam pelo cron-job.org. Agenda e
cota em [.github/workflows/agenda.md](.github/workflows/agenda.md).

---

## Banco de dados — Supabase

56 tabelas no schema `public`, todas com RLS. Inventário completo em
[docs/supabase-tabelas.md](docs/supabase-tabelas.md).

| Grupo | Tabelas |
|---|---|
| Modelo (16) | `configuracoes_sistema`, `tabela_solo`, `threshold_sazonal`, `meia_vida_secagem`, `enso_config`, `enso_regional_mult`, `aderencia_thresholds`, `veredicto_pesos`, `veredicto_limiares`, `meia_vida_clima_mult`, `biomas`, `trail_type_config`, `solo_type_config`, `inclinacao_config`, `aderencia_descricoes` |
| Trilhas | `trilhas`, `localidades`, `mantenedores`, `condicoes`, `previsao_blocos`, `condicoes_log`, `trilha_segmentos` |
| Usuários e social | `profiles`, `favoritos`, `seguidores`, `feed_eventos`, `bicicletas`, `assinaturas` |
| Interações | `observacoes_trilha`, `admin_aprovacoes` |
| Seleções | `selecoes_trilhas`, `selecao_trilhas_itens`, `selecao_membros`, `selecao_convites` |
| Pump tracks | `trilhas_pumptrack`, `condicoes_pumptrack`, `fotos_pumptrack`, `observacoes_pumptrack` |
| Alertas | `alertas_trilha`, `alertas_instagram` |
| Conteúdo | `instagram_dicas`, `noticias_clima`, `noticias_externas`, `frases_motivacionais` |
| Operação | `funcionalidades`, `api_usage_log`, `api_limits`, `pipeline_runs` |

Migrations em `supabase/migrations/`. As chaves JWT legadas do Supabase foram desativadas (26/12/2026) e não
devem ser reativadas: o app usa as chaves novas (publishable / secret).

---

## Configuração — Secrets e variáveis de ambiente

### GitHub Actions Secrets

| Secret | Uso |
|---|---|
| `SUPABASE_SERVICE_KEY` | Escrita no banco pelos scripts |
| `OPENWEATHER_API_KEY` | One Call 3.0 e `day_summary` |
| `WEATHERAPI_KEY` | Reserva de previsão, histórico e calor |
| `WINDY_API_KEY` | Última reserva da previsão |
| `FIRMS_MAP_KEY` | NASA FIRMS (reserva do INPE) |
| `DEEPSEEK_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `GROQ_API_KEY` | Cadeia de IA |
| `TAVILY_API_KEY` | Busca da notícia externa |
| `RESEND_API_KEY`, `BREVO_API_KEY`, `SEND_EMAIL_SECRET` | E-mail e checagem de consumo |
| `INSTAGRAM_ACCESS_TOKEN`, `INSTAGRAM_BUSINESS_ACCOUNT_ID`, `META_APP_ID`, `META_APP_SECRET` | Instagram |
| `GH_DISPATCH_TOKEN` | Disparo de workflows (e-mail) e atualização de secrets |

### Vercel / `.env.local`

```bash
NEXT_PUBLIC_SUPABASE_URL=...
NEXT_PUBLIC_SUPABASE_ANON_KEY=...        # chave publishable
SUPABASE_SERVICE_ROLE_KEY=...            # chave secret (só servidor)
NEXT_PUBLIC_APP_URL=...  NEXT_PUBLIC_SITE_URL=...
NEXT_PUBLIC_STRAVA_CLIENT_ID=...  STRAVA_CLIENT_SECRET=...
STRIPE_SECRET_KEY=...  STRIPE_WEBHOOK_SECRET=...
SEND_EMAIL_SECRET=...  RESEND_API_KEY=...  RESEND_LIMITE_DIA=200  BREVO_API_KEY=...
WEATHERAPI_KEY=...                       # reserva /api/clima e previsão estendida
```

Nunca criar o cliente do Supabase no nível de módulo: sem a variável na Vercel, todas as páginas quebram.

---

## Desenvolvimento local e testes

```bash
npm install
cp .env.example .env.local   # preencha as chaves
npm run dev                  # http://localhost:3000
npm run build                # confere tipos e build de produção
npx tsc --noEmit && npm run lint

pip install -r requirements.txt
python -m unittest discover -s tests -v   # sem rede e sem banco
```

Variáveis para rodar o agente localmente: `SUPABASE_SERVICE_KEY`, `OPENWEATHER_API_KEY`, `WEATHERAPI_KEY` e as
chaves de IA. Scripts isolados aceitam `--dry-run` onde faz sentido (ex: `alertas_risco.py`).

**Branches:** todo trabalho vai para `develop`; `main` recebe merge por PR. A Vercel publica a `main`.

---

## Campos da trilha

| Campo | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `name` | text | Sim | Nome da trilha |
| `lat`, `lon` | float | Sim | Coordenadas (centróide do GPX) |
| `solo_type` | text | Sim | Ver tabela abaixo |
| `exposicao` | text | Sim | `aberta`, `mista` ou `fechada` |
| `altitude_m` | int | Sim | Altitude média (m) |
| `trail_type` | text | Sim | `natural` ou `bikepark` |
| `regiao` | text | Sim | UF (SP, MG, RJ…) |
| `bioma` | text | Não | Ex: `Mata Atlântica` (ativa os coeficientes da mata) |
| `sensibilidade` | numeric | Não | Ajuste fino da tolerância (padrão 1.0) |
| `desnivel_m`, `extensao_km` | float | Não | Habilitam o cálculo de inclinação |
| `polyline`, `elevation_profile` | text/jsonb | Não | Traçado e perfil do GPX |
| `mantenedor_id` | uuid | Não | Mantenedor / bike park |
| `localidade_id` | uuid | Não | Cidade/estado (geocodificação reversa) |

### Valores de `solo_type`

| Valor | Meia-vida base aberta / mista / fechada (DEFAULT) | Quando usar |
|---|---|---|
| `terra` | 24h / 30h / 36h | Terra batida, barro, trilhas de mata |
| `misto` | 18h / 23h / 28h | Terra e pedra |
| `misto_mg` | 12h / 15h / 18h | Misto com minério (Quadrilátero Ferrífero) |
| `preto` | 14h / 19h / 24h | Serapilheira sobre Cambissolos/quartzitos |
| `pedra` | 6h / 8h / 10h | Predominantemente rochosa |
| `ferro` | 8h / 11h / 14h | Solo ferruginoso (Quadrilátero Ferrífero) |

Os valores mudam por macro-região (`meia_vida_secagem.regiao`): terra/fechada vai de 23h (Nordeste) a 56h (Norte).

Rajada que soma risco no veredicto: ≥ 25 km/h (aberta) · ≥ 30 km/h (fechada/mista) · ≥ 40 km/h vira rajada de
tempestade.

---

## APIs utilizadas

| API | Uso |
|---|---|
| [OpenWeather One Call 3.0](https://openweathermap.org/api/one-call-3) | Previsão horária (agora → +47h) e `day_summary` hoje/ontem |
| [Open-Meteo](https://open-meteo.com) | Previsão, histórico (`past_hours`) e nowcast ICON em batch multi-coordenada; tempo ao vivo no navegador |
| [WeatherAPI](https://www.weatherapi.com) | Reserva de previsão, histórico, chuva diária, calor e do Open-Meteo do navegador |
| [Windy](https://api.windy.com) | Última reserva da previsão |
| [NOAA CPC](https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt) | Índice ONI (ENSO) |
| [INPE Queimadas](https://terrabrasilis.dpi.inpe.br/queimadas/) | Focos de fogo (CSV diário) |
| [NASA FIRMS](https://firms.modaps.eosdis.nasa.gov) | Reserva dos focos de fogo (VIIRS) |
| DeepSeek · Anthropic Claude · Google Gemini · Groq | Narrativa, textos e notícias |
| [Tavily](https://tavily.com) | Busca da notícia externa (reserva: Claude com `web_search`) |
| [Resend](https://resend.com) · [Brevo](https://www.brevo.com) | E-mail |
| [Meta Graph API](https://developers.facebook.com/docs/graph-api) | Instagram |
| [Pollinations.ai](https://pollinations.ai) | Fundos das cenas do Reels |
| [Supabase](https://supabase.com) | Banco, Auth e Storage |
| [Strava API v3](https://developers.strava.com) | Importação de segmentos (admin) |
| [Stripe](https://stripe.com) | Assinaturas |
| [Nominatim](https://nominatim.openstreetmap.org) | Geocodificação reversa no cadastro |

> **Removido em jun/2026:** OpenWeather Timemachine (1 hora por chamada no One Call 3.0). Nunca reintroduzir
> como fonte de chuva.

---

## Dependências

### Web App (`package.json`)

```json
"next": "^15.5.31",
"react": "^18",
"@supabase/ssr": "^0.10.3",
"@supabase/supabase-js": "^2.49.4",
"@tabler/icons-react": "^3.44.0",
"@vercel/analytics": "^2.0.1",
"@vercel/speed-insights": "^2.0.0",
"leaflet": "^1.9.4",
"@stripe/stripe-js": "^9.5.0",
"stripe": "^22.1.1",
"tailwindcss": "^3.4.1",
"sharp": "^0.35.6",
"typescript": "^5"
```

`next` e `sharp` sobem juntos (Next 15.5.29+ aceita sharp ^0.35.5).

### Agente Python

Só biblioteca padrão do Python 3.11 no pipeline, no Hourly e nos scripts. `requirements.txt` (pytest, supabase)
serve aos testes; `requirements-lock.txt` fixa as versões no CI.

---

## Notas de versão

### V11 — Reservas de API, alertas de risco e app novo (dez/2026)

**App**
- Navegação Feed · Trilhas · Mapa · Perfil; `/dashboard` e `/gravar` removidos. Favoritas no topo do Feed.
- Card único `CardTrilhaAgora` em todo o app; hero escuro com curvas de nível; chips `FiltroChip`.
- Limite de 10 trilhas monitoradas; cadastro de trilha por GPX, publicada direto.
- Landing com vitrine de trilhas reais; `/t/[id]` público para o WhatsApp.
- Chuva desde o report nos cards; tempo ao vivo com reserva `/api/clima` (WeatherAPI).
- Seleções compartilhadas, feed social com seguidores, equipamento + dicas de setup.
- Trilhas sem favorito com clima (histórico e previsão) em azul claro, rótulo "Previsão climática", no app e no Story do mapa.

**Modelo e dados**
- Janela do histórico de anteontem 00h até agora (antes perdia a chuva de hoje).
- Nowcast ICON com concordância; "última chuva" só a partir de 0.2 mm/h.
- `day_summary` de hoje sem a previsão do resto do dia.
- Chuva prevista passa pela mata; D+2 nunca vem inteiro do OWM; tempestade futura no card do dia.
- Narrativa gerada por último e conferida contra o veredicto.
- Toda API com reserva no primeiro erro e disjuntores em 429.

**Operação**
- Disparo pelo cron-job.org; Hourly a cada 4h; agenda 06h diário + 12h sex–dom.
- Alertas de calor e fogo (INPE → NASA FIRMS) em todos os canais.
- OWM do Hourly só nos grupos com favorita (≈ 325/dia em vez de ≈ 570).
- Interruptores em `/admin/funcionalidades`; check diário das APIs com e-mail de status.
- E-mail Resend → Brevo; report por e-mail ligado por padrão, com opt-out.
- Instagram: templates novos, 8 fundos alternados, Story do mapa, token de Página.
- Telegram e Strava pessoal removidos; chaves JWT legadas do Supabase desativadas.

---

### Histórico anterior

> Notas de jun/2026 mantidas como registro. Parte do que descrevem foi substituída depois (fusão 70/30, fundos Pollinations nos Stories, renovação mensal do token, Telegram).

#### V10.2 — Instagram Feed + Stories com cards dedicados (jun/2026)

**Cards OG via Satori (`next/og`):**
- Feed 1080×1080: `/api/og/instagram` — background Pollinations.ai cacheado em `instagram-bg/{categoria}.jpg`
- Stories 1080×1920: `/api/og/instagram/stories` — layout vertical, foto no topo com gradiente fade, condições na área escura inferior
- 5 categorias climáticas com prompts fixos de fotografia aérea drone (sem pessoas, ciclistas ou objetos)
- Background compartilhado entre Feed e Stories — Stories nunca re-gera a imagem

**Caption aprimorada:**
- `texto_dinamico` (narrativa Claude AI) incluído após o veredicto
- `horarios_chuva` (janelas de chuva previstas: "24/06 21h–23h · 25/06 15h–22h...")
- Estrutura: nome + localização → veredicto + narrativa → solo → horários → clima → link → hashtags

**Renovação automática de token:**
- `scripts/refresh_instagram_token.py` + `.github/workflows/refresh-instagram-token.yml`
- Cron mensal (dia 1, 10h UTC) via `fb_exchange_token` com `META_APP_ID` + `META_APP_SECRET`
- Atualiza `INSTAGRAM_ACCESS_TOKEN` no GitHub via `gh secret set` (requer `GH_DISPATCH_TOKEN`)

**`pop_48h` → `pop_12h`:**
- Campo renomeado para refletir previsão máxima de 24h (não 48h)
- Migração adicionada em `condicoes_pumptrack`
- Atualizado em `mtb-forecast.py`, `pump-track/[id]`, `/trilhas` e endpoint OG

**Workflow:**
- Instagram post disparado por `workflow_run` após Agent MTB Forecaster (sem schedule próprio)
- Publica Feed → aguarda 3s → publica Stories (falha em Stories não cancela o Feed)

---

#### V10.1 — Unificação de nomenclatura do modelo (jun/2026)

Renomeação de parâmetros no agente Python e no schema Supabase para eliminar ambiguidade entre fontes de chuva, dossel e camadas de threshold. Sem mudança de comportamento — apenas clareza de leitura. Tabela completa de mapeamento:

| Nome antigo | Nome atual | Onde |
|---|---|---|
| `chuva_pct` / `vento_pct` / `sol_pct` | `chuva_penetracao` / `vento_penetracao` / `sol_penetracao` | coluna `biomas`, código |
| `bruto` / `bruto_raw` (+ `_48h`) | `chuva_solo_mm` / `chuva_ceu_mm` (+ `_48h`) | `fetch_historico_chuva_om()` |
| `bruto_ow` / `bruto_ow_raw` | `ow_chuva_solo_mm` / `ow_chuva_ceu_mm` | blend OM/OW no pipeline |
| `om_bruto` / `om_bruto_48h` / `om_bruto_raw` | `om_chuva_solo_mm` / `om_chuva_solo_48h_mm` / `om_chuva_ceu_mm` | blend OM/OW no pipeline |
| `fator_threshold` | `tolerancia_bioma` | coluna `biomas` |
| `fator_microclima()` / `fator_mc` | `fator_tolerancia()` / `fator_tol` | função + variável local |
| `thresh_local` / `thresh` / `thresh_desc` / `threshold_descanso` (6 grafias) | `limiar_descanso` | coluna `condicoes`, variáveis, debug |
| `efetivo_threshold` | `ef_normalizado` | variável local em `calcular_aderencia()` |
| `efetivo_combinado` (alias morto) | removido — usa `acumulo_ef` direto | `calcular_aderencia()` |
| `acumulo_bruto` / `acumulo_efetivo` (debug) | `acumulo_48h` / `acumulo_ef` | bloco `debug_model` |

**Excluídos da renomeação (mantidos):** `sensibilidade` (coluna por trilha) e `saturado` (flag de bikepark) — nomes já claros, sem ambiguidade.

**Convenção solo vs céu:** `*_solo_mm` = precipitação **após** interceptação de dossel (o que chega ao solo); `*_ceu_mm` = precipitação bruta **antes** do dossel. Aplicada simetricamente a Open-Meteo e OpenWeather.

---

#### V10.0 — Modelo Regional + Batch OM + Mantenedores (jun/2026)

**Arquitetura Open-Meteo em batch:**
- 1 chamada forecast + 1 chamada histórico cobrem todas as 133 trilhas / 23 grupos de clima
- Formato multi-coordenada: `latitude=a,b,c&longitude=x,y,z` — sem chamadas individuais por trilha
- OWM Timemachine removido completamente — causava amostras de 3 horas do mesmo horário, enviesando temperatura e meia-vida
- Zero-rain shortcircuit removido — com batch OM a economia de chamadas é irrelevante

**Detector de lag de assimilação:**
- OWM `day_summary` hoje + ontem como fonte secundária de precipitação
- Regra: se `ow_chuva_solo_mm > om_chuva_solo_48h_mm + 1.0mm` → lag detectado → adiciona `(ow_chuva_solo_mm - om_chuva_solo_48h_mm) × 0.9` ao acumulo_ef
- Flagrado em produção em 22 trilhas (11/06/2026): Reserva Natural Park OW=9.1mm vs OM=0.2mm

**Modelo regional:**
- `_UF_MACRO_REGIAO`: dict mapeia 27 UFs para 5 macro-regiões (NORTE, NORDESTE, CENTRO-OESTE, SUDESTE, SUL)
- `meia_vida_secagem`: nova coluna `regiao` com cascata exact → DEFAULT
- `threshold_sazonal`: entradas por macro-região além de UF específico
- `enso_regional_mult`: nova tabela — ENSO × macro-região com lógica inversa para NORTE/NORDESTE
- NORDESTE/NORTE: El Niño = seca = threshold sobe (inverso do sul do Brasil)

**Multiplicadores de garoa atualizados:**
- `umidade ≥ 95%` → 1.25 (era 1.15)
- `umidade 85–95%` → 1.18 (era 1.08)
- `nebulosidade ≥ 90%` → 1.20 (era 1.12)
- NOVA linha `umidade_nebulosidade_combo`: `humidity ≥ 85% AND cloud ≥ 70%` → × 1.10 adicional

**Feature Mantenedores:**
- Tabela `mantenedores` com FK em `trilhas`
- Componente `LogoMantenedor` (card: pill escuro; página: com link)
- `logo_url` sempre com `<img>` nativo — NUNCA `next/image`
- Upload via `/api/admin/upload-logo` → bucket `logos` Supabase Storage
- Página pública `/mantenedores/[id]`: hero + grid de TrilhaCards

**Colunas de auditoria em `condicoes`:**
- `cloud_pct` NUMERIC(5,1) — cobertura de nuvens no período histórico
- `humidity_pct` NUMERIC(5,1) — umidade média
- `temp_media_c` NUMERIC(5,1) — temperatura média
- `meia_vida_base_h` NUMERIC(5,1) — meia-vida base antes dos multiplicadores climáticos

**Correções frontend:**
- `TrilhaCard.tsx` + `DashboardTrailCard.tsx`: `topBarColor()` e `verdictStyle()` com prioridade EVITAR > ALERTA > LIBERADO, case-insensitive
- `CondicaoCard.tsx`: `badgeSolo` retorna null para GRIP PERFEITO; "Solo seco" apenas quando `aderencia_status === 'SECO'` ou `acumuloAgora < 0.3mm`
- `CondicaoCard.tsx`: `isAlertaVeredicto` usa `.toUpperCase().includes('ALERTA')` em vez de match exato

#### V9.0 — Pump Tracks + Foto de perfil (2026)

- 15 pump tracks do Brasil cadastrados (SP, RJ, MG, ES, SC, CE)
- Tabelas: `trilhas_pumptrack`, `condicoes_pumptrack`, `fotos_pumptrack`, `observacoes_pumptrack`
- `PumpTrackCard` com Waze, previsão 24h, iluminação, estacionamento, Instagram
- Coluna `avatar_url` em `profiles`, bucket `avatars` (2 MB, público)
- Navbar: avatar circular 30px

#### V8.0 — Migração Supabase principal

- Trilhas carregadas do Supabase (`aprovada = true`) com fallback para CSV
- 14 tabelas mestras editáveis via `/admin/tabelas` com dupla aprovação dual-admin
- Email personalizado por usuário com base em preferências

#### V7.8

- Google OAuth: login e cadastro com Google
- PWA: manifest.json · service worker · `PWAInstallPrompt`
- Cadastro manual de trilhas + compartilhamento WhatsApp

#### V5.22–V5.24 (agente)

- Sazonalidade: thresholds derivados de ERA5-Land 30 anos
- ENSO Nível 3 via ONI NOAA
- Campo `bioma` com microclima Mata Atlântica
- One Call API 3.0 como fonte primária
- Modelo de secagem por decaimento exponencial

---

*MTB Forecaster · Criado por Guilherme Leal e Douglas Santos · Saiba antes de pedalar*
