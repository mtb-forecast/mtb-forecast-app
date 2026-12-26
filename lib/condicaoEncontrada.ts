// Condição do solo que o rider encontrou (observacoes_trilha.condicao_encontrada).
// Os rótulos são os mesmos do card, do Story e do e-mail (SOLO_CURTO em
// components/CardTrilhaAgora.tsx), para o rider escolher com as palavras que o app usa.
// Os slugs não mudam: o CHECK da coluna e ajustar_por_observacoes() (mtb-forecast.py) usam
// seco/grip/boa/baixa/lama. "lama" vale como baixa aderência no pipeline.
export const CONDICOES_ENCONTRADAS = [
  { value: 'seco',  label: 'Solo seco',     bg: '#e0f2fe', color: '#0369a1' },
  { value: 'grip',  label: 'Grip perfeito', bg: '#dcfce7', color: '#166534' },
  { value: 'boa',   label: 'Solo úmido',    bg: '#d1fae5', color: '#065f46' },
  { value: 'baixa', label: 'Escorregadio',  bg: '#fef9c3', color: '#854d0e' },
  { value: 'lama',  label: 'Lama / barro',  bg: '#fee2e2', color: '#991b1b' },
] as const

export type CondicaoEncontrada = typeof CONDICOES_ENCONTRADAS[number]

export function condicaoEncontradaLabel(value: string | null | undefined): CondicaoEncontrada | null {
  return CONDICOES_ENCONTRADAS.find(c => c.value === value) ?? null
}
