# MTB Forecast — Diagramas de Fluxo do Sistema

> Diagramas Mermaid e ASCII dos fluxos operacionais do MTB Forecaster.
> **Revisado em 26/12/2026**: agenda pelo cron-job.org, cadeia de reservas de API, janela do histórico
> de anteontem 00h até agora, nowcast com concordância, narrativa por último, e-mail via Resend/Brevo,
> alertas de calor e fogo, clima das trilhas sem favorito, navegação Feed · Trilhas · Mapa · Perfil. Saíram: `/dashboard`, Telegram,
> Strava pessoal (`condicoes_strava`) e a aprovação de trilha.

---

## 1. Arquitetura geral do sistema

```
┌───────────────────────────────────────────────────────────────────────────┐
│                          FONTES EXTERNAS (com reserva)                     │
│  Previsão: OpenWeather One Call 3.0 → Open-Meteo → WeatherAPI → Windy      │
│  Histórico: Open-Meteo batch (past_hours) + ICON nowcast → WeatherAPI      │
│  Chuva hoje/ontem: OpenWeather day_summary → WeatherAPI history            │
│  ENSO: NOAA CPC ONI · Fogo: INPE Queimadas → NASA FIRMS                    │
│  IA: DeepSeek → Claude → Gemini → Groq → texto local                       │
└────────────────────────────────────┬──────────────────────────────────────┘
                                     ▼
┌───────────────────────────────────────────────────────────────────────────┐
│          GITHUB ACTIONS (disparo pelo cron-job.org via workflow_dispatch)  │
│  mtb-forecast.py      pipeline completo · 06h todo dia + 12h sex–dom       │
│  mtb-forecast-only.py Hourly · a cada 4h · só previsão + piora 12h         │
│  scripts/alertas_risco.py  calor e fogo (no fim dos dois)                  │
│  scripts/clima_sem_favorito.py  clima das trilhas sem favorito (idem)      │
│  mtb_email_html.py    report por e-mail após o pipeline                    │
│  scripts/post_*.py    Instagram (Stories, Feed, Reels) e notícias          │
│  scripts/check_apis.py  saúde das APIs, 06h, e-mail de status aos admins   │
└────────────────────────────────────┬──────────────────────────────────────┘
                                     ▼
┌───────────────────────────────────────────────────────────────────────────┐
│               SUPABASE (PostgreSQL + Auth + Storage + RLS)                 │
│  trilhas · condicoes · previsao_blocos · condicoes_log · favoritos         │
│  profiles · observacoes_trilha · feed_eventos · seguidores                 │
│  alertas_trilha · funcionalidades · api_usage_log · 16 tabelas do modelo   │
│  STORAGE: logos · avatars · pumptrack-photos · reels                       │
└────────────────────────────────────┬──────────────────────────────────────┘
                                     ▼
┌───────────────────────────────────────────────────────────────────────────┐
│                  WEB APP (Next.js 15 App Router / Vercel)                  │
│  Nav: Feed · Trilhas · Mapa · Perfil                                       │
│  Server Components leem o Supabase; o navegador recalcula o solo (drift)   │
│  e consulta o Open-Meteo direto (reserva: /api/clima com WeatherAPI)       │
└───────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Fluxo de execução do pipeline completo

```mermaid
flowchart TD
    START([cron-job.org → workflow_dispatch]) --> TABLES
    TABLES[Carrega as tabelas do modelo\ncaches globais via Supabase REST] --> ONI
    ONI[fetch_oni_atual\nNOAA ONI → fase_raw] --> TRILHAS
    TRILHAS[Trilhas aprovadas\nJOIN localidades + mantenedores\nmodelo completo só nas com favorito] --> BATCH
    BATCH[Prefetch em batch por grupo de clima\nOM previsão + OM histórico + ICON nowcast\nOWM onecall + day_summary\nreservas no 1º erro, disjuntor em 429] --> LOOP
    LOOP{Para cada trilha} --> PIPELINE
    PIPELINE[processar_trilha\nVer fluxo 3] --> OVR1
    OVR1[_aplicar_override_chuva_futura\nrain_12h > 10 mm → MELHOR ESPERAR] --> OVR2
    OVR2[_aplicar_override_vento_futuro\nrajada D+1..D+3 ≥ 50 km/h → ESPERAR] --> OBS
    OBS[ajustar_por_observacoes\nrelatos das últimas 24h\nlama → MELHOR ESPERAR] --> NARR
    NARR[finalizar_narrativa\ntexto_dinamico gerado por último\nconferido por _narrativa_contradiz] --> GRAVAR
    GRAVAR[gravar_supabase\ncondicoes + previsao_blocos + condicoes_log] --> MAIS
    MAIS{Mais trilhas?} -->|Sim| LOOP
    MAIS -->|Não| PUMPS
    PUMPS[Pump tracks\nsó previsão → condicoes_pumptrack] --> EMAIL
    EMAIL[mtb-forecast.py dispara mtb-email.yml] --> COMP
    COMP[passo: agregar_trilhas_compostas.py\npior caso dos trechos] --> ALERT
    ALERT[passo: alertas_risco.py\ncontinue-on-error no pipeline] --> CLIMA
    CLIMA[passo: clima_sem_favorito.py\ncontinue-on-error, ver fluxo 9b] --> END([Fim → workflow_run:\ninstagram-post + noticia-clima])
