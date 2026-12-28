// Escolha compartilhada entre veredicto_12h e veredicto (48h).
// Regra: mostra sempre o mais severo dos dois (EVITAR/ESPERAR > ALERTA > LIBERADO),
// nunca "prefira o 12h só porque existe" — ver CLAUDE.md, seção de prioridade de veredicto.
//
// A cor exibida é a do pipeline, sem camada extra no app (28/12/2026). Até então o app
// escalava DROP LIBERADO para "com alerta" quando havia algum sinal na tela (rajada prevista
// nas 24h, vento das últimas 48h, bloco de 6h com mais de 1 mm, piora do solo):
// `veredictoComAlerta`/`possuiAlertaVisivel`, removidos. O modelo já pesa esses sinais e,
// sozinhos, eles não bastam para tirar o verde. Continuam aparecendo como avisos no card e
// na lista de alertas, sem mudar a cor.
export function veredictoSeverity(v: string | null | undefined): number {
  if (!v) return -1
  const u = v.toUpperCase()
  if (u.includes('ESPERAR') || u.includes('EVITAR')) return 2
  if (u.includes('ALERTA')) return 1
  return 0
}

export function selecionarVeredicto(
  veredicto: string | null | undefined,
  veredicto12h: string | null | undefined
): string | null {
  const v48 = veredicto?.trim() || ''
  const v12 = veredicto12h?.trim() || ''
  if (!v12) return v48 || null
  if (!v48) return v12
  return veredictoSeverity(v12) >= veredictoSeverity(v48) ? v12 : v48
}
