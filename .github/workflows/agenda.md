# Agenda dos workflows (revisada em 27/12/2026)

O schedule nativo do GitHub Actions descartava ~80% dos ticks. Desde 23/12/2026, os workflows
principais rodam pelo **cron-job.org** (fuso America/Sao_Paulo), que chama `workflow_dispatch`
com o `GH_DISPATCH_TOKEN`. Mudou um horário lá → atualizar este arquivo e `lib/schedule.ts`
(`REPORT_SCHEDULE`, usado na tela do report por e-mail).

## Pipeline completo (`mtb-forecast-workflow.yml`), via cron-job.org

| Horário BRT | Seg | Ter | Qua | Qui | Sex | Sáb | Dom |
|---|---|---|---|---|---|---|---|
| 06h | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 12h | — | — | — | — | ✓ | ✓ | ✓ |

As rodadas de 16h e 20h foram desligadas em dez/2026. Ao terminar, o pipeline dispara por
`workflow_run` o `instagram-post.yml` (Story de condição + Story do mapa), o `noticia-clima.yml`, o
`instagram-dica.yml` e o `noticia-externa.yml`. Dica e notícia
externa conferem se já postaram hoje (00h BRT) e só a primeira execução automática do dia posta.
O e-mail (`mtb-email.yml`) é disparado pelo próprio pipeline.

## Hourly (`mtb-forecast-hourly.yml`), via cron-job.org

