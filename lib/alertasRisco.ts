import type { SupabaseClient } from '@supabase/supabase-js'

// Alertas de calor extremo e de fogo perto da trilha (tabela alertas_trilha, 26/12/2026).
// Gravados por scripts/alertas_risco.py depois do pipeline e do Hourly, só para trilhas
// monitoradas (com favorito). `chip`, `titulo` e `texto` vêm prontos do script: o card, a
// página, o popup do mapa, o feed, o e-mail e o Story mostram o mesmo texto.
// Só aviso: não muda status, cor nem ordem dos cards.

export type TipoAlertaRisco = 'calor' | 'incendio'
export type NivelAlertaRisco = 'forte' | 'extremo' | 'regiao' | 'perto'

export type FocoAlerta = { lat: number; lon: number; km: number; rumo: number; horas: number }
export type DadosAlertaRisco = {
  // incêndio
  focos?: FocoAlerta[]
  km_mais_perto?: number
  risco?: string | null
  dias_sem_chuva?: number | null
  // calor
  data?: string
  dia?: string
  sens_max?: number | null
  temp_max?: number | null
  uv_max?: number | null
  horas?: { h: number; sens: number | null }[]
  fonte?: string
}

export type AlertaRisco = {
  trilha_id: string
  tipo: TipoAlertaRisco
  nivel: NivelAlertaRisco
  titulo: string
  chip: string
  texto: string
  dados: DadosAlertaRisco
  valido_ate: string
  atualizado_em: string
}

export const CAMPOS_ALERTA = 'trilha_id, tipo, nivel, titulo, chip, texto, dados, valido_ate, atualizado_em'

// Cores por nível. Fogo perto = vermelho; focos na região = cinza de fumaça;
// calor extremo = laranja; calor forte = âmbar (o mesmo do "+X mm desde o report").
export const ESTILO_ALERTA: Record<NivelAlertaRisco, {
  chipFundo: string; chipTexto: string; fundo: string; borda: string; titulo: string; texto: string; icone: string
}> = {
  perto:   { chipFundo: 'rgba(220,38,38,.11)', chipTexto: '#B91C1C', fundo: '#FEF2F2', borda: '#FECACA', titulo: '#991B1B', texto: '#7F1D1D', icone: '#DC2626' },
  regiao:  { chipFundo: '#EFEDEA', chipTexto: '#57534E', fundo: '#FAFAF9', borda: '#E7E5E4', titulo: '#44403C', texto: '#57534E', icone: '#78716C' },
  extremo: { chipFundo: 'rgba(234,88,12,.13)', chipTexto: '#C2410C', fundo: '#FFF7ED', borda: '#FED7AA', titulo: '#9A3412', texto: '#7C2D12', icone: '#EA580C' },
  forte:   { chipFundo: 'rgba(245,158,11,.13)', chipTexto: '#B45309', fundo: '#FFFBEB', borda: '#FDE68A', titulo: '#92400E', texto: '#78350F', icone: '#D97706' },
}

// Fogo perto primeiro; depois calor extremo, focos na região, calor forte.
const ORDEM: Record<NivelAlertaRisco, number> = { perto: 0, extremo: 1, regiao: 2, forte: 3 }

export function ordenarAlertas(lista: AlertaRisco[]): AlertaRisco[] {
  return [...lista].sort((a, b) => ORDEM[a.nivel] - ORDEM[b.nivel])
}

// Só os vigentes (o script apaga os vencidos, mas o app não depende disso).
export function alertasVigentes(lista: AlertaRisco[], agora: number = Date.now()): AlertaRisco[] {
  return ordenarAlertas(lista.filter(a => Date.parse(a.valido_ate) > agora))
}

export function agruparPorTrilha(lista: AlertaRisco[]): Record<string, AlertaRisco[]> {
  const out: Record<string, AlertaRisco[]> = {}
  for (const a of alertasVigentes(lista)) (out[a.trilha_id] ??= []).push(a)
  return out
}

// { trilhaId: alertas vigentes } para um conjunto de trilhas. Falha = objeto vazio (sem aviso, nunca erro).
export async function buscarAlertasRisco(sb: SupabaseClient, ids: string[]): Promise<Record<string, AlertaRisco[]>> {
  const unicos = Array.from(new Set(ids.filter(Boolean)))
  if (!unicos.length) return {}
  const todos: AlertaRisco[] = []
  try {
    for (let i = 0; i < unicos.length; i += 200) {
      const { data, error } = await sb
        .from('alertas_trilha')
        .select(CAMPOS_ALERTA)
        .in('trilha_id', unicos.slice(i, i + 200))
        .gt('valido_ate', new Date().toISOString())
      if (error) return {}
      todos.push(...((data ?? []) as AlertaRisco[]))
    }
  } catch {
    return {}
  }
  return agruparPorTrilha(todos)
}

// Título do evento do feed: o script guarda o nível em feed_eventos.veredicto.
export function tituloEventoAlerta(tipo: string, nivel: string | null | undefined): string {
  if (tipo === 'alerta_incendio') return nivel === 'regiao' ? 'Focos de fogo na região' : 'Fogo perto da trilha'
  return nivel === 'forte' ? 'Calor forte' : 'Calor extremo'
}

export function nivelEventoAlerta(tipo: string, nivel: string | null | undefined): NivelAlertaRisco {
  if (tipo === 'alerta_incendio') return nivel === 'regiao' ? 'regiao' : 'perto'
  return nivel === 'forte' ? 'forte' : 'extremo'
}
