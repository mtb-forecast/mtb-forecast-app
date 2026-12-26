import type { Condicao } from '@/lib/types'

// Trilha sem favorito (26/12/2026): não passa pelo modelo de solo (o pipeline grava
// aderencia_status 'SEM FAVORITO'), mas tem clima. scripts/clima_sem_favorito.py grava o
// histórico (última chuva, chuva de ontem e hoje, temperatura) e a previsão de 24h; a
// previsão horária (blocos, D+1 a D+3) vem do Hourly. Na região de uma trilha monitorada
// os números são copiados do report dela; fora, vêm do Open-Meteo (reserva WeatherAPI).

export const STATUS_SEM_FAVORITO = 'SEM FAVORITO'

// Rótulo da trilha sem monitoramento nos cards, no popup e na legenda do /mapa e no hero da
// página (tom 'azul' do CardTrilhaAgora; 26/12/2026, pedido do usuário). O convite para
// favoritar fica dentro da página da trilha, não no card.
export const ROTULO_SO_CLIMA = 'Previsão climática'

export function semMonitoramento(c: Pick<Condicao, 'aderencia_status'> | null | undefined): boolean {
  return (c?.aderencia_status ?? '').trim() === STATUS_SEM_FAVORITO
}

export type ClimaSemFavorito = {
  origem: 'regiao' | 'api'
  fonte: string
  chuvaOntemHojeMm: number | null
  // Trilha monitorada cujo report foi copiado (só origem 'regiao')
  referencia: { trilha: string; reportEm: string } | null
}

// Lê dados_json.clima (string JSON ou objeto). null se a trilha ainda não recebeu clima.
export function lerClima(c: Pick<Condicao, 'dados_json'> | null | undefined): ClimaSemFavorito | null {
  let d: unknown = c?.dados_json
  if (typeof d === 'string') {
    try { d = JSON.parse(d) } catch { return null }
  }
  const clima = (d as { clima?: Record<string, unknown> } | null)?.clima
  if (!clima || typeof clima !== 'object') return null
  const ref = clima.referencia as { trilha?: string; report_em?: string } | undefined
  return {
    origem: clima.origem === 'regiao' ? 'regiao' : 'api',
    fonte: String(clima.fonte ?? ''),
    chuvaOntemHojeMm: typeof clima.chuva_ontem_hoje_mm === 'number' ? clima.chuva_ontem_hoje_mm : null,
    referencia: ref?.trilha && ref.report_em ? { trilha: ref.trilha, reportEm: ref.report_em } : null,
  }
}
