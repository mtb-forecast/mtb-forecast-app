# MTB Forecast — Diagramas de Fluxo do Sistema

> Diagramas Mermaid e ASCII dos fluxos operacionais do MTB Forecaster.
> **Revisado em 27/12/2026** (arquitetura geral movida para o README; confirmação de chuva por METAR no fluxo do lag;
> fluxo 3b do veredicto: teto da previsão, pisos de rajada, override das 12h com 20/10 mm, relato pelo limiar do modelo;
> fluxo 2b do grupo de clima por distância; fluxo 2c do Hourly com a fonte por grupo).
> Revisão de 26/12/2026: agenda pelo cron-job.org, cadeia de reservas de API, janela do histórico
> de anteontem 00h até agora, nowcast com concordância, narrativa por último, e-mail via Resend/Brevo,
> alertas de calor e fogo, clima das trilhas sem favorito, navegação Feed · Trilhas · Mapa · Perfil. Saíram: `/dashboard`, Telegram,
> Strava pessoal (`condicoes_strava`) e a aprovação de trilha.

---

## 1. Arquitetura geral do sistema

O mapa geral (agendamento → execução → fontes com reservas → Supabase → saídas), a agenda do cron-job.org,
a cadeia de workflows por `workflow_run` e os diagramas do Hourly e do app ficam no
[README, seção "Visão geral da arquitetura"](../README.md#visão-geral-da-arquitetura). Este arquivo detalha os
fluxos internos.

---

## 2. Fluxo de execução do pipeline completo

```mermaid
flowchart TD
    START([cron-job.org → workflow_dispatch]) --> TABLES
    TABLES[Carrega as tabelas do modelo\ncaches globais via Supabase REST] --> ONI
    ONI[fetch_oni_atual\nNOAA ONI → fase_raw] --> TRILHAS
    TRILHAS[Trilhas aprovadas\nJOIN localidades + mantenedores\nmodelo completo só nas com favorito] --> GRUPO
    GRUPO[Grupos de clima por distância\nmtb_grupo_clima com TODAS as aprovadas\nponto de previsão = centro do grupo\nver fluxo 2b] --> BATCH
    BATCH[Prefetch em batch por grupo de clima\nno ponto do grupo, _clat/_clon\nOM previsão + OM histórico + ICON nowcast\nOWM onecall + day_summary\nreservas no 1º erro, disjuntor em 429] --> LOOP
    LOOP{Para cada trilha} --> PIPELINE
    PIPELINE[processar_trilha\nVer fluxo 3] --> OVR1
    OVR1[_aplicar_override_chuva_futura\n12h e 48h, mtb_regras_previsao\n> 20 mm ou ≥ 10 mm em 3h ou rajada ≥ 50 → ESPERAR\n> 3 mm ou rajada ≥ 40 → alerta\nnão mexe na aderência] --> OBS
    OBS[ajustar_por_observacoes\nrelatos das últimas 24h, teto +2\nESPERAR acima do limiar do modelo\nlama → MELHOR ESPERAR] --> NARR
    NARR[finalizar_narrativa\ntexto_dinamico gerado por último\nconferido por _narrativa_contradiz] --> GRAVAR
    GRAVAR[gravar_supabase\ncondicoes + previsao_blocos\ncondicoes_log com veredicto_12h,\naderencia_status, motivo e rajada_12h] --> MAIS
    MAIS{Mais trilhas?} -->|Sim| LOOP
    MAIS -->|Não| PUMPS
    PUMPS[Pump tracks\nsó previsão → condicoes_pumptrack] --> EMAIL
    EMAIL[mtb-forecast.py dispara mtb-email.yml] --> COMP
    COMP[passo: agregar_trilhas_compostas.py\npior caso dos trechos] --> ALERT
    ALERT[passo: alertas_risco.py\ncontinue-on-error no pipeline] --> CLIMA
    CLIMA[passo: clima_sem_favorito.py\ncontinue-on-error, ver fluxo 9b] --> END([Fim → workflow_run:\ninstagram-post + noticia-clima])
```

---

## 2b. Grupo de clima por distância (`mtb_grupo_clima`)

Trilhas do mesmo grupo (`local_key`) dividem as consultas de tempo (OWM, `day_summary`, Open-Meteo,
WeatherAPI, MET Norway) e usam o mesmo ponto de previsão: o centro do grupo. Os quatro scripts que consultam o
tempo agrupam igual, sempre com **todas** as trilhas aprovadas: o pipeline completo (que só processa as
favoritas, mas busca as coordenadas de todas), o Hourly, o `clima_sem_favorito` e o calor do `alertas_risco`.

```mermaid
flowchart TD
    IN([Todas as trilhas aprovadas\nid, lat, lon]) --> ORD[Ordem fixa: latitude, longitude, id\nmesmo conjunto dá sempre os mesmos grupos]
    ORD --> LIG[Ligação: duas trilhas a até 2 km\nLIGACAO_KM ficam no mesmo grupo, encadeando]
    LIG --> DIAM{Grupo passa de 6 km\nde ponta a ponta?\nDIAMETRO_MAX_KM}
    DIAM -->|Sim| DIV[Divide em pedaços de até 3 km de raio\nsementes em ordem fixa]
    DIAM -->|Não| PONTO
    DIV --> PONTO[Ponto de previsão = centro da caixa do grupo\nclima_lat/clima_lon · _clat/_clon no pipeline\ncoord_clima nos outros scripts]
    PONTO --> USO[Consultas de tempo uma vez por grupo, no ponto\nOWM onecall + day_summary, Open-Meteo,\nWeatherAPI, MET Norway, calor dos alertas]
    PONTO -.não usa.-> TRILHA[Solo, METAR e mapa:\ncoordenada de cada trilha]
    IN -->|consulta das coordenadas falha| FALHA[Agrupa só entre as trilhas carregadas\ne avisa no log]
```

- Em 27/12/2026: 165 trilhas, **102 grupos**, 33 com trilha favoritada; nenhuma trilha a mais de 1.9 km do
  ponto do grupo. A cota do OWM depende disso: grupos com favorita × 3 + pump tracks no pipeline, grupos com
  favorita × 6 no Hourly (conta em `.github/workflows/agenda.md`).
- Trilha nova pode mudar o grupo das vizinhas, o que é esperado.
- Por que mudou: até 27/12/2026 o grupo era o nome do bairro. "Boa Vista" juntava São Vicente e Mairiporã, a
  72 km, com números idênticos; e trilhas vizinhas em bairros diferentes tinham pontos diferentes (Hopi Hari em
  grip perfeito, Trilha dos Macacos 2026 a 770 m em baixa aderência).
- Nunca montar a chave à mão nem usar `trail["lat"]` numa URL de tempo. Testes: `tests/test_grupo_clima.py`.

---

## 2c. Hourly (`mtb-forecast-only.py`) — previsão por grupo de clima

`mtb-forecast-hourly.yml`, a cada 4h (02/06/10/14/18/22h BRT, cron-job.org). Atualiza só as colunas de previsão
de **todas** as trilhas aprovadas, com e sem favorito. Não toca em solo (`aderencia_status`, `acumulo_ef`),
histórico de chuva nem `texto_dinamico`. A previsão é escolhida uma vez por grupo de clima e copiada para todas
as trilhas do grupo.

```mermaid
flowchart TD
    START([cron-job.org → workflow_dispatch]) --> HORA{Hora BRT em OWM_HORAS_BRT
e OPENWEATHER_KEY presente?}
    HORA --> LOAD[load_trails: todas as aprovadas
mtb_grupo_clima.aplicar → local_key e ponto do grupo
load_status_atual: status e veredicto_12h]
    LOAD --> GRUPOS[Um representante por local_key
102 grupos em 27/12/2026]
    GRUPOS --> FAV[grupos_com_favorito
33 grupos elegíveis ao OWM
leitura falhou → None = todos]
    FAV --> OMB[fetch_om_forecast_batch
1 chamada multi-coordenada
no ponto de cada grupo]
    OMB --> FALT{Grupo sem resposta do OM?}
    FALT -->|Sim| WA[fetch_weatherapi_grupos
1 consulta por grupo faltante
weatherapi_para_om: mesmo formato do OM]
    FALT -->|Não| ESC
    WA --> ESC[escolher_fontes, grupo a grupo]
    ESC --> Q{OWM liberado nesta hora,
cota não esgotada e
grupo com favorita?}
    Q -->|Sim| OWM[OWM One Call no ponto do grupo
coord_clima]
    OWM -->|429| OFF[Desliga o OWM no resto da execução]
    OWM -->|ok| F1[fonte = owm]
    OWM -->|erro| CONV
    OFF --> CONV
    Q -->|Não| CONV[om_para_hourly_owm
km/h → m/s, pop 0–1, corte na hora atual
precipitation, nunca só rain]
    CONV -->|horas suficientes| F2[fonte = om ou weatherapi]
    CONV -->|sem dado| F3[fonte = nenhuma]
    F1 & F2 --> TR[Para cada trilha: hourly do grupo dela]
    TR --> MET[compute_12h_metrics · compute_blocos_24h
veredicto_12h_simples, regra de mtb_regras_previsao
D+1/D+2 do OWM só com 24h, senão OM/WeatherAPI;
dia que faltar → MET Norway; sem fonte → nulo]
    MET --> GRAV{deve_gravar_veredicto_12h?
só se mais grave que o atual
nunca em SEM FAVORITO}
    GRAV --> PATCH[(PATCH condicoes: rain/wind/rajada/pop/pico_3h 12h,
fds_d1..d3, veredicto_12h se aprovado
previsao_blocos: DELETE + INSERT de 4 blocos de 6h)]
    F3 --> EXIT[Grava o resto e termina com exit 1]
    PATCH --> NEXT[clima_sem_favorito.py → alertas_risco.py
→ post_instagram_alertas.py]
```

- **Uma previsão por grupo**: trilhas do mesmo grupo recebem exatamente os mesmos números de previsão. Uma trilha
  sem favorito no grupo de uma monitorada recebe a previsão do OWM; grupo só com trilhas sem favorito usa o
  Open-Meteo.
- **Cota**: OWM só nas 6 horas de `OWM_HORAS_BRT` e só nos grupos com favorita: 33 × 6 = 198 por dia. Se a
  leitura dos favoritos falhar, todos os 102 grupos ficam elegíveis (612 por dia). Conta em
  `.github/workflows/agenda.md`.
- **Log**: uma linha `[fonte] <grupo>: owm|om|weatherapi` por grupo e o resumo
  `Fontes: OWM=… · Open-Meteo=… · WeatherAPI=… · nenhuma=…`.
- **Nenhum erro é repetido**: no primeiro erro, entra a reserva; o 429 do OWM desliga a fonte no resto da execução.
- **O que fica da rodada completa**: o veredicto de 48h, o `fds_d*_veredicto` (cor de cada card D+N), o solo e o
  texto. Os números dos cards D+N são refeitos, a cor não. Dia que o OWM e o OM/WeatherAPI não cobrem (com a
  WeatherAPI, `days=3`, falta o D+3) vem do MET Norway (`fetch_metno_dias`, grátis e sem chave, 1 consulta por grupo, primeiro erro desliga);
  dia sem nenhuma fonte grava os números como nulos. Fórmulas em [formulas-modelo.md, seção 2](formulas-modelo.md).
- Alinhamento com o pipeline completo (invariante 18): mesmos limiares (`mtb_regras_previsao.py`), mesmas
  unidades (vento em m/s, rajada em km/h) e o mesmo grupo de clima. Testes: `tests/test_forecast_only.py` e
  `tests/test_regras_previsao.py`.

---

## 3. Pipeline por trilha (`processar_trilha`)

```mermaid
flowchart TD
    TRAIL([Trilha]) --> SOLO
    SOLO[_lookup_solo\nclay_pct, sand_pct, texture_class] --> PREV
    PREV[Previsão horária do grupo, no ponto do grupo\nsolo e METAR pela coordenada da trilha\nOWM; se fora: om_forecast_para_hourly_ow\nD+N só do OWM se o dia tiver 24h] --> HIST
    HIST[Histórico OM: anteontem 00h → agora\nprecipitation, temp, vento, nuvens, umidade\núltimas 6h combinadas com ICON\n≥ 0.2 mm nos dois para contar] --> DAYSUM
    DAYSUM[day_summary hoje+ontem\nmenos a previsão do resto de hoje\nlag se OW > OM + 1.0 mm\nsó com confirmação decidir_lag_owm:\nMETAR → histórico horário ≥ 0.2 mm\n→ +dif × 0.9] --> ENSO
    ENSO[_enso_mult_regional\nfase_raw × macro-região] --> MEIAVIDA
    MEIAVIDA[meia-vida: base por solo/exposição/região\n× clima × trail_type, clamp 4–72h] --> ACUMULO
    ACUMULO[acumulo_ef = Σ p × chuva_penetracao × 0.5^t/τ\n+ lag] --> ADERENCIA
    ADERENCIA[calcular_aderencia\nsó chuva caída e sinais observados\nef_normalizado = ef / fator_tolerancia\nrecuperação < limiar × 1.5\ngaroa ativa: GRIP → BOA\nsem garoa de modelo com METAR seco] --> FUTURA
    FUTURA[aderência futura por blocos de 6h\nchuva prevista × chuva_penetracao] --> VEREDICTO
    VEREDICTO[veredicto\nver fluxo 3b e docs/veredicto.md] --> RESULTADO([resultado + _narrativa_ctx])
```

---

## 3b. Veredicto (`veredicto()` e ajustes depois do modelo)

Pesos em `veredicto_pesos`, limiares em `veredicto_limiares` (1 e 3). A previsão conta uma vez só: os
fatores que vêm só dela somam no máximo `_TETO_PONTOS_PREVISAO = 2`. Com solo seco ou grip, a previsão
sozinha leva no máximo a "Veja os alertas"; MELHOR ESPERAR por previsão vem só das regras fortes (pisos de
rajada e override das 12h).

```mermaid
flowchart TD
    IN([aderência de agora + previsão + trilha]) --> SOLO
    SOLO[Solo e estrutura: risco\nBAIXA 4 · BOA - ÚMIDO 2 · GRIP 1 · SECO 0\ninclinação > 30% +2 / > 20% +1 só com solo úmido\nnatural úmida +1 · bikepark −1, saturado +2\nvento histórico nível 3 +2, nível 2 +1, encharcado +1\nrajada prevista ≥ 40 km/h +2] --> SOMA
    IN --> PREVF
    PREVF[Só previsão: risco_prev\npico 3h ≥ 15 +3 / ≥ 10 +1\npróximas 3h ≥ 10 +2 / ≥ 5 +1\nchuva ≥ 8 mm +1 · vento ≥ 12 m/s +1\nrajada prevista 25–30 a 40 km/h +1\nnatural inclinada com chuva +1\npiora prevista +2/+1 · melhora −1] --> TETO
    TETO[min risco_prev, 2\n_TETO_PONTOS_PREVISAO] --> SOMA
    SOMA[risco = max 0, solo + teto] --> PISO
    PISO{Pisos de rajada prevista\nmtb_regras_previsao} -->|≥ 50 km/h| P50[risco ≥ 4]
    PISO -->|40–50 km/h| P40[risco ≥ 2]
    PISO -->|< 40| CLASS
    P50 --> CLASS
    P40 --> CLASS
    CLASS{risco} -->|≤ 1| LIB[DROP LIBERADO]
    CLASS -->|2–3| ALE[Veja os alertas]
    CLASS -->|≥ 4| ESP[MELHOR ESPERAR]
    LIB & ALE & ESP --> O1
    O1[override das 12h, nos veredictos de 12h e 48h\nnivel_previsao_12h, a mesma regra do Hourly\n> 20 mm, ≥ 10 mm em 3h ou rajada ≥ 50 → ESPERAR\n> 3 mm, bloco de 6h > 3, ≥ 3 mm em 3h ou rajada ≥ 40 → alerta\nnão mexe na aderência; BAIXA fica como está] --> O2
    O2[override de vento D+1..D+3\n≥ 50 km/h → ESPERAR · 40–50 → alerta] --> O3
    O3[relatos das últimas 24h\nseco −1 · baixa +1 · lama +2, teto +2, só piora\nESPERAR com risco > veredicto_limiares 1, hoje 3\nlama → aderência BAIXA e ESPERAR] --> EXIB
    EXIB([Exibido: pior entre 12h e 48h\nfechada pelos riders vence\nHourly só piora o 12h])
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
    LAG{OW day_summary sem previsão de hoje\n× chuva_penetracao > OM + 1.0?} -->|Sim| CONF
    CONF{Confirmado?\nMETAR sem chuva descarta\nMETAR com chuva confirma\nsenão histórico horário ≥ 0.2 mm\nteto 4× sem METAR} -->|Sim| ADD[ef += diferença × 0.9]
    CONF -->|Não, lag descartado| RES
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
    DISP --> DICA[dica do app, 1 consulta por rodada\npostada hoje ou próxima do rodízio\ninterruptor dica_no_report; falha = sem dica]
    DICA --> Q[profiles com receber_email = true e e-mail]
    Q --> FAV{Tem favoritas?} -->|Não| SKIP[pula]
    FAV -->|Sim| MONTA[mtb_email_html.py\nmesma regra do app: pior 12h/48h,\nfechada vence, solo com drift,\nalertas de calor e fogo,\ndica do app no fim]
    MONTA --> API[/api/send-email\nHTML + texto puro para agentes de IA]
    API --> RESEND{Resend ok?}
    RESEND -->|Sim| OK([enviado])
    RESEND -->|429 / 5xx / sem resposta
ou cota do dia > 200| BREVO[Brevo] --> OK
```

Opt-out no card "Report por e-mail" da aba Conta (`/perfil?aba=report`). Não remover (LGPD).

A dica do app (28/12/2026) vai no fim do mesmo e-mail, no bloco "=== DICA DO APP ===", para os agentes de IA
de `/agentes` ajudarem o usuário a usar o app. É a mesma dica do feed e do Instagram; não há e-mail separado.

---

## 9. Alertas de calor e fogo

```mermaid
flowchart TD
    START([Fim do pipeline e de cada Hourly]) --> FF{ff.ligado alertas_risco?}
    FF -->|Não| END0([sai])
    FF -->|Sim| TR[Trilhas monitoradas]
    TR --> FOGO[Focos de satélite das últimas 24h\nINPE Queimadas → NASA FIRMS\nsó até 5 km (região 5–15 km saiu em 29/12/2026)]
    TR --> CALOR[Calor hoje/amanhã/depois, 6h–20h\num ponto por grupo de clima, pontos_de_calor\nOpen-Meteo → WeatherAPI\nextremo: sensação ≥ 40 ou máx ≥ 37\nforte: sensação ≥ 37 ou máx ≥ 34]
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
    FF -->|Sim| GR[Trilhas sem favorito\nmesmo grupo de clima por distância\nque o pipeline, local_key]
    GR --> REF{Trilha monitorada no mesmo grupo\ncom report de hoje?}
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
