import Link from 'next/link'
import { IconChevronRight } from '@tabler/icons-react'
import { createSupabaseServerClient } from '@/lib/supabase-server'
import { fetchStatusAtivoPorTrilha } from '@/lib/statusTrilha'
import { condicoesArray } from '@/lib/display'
import CarrosselTrilho from './CarrosselTrilho'
import { CardTrilhaAgora, CardTrilhaEstilos, CARD_BASE, CARD_ALTURA, resumirTrilha, ordenarCards } from './CardTrilhaAgora'

// Bloco fixo no topo do Feed: condição atual das trilhas favoritas num carrossel
// horizontal de cards (scroll-snap nativo; no desktop, setas via CarrosselTrilho),
// toque leva aos detalhes.
// O card em si é o CardTrilhaAgora, o mesmo do grid de /favoritas.

const MAX_CARDS = 10
const LARGURA = 172

export default async function SuasTrilhasAgora({ favTrilhaIds }: { favTrilhaIds: string[] }) {
  if (!favTrilhaIds.length) {
    return (
      <Link href="/trilhas" style={{ ...CARD_BASE, display: 'flex', alignItems: 'center', gap: 12, padding: '14px 16px', textDecoration: 'none', marginBottom: 16 }}>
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

  const linhas = ordenarCards(trilhas.map(t => {
    const cond = condicoesArray(t.condicoes)[0]
    // previsao_24h não é coluna: é montado a partir de previsao_blocos (usado
    // pelo veredictoComAlerta pra detectar chuva prevista).
    return resumirTrilha(t, cond ? { ...cond, previsao_24h: t.previsao_blocos ?? [] } : null, statusMap[t.id])
  }))
  const visiveis = linhas.slice(0, MAX_CARDS)
  const sobra = linhas.length - visiveis.length

  return (
    <section style={{ marginBottom: 20 }}>
      <CardTrilhaEstilos />
      <style>{'.sta-trilho::-webkit-scrollbar{display:none}'}</style>
      <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 12, marginBottom: 10 }}>
        <span style={{ ...TITULO, marginBottom: 0 }}>Suas trilhas agora</span>
        {linhas.length > 1 && (
          <Link href="/favoritas" style={{ fontSize: 12, color: '#6d745f', textDecoration: 'none', fontFamily: 'var(--font-dm-mono)', whiteSpace: 'nowrap' }}>
            Ver todas ({linhas.length}) →
          </Link>
        )}
      </div>
      <CarrosselTrilho style={{
        display: 'flex', gap: 10, overflowX: 'auto', scrollSnapType: 'x mandatory',
        scrollbarWidth: 'none', padding: '2px 2px 10px', margin: '0 -2px',
        WebkitOverflowScrolling: 'touch',
      }}>
        {visiveis.map(l => (
          <CardTrilhaAgora key={l.id} card={l} style={{ flex: `0 0 ${LARGURA}px`, scrollSnapAlign: 'start' }} />
        ))}
        {sobra > 0 && (
          <Link href="/favoritas" className="sta-card" style={{
            ...CARD_BASE, flex: '0 0 112px', scrollSnapAlign: 'start', textDecoration: 'none',
            display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
            gap: 4, minHeight: CARD_ALTURA, background: '#F8F9F5', color: '#6d745f',
          }}>
            <span style={{ fontFamily: 'var(--font-barlow-condensed)', fontSize: 30, fontWeight: 600, lineHeight: 1 }}>+{sobra}</span>
            <span style={{ fontSize: 10, fontFamily: 'var(--font-dm-mono)', letterSpacing: '.9px', textTransform: 'uppercase' }}>ver todas</span>
          </Link>
        )}
      </CarrosselTrilho>
    </section>
  )
}

export function SuasTrilhasAgoraSkeleton() {
  return (
    <section style={{ marginBottom: 20 }} aria-hidden>
      <span style={TITULO}>Suas trilhas agora</span>
      <div style={{ display: 'flex', gap: 10, overflow: 'hidden', padding: '2px 0 10px' }}>
        {[0, 1, 2, 3].map(i => <div key={i} style={{ ...CARD_BASE, flex: `0 0 ${LARGURA}px`, height: CARD_ALTURA, opacity: 0.6 }} />)}
      </div>
    </section>
  )
}

const TITULO: React.CSSProperties = {
  fontFamily: 'var(--font-dm-mono)', fontSize: 11, letterSpacing: '1.5px',
  textTransform: 'uppercase', color: '#9AA093', display: 'block', marginBottom: 10,
}
