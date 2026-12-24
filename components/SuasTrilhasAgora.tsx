import Link from 'next/link'
import { IconAlertTriangle, IconArrowUpRight, IconChevronRight, IconCloudRain, IconSun, IconDroplet, IconDropletFilled } from '@tabler/icons-react'
import { createSupabaseServerClient } from '@/lib/supabase-server'
import { selecionarVeredicto, veredictoComAlerta } from '@/lib/veredicto'
import { fetchStatusAtivoPorTrilha, statusTrilhaLabel } from '@/lib/statusTrilha'
import { condicoesArray } from '@/lib/display'
import { formatLocalidade } from '@/lib/geocoding'

// Bloco fixo no topo do Feed: condição atual das trilhas favoritas num carrossel
// horizontal de cards (scroll-snap nativo, sem JS), toque leva aos detalhes. Substitui a lista de favoritas do antigo /dashboard.

const MAX_CARDS = 10

type Tom = 'verde' | 'amarelo' | 'vermelho' | 'cinza'

const COR: Record<Tom, string> = {
  verde: '#22C55E', amarelo: '#F59E0B', vermelho: '#EF4444', cinza: '#C4C8BE',
}
const ORDEM: Record<Tom, number> = { verde: 0, amarelo: 1, vermelho: 2, cinza: 3 }

// Texto mais escuro (legível sobre fundo branco) e halo do ponto de status.
const TEXTO_TOM: Record<Tom, string> = {
  verde: '#15803D', amarelo: '#B45309', vermelho: '#B91C1C', cinza: '#6B7066',
}
const FUNDO_TOM: Record<Tom, string> = {
  verde: 'rgba(34,197,94,.18)', amarelo: 'rgba(245,158,11,.2)', vermelho: 'rgba(239,68,68,.16)', cinza: 'rgba(0,0,0,.06)',
}
// Brilho do canto do card (mesma cor do veredicto, bem diluída)
const BRILHO: Record<Tom, string> = {
  verde: 'rgba(34,197,94,.16)', amarelo: 'rgba(245,158,11,.17)', vermelho: 'rgba(239,68,68,.13)', cinza: 'rgba(0,0,0,.035)',
}

const SOLO_CURTO: Record<string, { chave: SoloChave; texto: string }> = {
  'SECO': { chave: 'seco', texto: 'Solo seco' },
  'GRIP PERFEITO': { chave: 'seco', texto: 'Grip perfeito' },
  'BOA ADERÊNCIA - ÚMIDO': { chave: 'umido', texto: 'Solo úmido' },
  'BAIXA ADERÊNCIA': { chave: 'escorregadio', texto: 'Escorregadio' },
}
const SOLO_ICON: Record<SoloChave, typeof IconSun> = {
  seco: IconSun, umido: IconDroplet, escorregadio: IconDropletFilled,
}

// Chuva prevista abaixo disso não aparece no card (ruído de modelo).
const CHUVA_MIN_MM = 1

// Prioridade EVITAR/ESPERAR > ALERTA > LIBERADO (CLAUDE.md) — nunca match exato.
function classificar(v: string | null): { tom: Tom; label: string } {
  if (!v) return { tom: 'cinza', label: 'Aguardando dados' }
  const u = v.toUpperCase()
  if (u.includes('ESPERAR') || u.includes('EVITAR')) return { tom: 'vermelho', label: 'Melhor esperar' }
  if (u.includes('ALERTA')) return { tom: 'amarelo', label: 'Com alerta' }
  if (u.includes('LIBERADO')) return { tom: 'verde', label: 'Liberado' }
  return { tom: 'cinza', label: 'Aguardando dados' }
}

type SoloChave = 'seco' | 'umido' | 'escorregadio'
type Linha = {
  id: string; nome: string; local: string; tom: Tom; status: string
  solo: { chave: SoloChave; texto: string } | null
  aviso: string | null
  chuva24: number | null
}