```

---

## 3. Pipeline por trilha (`processar_trilha`)

```mermaid
flowchart TD
    TRAIL([Trilha]) --> SOLO
    SOLO[_lookup_solo\nclay_pct, sand_pct, texture_class] --> PREV
    PREV[Previsão horária do grupo\nOWM; se fora: om_forecast_para_hourly_ow\nD+N só do OWM se o dia tiver 24h] --> HIST
    HIST[Histórico OM: anteontem 00h → agora\nprecipitation, temp, vento, nuvens, umidade\núltimas 6h combinadas com ICON\n≥ 0.2 mm nos dois para contar] --> DAYSUM
    DAYSUM[day_summary hoje+ontem\nmenos a previsão do resto de hoje\nlag se OW > OM + 1.0 mm → +dif × 0.9] --> ENSO
    ENSO[_enso_mult_regional\nfase_raw × macro-região] --> MEIAVIDA
    MEIAVIDA[meia-vida: base por solo/exposição/região\n× clima × trail_type, clamp 4–72h] --> ACUMULO
    ACUMULO[acumulo_ef = Σ p × chuva_penetracao × 0.5^t/τ\n+ lag] --> ADERENCIA
    ADERENCIA[calcular_aderencia\nef_normalizado = ef / fator_tolerancia\nrecuperação < limiar × 1.5\ngaroa ativa: GRIP → BOA] --> FUTURA
    FUTURA[aderência futura por blocos de 6h\nchuva prevista × chuva_penetracao] --> VEREDICTO
    VEREDICTO[veredicto\nver docs/veredicto.md] --> RESULTADO([resultado + _narrativa_ctx])
