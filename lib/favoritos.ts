import { supabase } from '@/lib/supabase'

import { LIMITE_FAVORITAS } from '@/lib/limites'

export { LIMITE_FAVORITAS }

export type ResultadoFavoritar =
  | { ok: true }
  | { ok: false; motivo: 'limite'; total: number; precisa: number }
  | { ok: false; motivo: 'erro' }

function erroDeLimite(err: { message?: string } | null): boolean {
  return !!err?.message?.includes('LIMITE_FAVORITAS')
}

// Favoritar uma trilha composta (ver trilha_segmentos / CLAUDE.md) favorita
// automaticamente também os trechos componentes. Sem isso, os trechos nunca
// entram no filtro de favoritos que o pipeline usa pra decidir quais trilhas
// processar por completo (`ids_com_favorito` em mtb-forecast.py) -- ficariam
// com condição desatualizada mesmo fazendo parte de um percurso que o rider
// está acompanhando. Os trechos contam no limite: se não couberem todos, a
// composta não é favoritada (meio percurso monitorado engana o rider).
//
// Usar sempre esta função (nunca inserir direto em `favoritos`) pra manter
// esse comportamento consistente em toda a UI -- ver TrilhaAcoes,
// FavoritasGrid, MantenedorContent, TrailObservations e
// /trilhas/page.tsx. Em `motivo: 'limite'`, mostrar <AvisoLimiteFavoritas />.
export async function favoritarTrilha(userId: string, trilhaId: string): Promise<ResultadoFavoritar> {
  const [{ data: atuais }, { data: segmentos }] = await Promise.all([
    supabase.from('favoritos').select('trilha_id').eq('user_id', userId),
    supabase.from('trilha_segmentos').select('trilha_componente_id').eq('trilha_composta_id', trilhaId),
  ])

  const jaTem = new Set((atuais ?? []).map(f => f.trilha_id as string))
  if (jaTem.has(trilhaId)) return { ok: true }

  const trechosNovos = [...new Set((segmentos ?? []).map(s => s.trilha_componente_id as string))]
    .filter(id => id !== trilhaId && !jaTem.has(id))
  const precisa = 1 + trechosNovos.length
  if (jaTem.size + precisa > LIMITE_FAVORITAS) {
    return { ok: false, motivo: 'limite', total: jaTem.size, precisa }
  }

  const { error } = await supabase.from('favoritos').insert({ user_id: userId, trilha_id: trilhaId })
  if (error) {
    return erroDeLimite(error)
      ? { ok: false, motivo: 'limite', total: jaTem.size, precisa }
      : { ok: false, motivo: 'erro' }
  }

  if (trechosNovos.length > 0) {
    const rows = trechosNovos.map(id => ({ user_id: userId, trilha_id: id }))
    await supabase.from('favoritos').upsert(rows, { onConflict: 'user_id,trilha_id', ignoreDuplicates: true })
  }
  return { ok: true }
}

// Desfavoritar NÃO cascateia pros trechos -- eles podem estar favoritados
// por conta própria (pelo mesmo usuário, diretamente) ou fazer parte de
// outra trilha composta ainda favoritada.
export async function desfavoritarTrilha(userId: string, trilhaId: string): Promise<void> {
  await supabase.from('favoritos').delete().eq('user_id', userId).eq('trilha_id', trilhaId)
}
