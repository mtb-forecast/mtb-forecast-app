# Agenda dos workflows (26/12/2026)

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
`workflow_run` o `instagram-post.yml` (Story de condição + Story do mapa) e o `noticia-clima.yml`.
O e-mail (`mtb-email.yml`) é disparado pelo próprio pipeline.

## Demais workflows

| Workflow | Quando | Disparo |
|---|---|---|
| `mtb-forecast-hourly.yml` | 00h, 04h, 08h, 12h, 16h e 20h BRT | cron-job.org (`0 */4 * * *`) |
| `check-apis.yml` | 06h BRT | cron-job.org |
| `instagram-dica.yml` | 06h30 BRT | schedule nativo (`30 9 * * *` UTC) |
| `noticia-externa.yml` | 07h BRT | schedule nativo (`0 10 * * *` UTC) |
| `reels-clima-extremo.yml` | 07h20 BRT | schedule nativo (`20 10 * * *` UTC) |
| `refresh-instagram-token.yml` | segunda, 07h BRT | schedule nativo (`0 10 * * 1` UTC) |
| `provas-instagram.yml` | 08h BRT (contagem às segundas) | cron-job.org; schedule nativo 08h10 (`10 11 * * *` UTC) como reserva |
| `instagram-post.yml` | depois do pipeline completo | `workflow_run` (ou manual, com `so_mapa`/região) |
| `noticia-clima.yml` | depois do pipeline completo, se verde | `workflow_run` |
| `mtb-email.yml` | depois do pipeline completo | `workflow_dispatch` |
| `mtb-forecast-parcial.yml` | manual | `workflow_dispatch` |

## Cota do OpenWeather (1.000 chamadas por dia UTC)

Pipeline ≈ 124 por rodada; Hourly ≈ 95 por rodada, só nas horas de `OWM_HORAS_BRT`. Total ≈ 694/dia
(seg–qui) e ≈ 818/dia (sex–dom). Rodada nova com OWM exige refazer a conta (ver CLAUDE.md).
Não agendar rodada com OWM logo depois da meia-noite UTC: a cota não zera exatamente às 00h.
