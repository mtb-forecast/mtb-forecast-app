'use client'

import { useEffect, useState, useCallback, useMemo, useRef, Suspense } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import Link from 'next/link'
import { supabase, getClientUser } from '@/lib/supabase'
import { favoritarTrilha, desfavoritarTrilha } from '@/lib/favoritos'
import { TrilhaComCondicao, PumpTrack } from '@/lib/types'
import { selecionarVeredicto } from '@/lib/veredicto'
import { fetchStatusAtivoPorTrilha } from '@/lib/statusTrilha'
import { condicoesArray } from '@/lib/display'
import GridTrilhasAgora from '@/components/GridTrilhasAgora'
import AvisoLimiteFavoritas from '@/components/AvisoLimiteFavoritas'
import { resumirTrilha, CardTrilhaEstilos, type Tom } from '@/components/CardTrilhaAgora'
import PumpTrackCard from '@/components/PumpTrackCard'
import {
  IconChevronDown, IconSearch, IconRoute, IconShieldCheck,
  IconMap2, IconStar, IconMessageStar, IconPlus, IconX,
  IconMapPin, IconBuilding, IconTrees, IconTool, IconCheck, type Icon as TablerIcon,
} from '@tabler/icons-react'
import { SIGLA_PARA_ESTADO_NOME } from '@/lib/geocoding'

// Blocos de resumo do hero (mesmas cores do VeredictoHero da página da trilha).
// Tocar num bloco filtra o grid por aquela cor.
const RESUMO: { tom: Tom; rotulo: string; frase: string; cor: string }[] = [
  { tom: 'verde',    rotulo: 'Liberadas',  frase: 'liberadas',      cor: '#4ADE80' },
  { tom: 'amarelo',  rotulo: 'Com alerta', frase: 'com alerta',     cor: '#FBBF24' },
  { tom: 'vermelho', rotulo: 'Esperar',    frase: 'melhor esperar', cor: '#F87171' },
]


const VEREDICTO_ORDER: Record<string, number> = {
  'DROP LIBERADO': 0,
  'DROP LIBERADO - Veja os alertas': 1,
  'MELHOR ESPERAR': 2,
}

function rankTrilhas(trilhas: TrilhaComCondicao[]): TrilhaComCondicao[] {
  return [...trilhas].sort((a, b) => {
    const va = selecionarVeredicto(a.condicao?.veredicto, a.condicao?.veredicto_12h) || ''
    const vb = selecionarVeredicto(b.condicao?.veredicto, b.condicao?.veredicto_12h) || ''
    const oa = VEREDICTO_ORDER[va] ?? 3
    const ob = VEREDICTO_ORDER[vb] ?? 3
    if (oa !== ob) return oa - ob
    const sa = a.condicao?.aderencia_score ?? 999
    const sb = b.condicao?.aderencia_score ?? 999
    return sa - sb
  })
}