export default async function SuasTrilhasAgora({ favTrilhaIds }: { favTrilhaIds: string[] }) {
  if (!favTrilhaIds.length) {
    return (
      <Link href="/trilhas" style={{ ...CARD, display: 'flex', alignItems: 'center', gap: 12, padding: '14px 16px', textDecoration: 'none', marginBottom: 16 }}>
        <span style={{ flex: 1, fontSize: 13, color: '#6B7066' }}>
          Favorite trilhas para ver a condição delas aqui, sempre atualizada.
        </span>
        <IconChevronRight size={16} style={{ color: '#9AA093', flexShrink: 0 }} />
      </Link>
    )
  }

  const sb = await createSupabaseServerClient()
  const { data } = await sb.from('trilhas')
    .select(`
      id, name, regiao, exposicao,
      localidades(cidade, estado, localidade),
      condicoes(
        veredicto, veredicto_12h, aderencia_status,
        aderencia_futura_status, aderencia_futura_label,
        rajada_max_kmh, alerta_vento_nivel, gerado_em
      ),
      previsao_blocos(bloco, rain_mm)
    `)
    .in('id', favTrilhaIds)
    .eq('aprovada', true)
    .order('gerado_em', { foreignTable: 'condicoes', ascending: false })
    .limit(1, { foreignTable: 'condicoes' })

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const trilhas = (data as any[] ?? [])
  if (!trilhas.length) return null

  const statusMap = await fetchStatusAtivoPorTrilha(sb, trilhas.map(t => t.id))

  const linhas: Linha[] = trilhas.map(t => {
    const cond = condicoesArray(t.condicoes)[0]
    // previsao_24h não é coluna: é montado a partir de previsao_blocos (usado
    // pelo veredictoComAlerta pra detectar chuva prevista).
    const condAlerta = cond ? { ...cond, previsao_24h: t.previsao_blocos ?? [] } : null
    const base = cond ? selecionarVeredicto(cond.veredicto, cond.veredicto_12h) : null
    let { tom, label } = classificar(veredictoComAlerta(base, condAlerta, t.exposicao))

    const status = statusMap[t.id] ?? []
    if (status.includes('fechada')) {
      tom = 'vermelho'
      label = 'Trilha fechada'
    }

    const fechada = label === 'Trilha fechada'
    const soloInfo = cond?.aderencia_status ? SOLO_CURTO[cond.aderencia_status] ?? null : null
    const avisoStatus = status.find(s => s !== 'fechada' && s !== 'manutencao')
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const chuva = ((t.previsao_blocos ?? []) as any[]).reduce((s, b) => s + (Number(b.rain_mm) || 0), 0)

    return {
      id: t.id,
      nome: t.name,
      local: formatLocalidade(t.localidades, t.regiao),
      tom,
      status: label,
      solo: soloInfo && tom !== 'cinza' && !fechada ? soloInfo : null,
      aviso: avisoStatus ? (statusTrilhaLabel(avisoStatus)?.label ?? avisoStatus) : null,
      chuva24: chuva >= CHUVA_MIN_MM ? Math.round(chuva) : null,
    }
  })

  linhas.sort((a, b) => ORDEM[a.tom] - ORDEM[b.tom] || a.nome.localeCompare(b.nome, 'pt-BR'))
  const visiveis = linhas.slice(0, MAX_CARDS)
  const sobra = linhas.length - visiveis.length

  return (
    <section style={{ marginBottom: 20 }}>
      <style>{`.sta-trilho::-webkit-scrollbar{display:none}.sta-card{transition:transform .15s,box-shadow .15s}.sta-card:hover{transform:translateY(-2px);box-shadow:0 8px 22px rgba(0,0,0,.09)}.sta-seta{transition:transform .15s,color .15s}.sta-card:hover .sta-seta{transform:translate(2px,-2px);color:#6d745f}`}</style>
      <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 12, marginBottom: 10 }}>
        <span style={{ ...TITULO, marginBottom: 0 }}>Suas trilhas agora</span>
        {linhas.length > 1 && (
          <Link href="/favoritas" style={{ fontSize: 12, color: '#6d745f', textDecoration: 'none', fontFamily: 'var(--font-dm-mono)', whiteSpace: 'nowrap' }}>
            Ver todas ({linhas.length}) →
          </Link>
        )}
      </div>
      <div className="sta-trilho" style={{
        display: 'flex', gap: 10, overflowX: 'auto', scrollSnapType: 'x mandatory',
        scrollbarWidth: 'none', padding: '2px 2px 10px', margin: '0 -2px',
        WebkitOverflowScrolling: 'touch',
      }}>
        {visiveis.map(l => {
          const SoloIcon = l.aviso ? IconAlertTriangle : l.solo ? SOLO_ICON[l.solo.chave] : null
          return (
            <Link key={l.id} href={`/trilhas/${l.id}`} className="sta-card" style={{
              ...CARD, flex: '0 0 172px', scrollSnapAlign: 'start', textDecoration: 'none',
              display: 'flex', flexDirection: 'column', padding: '14px 14px 13px', minHeight: 168,
              // Brilho suave da cor do veredicto no canto superior direito
              background: `radial-gradient(130% 75% at 100% 0%, ${BRILHO[l.tom]} 0%, rgba(255,255,255,0) 62%), #FFFFFF`,
            }}>
              <span style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                <span style={{
                  display: 'flex', alignItems: 'center', gap: 7, minWidth: 0,
                  fontFamily: 'var(--font-dm-mono)', fontSize: 10, fontWeight: 500, letterSpacing: '.9px',
                  textTransform: 'uppercase', color: TEXTO_TOM[l.tom], whiteSpace: 'nowrap',
                }}>
                  <span style={{
                    width: 7, height: 7, borderRadius: '50%', background: COR[l.tom], flexShrink: 0,
                    boxShadow: `0 0 0 3px ${FUNDO_TOM[l.tom]}`,
                  }} />
                  <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{l.status}</span>
                </span>
                <IconArrowUpRight className="sta-seta" size={15} style={{ color: '#B5BAAE', flexShrink: 0 }} />
              </span>
              <span style={{
                fontFamily: 'var(--font-barlow-condensed)', fontSize: 22, fontWeight: 600,
                color: '#161914', lineHeight: 1.05, letterSpacing: '.2px', marginTop: 14,
                display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden',
              }}>
                {l.nome}
              </span>
              {l.local && (
                <span style={{
                  fontFamily: 'var(--font-dm-mono)', fontSize: 10, color: '#9AA093', marginTop: 5,
                  whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
                }}>
                  {l.local}
                </span>
              )}
              <span style={{ flex: 1 }} />
              {(l.solo || l.aviso || l.chuva24 !== null) && (
                <span style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: 5, marginTop: 12 }}>
                  {(l.solo || l.aviso) && (
                    <span style={{ ...CHIP, background: '#F2F3EE', color: '#4A5045' }}>
                      {SoloIcon && <SoloIcon size={13} style={{ flexShrink: 0 }} />}
                      <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{l.aviso ?? l.solo?.texto}</span>
                    </span>
                  )}
                  {l.chuva24 !== null && (
                    <span style={{ ...CHIP, background: 'rgba(37,99,235,.08)', color: '#1D4ED8' }}>
                      <IconCloudRain size={13} style={{ flexShrink: 0 }} />
                      {l.chuva24}mm em 24h
                    </span>
                  )}
                </span>
              )}
            </Link>
          )
        })}
        {sobra > 0 && (
          <Link href="/favoritas" className="sta-card" style={{
            ...CARD, flex: '0 0 112px', scrollSnapAlign: 'start', textDecoration: 'none',
            display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
            gap: 4, minHeight: 168, background: '#F8F9F5', color: '#6d745f',
          }}>
            <span style={{ fontFamily: 'var(--font-barlow-condensed)', fontSize: 30, fontWeight: 600, lineHeight: 1 }}>+{sobra}</span>
            <span style={{ fontSize: 10, fontFamily: 'var(--font-dm-mono)', letterSpacing: '.9px', textTransform: 'uppercase' }}>ver todas</span>
          </Link>
        )}
      </div>
    </section>
  )
}

