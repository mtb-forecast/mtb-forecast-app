// Helpers puros do CondicaoCard (sem React) — cálculo de solo com drift, cores e formatação.
import type { Condicao } from '@/lib/types'

export const TZ = 'America/Sao_Paulo'

// Minuto do dia (0-1439) no horário de Brasília, independente do fuso do dispositivo/navegador.
export function nowMinBRT(): number {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: TZ, hour: '2-digit', minute: '2-digit', hour12: false,
  }).formatToParts(new Date())
  const h = Number(parts.find(p => p.type === 'hour')?.value ?? 0)
  const m = Number(parts.find(p => p.type === 'minute')?.value ?? 0)
  return h * 60 + m
}

export function verdictBorderColor(v: string): string {
  if (v.trim() === 'DROP LIBERADO') return '#22C55E'
  if (v.includes('MELHOR ESPERAR')) return '#EF4444'
  return '#F59E0B'
}

export function aderSev(s: string | null | undefined): number {
  return ({ 'SECO': 0, 'GRIP PERFEITO': 1, 'BOA ADERÊNCIA - ÚMIDO': 2, 'BAIXA ADERÊNCIA': 3 } as Record<string, number>)[s ?? ''] ?? 0
}

// Fração da chuva que chega ao solo sob a mata (condicoes.dados_json.chuva_penetracao).
// A chuva prevista dos blocos é chuva de céu; o acumulo_ef é chuva de solo. Somar as duas
// cruas inflava o prazo até o grip em mata fechada (CLAUDE.md, invariante 2).
// Sem o dado (report antigo), 1 = comportamento anterior.
export function chuvaPenetracao(condicao: Pick<Condicao, 'dados_json'>): number {
  let d: unknown = condicao.dados_json
  if (typeof d === 'string') {
    try { d = JSON.parse(d) } catch { return 1 }
  }
  const v = (d as { chuva_penetracao?: unknown } | null)?.chuva_penetracao
  return typeof v === 'number' && v > 0 && v <= 1 ? v : 1
}

// Drift do acúmulo efetivo desde gerado_em — nunca exibir condicoes.acumulo_ef bruto (CLAUDE.md).
export function recalcularSolo(condicao: Condicao) {
  const agora    = new Date()
  const geradoEm = new Date(condicao.gerado_em)
  if (isNaN(geradoEm.getTime())) {
    return { driftHoras: 0, acumuloAgora: 0, ultimaChuvaH: condicao.ultima_chuva_h ?? 0, horasParaGrip: 0, temChuvaFutura: false, trilhaSecaEmAgora: 0 }
  }
  const driftHoras  = (agora.getTime() - geradoEm.getTime()) / 3600000
  const meiaVida    = condicao.meia_vida_h ?? 24
  const acumuloBase = condicao.acumulo_ef ?? 0
  const GRIP_THRESHOLD = condicao.grip_threshold_ef ?? 3.0
  const penetracao = chuvaPenetracao(condicao)

  const acumuloAgora = acumuloBase * Math.pow(0.5, driftHoras / meiaVida)
  const trilhaSecaEmAgora = acumuloAgora > GRIP_THRESHOLD
    ? Math.max(0, Math.round(meiaVida * Math.log2(acumuloAgora / GRIP_THRESHOLD) * 10) / 10)
    : 0

  // Option C: step through future blocks sequentially to find last rainy block peak
  let lastRainEndH: number | null = null
  let peakAtLastRainEnd = 0
  let prevH   = 0
  let prevAcc = acumuloAgora

  for (const bloco of (condicao.previsao_24h ?? [])) {
    const horaInicio = parseInt(bloco.label.split('h')[0])
    const horaBloco  = new Date(geradoEm)
    horaBloco.setHours(horaInicio, 0, 0, 0)
    if (horaBloco <= agora) continue

    const h        = (horaBloco.getTime() - agora.getTime()) / 3600000
    const accStart = prevAcc * Math.pow(0.5, (h - prevH) / meiaVida)
    const accAfter = accStart + bloco.rain_mm * penetracao

    if (bloco.rain_mm > 0.5) {
      lastRainEndH      = h + 6
      peakAtLastRainEnd = accAfter * Math.pow(0.5, 6 / meiaVida)
    }

    prevH   = h
    prevAcc = accAfter
  }

  const temChuvaFutura = lastRainEndH !== null && peakAtLastRainEnd > GRIP_THRESHOLD
  const horasParaGrip  = temChuvaFutura
    ? Math.round(meiaVida * Math.log2(peakAtLastRainEnd / GRIP_THRESHOLD) * 10) / 10
    : trilhaSecaEmAgora

  return {
    driftHoras:       Math.round(driftHoras * 10) / 10,
    acumuloAgora:     Math.round(acumuloAgora * 10) / 10,
    ultimaChuvaH:     Math.round(((condicao.ultima_chuva_h ?? 0) + driftHoras) * 10) / 10,
    horasParaGrip,
    temChuvaFutura,
    trilhaSecaEmAgora,
  }
}

export function barZone(aderencia: string): number {
  if (aderencia === 'SECO')                  return 100
  if (aderencia === 'GRIP PERFEITO')         return 80
  if (aderencia === 'BOA ADERÊNCIA - ÚMIDO') return 62
  if (aderencia === 'BAIXA ADERÊNCIA')       return 15
  return 0
}

export function zoneColor(zone: number): string {
  if (zone >= 100) return '#A16207'  // amarelo — SECO
  if (zone >= 80)  return '#15803D'  // verde   — GRIP PERFEITO
  if (zone >= 62)  return '#4D7C0F'  // lima    — BOA ADERÊNCIA - ÚMIDO
  if (zone >= 15)  return '#C2410C'  // laranja — reserva / sem uso
  return '#B91C1C'                   // vermelho — BAIXA ADERÊNCIA
}

export function fmtH(h: number): string {
  if (h < 24) return `~${Math.round(h)}h restantes`
  const dias = Math.floor(h / 24); const hrs = Math.round(h % 24)
  return `~${dias}d ${hrs}h restantes`
}

export function fmtHAposChuva(h: number): string {
  if (h < 24) return `~${Math.round(h)}h após chuva`
  const dias = Math.floor(h / 24); const hrs = Math.round(h % 24)
  return hrs > 0 ? `~${dias}d ${hrs}h após chuva` : `~${dias}d após chuva`
}

// ── Estilos compartilhados entre as seções ────────────────────────────────────

// Rótulo de seção no padrão dos cards novos (DM Mono, oliva claro)
export const SEC: React.CSSProperties = {
  fontFamily: 'var(--font-dm-mono)', fontSize: 10, color: '#9AA093', textTransform: 'uppercase',
  letterSpacing: '1.2px', fontWeight: 500,
}

export const DIV: React.CSSProperties = { borderTop: '1px solid rgba(0,0,0,.06)' }

// Cartão de seção da página /trilhas/[id] (condição, previsão, dias, luz, mapa, avaliações).
export const CARD: React.CSSProperties = {
  background: '#FFFFFF', borderRadius: 18, border: '1px solid rgba(0,0,0,.07)',
  boxShadow: '0 2px 10px rgba(0,0,0,.05)',
}

export type TablerIcon = React.ComponentType<{ size?: number | string; style?: React.CSSProperties; className?: string }>