function TrilhasContent() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const estadoInicial = searchParams.get('estado') || ''

  const [mounted, setMounted] = useState(false)
  const [trilhasAll, setTrilhasAll] = useState<TrilhaComCondicao[]>([])
  const [pumptracksAll, setPumptracksAll] = useState<PumpTrack[]>([])
  const [pumptracksCount, setPumptracksCount] = useState(0)
  const [loading, setLoading] = useState(true)
  const [loadingTrilhas, setLoadingTrilhas] = useState(false)
  const [search, setSearch] = useState('')
  const [filtroTom, setFiltroTom] = useState<Tom | null>(null)
  const [avisoLimite, setAvisoLimite] = useState<{ total: number; precisa: number } | null>(null)
  const fecharAviso = useCallback(() => setAvisoLimite(null), [])

  const [estadoSelecionado, setEstadoSelecionado] = useState(estadoInicial)
  const [cidadeSelecionada, setCidadeSelecionada] = useState('')
  const [localidadeSelecionada, setLocalidadeSelecionada] = useState('')

  const [estados, setEstados] = useState<string[]>([])
  const [mantenedoresList, setMantenedoresList] = useState<{ id: string; nome: string; nome_primario: string | null; nome_secundario: string | null }[]>([])

  const [userId, setUserId] = useState<string | null>(null)
  const [favoritos, setFavoritos] = useState<Set<string>>(new Set())
  useEffect(() => { setMounted(true) }, [])

  // Init leve: auth + estados + count de pumptracks + mantenedores
  useEffect(() => {
    async function init() {
      try {
        const user = await getClientUser()
        if (!user) { window.location.href = '/login'; return }
        setUserId(user.id)

        const [{ data: favData }, { data: estadosData }, { data: ptCountData }, { data: mantData }, { data: perfil }] =
          await Promise.all([
            supabase.from('favoritos').select('trilha_id').eq('user_id', user.id),
            supabase.from('localidades').select('estado').order('estado'),
            supabase.from('trilhas_pumptrack').select('id, uf'),
            supabase.from('mantenedores').select('id, nome, nome_primario, nome_secundario').eq('ativo', true).order('nome'),
            supabase.from('profiles').select('regiao').eq('id', user.id).maybeSingle(),
          ])

        if (favData) setFavoritos(new Set(favData.map((f: { trilha_id: string }) => f.trilha_id)))

        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const ptRows = (ptCountData as any[] | null) ?? []
        setPumptracksCount(ptRows.length)

        const trailStates = (estadosData || []).map((r: { estado: string }) => r.estado).filter(Boolean)
        const ptStates = ptRows.map((pt: { uf: string }) => pt.uf).filter(Boolean)
        const listaEstados = [...new Set([...trailStates, ...ptStates])].sort() as string[]
        setEstados(listaEstados)

        // Sem ?estado= na URL, abre direto no estado do perfil (em vez da tela vazia
        // "selecione um estado"). replace: não cria entrada extra no histórico.
        const ufPerfil = (perfil as { regiao?: string | null } | null)?.regiao
        if (!estadoInicial && ufPerfil && listaEstados.includes(ufPerfil)) {
          setEstadoSelecionado(ufPerfil)
          router.replace(`/trilhas?estado=${ufPerfil}`, { scroll: false })
        }

        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        if (mantData) setMantenedoresList(mantData as any[])
      } catch (err) {
        console.error('Erro ao carregar dados iniciais:', err)
      } finally {
        setLoading(false)
      }
    }
    init()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Fetch pesado: trilhas + pumptracks do estado selecionado
  useEffect(() => {
    if (!estadoSelecionado || !userId) {
      setTrilhasAll([])
      setPumptracksAll([])
      return
    }
    let cancelled = false
    setLoadingTrilhas(true)

    async function fetchTrilhas() {
      try {
        const [{ data: trilhasData }, { data: ptData }] = await Promise.all([
          supabase
            .from('trilhas')
            .select(`
              id, name, lat, lon, bioma, trail_type, regiao, exposicao,
              localidades(cidade, estado, localidade),
              mantenedor:mantenedores(id,nome,nome_primario,nome_secundario,cor_primaria,cor_secundaria,logo_url,site_url),
              condicoes(
                veredicto, veredicto_12h,
                aderencia_status, aderencia_futura_status, aderencia_futura_label,
                pico_3h, wind_ms, chuva_solo_48h, ultima_chuva_h,
                rajada_max_kmh, alerta_vento_nivel,
                texto_dinamico, frase_secagem, gerado_em
              ),
              previsao_blocos(bloco, rain_mm)
            `)
            .eq('aprovada', true)
            .eq('regiao', estadoSelecionado)
            .order('gerado_em', { foreignTable: 'condicoes', ascending: false })
            .order('name'),
          supabase
            .from('trilhas_pumptrack')
            .select(`
              id, nome, cidade, uf, endereco, latitude, longitude,
              tipo_superficie, comprimento_estimado, iluminacao, estacionamento,
              fonte, google_maps_url, instagram, status_validacao,
              condicoes_pumptrack(gerado_em, rain_mm, pico_3h, wind_kmh, temp_max, temp_min, pop_12h)
            `)
            .eq('uf', estadoSelecionado)
            .order('nome'),
        ])

        if (cancelled) return

        if (trilhasData) {
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          const mapped = (trilhasData as any[]).map((t) => {
            const arr = condicoesArray(t.condicoes)
            const condicao = arr[0] ?? undefined
            // previsao_24h não é coluna: vem de previsao_blocos (chuva no card e no
            // veredictoComAlerta, igual ao Feed)
            if (condicao && Array.isArray(t.previsao_blocos) && t.previsao_blocos.length) condicao.previsao_24h = t.previsao_blocos
            return { ...t, condicao } as TrilhaComCondicao
          })
          const statusMap = await fetchStatusAtivoPorTrilha(supabase, mapped.map(t => t.id))
          setTrilhasAll(mapped.map(t => ({ ...t, status_ativo: statusMap[t.id] ?? null })))
        }

        if (ptData) {
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          const mapped = (ptData as any[]).map((pt) => {
            const arr = Array.isArray(pt.condicoes_pumptrack) ? pt.condicoes_pumptrack : []
            return { ...pt, condicao: arr[0] ?? undefined } as PumpTrack
          })
          setPumptracksAll(mapped)
        }
      } catch (err) {
        if (!cancelled) console.error('Erro ao carregar trilhas:', err)
      } finally {
        if (!cancelled) setLoadingTrilhas(false)
      }
    }
    fetchTrilhas()
    return () => { cancelled = true }
  }, [estadoSelecionado, userId])

  // Reseta seleções em cascata quando filtros pai mudam
  useEffect(() => {
    setCidadeSelecionada('')
    setLocalidadeSelecionada('')
    setFiltroTom(null)
  }, [estadoSelecionado])

  useEffect(() => {
    setLocalidadeSelecionada('')
  }, [cidadeSelecionada])

  // Cidades disponíveis — derivadas das trilhas já carregadas (evita mostrar cidades sem trilhas)
  const cidades = useMemo(() => {
    if (!estadoSelecionado) return []
    const set = new Set<string>()
    for (const t of trilhasAll) {
      const estado = t.localidades?.estado || t.regiao
      if (estado === estadoSelecionado && t.localidades?.cidade) set.add(t.localidades.cidade)
    }
    for (const pt of pumptracksAll) {
      if (pt.uf === estadoSelecionado && pt.cidade) set.add(pt.cidade)
    }
    return [...set].sort()
  }, [trilhasAll, pumptracksAll, estadoSelecionado])

  // Localidades disponíveis — derivadas das trilhas da cidade selecionada
  const localidadesOpts = useMemo(() => {
    if (!estadoSelecionado || !cidadeSelecionada) return []
    const set = new Set<string>()
    for (const t of trilhasAll) {
      const estado = t.localidades?.estado || t.regiao
      if (estado === estadoSelecionado && t.localidades?.cidade === cidadeSelecionada && t.localidades?.localidade) {
        set.add(t.localidades.localidade)
      }
    }
    return [...set].sort()
  }, [trilhasAll, estadoSelecionado, cidadeSelecionada])

  function handleEstadoChange(estado: string) {
    setEstadoSelecionado(estado)
    setSearch('')
    router.push(estado ? `/trilhas?estado=${estado}` : '/trilhas', { scroll: false })
  }

  const toggleFavorito = useCallback(async (trilhaId: string) => {
    if (!userId) return
    if (favoritos.has(trilhaId)) {
      await desfavoritarTrilha(userId, trilhaId)
      setFavoritos(prev => { const s = new Set(prev); s.delete(trilhaId); return s })
    } else {
      const r = await favoritarTrilha(userId, trilhaId)
      if (r.ok) setFavoritos(prev => new Set([...prev, trilhaId]))
      else if (r.motivo === 'limite') setAvisoLimite({ total: r.total, precisa: r.precisa })
    }
  }, [userId, favoritos])

  // Filtragem client-side — estado já filtrado no banco; apenas cidade/localidade aqui
  const trilhasFiltradas = useMemo(() => {
    if (!estadoSelecionado) return []
    return trilhasAll.filter(t => {
      if (cidadeSelecionada && t.localidades?.cidade !== cidadeSelecionada) return false
      if (localidadeSelecionada && t.localidades?.localidade !== localidadeSelecionada) return false
      return true
    })
  }, [trilhasAll, estadoSelecionado, cidadeSelecionada, localidadeSelecionada])

  const ranked = useMemo(() => rankTrilhas(trilhasFiltradas), [trilhasFiltradas])

  const filtered = useMemo(() =>
    search
      ? ranked.filter(t => t.name.toLowerCase().includes(search.toLowerCase()))
      : ranked
  , [ranked, search])

  // Cor de cada trilha pela mesma regra do card (resumirTrilha) — conta pro hero e
  // filtra o grid quando um bloco do resumo está ativo.
  const tomPorId = useMemo(() => {
    const m = new Map<string, Tom>()
    for (const t of filtered) m.set(t.id, resumirTrilha(t, t.condicao, t.status_ativo).tom)
    return m
  }, [filtered])
  const contagem = useMemo(() => {
    const c: Record<Tom, number> = { verde: 0, amarelo: 0, vermelho: 0, azul: 0, cinza: 0 }
    for (const tom of tomPorId.values()) c[tom]++
    return c
  }, [tomPorId])
  const visiveis = useMemo(
    () => (filtroTom ? filtered.filter(t => tomPorId.get(t.id) === filtroTom) : filtered),
    [filtered, filtroTom, tomPorId],
  )

  const filtroLabel = useMemo(
    () => [localidadeSelecionada, cidadeSelecionada, estadoSelecionado].filter(Boolean).join(', '),
    [localidadeSelecionada, cidadeSelecionada, estadoSelecionado]
  )
  // Tag de local do hero: nome do estado por extenso (+ cidade/localidade se filtradas).
  const localTag = estadoSelecionado
    ? [localidadeSelecionada, cidadeSelecionada, SIGLA_PARA_ESTADO_NOME[estadoSelecionado] ?? estadoSelecionado]
        .filter(Boolean).join(' · ')
    : 'Brasil'

  const pumptracks = useMemo(() => {
    if (!estadoSelecionado) return []
    return pumptracksAll.filter(pt => {
      if (pt.uf !== estadoSelecionado) return false
      if (cidadeSelecionada && pt.cidade !== cidadeSelecionada) return false
      if (search && !pt.nome.toLowerCase().includes(search.toLowerCase())) return false
      return true
    })
  }, [pumptracksAll, estadoSelecionado, cidadeSelecionada, search])

  if (!mounted) return null

  const totalTrilhas = filtered.length
  const mostrarResumo = !!estadoSelecionado && !loadingTrilhas && totalTrilhas > 0

  return (
    <div style={{ minHeight: '100vh', background: '#F5F6F2' }}>

      <style>{`
        @keyframes spin { to { transform: rotate(360deg) } }
        .trilhas-busca:focus { box-shadow: 0 0 0 3px rgba(109,116,95,.22) !important; border-color: rgba(109,116,95,.45) !important; }
        .trilhas-pilulas::-webkit-scrollbar { display: none; }
        .trilhas-chip { transition: background .15s, border-color .15s, box-shadow .15s; }
        .trilhas-chip:hover { border-color: rgba(0,0,0,.22) !important; box-shadow: 0 2px 8px rgba(0,0,0,.07) !important; }
        .trilhas-chip[data-ativo="1"]:hover { border-color: #1A1D18 !important; }
        .trilhas-chip:focus-within { box-shadow: 0 0 0 3px rgba(109,116,95,.25) !important; }
        .trilhas-pop-item:hover { background: #F2F3EE !important; }
        .trilhas-pop-item[aria-selected="true"]:hover { background: rgba(109,116,95,.16) !important; }
        @keyframes trilhasPop { from { opacity: 0; transform: translateY(-4px) } to { opacity: 1; transform: none } }
        .trilhas-pop { animation: trilhasPop .12s ease-out; }
        .trilhas-cadastrar { transition: background .15s, transform .15s; }
        .trilhas-cadastrar:hover { background: #FFFFFF !important; transform: translateY(-1px); }
        @media (max-width: 640px) { .trilhas-cadastrar-txt { display: none; } }
        .trilhas-resumo button { transition: border-color .15s, background .15s; }
        .trilhas-resumo button:hover { background: rgba(255,255,255,.08) !important; }
        @media (max-width: 640px) {
          .trilhas-dicas-grid { grid-template-columns: 1fr !important; }
        }
      `}</style>

      <AvisoLimiteFavoritas aviso={avisoLimite} onFechar={fecharAviso} />

      {/* ── Hero ────────────────────────────────────────────────────────── */}
      <div style={{ position: 'relative', overflow: 'hidden', background: '#141612', padding: '28px 20px 26px' }}>
        <div
          aria-hidden
          style={{
            position: 'absolute', inset: 0, zIndex: 0, pointerEvents: 'none',
            backgroundImage: `url("data:image/svg+xml,${encodeURIComponent('<svg xmlns=\'http://www.w3.org/2000/svg\' width=\'900\' height=\'500\' viewBox=\'0 0 900 500\'><g fill=\'none\' stroke=\'%236d745f\' stroke-opacity=\'.18\' stroke-width=\'1.3\'><path d=\'M750,80 C820,120 870,200 850,300 C830,400 760,450 670,440 C580,430 520,370 530,280 C540,190 620,100 700,80 C720,74 738,72 750,80 Z\'/><path d=\'M750,40 C840,90 910,190 885,310 C860,430 775,490 670,475 C565,460 490,385 505,275 C520,165 620,60 715,42 C728,39 740,37 750,40 Z\'/><path d=\'M750,115 C800,148 835,215 818,295 C800,375 743,415 668,406 C593,397 548,346 556,276 C564,206 630,138 692,118 C712,112 732,108 750,115 Z\'/><path d=\'M750,150 C782,172 802,228 788,292 C774,355 728,386 668,378 C608,370 574,326 580,272 C586,218 636,170 682,155 C704,148 728,145 750,150 Z\'/></g></svg>')}"`,
            backgroundSize: 'cover',
            backgroundPosition: 'right center',
          }}
        />

        <div style={{ position: 'relative', zIndex: 1, maxWidth: 1200, margin: '0 auto' }}>
          <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12 }}>
            <div style={{ minWidth: 0 }}>
              <div style={{
                display: 'inline-flex', alignItems: 'center', gap: 6, maxWidth: '100%',
                background: 'rgba(255,255,255,.06)', border: '1px solid rgba(255,255,255,.10)',
                borderRadius: 999, padding: '4px 11px 4px 8px', marginBottom: 12,
                fontFamily: 'var(--font-dm-mono)', fontSize: 11, letterSpacing: '.8px',
                textTransform: 'uppercase', color: '#C9CDC4',
              }}>
                <span style={{ display: 'inline-flex', color: '#A8B08F', flexShrink: 0 }}><IconMapPin size={13} /></span>
                <span style={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{localTag}</span>
              </div>
              <h1 style={{
                fontFamily: 'var(--font-barlow-condensed)', fontSize: 'clamp(34px, 6vw, 50px)', fontWeight: 800,
                textTransform: 'uppercase', color: '#F4F3EF', lineHeight: 0.95, margin: 0,
              }}>
                Trilhas
              </h1>
              <p style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 11.5, color: 'rgba(209,213,219,.75)', margin: '10px 0 0' }}>
                {estadoSelecionado
                  ? loadingTrilhas
                    ? 'carregando…'
                    : `${totalTrilhas} trilha${totalTrilhas !== 1 ? 's' : ''}${pumptracks.length > 0 ? ` · ${pumptracks.length} pump track${pumptracks.length !== 1 ? 's' : ''}` : ''}`
                  : 'Escolha um estado pra ver as trilhas monitoradas'}
              </p>
            </div>
            <Link
              href="/trilhas/cadastrar"
              className="trilhas-cadastrar"
              aria-label="Cadastrar trilha"
              style={{
                display: 'inline-flex', alignItems: 'center', gap: 8, flexShrink: 0,
                background: '#F4F3EF', color: '#141612', borderRadius: 12, padding: '7px 14px 7px 7px',
                fontSize: 13, fontWeight: 700, textDecoration: 'none', whiteSpace: 'nowrap',
                boxShadow: '0 4px 14px rgba(0,0,0,.25)',
              }}
            >
              <span style={{
                display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
                width: 24, height: 24, borderRadius: 8, background: '#6d745f', color: '#F4F3EF',
              }}>
                <IconPlus size={15} stroke={2.4} />
              </span>
              <span>Cadastrar<span className="trilhas-cadastrar-txt"> trilha</span></span>
            </Link>
          </div>

          {/* Resumo por cor — toque filtra o grid */}
          {mostrarResumo && (
            <div className="trilhas-resumo" style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 8, marginTop: 18, maxWidth: 560 }}>
              {RESUMO.map(r => {
                const ativo = filtroTom === r.tom
                const n = contagem[r.tom]
                return (
                  <button
                    key={r.tom}
                    type="button"
                    onClick={() => setFiltroTom(ativo ? null : r.tom)}
                    aria-pressed={ativo}
                    disabled={n === 0 && !ativo}
                    style={{
                      textAlign: 'left', cursor: n === 0 && !ativo ? 'default' : 'pointer',
                      background: ativo ? 'rgba(255,255,255,.08)' : 'rgba(255,255,255,.04)',
                      border: `1px solid ${ativo ? r.cor : 'rgba(255,255,255,.09)'}`,
                      borderRadius: 14, padding: '10px 12px', opacity: n === 0 && !ativo ? 0.5 : 1,
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      <span style={{ width: 7, height: 7, borderRadius: '50%', background: r.cor, flexShrink: 0 }} />
                      <span style={{
                        fontFamily: 'var(--font-dm-mono)', fontSize: 9.5, letterSpacing: '1px',
                        textTransform: 'uppercase', color: '#9AA093', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
                      }}>
                        {r.rotulo}
                      </span>
                    </div>
                    <div style={{ fontFamily: 'var(--font-barlow-condensed)', fontSize: 28, fontWeight: 700, lineHeight: 1, color: n > 0 ? r.cor : '#6B7066', marginTop: 6 }}>
                      {n}
                    </div>
                  </button>
                )
              })}
            </div>
          )}
        </div>
      </div>

      {/* ── Filtros: busca + pílulas ────────────────────────────────────── */}
      <div style={{ background: '#F5F6F2', borderBottom: '1px solid rgba(0,0,0,.07)', padding: '14px 20px 12px' }}>
        <div style={{ maxWidth: 1200, margin: '0 auto' }}>
          {estadoSelecionado && (
            <div style={{ position: 'relative', marginBottom: 10 }}>
              <IconSearch size={16} style={{ position: 'absolute', left: 14, top: '50%', transform: 'translateY(-50%)', color: '#9AA093', pointerEvents: 'none' }} />
              <input
                type="text"
                placeholder="Buscar trilha ou pump track..."
                value={search}
                onChange={e => setSearch(e.target.value)}
                className="trilhas-busca"
                style={{
                  width: '100%', boxSizing: 'border-box', height: 44, padding: '0 40px 0 40px',
                  borderRadius: 14, border: '1px solid rgba(0,0,0,.09)', background: '#FFFFFF',
                  fontSize: 14, color: '#1A1D18', outline: 'none', boxShadow: '0 1px 4px rgba(0,0,0,.04)',
                }}
              />
              {search && (
                <button type="button" onClick={() => setSearch('')} aria-label="Limpar busca" style={{
                  position: 'absolute', right: 10, top: '50%', transform: 'translateY(-50%)',
                  display: 'inline-flex', background: 'none', border: 'none', padding: 4, cursor: 'pointer', color: '#9AA093',
                }}>
                  <IconX size={16} />
                </button>
              )}
            </div>
          )}

          <div className="trilhas-pilulas" style={{ display: 'flex', gap: 8, overflowX: 'auto', scrollbarWidth: 'none', padding: '2px 2px 4px', margin: '0 -2px' }}>
            <FiltroChip
              Icon={IconMapPin} rotulo="Estado" ariaLabel="Estado"
              value={estadoSelecionado} onChange={handleEstadoChange}
              texto={estadoSelecionado ? (SIGLA_PARA_ESTADO_NOME[estadoSelecionado] ?? estadoSelecionado) : 'Escolher'}
              ativo={!!estadoSelecionado}
              vazio="Escolher estado"
              opcoes={estados.map(e => ({ value: e, label: SIGLA_PARA_ESTADO_NOME[e] ? `${SIGLA_PARA_ESTADO_NOME[e]} (${e})` : e }))}
            />

            {estadoSelecionado && cidades.length > 0 && (
              <FiltroChip
                Icon={IconBuilding} rotulo="Cidade" ariaLabel="Cidade"
                value={cidadeSelecionada} onChange={setCidadeSelecionada}
                texto={cidadeSelecionada || 'Todas'} ativo={!!cidadeSelecionada}
                vazio="Todas as cidades"
                opcoes={cidades.map(c => ({ value: c, label: c }))}
              />
            )}

            {cidadeSelecionada && localidadesOpts.length > 0 && (
              <FiltroChip
                Icon={IconTrees} rotulo="Local" ariaLabel="Localidade"
                value={localidadeSelecionada} onChange={setLocalidadeSelecionada}
                texto={localidadeSelecionada || 'Todos'} ativo={!!localidadeSelecionada}
                vazio="Todas as localidades"
                opcoes={localidadesOpts.map(l => ({ value: l, label: l }))}
              />
            )}

            {/* Mantenedor / Bike Park — navega pra página do mantenedor */}
            {mantenedoresList.length > 0 && (
              <FiltroChip
                Icon={IconTool} rotulo="Mantenedor" ariaLabel="Mantenedores e Bike Parks"
                value="" onChange={v => { if (v) router.push(`/mantenedores/${v}`) }}
                texto="Bike parks e grupos" ativo={false}
                rotuloNativo="Mantenedores / Bike Park"
                opcoes={mantenedoresList.map(m => ({
                  value: m.id, label: [m.nome_primario || m.nome, m.nome_secundario].filter(Boolean).join(' '),
                }))}
              />
            )}
          </div>
        </div>
      </div>

      {/* ── Conteúdo ────────────────────────────────────────────────────── */}
      <div className="trilhas-content" style={{ maxWidth: 1200, margin: '0 auto', padding: '20px 20px 32px' }}>

        {/* Onboarding — sem estado selecionado */}
        {!estadoSelecionado && (
          <>
            <div
              className="trilhas-dicas-grid"
              style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 12, marginBottom: 24 }}
            >
              {[
                { Icon: IconMap2,        title: 'Escolha o estado',       text: 'Toque em "Estado" acima. Dica: com o estado salvo no seu perfil, a lista já abre nele.' },
                { Icon: IconStar,        title: 'Favorite suas trilhas',  text: 'As favoritas aparecem no topo do Feed, com a condição sempre atualizada.' },
                { Icon: IconMessageStar, title: 'Avalie as trilhas',      text: 'Compartilhe como estava a trilha com outros riders — sua experiência ajuda a comunidade.' },
              ].map(({ Icon, title, text }) => (
                <div
                  key={title}
                  style={{ background: '#FFFFFF', borderRadius: 18, border: '1px solid rgba(0,0,0,.07)', padding: 20, boxShadow: '0 2px 10px rgba(0,0,0,.05)' }}
                >
                  <Icon size={22} color="#6d745f" style={{ display: 'block', marginBottom: 12 }} />
                  <p style={{ fontSize: 14, fontWeight: 600, color: '#1A1D18', margin: '0 0 6px' }}>{title}</p>
                  <p style={{ fontSize: 13, color: '#6B7280', lineHeight: 1.55, margin: 0 }}>{text}</p>
                </div>
              ))}

              {/* Card Pump Track — destaque roxo */}
              <div style={{
                background: '#FFFFFF', borderRadius: 18,
                border: '1px solid rgba(124,58,237,.2)', padding: 20,
                position: 'relative', overflow: 'hidden', boxShadow: '0 2px 8px rgba(0,0,0,.04)',
              }}>
                <div style={{
                  position: 'absolute', top: 0, left: 0, right: 0, height: 3,
                  background: 'linear-gradient(90deg, #7C3AED, #A78BFA)',
                }} />
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
                  <IconRoute size={22} style={{ color: '#7C3AED' }} />
                  <span style={{
                    background: 'rgba(124,58,237,.1)', color: '#7C3AED',
                    fontSize: 10, fontWeight: 700, borderRadius: 999, padding: '2px 8px',
                    letterSpacing: '0.06em', textTransform: 'uppercase',
                  }}>Novo</span>
                </div>
                <p style={{ fontSize: 14, fontWeight: 600, color: '#1A1D18', margin: '0 0 6px' }}>
                  Pump Tracks no mapa
                </p>
                <p style={{ fontSize: 13, color: '#6B7280', lineHeight: 1.55, margin: '0 0 12px' }}>
                  {pumptracksCount} pump tracks cadastrados com previsão do tempo e navegação via Waze. Selecione seu estado para ver os locais próximos.
                </p>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  {['Asfalto', 'Terra', 'Homologado', 'Waze'].map(tag => (
                    <span key={tag} style={{
                      fontSize: 11, color: '#7C3AED', background: 'rgba(124,58,237,.08)',
                      borderRadius: 999, padding: '2px 8px',
                    }}>{tag}</span>
                  ))}
                </div>
              </div>

              {/* Card Mantenedores / Bike Park — destaque verde, full width */}
              {mantenedoresList.length > 0 && (
                <div style={{
                  gridColumn: '1 / -1',
                  background: '#FFFFFF', borderRadius: 18,
                  border: '1px solid rgba(109,116,95,.2)', padding: 20,
                  position: 'relative', overflow: 'hidden', boxShadow: '0 2px 8px rgba(0,0,0,.04)',
                }}>
                  <div style={{
                    position: 'absolute', top: 0, left: 0, right: 0, height: 3,
                    background: 'linear-gradient(90deg, #4a6741, #a8b899)',
                  }} />
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 10 }}>
                    <IconShieldCheck size={22} style={{ color: '#6d745f' }} />
                    <p style={{ fontSize: 14, fontWeight: 600, color: '#1A1D18', margin: 0 }}>
                      Mantenedores & Bike Parks
                    </p>
                    <span style={{
                      background: 'rgba(34,197,94,.1)', color: '#15803d',
                      fontSize: 10, fontWeight: 700, borderRadius: 999, padding: '2px 8px',
                      letterSpacing: '0.06em', textTransform: 'uppercase',
                    }}>
                      {mantenedoresList.length} ativo{mantenedoresList.length !== 1 ? 's' : ''}
                    </span>
                  </div>
                  <p style={{ fontSize: 13, color: '#6B7280', lineHeight: 1.55, margin: '0 0 12px' }}>
                    Trilhas monitoradas e mantidas por marcas e parques parceiros. Clique para ver todas as trilhas de cada mantenedor.
                  </p>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                    {mantenedoresList.map(m => (
                      <Link
                        key={m.id}
                        href={`/mantenedores/${m.id}`}
                        style={{
                          fontSize: 12, fontWeight: 600,
                          color: '#4a6741', background: '#f0f3ec',
                          border: '1px solid rgba(109,116,95,.2)', borderRadius: 999,
                          padding: '4px 12px', textDecoration: 'none',
                        }}
                      >
                        {[m.nome_primario || m.nome, m.nome_secundario].filter(Boolean).join(' ')} →
                      </Link>
                    ))}
                  </div>
                </div>
              )}
            </div>

          </>
        )}

        {/* Loading trilhas */}
        {loadingTrilhas && estadoSelecionado && (
          <div style={{ display: 'flex', justifyContent: 'center', padding: '80px 0' }}>
            <div style={{ width: 32, height: 32, border: '2px solid #E5E7EB', borderTopColor: '#6d745f', borderRadius: '50%', animation: 'spin 0.8s linear infinite' }} />
          </div>
        )}

        {/* Lista de trilhas */}
        {!loadingTrilhas && estadoSelecionado && (
          <>
            {/* Trilhas MTB — ou estado vazio se não houver nenhuma NEM pump track */}
            {filtered.length === 0 && pumptracks.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '48px 0' }}>
                <p style={{ fontSize: 15, color: '#6B7280', margin: '0 0 20px' }}>
                  {search
                    ? `Nenhum resultado para "${search}".`
                    : `Nenhuma trilha cadastrada em ${filtroLabel} ainda.`}
                </p>
                {!search && (
                  <Link
                    href="/trilhas/cadastrar"
                    style={{
                      display: 'inline-block',
                      background: '#1A1D18', color: '#F4F3EF',
                      borderRadius: 8, padding: '12px 24px',
                      fontSize: 14, fontWeight: 600, textDecoration: 'none',
                    }}
                  >
                    Cadastrar a primeira trilha →
                  </Link>
                )}
              </div>
            ) : (
              // Ordem de entrada = rankTrilhas (grip); o grid só agrupa por cor
              <>
              {filtroTom && (
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12, fontFamily: 'var(--font-dm-mono)', fontSize: 11.5, color: '#6B7066' }}>
                  Mostrando só: {RESUMO.find(r => r.tom === filtroTom)?.frase} ({visiveis.length})
                  <button type="button" onClick={() => setFiltroTom(null)} style={{
                    background: 'none', border: 'none', padding: 0, cursor: 'pointer', color: '#6d745f',
                    fontFamily: 'inherit', fontSize: 'inherit', textDecoration: 'underline',
                  }}>
                    ver todas
                  </button>
                </div>
              )}
              <GridTrilhasAgora
                trilhas={visiveis}
                favoritos={favoritos}
                onToggleFavorito={toggleFavorito}
                desempate="entrada"
              />
              </>
            )}

            {/* ── Seção Pump Tracks — sempre renderizada quando há resultados ── */}
            {pumptracks.length > 0 && (
              <div style={{ marginTop: filtered.length > 0 ? 32 : 0 }}>
                <div style={{ display: 'flex', alignItems: 'baseline', gap: 10, marginBottom: 12 }}>
                  <span style={{
                    fontFamily: 'var(--font-dm-mono)', fontSize: 11, letterSpacing: '1.5px',
                    textTransform: 'uppercase', color: '#7C3AED', display: 'inline-flex', alignItems: 'center', gap: 7,
                  }}>
                    <span style={{ width: 7, height: 7, borderRadius: '50%', background: '#7C3AED' }} />
                    Pump tracks
                  </span>
                  <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 11, color: '#9AA093' }}>
                    {pumptracks.length} local{pumptracks.length !== 1 ? 'is' : ''}
                  </span>
                </div>
                {/* Mesmo grid e card do padrão das trilhas (CardTrilhaAgora) */}
                <CardTrilhaEstilos />
                <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-3">
                  {pumptracks.map(pt => (
                    <div key={pt.id} className="sta-cel" style={{ display: 'flex' }}>
                      <PumpTrackCard pt={pt} />
                    </div>
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  )
}

export default function TrilhasPage() {
  return (
    <Suspense fallback={<div style={{ minHeight: '100vh', background: '#F5F6F2' }} />}>
      <TrilhasContent />
    </Suspense>
  )
}

// Chip de filtro: visual próprio (ícone + rótulo + valor). No toque (celular) o
// <select> nativo fica transparente por cima e abre o seletor do sistema; com mouse
// (desktop) abre um popover no mesmo estilo, com busca quando a lista é longa.
// O popover é position:fixed para não ser cortado pelo trilho com overflow-x.
type OpcaoFiltro = { value: string; label: string }

function useMouseFino() {
  const [fino, setFino] = useState(false)
  useEffect(() => {
    const mq = window.matchMedia('(hover: hover) and (pointer: fine)')
    const atualizar = () => setFino(mq.matches)
    atualizar()
    mq.addEventListener('change', atualizar)
    return () => mq.removeEventListener('change', atualizar)
  }, [])
  return fino
}

function FiltroChip({ Icon, rotulo, texto, ativo, value, onChange, ariaLabel, opcoes, vazio, rotuloNativo }: {
  Icon: TablerIcon
  rotulo: string
  texto: string
  ativo: boolean
  value: string
  onChange: (v: string) => void
  ariaLabel: string
  opcoes: OpcaoFiltro[]
  /** Opção "todas" (valor vazio). Sem ela, a lista só tem as opções (ex.: mantenedor). */
  vazio?: string
  /** Texto da opção vazia no select nativo quando não há `vazio` selecionável. */
  rotuloNativo?: string
}) {
  const mouse = useMouseFino()
  const chipRef = useRef<HTMLDivElement>(null)
  const painelRef = useRef<HTMLDivElement>(null)
  const [aberto, setAberto] = useState(false)
  const [pos, setPos] = useState<{ top: number; left: number; width: number } | null>(null)
  const [busca, setBusca] = useState('')
  const comBusca = opcoes.length > 8

  const lista = useMemo(() => {
    const todas = vazio ? [{ value: '', label: vazio }, ...opcoes] : opcoes
    const q = busca.trim().toLowerCase()
    return q ? todas.filter(o => o.value === '' || o.label.toLowerCase().includes(q)) : todas
  }, [opcoes, vazio, busca])

  function abrir() {
    const r = chipRef.current?.getBoundingClientRect()
    if (!r) return
    const width = Math.min(Math.max(r.width, 240), 320)
    const left = Math.max(12, Math.min(r.left, window.innerWidth - width - 12))
    setPos({ top: r.bottom + 6, left, width })
    setBusca('')
    setAberto(true)
  }
  function escolher(v: string) {
    setAberto(false)
    if (v !== value) onChange(v)
  }

  // Fecha com clique fora, Esc, scroll da página ou resize.
  useEffect(() => {
    if (!aberto) return
    const fora = (e: MouseEvent) => {
      const alvo = e.target as Node
      if (!painelRef.current?.contains(alvo) && !chipRef.current?.contains(alvo)) setAberto(false)
    }
    const tecla = (e: KeyboardEvent) => { if (e.key === 'Escape') setAberto(false) }
    const fechar = (e: Event) => { if (!painelRef.current?.contains(e.target as Node)) setAberto(false) }
    document.addEventListener('mousedown', fora)
    document.addEventListener('keydown', tecla)
    window.addEventListener('scroll', fechar, true)
    window.addEventListener('resize', fechar)
    return () => {
      document.removeEventListener('mousedown', fora)
      document.removeEventListener('keydown', tecla)
      window.removeEventListener('scroll', fechar, true)
      window.removeEventListener('resize', fechar)
    }
  }, [aberto])

  return (
    <div
      ref={chipRef}
      className="trilhas-chip"
      data-ativo={ativo ? '1' : '0'}
      style={{
        position: 'relative', flexShrink: 0, display: 'inline-flex', alignItems: 'center', gap: 9,
        height: 44, padding: '0 12px 0 6px', borderRadius: 14, boxSizing: 'border-box', maxWidth: 260,
        background: ativo ? '#1A1D18' : '#FFFFFF',
        border: `1px solid ${ativo ? '#1A1D18' : aberto ? 'rgba(109,116,95,.55)' : 'rgba(0,0,0,.09)'}`,
        boxShadow: ativo ? '0 4px 12px rgba(20,22,18,.18)' : '0 1px 4px rgba(0,0,0,.04)',
      }}
    >
      <span style={{
        display: 'inline-flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
        width: 32, height: 32, borderRadius: 10,
        background: ativo ? 'rgba(168,176,143,.18)' : 'rgba(109,116,95,.10)',
        color: ativo ? '#C5CDA8' : '#6d745f',
      }}>
        <Icon size={16} stroke={1.8} />
      </span>
      <span style={{ display: 'flex', flexDirection: 'column', minWidth: 0, lineHeight: 1.15 }}>
        <span style={{
          fontFamily: 'var(--font-dm-mono)', fontSize: 9, letterSpacing: '1px', textTransform: 'uppercase', color: '#9AA093',
        }}>
          {rotulo}
        </span>
        <span style={{
          fontSize: 13, fontWeight: 600, color: ativo ? '#F4F3EF' : '#1A1D18',
          whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
        }}>
          {texto}
        </span>
      </span>
      <span style={{
        display: 'inline-flex', flexShrink: 0, color: '#9AA093', marginLeft: 2,
        transform: aberto ? 'rotate(180deg)' : 'none', transition: 'transform .15s',
      }}>
        <IconChevronDown size={14} />
      </span>

      {mouse ? (
        <button
          type="button"
          aria-label={ariaLabel}
          aria-haspopup="listbox"
          aria-expanded={aberto}
          onClick={() => (aberto ? setAberto(false) : abrir())}
          style={{ position: 'absolute', inset: 0, opacity: 0, cursor: 'pointer', border: 0, background: 'none' }}
        />
      ) : (
        <select
          value={value}
          onChange={e => onChange(e.target.value)}
          aria-label={ariaLabel}
          style={{
            position: 'absolute', inset: 0, width: '100%', height: '100%', opacity: 0,
            cursor: 'pointer', appearance: 'none', WebkitAppearance: 'none', border: 0, fontSize: 16,
          }}
        >
          <option value="">{vazio ?? rotuloNativo ?? rotulo}</option>
          {opcoes.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      )}

      {aberto && pos && (
        <div
          ref={painelRef}
          role="listbox"
          aria-label={ariaLabel}
          className="trilhas-pop"
          style={{
            position: 'fixed', top: pos.top, left: pos.left, width: pos.width, zIndex: 60,
            background: '#FFFFFF', borderRadius: 14, border: '1px solid rgba(0,0,0,.08)',
            boxShadow: '0 12px 32px rgba(20,22,18,.16), 0 2px 6px rgba(20,22,18,.06)',
            overflow: 'hidden', display: 'flex', flexDirection: 'column',
          }}
        >
          {comBusca && (
            <div style={{ position: 'relative', padding: 8, borderBottom: '1px solid rgba(0,0,0,.06)' }}>
              <IconSearch size={14} style={{ position: 'absolute', left: 19, top: '50%', transform: 'translateY(-50%)', color: '#9AA093', pointerEvents: 'none' }} />
              <input
                autoFocus
                value={busca}
                onChange={e => setBusca(e.target.value)}
                onKeyDown={e => {
                  if (e.key === 'Enter') {
                    const primeira = lista.find(o => o.value !== '') ?? lista[0]
                    if (primeira) escolher(primeira.value)
                  }
                }}
                placeholder={`Buscar ${rotulo.toLowerCase()}…`}
                style={{
                  width: '100%', boxSizing: 'border-box', height: 34, padding: '0 10px 0 30px',
                  borderRadius: 9, border: '1px solid rgba(0,0,0,.09)', background: '#F8F9F5',
                  fontSize: 13, color: '#1A1D18', outline: 'none',
                }}
              />
            </div>
          )}
          <div style={{ maxHeight: 300, overflowY: 'auto', padding: 6 }}>
            {lista.map(o => {
              const sel = o.value === value && (o.value !== '' || !!vazio)
              return (
                <button
                  key={o.value || '__vazio'}
                  type="button"
                  role="option"
                  aria-selected={sel}
                  onClick={() => escolher(o.value)}
                  className="trilhas-pop-item"
                  style={{
                    width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10,
                    textAlign: 'left', border: 0, borderRadius: 9, padding: '9px 10px', cursor: 'pointer',
                    background: sel ? 'rgba(109,116,95,.12)' : 'transparent',
                    fontSize: 13, fontWeight: sel ? 700 : 500,
                    color: o.value === '' ? '#6B7066' : '#1A1D18',
                  }}
                >
                  <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{o.label}</span>
                  {sel && <span style={{ display: 'inline-flex', color: '#6d745f', flexShrink: 0 }}><IconCheck size={15} /></span>}
                </button>
              )
            })}
            {lista.length === 0 && (
              <div style={{ padding: '12px 10px', fontSize: 12, color: '#9AA093' }}>Nada encontrado</div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
