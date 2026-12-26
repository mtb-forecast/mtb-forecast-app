import type { SupabaseClient } from '@supabase/supabase-js'
import type { FeedItem, FeedEvento, Observacao, FeedPerfilMini, NoticiaClima, NoticiaExterna, Dica } from './types'

const BRT_OFFSET_MS = 3 * 60 * 60 * 1000

// Kill switch da notícia climática (visão geral agregada, gerada por
// scripts/post_noticia_clima.py). Setar false aqui remove o card do feed do
// app instantaneamente, sem precisar desligar o workflow ou o script.
const NOTICIA_CLIMA_ATIVO = true

// Kill switch da notícia externa (busca real na web, gerada por
// scripts/post_noticia_externa.py). Independente do switch acima.
const NOTICIA_EXTERNA_ATIVA = true

// Kill switch das dicas (instagram_dicas) no feed do app — tabela originalmente
// só alimentava o rodízio de post diário no Instagram; conectada ao /feed também
// (09/09/2026), mostrando a "dica do dia" no dia em que o rodízio a postou
// (ultima_postagem), não em que ela foi cadastrada no banco.
const DICAS_FEED_ATIVO = true

export type FeedRange = { startUTC: string; endUTC: string }

// Brasil não observa horário de verão desde 2019 — BRT = UTC-3 fixo o ano todo.
export function brtDayRange(daysAgo: number): FeedRange {
  const nowBRT = new Date(Date.now() - BRT_OFFSET_MS)
  const y = nowBRT.getUTCFullYear()
  const m = nowBRT.getUTCMonth()
  const d = nowBRT.getUTCDate()
  const startOfTodayUTCms = Date.UTC(y, m, d) + BRT_OFFSET_MS // meia-noite BRT, em UTC
  const startMs = startOfTodayUTCms - daysAgo * 86_400_000
  const endMs = startMs + 86_400_000
  return { startUTC: new Date(startMs).toISOString(), endUTC: new Date(endMs).toISOString() }
}

export function brtDayLabel(daysAgo: number): string {
  if (daysAgo === 0) return 'Hoje'
  if (daysAgo === 1) return 'Ontem'
  const nowBRT = new Date(Date.now() - BRT_OFFSET_MS)
  const dateBRT = new Date(nowBRT.getTime() - daysAgo * 86_400_000)
  const dd = String(dateBRT.getUTCDate()).padStart(2, '0')
  const mm = String(dateBRT.getUTCMonth() + 1).padStart(2, '0')
  return `${dd}/${mm}`
}

export async function getFeedContext(sb: SupabaseClient, userId: string) {
  const [{ data: favRows }, { data: followingRows }] = await Promise.all([
    sb.from('favoritos').select('trilha_id').eq('user_id', userId),
    sb.from('seguidores').select('following_id').eq('follower_id', userId),
  ])

  const trilhaIds = (favRows ?? []).map((f: { trilha_id: string }) => f.trilha_id)
  const followingIds = (followingRows ?? []).map((f: { following_id: string }) => f.following_id)

  return { trilhaIds, followingIds }
}