export function SuasTrilhasAgoraSkeleton() {
  return (
    <section style={{ marginBottom: 20 }} aria-hidden>
      <span style={TITULO}>Suas trilhas agora</span>
      <div style={{ display: 'flex', gap: 10, overflow: 'hidden', padding: '2px 0 10px' }}>
        {[0, 1, 2, 3].map(i => <div key={i} style={{ ...CARD, flex: '0 0 172px', height: 168, opacity: 0.6 }} />)}
      </div>
    </section>
  )
}

const CARD: React.CSSProperties = {
  background: '#FFFFFF', border: '1px solid rgba(0,0,0,.07)', borderRadius: 18,
  boxShadow: '0 2px 10px rgba(0,0,0,.05)', overflow: 'hidden',
}

const CHIP: React.CSSProperties = {
  display: 'inline-flex', alignItems: 'center', gap: 5, maxWidth: '100%', overflow: 'hidden',
  fontSize: 11, fontWeight: 500, borderRadius: 8, padding: '4px 8px', whiteSpace: 'nowrap',
}

const TITULO: React.CSSProperties = {
  fontFamily: 'var(--font-dm-mono)', fontSize: 11, letterSpacing: '1.5px',
  textTransform: 'uppercase', color: '#9AA093', display: 'block', marginBottom: 10,
}