```

---

## 4. Pipeline de cálculo de meia-vida

```mermaid
flowchart TD
    SOLO([solo_type + exposicao\n+ regiao UF]) --> MACRO

    MACRO[_macro_regiao uf\nUF → NORTE/NORDESTE/\nCENTRO-OESTE/SUDESTE/SUL] --> BASE

    BASE[meia_vida_secagem lookup\nChave: solo_type + exposicao + regiao\nCascata:\n1. macro_regiao exata\n2. DEFAULT] --> AUDIT

    AUDIT[Grava meia_vida_base_h\nAuditoria: antes dos\nmultiplicadores climáticos] --> BIOMA

    BIOMA[_lookup_bioma trail, mes\nvento_penetracao e sol_penetracao para\najustar variáveis climáticas\nSazonalidade se aplicável] --> VENTO_EF

    VENTO_EF[wind_kmh_efetivo =\nwind_kmh × vento_penetracao\ncloud_efetivo =\n100 - 100-cloud × sol_penetracao] --> TEMP

    TEMP{temperatura?} -->|≥ 35°C| T1[× 0.65]
    TEMP -->|30–35°C| T2[× 0.75]
    TEMP -->|26–30°C| T3[× 0.86]
    TEMP -->|≤ 16°C| T4[× 1.12]
    TEMP -->|outros| T0[× 1.00]
    T1 & T2 & T3 & T4 & T0 --> VENTO_MULT

    VENTO_MULT{wind_kmh_efetivo?} -->|≥ 40| V1[× 0.75]
    VENTO_MULT -->|20–40| V2[× 0.85]
    VENTO_MULT -->|10.8–20| V3[× 0.92]
    VENTO_MULT -->|≤ 3.6| V4[× 1.05]
    VENTO_MULT -->|outros| V0[× 1.00]
    V1 & V2 & V3 & V4 & V0 --> COMBO_CV

    COMBO_CV{temp≥30 E wind≥20?} -->|Sim| CV1[× 0.80 combo]
    COMBO_CV -->|Não| CV0[× 1.00]
    CV1 & CV0 --> NUVEM

    NUVEM{cloud_efetivo?} -->|≥ 90%| N1[× 1.20]
    NUVEM -->|70–90%| N2[× 1.06]
    NUVEM -->|≤ 25%| N3[× 0.94]
    NUVEM -->|outros| N0[× 1.00]
    N1 & N2 & N3 & N0 --> UMID

    UMID{humidity_pct?} -->|≥ 95%| U1[× 1.25]
    UMID -->|85–95%| U2[× 1.18]
    UMID -->|≤ 45%| U3[× 0.93]
    UMID -->|outros| U0[× 1.00]
    U1 & U2 & U3 & U0 --> GAROA

    GAROA{humidity≥85\nE cloud≥70?} -->|Sim| G1[× 1.10 combo garoa\nse linha existir na tabela]
    GAROA -->|Não| G0[× 1.00]
    G1 & G0 --> TTY

    TTY[trail_type_config lookup\ntrail_type + exposicao\nNatural fechada: × 1.30\nBikepark aberta: × 0.60] --> CLAMP

    CLAMP[clamp final\nmax 4h, min 72h\nconfigurações_sistema] --> RESULT([meia_vida_h final\ngravado em condicoes])
```

---

## 5. Cálculo de `acumulo_ef`

```mermaid
flowchart TD
    OM([Open-Meteo batch\nprecipitation = rain + showers + snow\nanteontem 00h → hora corrente]) --> ICON
    ICON[_combinar_hora_recente\núltimas 6h: OM e ICON ≥ 0.2 mm → maior\ndiscordam → menor\nprecips = list precips, nunca no lugar] --> BIOMA
    BIOMA[_lookup_bioma trail, mes\nchuva_penetracao] --> LOOP
    LOOP{Para cada hora} --> P
    P[p = p_bruto × chuva_penetracao\nse p_bruto ≥ 0.2: ultima_chuva_h\nchuva_solo_48h soma de ontem 00h em diante] --> PESO
    PESO[ef += p × 0.5^horas_atras/meia_vida] --> LOOP
    LOOP -->|fim| LAG
    LAG{OW day_summary sem previsão de hoje\n× chuva_penetracao > OM + 1.0?} -->|Sim| ADD[ef += diferença × 0.9]
    LAG -->|Não| RES
    ADD --> RES([acumulo_ef · chuva_solo_48h · ultima_chuva_h])
```

---

## 6. Fluxo ENSO regional

```mermaid
flowchart TD
    NOAA([NOAA oni.ascii.txt\nURL: cpc.ncep.noaa.gov]) --> PARSE

    PARSE[Lê partes 3 = ANOM\nValidação 3 camadas:\n1. header != 4 cols\n2. SST fora 20-32°C\n3. ANOM fora -4..+4\nFallback: oni=0.0 neutro] --> CLASS

    CLASS[classificar_enso oni\nRetorna:\n- fase texto exibível\n- fase_raw chave\n- mult genérico\n- emoji] --> TRILHA

    TRILHA([trilha com campo regiao\nEx: SP, MG, AM]) --> MACRO

    MACRO[_macro_regiao uf\nDict _UF_MACRO_REGIAO\n27 UFs → 5 macro-regiões\nFallback: SUDESTE] --> LOOKUP

    LOOKUP[_enso_mult_regional\nChave: fase_raw + macro_regiao\nLookup em enso_regional_mult] --> LOGICA

    LOGICA{macro_regiao?} -->|SUL/SUDESTE| SUD[El Niño: mult < 1.0\nMais chuva no sul\nthreshold desce\nmodelo mais permissivo]
    LOGICA -->|NORTE/NORDESTE/CENTRO-OESTE| NNE[El Niño: mult > 1.0\nSECA no norte e no Cerrado\nthreshold sobe\nCentro-Oeste mais moderado 1.08-1.12\nmodelo mais conservador]

    SUD & NNE --> APPLY

    APPLY[thresh = base_sazonal\n× enso_mult_regional\n× fator_tolerancia\n\nFallback se não encontrado:\nusa mult genérico de enso_config] --> RESULT([threshold_solo_descansado\nthreshold_bikepark_saturado])