export async function fetchFeedItems(
  sb: SupabaseClient,
  userId: string,
  trilhaIds: string[],
  followingIds: string[],
  range: FeedRange,
): Promise<FeedItem[]> {
  // Pipeline: só trilhas favoritadas. Avaliações: trilhas favoritadas OU usuários seguidos.
  const eventosPromise = trilhaIds.length > 0
    ? sb
        .from('feed_eventos')
        .select('id, trilha_id, tipo, texto, veredicto, created_at')
        .in('tipo', ['pipeline', 'alerta_tempestade', 'alerta_calor', 'alerta_incendio'])
        .in('trilha_id', trilhaIds)
        .gte('created_at', range.startUTC)
        .lt('created_at', range.endUTC)
        .order('created_at', { ascending: false })
        .limit(200)
    : Promise.resolve({ data: [] as FeedEvento[] })

  const obsPromise = (() => {
    if (trilhaIds.length === 0 && followingIds.length === 0) {
      return Promise.resolve({ data: [] as Observacao[] })
    }
    let obsQuery = sb
      .from('observacoes_trilha')
      .select('id, trilha_id, user_id, estrelas, texto, condicao_encontrada, status_trilha, veredicto_sistema, created_at, profiles (apelido, nome, email, avatar_url)')

    if (trilhaIds.length > 0 && followingIds.length > 0) {
      obsQuery = obsQuery.or(`trilha_id.in.(${trilhaIds.join(',')}),user_id.in.(${followingIds.join(',')})`)
    } else if (trilhaIds.length > 0) {
      obsQuery = obsQuery.in('trilha_id', trilhaIds)
    } else {
      obsQuery = obsQuery.in('user_id', followingIds)
    }
    return obsQuery
      .gte('created_at', range.startUTC)
      .lt('created_at', range.endUTC)
      .order('created_at', { ascending: false })
      .limit(200)
  })()

  // Só eventos em que eu (viewer) sou diretamente parte: fui seguido, ou eu segui
  // alguém. NÃO mostra "alguém que eu sigo passou a seguir outra pessoa" — isso
  // poluía o feed com atividade de terceiros sem relação comigo.
  const seguidaOr = `following_id.eq.${userId},follower_id.eq.${userId}`

  const seguidaPromise = sb
    .from('feed_eventos')
    .select('id, tipo, follower_id, following_id, created_at')
    .eq('tipo', 'seguida')
    .or(seguidaOr)
    .gte('created_at', range.startUTC)
    .lt('created_at', range.endUTC)
    .order('created_at', { ascending: false })
    .limit(200)

  // Seleção: só o próprio destinatário vê "você foi adicionado" (não broadcast).
  const selecaoMembroPromise = sb
    .from('feed_eventos')
    .select('id, tipo, texto, selecao_id, destinatario_id, created_at, selecoes_trilhas ( nome, data )')
    .eq('tipo', 'selecao_membro')
    .eq('destinatario_id', userId)
    .gte('created_at', range.startUTC)
    .lt('created_at', range.endUTC)
    .order('created_at', { ascending: false })
    .limit(50)

  // Notícia climática: broadcast para todos os usuários (não depende de
  // favoritos/seguidores). Tabela isolada — ver lib/feed.ts NOTICIA_CLIMA_ATIVO.
  const noticiaClimaPromise = NOTICIA_CLIMA_ATIVO
    ? sb
        .from('noticias_clima')
        .select('id, frase_destaque, bullets, created_at')
        .gte('created_at', range.startUTC)
        .lt('created_at', range.endUTC)
        .order('created_at', { ascending: false })
        .limit(20)
    : Promise.resolve({ data: [] as NoticiaClima[] })

  // Notícia externa: também broadcast, mesmo padrão da notícia climática,
  // mas alimentada por busca real na web (não é dado interno das trilhas).
  const noticiaExternaPromise = NOTICIA_EXTERNA_ATIVA
    ? sb
        .from('noticias_externas')
        .select('id, frase_destaque, bullets, fontes, created_at')
        .gte('created_at', range.startUTC)
        .lt('created_at', range.endUTC)
        .order('created_at', { ascending: false })
        .limit(20)
    : Promise.resolve({ data: [] as NoticiaExterna[] })

  // Dicas: broadcast pra todos, filtrado por ativo=true. Usa ultima_postagem (quando
  // o rodízio diário efetivamente postou no Instagram) em vez de created_at — assim
  // a "dica do dia" aparece no feed todo dia, não só quando uma dica nova é cadastrada.
  const dicasPromise = DICAS_FEED_ATIVO
    ? sb
        .from('instagram_dicas')
        .select('id, titulo, subtitulo, itens, rodape, ultima_postagem')
        .eq('ativo', true)
        .not('ultima_postagem', 'is', null)
        .gte('ultima_postagem', range.startUTC)
        .lt('ultima_postagem', range.endUTC)
        .order('ultima_postagem', { ascending: false })
        .limit(20)
    : Promise.resolve({ data: [] as (Dica & { ultima_postagem: string })[] })

  const [{ data: eventos }, { data: observacoes }, { data: seguidas }, { data: selecaoMembros }, { data: noticiasClima }, { data: noticiasExternas }, { data: dicas }] = await Promise.all([
    eventosPromise,
    obsPromise,
    seguidaPromise,
    selecaoMembroPromise,
    noticiaClimaPromise,
    noticiaExternaPromise,
    dicasPromise,
  ])

  const trilhaIdsParaNome = Array.from(new Set([
    ...(eventos ?? []).map((e: FeedEvento) => e.trilha_id).filter(Boolean) as string[],
    ...((observacoes ?? []) as unknown as Observacao[]).map(o => o.trilha_id).filter(Boolean) as string[],
  ]))

  const { data: trilhasData } = trilhaIdsParaNome.length > 0
    ? await sb.from('trilhas').select('id, name').in('id', trilhaIdsParaNome)
    : { data: [] as { id: string; name: string }[] }

  const nomeById = new Map((trilhasData ?? []).map((t: { id: string; name: string }) => [t.id, t.name]))

  const perfilIdsSeguida = Array.from(new Set(
    ((seguidas ?? []) as FeedEvento[]).flatMap(s => [s.follower_id, s.following_id]).filter(Boolean) as string[]
  ))

  const { data: perfisData } = perfilIdsSeguida.length > 0
    ? await sb.from('profiles').select('id, apelido, nome, avatar_url').in('id', perfilIdsSeguida)
    : { data: [] as ({ id: string } & FeedPerfilMini)[] }

  const perfilById = new Map((perfisData ?? []).map(p => [p.id, p as FeedPerfilMini]))

  const eventoItems: FeedItem[] = ((eventos ?? []) as FeedEvento[]).map(e => ({
    kind: e.tipo === 'alerta_tempestade' ? 'tempestade'
      : e.tipo === 'alerta_calor' || e.tipo === 'alerta_incendio' ? 'alerta_risco'
      : 'pipeline',
    ...e,
    trilha_nome: e.trilha_id ? nomeById.get(e.trilha_id) : undefined,
  } as FeedItem))

  const obsItems: FeedItem[] = ((observacoes ?? []) as unknown as Observacao[]).map(o => ({
    kind: 'avaliacao',
    ...o,
    trilha_nome: o.trilha_id ? nomeById.get(o.trilha_id) : undefined,
  }))

  const seguidaItems: FeedItem[] = ((seguidas ?? []) as FeedEvento[]).map(s => ({
    kind: 'seguida',
    ...s,
    follower_perfil: s.follower_id ? perfilById.get(s.follower_id) : undefined,
    following_perfil: s.following_id ? perfilById.get(s.following_id) : undefined,
  }))

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const selecaoMembroItems: FeedItem[] = ((selecaoMembros ?? []) as any[]).map(e => {
    const sel = Array.isArray(e.selecoes_trilhas) ? e.selecoes_trilhas[0] : e.selecoes_trilhas
    return {
      kind: 'selecao_membro',
      id: e.id, tipo: e.tipo, texto: e.texto, selecao_id: e.selecao_id,
      destinatario_id: e.destinatario_id, created_at: e.created_at,
      selecao_nome: sel?.nome, selecao_data: sel?.data,
    }
  })

  const noticiaClimaItems: FeedItem[] = ((noticiasClima ?? []) as NoticiaClima[]).map(n => ({
    kind: 'noticia_clima',
    ...n,
  }))

  const noticiaExternaItems: FeedItem[] = ((noticiasExternas ?? []) as NoticiaExterna[]).map(n => ({
    kind: 'noticia_externa',
    ...n,
  }))

  const dicaItems: FeedItem[] = ((dicas ?? []) as (Dica & { ultima_postagem: string })[]).map(d => ({
    kind: 'dica',
    id: d.id,
    titulo: d.titulo,
    subtitulo: d.subtitulo,
    itens: d.itens,
    rodape: d.rodape,
    created_at: d.ultima_postagem,
  }))

  return [...eventoItems, ...obsItems, ...seguidaItems, ...selecaoMembroItems, ...noticiaClimaItems, ...noticiaExternaItems, ...dicaItems].sort(
    (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
  )
}
