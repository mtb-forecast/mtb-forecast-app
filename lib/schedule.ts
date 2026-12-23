// Mirrors os jobs do cron-job.org que disparam mtb-forecast-workflow.yml via workflow_dispatch
// (ver project_github_actions_cron_instabilidade em memória do usuário — schedule nativo do
// GitHub Actions descartava ~80% dos ticks, migrado em 23/12/2026).
// Update this file whenever os horários no cron-job.org forem alterados.
//
//   cron: "0 6 * * *"      → 06h BRT — todos os dias; ver notif_horarios (CHECK
//                             constraint no banco + mtb_email_html.py) — não renomear a janela
//   cron: "0 16 * * *"     → 16h BRT — todos os dias (captura chuvas da tarde)
//   cron: "0 12 * * 5,6,0" → 12h BRT — Sex, Sáb, Dom
//   cron: "0 20 * * 5,6"   → 20h BRT — Sex e Sáb

export const REPORT_SCHEDULE = [
  { hora: '06h', dias: 'Seg–Dom', cron: '0 6 * * *'      },
  { hora: '12h', dias: 'Sex–Dom', cron: '0 12 * * 5,6,0' },
  { hora: '16h', dias: 'Seg–Dom', cron: '0 16 * * *'     },
  { hora: '20h', dias: 'Sex–Sáb', cron: '0 20 * * 5,6'   },
] as const

// "06h, 12h, 16h e 20h"
export const HORARIOS_LABEL = (REPORT_SCHEDULE.map(s => s.hora) as string[])
  .reduce((acc, h, i, arr) => i === arr.length - 1 ? `${acc} e ${h}` : `${acc}, ${h}`)

// "Seg–Dom às 06h · Sex–Dom às 12h · Seg–Dom às 16h · Sex–Sáb às 20h"
export const HORARIOS_DETALHE = REPORT_SCHEDULE
  .map(s => `${s.dias} às ${s.hora}`)
  .join(' · ')

// "06h e 16h (diário), 12h e 20h (fins de semana)"
export const HORARIOS_RESUMO = '06h e 16h (diário), 12h e 20h (fins de semana)'