```

---

## 7. Fluxo de autenticação do Web App

```mermaid
flowchart TD
    USER([Usuário acessa rota]) --> MW
    MW[middleware.ts\ncreateServerClient supabase/ssr\ngetUser verificação JWT] --> PUB
    PUB{Rota pública?\n/ · /login · /cadastro · /auth/* · /t/\n/planos · /selecoes/convite/} -->|Sim| ROUTE
    PUB -->|Não| AUTH
    AUTH{Sessão válida?} -->|Não| LOGIN[/login]
    AUTH -->|Sim| ROUTE
    LOGIN --> METODO{E-mail/senha ou Google}
    METODO --> CALLBACK[/auth/callback\nprocessa o code\nrecuperação de senha → /auth/nova-senha]
    CALLBACK -->|ok| FEED[/feed]
    CALLBACK -->|falha| LOGIN
    FEED --> ROUTE([Rota carregada])
```

`?ref=trilha|whatsapp&trilha=<uuid>` no cadastro devolve o visitante à trilha depois de criar a conta.

---

## 8. Report por e-mail

```mermaid
flowchart TD
    PIPE([Pipeline completo termina]) --> DISP[dispara mtb-email.yml]
    DISP --> Q[profiles com receber_email = true e e-mail]
    Q --> FAV{Tem favoritas?} -->|Não| SKIP[pula]
    FAV -->|Sim| MONTA[mtb_email_html.py\nmesma regra do app: pior 12h/48h,\nfechada vence, solo com drift,\nalertas de calor e fogo]
    MONTA --> API[/api/send-email\nHTML + texto puro para agentes de IA]
    API --> RESEND{Resend ok?}
    RESEND -->|Sim| OK([enviado])
    RESEND -->|429 / 5xx / sem resposta
ou cota do dia > 200| BREVO[Brevo] --> OK
```

Opt-out no card "Report por e-mail" da aba Conta (`/perfil?aba=report`). Não remover (LGPD).

---

## 9. Alertas de calor e fogo

```mermaid
flowchart TD
    START([Fim do pipeline e de cada Hourly]) --> FF{ff.ligado alertas_risco?}
    FF -->|Não| END0([sai])
    FF -->|Sim| TR[Trilhas monitoradas]
    TR --> FOGO[Focos de satélite das últimas 24h\nINPE Queimadas → NASA FIRMS\n≤ 5 km perto · 5–15 km região]
    TR --> CALOR[Calor hoje/amanhã/depois, 6h–20h\nOpen-Meteo → WeatherAPI\nextremo: sensação ≥ 40 ou máx ≥ 37\nforte: sensação ≥ 37 ou máx ≥ 34]
    FOGO & CALOR --> GRAVA[alertas_trilha\nválido por 9h]
    GRAVA --> FEED[feed_eventos se novo ou pior\ncalor forte não vai ao feed]
    FEED --> IG[post_instagram_alertas.py\nStories de fogo e de calor extremo\nff.ligado alertas_instagram]
```

O mesmo `chip`/`titulo`/`texto` aparece no card, no mapa, na página da trilha, no feed, no e-mail e no Story.

---

## 9b. Clima das trilhas sem favorito

```mermaid
flowchart TD
    START([Fim do pipeline e de cada Hourly]) --> FF{ff.ligado clima_sem_favorito?}
    FF -->|Não| END0([sai])
    FF -->|Sim| GR[Trilhas sem favorito\nagrupadas por local_key]
    GR --> REF{Trilha monitorada no grupo\ncom report de hoje?}
    REF -->|Sim| COPIA[Copia o report dela\nchuva do céu: dados_json.chuva_ceu_48h\n+ chuva do Open-Meteo depois do report]
    REF -->|Não| API[Open-Meteo batch\nanteontem 00h → +24h\nreserva: WeatherAPI]
    COPIA & API --> GRAVA[PATCH condicoes\nsó onde aderencia_status = SEM FAVORITO\nnunca toca solo nem veredicto]
    GRAVA --> APP([App: tom azul, rótulo Previsão climática\nhero e cartões só de clima na página])
```

A previsão horária (`previsao_blocos`, D+1 a D+3) dessas trilhas vem do Hourly, que roda para todas. Ao ser
favoritada, a trilha entra no pipeline completo na rodada seguinte.

---

## 10. Cadastro de trilha (sem aprovação)

```mermaid
flowchart TD
    RIDER([Rider em /trilhas/cadastrar]) --> TIPO{Trilha MTB ou Pump Track}
    TIPO -->|Trilha| GPX[Import de GPX\nlerGpx: centróide, distância,\nganho, perfil ≤ 200 pts]
    GPX --> CAMPOS[solo_type, exposicao, trail_type,\nbioma, sensibilidade, mantenedor]
    CAMPOS --> LOC[getOrCreateLocalidade\ngeocodificação reversa]
    LOC --> INS[INSERT trilhas\naprovada = true]
    TIPO -->|Pump track| PT[INSERT trilhas_pumptrack]
    INS --> NEXT([Entra no app na hora;\nmodelo de solo quando alguém favoritar])
```

Admins editam trilhas aprovadas em `/admin/trilhas` e importam do Strava em `/admin/importar-strava`
(`/api/admin/strava-routes`, `/api/admin/strava-segment`). O Strava pessoal dos riders saiu.

---

## 11. Fluxo de dados do frontend

```mermaid
flowchart TD
    SB([Supabase]) --> SC[Server Components\ntrilhas + condicoes + previsao_blocos\nfavoritos, mantenedores, alertas_trilha]
    SC --> CARD[CardTrilhaAgora / resumirTrilha\ncard único: Feed, /favoritas, /trilhas,\nmantenedor, popup do mapa, landing\nsem favorito = azul, Previsão climática]
    CARD --> DRIFT[recalcularSolo\nefAgora = acumulo_ef × 0.5^h/meia_vida\n+ chuva desde o report × chuva_penetracao]
    CARD --> VER[selecionarVeredicto\npior entre 12h e 48h\nESPERAR/EVITAR > ALERTA > LIBERADO]
    CARD --> CHUVA[useChuvaRecente\nOpen-Meteo do navegador → /api/clima\nchip ≥ 0,5 mm desde o report]
    DRIFT & VER & CHUVA --> RENDER[Render]
    RENDER --> INT{Interação}
    INT -->|Favoritar| FAV[favoritos, limite de 10]
    INT -->|Avaliar / check-in| OBS[observacoes_trilha\ncondição encontrada + status da trilha]
    INT -->|Compartilhar| SHARE[/t/id no WhatsApp]
```

---

## 12. Fluxo de upload de logo de mantenedor

```
Admin acessa cadastro/edição de mantenedor
      │
      ▼
Seleciona arquivo de imagem (jpeg/png/webp)
      │
      ▼
Frontend — compressão via canvas:
  canvas.drawImage(img)
  canvas.toBlob('image/webp', 0.85)
  FormData com Blob WebP
      │
      ▼
POST /api/admin/upload-logo
  ├─ Valida tipo e tamanho
  ├─ Supabase Storage: upload para bucket 'logos'
  │    Path: mantenedores/{mantenedor_id}/{timestamp}.webp
  └─ Retorna logo_url pública
      │
      ▼
Admin confirma logo no preview ao vivo
      │
      ▼
UPDATE mantenedores SET logo_url = url
      │
      ▼
LogoMantenedor component exibe com <img> nativo
(NÃO next/image — domínio Supabase fora de remotePatterns)
```

---

## 13. Mantenedor nos cards

```
                    /trilhas?estado=SP
                          │
          ┌───────────────┴──────────────────┐
          ▼                                   ▼
  Trilha sem mantenedor_id           Trilha com mantenedor_id
          │                                   │
  CardTrilhaAgora normal                  CardTrilhaAgora com LogoMantenedor
  sem pill/logo                      pill escuro #1e2018
                                     nome_primario + nome_secundario
                                     cores dinâmicas
                                              │
                                    Select "Mantenedores / Bike Park"
                                              │
                                              ▼
                                  Navega para /mantenedores/[id]
                                              │
                                              ▼
                                  Hero: logo (se preenchido) + nome
                                  com link ↗ site_url
                                              │
                                              ▼
                                  GridTrilhasAgora com as trilhas
                                  do mantenedor com condição atual
```