| Horário BRT | 02h | 06h | 10h | 14h | 18h | 22h |
|---|---|---|---|---|---|---|
| Todo dia | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| OWM (`OWM_HORAS_BRT`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ (01h UTC, conta no dia UTC seguinte) |

cron-job.org `0 2,6,10,14,18,22 * * *` desde 27/12/2026 (de 24 a 27/12 era a cada 4h a partir de 00h; antes, de
hora em hora). `OWM_HORAS_BRT` (padrão `2,6,10,14,18,22` no `mtb-forecast-only.py`) tem que ter as mesmas horas
do cron: rodada fora dessas horas usa só o Open-Meteo, e se nenhuma coincidir o OWM nunca é usado. Job de 10 min,
sem `concurrency` e sem schedule nativo de reserva.

Passos do job, cada um com `if: !cancelled()` (um passo que falha não impede os seguintes, mas deixa o job vermelho):

1. `mtb-forecast-only.py`: grupos de clima por distância com todas as trilhas aprovadas; Open-Meteo em lote no
   ponto de cada grupo (WeatherAPI nos grupos sem resposta); OWM só nos grupos com favorita e só nas horas de
   `OWM_HORAS_BRT`. Grava as colunas de previsão de todas as trilhas e só piora o `veredicto_12h`. Dia D+1..D+3
   que faltar (com a WeatherAPI, o D+3) vem do MET Norway (grátis, sem chave), 1 consulta por grupo, só quando o
   Open-Meteo falha; o primeiro erro o desliga. Grupo sem nenhuma fonte = exit 1. Fluxo completo no 2c de `docs/fluxos.md`.
2. `scripts/clima_sem_favorito.py`: última chuva, chuva de ontem e hoje e previsão de 24h das trilhas sem favorito.
3. `scripts/alertas_risco.py`: fogo (INPE → NASA FIRMS) e calor (um ponto por grupo de clima).
4. `scripts/post_instagram_alertas.py`: Stories de alerta novo ou que piorou.

Nenhum passo do Hourly gasta OWM além do 1º: são 33 grupos com favorita × 6 rodadas = 198 consultas por dia
(conta abaixo).

## Demais workflows

| Workflow | Quando | Disparo |
|---|---|---|
| `mtb-forecast-hourly.yml` | 02h, 06h, 10h, 14h, 18h e 22h BRT (desde 27/12/2026) | cron-job.org (`0 2,6,10,14,18,22 * * *`) |
| `check-apis.yml` | 06h BRT | cron-job.org |
| `auditoria-diaria.yml` | 09h BRT | cron-job.org (sem reserva nativa: mandaria 2 e-mails) |
| `instagram-dica.yml` | depois do pipeline completo (1 por dia) | `workflow_run`; schedule nativo 06h30 (`30 9 * * *` UTC) como reserva |
| `noticia-externa.yml` | depois do pipeline completo (1 por dia) | `workflow_run`; schedule nativo 07h (`0 10 * * *` UTC) como reserva |
| `refresh-instagram-token.yml` | segunda, 07h BRT | schedule nativo (`0 10 * * 1` UTC) |
| `provas-instagram.yml` | 08h BRT (contagem às segundas) | cron-job.org; schedule nativo 08h10 (`10 11 * * *` UTC) como reserva |
| `instagram-post.yml` | depois do pipeline completo | `workflow_run` (ou manual, com `so_mapa`/região) |
| `noticia-clima.yml` | depois do pipeline completo, se verde | `workflow_run` |
| `mtb-email.yml` | depois do pipeline completo | `workflow_dispatch` |
| `mtb-forecast-parcial.yml` | manual | `workflow_dispatch` |
| `testes.yml` | em cada PR e em cada push no `develop` | `pull_request` / `push` (não é agendado) |

## Linha do tempo de um dia (BRT)

| Hora | Seg–Qui | Sex–Dom | Disparo |
|---|---|---|---|
| 02h | Hourly | Hourly | cron-job.org |
| 06h | Pipeline completo, Hourly e check de APIs, em paralelo | idem | cron-job.org |
| logo depois do pipeline | e-mail, Story de condição + mapa, notícia climática (se verde), dica, notícia externa | idem | `workflow_dispatch` pelo script / `workflow_run` |
| 06h30 · 07h | reserva da dica e da notícia externa (só postam se a cadeia não postou) | idem | schedule nativo |
| 07h (seg) | renovação do token do Instagram | — | schedule nativo |
| 08h | Stories das provas (contagem só às segundas) | idem | cron-job.org; reserva nativa 08h10 |
| 10h | Hourly | Hourly | cron-job.org |
| 12h | — | Pipeline completo (+ a mesma cadeia; dica e notícia externa não repetem) | cron-job.org |
| 14h · 18h · 22h | Hourly | Hourly | cron-job.org |

Às 06h o pipeline, o Hourly e o check de APIs rodam ao mesmo tempo: não há `concurrency` entre o pipeline e o
Hourly. O Hourly só grava as colunas de previsão e só piora o `veredicto_12h`; o pipeline reescreve a linha
inteira de `condicoes`. Só os jobs de post (dica, notícia externa, provas) e o check têm `concurrency`
próprio, para não rodarem duas vezes em paralelo.

## O que cada rodada faz

| Workflow | Passos |
|---|---|
| `mtb-forecast-workflow.yml` | `mtb-forecast.py` (modelo de solo e veredicto das trilhas com favorito, pump tracks, dispara o e-mail) → `agregar_trilhas_compostas.py` → `alertas_risco.py` → `clima_sem_favorito.py` (os dois últimos com `continue-on-error`) |
| `mtb-forecast-hourly.yml` | `mtb-forecast-only.py` (previsão de todas as trilhas, só piora o 12h) → `clima_sem_favorito.py` → `alertas_risco.py` → `post_instagram_alertas.py` |
| `mtb-forecast-parcial.yml` | Pipeline completo só de um estado (`MTB_ESTADO`) ou de uma trilha (`TRILHA_DEBUG`), sem pump tracks, + compostas. Exige estado ou trilha |
| `check-apis.yml` | `check_apis.py` (APIs, cotas, modelos de IA, token do Instagram) → e-mail de status aos admins em toda rodada |
| `provas-instagram.yml` | `post_instagram_provas.py`; rodar de novo no mesmo dia só publica o que faltou |

## Ao mudar um horário

1. Ajustar no cron-job.org (fuso America/Sao_Paulo).
2. Atualizar este arquivo, o comentário no topo do workflow e a tabela "Agenda" do README.
3. Pipeline completo: `lib/schedule.ts` (`REPORT_SCHEDULE`, mostrado na tela do report por e-mail).
4. Hourly: `OWM_HORAS_BRT` com as mesmas horas do cron, senão nenhuma rodada usa o OWM.
5. Rodada nova com OWM: refazer a conta da cota abaixo.

## Cota do OpenWeather (1.000 chamadas por dia UTC)

A unidade da conta é o **grupo de clima** (`mtb_grupo_clima.py`), não a trilha. Trilhas a até 2 km uma da outra
ficam no mesmo grupo, e um grupo com mais de 6 km de ponta a ponta é dividido. Cada grupo tem um ponto de previsão,
o centro do grupo, e as consultas de tempo saem dele uma vez por grupo. O pipeline, o Hourly, o
`clima_sem_favorito.py` e o calor do `alertas_risco.py` usam os mesmos grupos, montados sempre com todas as
trilhas aprovadas. Só os grupos com trilha favoritada gastam OWM; os outros usam o Open-Meteo.

Em 27/12/2026: 165 trilhas, 102 grupos de clima, 33 com trilha favoritada, 19 pump tracks.

| Consumidor | Conta | Por dia |
|---|---|---|
| Pipeline completo | grupos com favorita × 3 (1 onecall + 2 day_summary, em cache por `local_key`) + 1 onecall por pump track = 33 × 3 + 19 = 118 por rodada | 118 (seg–qui) · 236 (sex–dom) |
| Hourly | 33 grupos × 1 onecall (`grupos_com_favorito`), só nas 6 horas de `OWM_HORAS_BRT` | 198 |
| Check de APIs | 1 onecall + 1 day_summary | 2 |
| **Total** | | **≈ 318 (seg–qui) · ≈ 436 (sex–dom)** |

Medido no `api_usage_log` em 26 e 27/12/2026, antes do grupo por distância (34 grupos): pipeline 121 por rodada
(53 onecall + 68 day_summary) e Hourly 34 por rodada. Se a leitura dos favoritos falhar, o Hourly consulta os 102
grupos (612/dia): ≈ 732/850. Grupo novo com favorita, rodada extra ou horário novo exigem refazer a conta
(ver CLAUDE.md). Rodada manual do pipeline: +118; parcial: 3 × grupos com favorita do recorte, sem pump tracks.
Favorita numa trilha de um grupo que ainda não tinha favorita soma 3 por rodada do pipeline e 6 por dia no
Hourly (cerca de +9 a +12 por dia). Favorita num grupo que já tinha não muda nada. Trilha nova a até 2 km de
outra entra no grupo dela e também não muda a conta. Para recontar os grupos com favorita, rodar
`agrupar` do `mtb_grupo_clima.py` com as coordenadas de todas as trilhas aprovadas, ou contar as
linhas `[fonte] <grupo>: owm` no log de uma rodada do Hourly num horário de `OWM_HORAS_BRT` (o log tem uma linha
por grupo, e só os grupos com favorita saem com `owm`).
Não agendar rodada com OWM logo depois da meia-noite UTC: a cota não zera exatamente às 00h.
