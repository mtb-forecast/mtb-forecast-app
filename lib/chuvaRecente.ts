// Chuva que caiu DEPOIS do último report do pipeline (condicoes.gerado_em), para avisar
// nos cards que o solo pode estar mais úmido do que o status indica. O modelo de solo só
// absorve essa chuva na próxima rodada completa (06h todo dia, 12h sex–dom); o job de
// previsão (a cada 4h) não toca no histórico.
//
// Mesma regra do aviso da página da trilha (components/condicao/useClimaAoVivo.ts): soma a
// precipitação horária do Open-Meteo (reserva: WeatherAPI via /api/clima) com horário > gerado_em e <= agora; avisa a partir de
// CHUVA_RECENTE_MIN_MM. Aqui em lote: UMA requisição multi-coordenada para todos os cards.
// Só exibição — não muda status, cor nem ordem dos cards.

import { buscarOpenMeteo } from './clima/openMeteo'

export const CHUVA_RECENTE_MIN_MM = 0.5

// Report mais antigo que isso não ganha aviso (a página já está desatualizada de qualquer forma
// e a consulta ficaria longa).
const MAX_HORAS = 72
// Coordenadas por requisição (a URL cresce ~20 caracteres por ponto).
const LOTE = 100

export type PontoChuva = { id: string; lat: number; lon: number; geradoEm: string }

type RespostaOM = { hourly?: { time?: string[]; precipitation?: (number | null)[] } }

// Horários do OM vêm em BRT sem fuso (timezone=America/Sao_Paulo, UTC-3 sem horário de verão).
function horaBrt(t: string): number {
  return Date.parse(`${t}:00.000-03:00`)
}

export function somarChuvaDesde(
  times: string[], precips: (number | null)[], geradoEm: number, agora: number,
): number {
  let soma = 0
  for (let i = 0; i < times.length; i++) {
    const t = horaBrt(times[i])
    if (t > geradoEm && t <= agora) soma += Number(precips[i]) || 0
  }
  return Math.round(soma * 10) / 10
}

// Agrupa pontos pela coordenada (~1 km) — trilhas vizinhas compartilham a mesma consulta.
export function agruparPontos(pontos: PontoChuva[], agora: number) {
  const grupos = new Map<string, { lat: number; lon: number; pontos: { id: string; gerado: number }[] }>()
  for (const p of pontos) {
    const gerado = Date.parse(p.geradoEm)
    if (!Number.isFinite(p.lat) || !Number.isFinite(p.lon) || !Number.isFinite(gerado)) continue
    const horas = (agora - gerado) / 3_600_000
    if (horas <= 0 || horas > MAX_HORAS) continue
    const chave = `${p.lat.toFixed(2)},${p.lon.toFixed(2)}`
    const g = grupos.get(chave) ?? { lat: Number(p.lat.toFixed(2)), lon: Number(p.lon.toFixed(2)), pontos: [] }
    g.pontos.push({ id: p.id, gerado })
    grupos.set(chave, g)
  }
  return [...grupos.values()]
}

export function paramsChuvaRecente(lats: number[], lons: number[], pastHours: number) {
  return {
    latitude: lats.join(','), longitude: lons.join(','),
    hourly: 'precipitation', past_hours: pastHours, forecast_hours: 1,
    timezone: 'America/Sao_Paulo',
  }
}

// Devolve { trilhaId: mm desde o report }. Falha de rede = objeto vazio (sem aviso, nunca erro).
export async function buscarChuvaRecente(
  pontos: PontoChuva[], agora: number = Date.now(), signal?: AbortSignal,
): Promise<Record<string, number>> {
  const grupos = agruparPontos(pontos, agora)
  const resultado: Record<string, number> = {}
  for (let i = 0; i < grupos.length; i += LOTE) {
    const lote = grupos.slice(i, i + LOTE)
    const maisAntigo = Math.min(...lote.flatMap(g => g.pontos.map(p => p.gerado)))
    const pastHours = Math.min(MAX_HORAS, Math.ceil((agora - maisAntigo) / 3_600_000) + 1)
    try {
      // Open-Meteo e, no primeiro erro, a reserva (WeatherAPI via /api/clima)
      const corpo = await buscarOpenMeteo(paramsChuvaRecente(lote.map(g => g.lat), lote.map(g => g.lon), pastHours), signal)
      // 1 coordenada → objeto; várias → array (mesma regra do batch do pipeline)
      const itens: RespostaOM[] = Array.isArray(corpo) ? corpo : [corpo]
      lote.forEach((g, j) => {
        const times = itens[j]?.hourly?.time ?? []
        const precips = itens[j]?.hourly?.precipitation ?? []
        for (const p of g.pontos) resultado[p.id] = somarChuvaDesde(times, precips, p.gerado, agora)
      })
    } catch {
      // sem aviso
    }
  }
  return resultado
}

export function formatarChuvaRecente(mm: number): string {
  return mm < 10 ? mm.toFixed(1) : String(Math.round(mm))
}
