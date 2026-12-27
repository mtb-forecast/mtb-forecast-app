# Agenda dos workflows (27/12/2026)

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
`instagram-dica.yml` e o `noticia-externa.yml` (este dispara o `reels-clima-extremo.yml`). Dica, notícia
externa e Reels conferem se já postaram hoje (00h BRT) e só a primeira execução automática do dia posta.
O e-mail (`mtb-email.yml`) é disparado pelo próprio pipeline.

## Demais workflows

| Workflow | Quando | Disparo |
|---|---|---|
| `mtb-forecast-hourly.yml` | 02h, 06h, 10h, 14h, 18h e 22h BRT (desde 27/12/2026) | cron-job.org (`0 2,6,10,14,18,22 * * *`) |
| `check-apis.yml` | 06h BRT | cron-job.org |
| `instagram-dica.yml` | depois do pipeline completo (1 por dia) | `workflow_run`; schedule nativo 06h30 (`30 9 * * *` UTC) como reserva |
| `noticia-externa.yml` | depois do pipeline completo (1 por dia) | `workflow_run`; schedule nativo 07h (`0 10 * * *` UTC) como reserva |
| `reels-clima-extremo.yml` | depois da notícia externa (1 por dia) | `workflow_run`; schedule nativo 07h20 (`20 10 * * *` UTC) como reserva |
| `refresh-instagram-token.yml` | segunda, 07h BRT | schedule nativo (`0 10 * * 1` UTC) |
| `provas-instagram.yml` | 08h BRT (contagem às segundas) | cron-job.org; schedule nativo 08h10 (`10 11 * * *` UTC) como reserva |
| `instagram-post.yml` | depois do pipeline completo | `workflow_run` (ou manual, com `so_mapa`/região) |
| `noticia-clima.yml` | depois do pipeline completo, se verde | `workflow_run` |
| `mtb-email.yml` | depois do pipeline completo | `workflow_dispatch` |
| `mtb-forecast-parcial.yml` | manual | `workflow_dispatch` |

## Cota do OpenWeather (1.000 chamadas por dia UTC)

Pipeline ≈ 124 por rodada; Hourly ≈ 54 por rodada (só grupos com trilha favoritada, `grupos_com_favorito`),
nas 6 horas de `OWM_HORAS_BRT` ≈ 325/dia. Total ≈ 450/dia (seg–qui) e ≈ 570/dia (sex–dom). Se a leitura dos
favoritos falhar, o Hourly consulta todos os grupos (≈ 694/818). Rodada nova com OWM exige refazer a conta
(ver CLAUDE.md).
Não agendar rodada com OWM logo depois da meia-noite UTC: a cota não zera exatamente às 00h.
