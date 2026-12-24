// Mirrors os jobs do cron-job.org que disparam mtb-forecast-workflow.yml via workflow_dispatch
// (ver project_github_actions_cron_instabilidade em memória do usuário — schedule nativo do
// GitHub Actions descartava ~80% dos ticks, migrado em 23/12/2026).
// Update this file whenever os horários no cron-job.org forem alterados.
//
//   cron: "0 6 * * *"      → 06h BRT — todos os dias
//   cron: "0 12 * * 5,6,0" → 12h BRT — Sex, Sáb, Dom
// As rodadas de 16h e 20h foram desligadas em dez/2026.

export const REPORT_SCHEDULE = [
  { hora: '06h', dias: 'Seg–Dom', cron: '0 6 * * *'      },
  { hora: '12h', dias: 'Sex–Dom', cron: '0 12 * * 5,6,0' },
] as const

// "06h e 12h"
export const HORARIOS_LABEL = (REPORT_SCHEDULE.map(s => s.hora) as string[])
  .reduce((acc, h, i, arr) => i === arr.length - 1 ? `${acc} e ${h}` : `${acc}, ${h}`)

// "Seg–Dom às 06h · Sex–Dom às 12h"
export const HORARIOS_DETALHE = REPORT_SCHEDULE
  .map(s => `${s.dias} às ${s.hora}`)
  .join(' · ')

// "06h (diário) e 12h (sex a dom)"
export const HORARIOS_RESUMO = '06h (diário) e 12h (sex a dom)'
