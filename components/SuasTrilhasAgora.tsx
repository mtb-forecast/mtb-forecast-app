import Link from 'next/link'
import { IconChevronRight } from '@tabler/icons-react'
import { createSupabaseServerClient } from '@/lib/supabase-server'
import { selecionarVeredicto, veredictoComAlerta } from '@/lib/veredicto'
import { fetchStatusAtivoPorTrilha, statusTrilhaLabel } from '@/lib/statusTrilha'
import { condicoesArray } from '@/lib/display'
import { formatLocalidade } from '@/lib/geocoding'

// Bloco fixo no topo do Feed: condição atual das trilhas favoritas, uma linha por
// trilha, toque leva aos detalhes. Substitui a lista de favoritas do antigo /dashboard.

const MAX_LINHAS = 6

type Tom = 'verde' | 'amarelo' | 'vermelho' | 'cinza'

const COR: Record<Tom, string> = {
  verde: '#22C55E', amarelo: '#F59E0B', vermelho: '#EF4444', cinza: '#C4C8BE',
}
const ORDEM: Record<Tom, number> = { verde: 0, amarelo: 1, vermelho: 2, cinza: 3 }

const SOLO_CURTO: Record<string, string> = {
  'SECO': 'solo seco',
  'GRIP PERFEITO': 'grip perfeito',
  'BOA ADERÊNCIA - ÚMIDO': 'solo úmido',
  'BAIXA ADERÊNCIA': 'solo escorregadio',
}

// Prioridade EVITAR/ESPERAR > ALERTA > LIBERADO (CLAUDE.md) — nunca match exato.
function classificar(v: string | null): { tom: Tom; label: string } {
  if (!v) return { tom: 'cinza', label: 'Aguardando dados' }
  const u = v.toUpperCase()
  if (u.includes('ESPERAR') || u.includes('EVITAR')) return { tom: 'vermelho', label: 'Melhor esperar' }
  if (u.includes('ALERTA')) return { tom: 'amarelo', label: 'Liberado com alerta' }
  if (u.includes('LIBERADO')) return { tom: 'verde', label: 'Drop liberado' }
  return { tom: 'cinza', label: 'Aguardando dados' }
}

type Linha = { id: string; nome: string; local: string; tom: Tom; resumo: string }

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

    const partes = [label]
    const solo = cond?.aderencia_status ? SOLO_CURTO[cond.aderencia_status] : null
    if (solo && tom !== 'cinza' && label !== 'Trilha fechada') partes.push(solo)
    const aviso = status.find(s => s !== 'fechada' && s !== 'manutencao')
    if (aviso) partes.push(statusTrilhaLabel(aviso)?.label ?? aviso)

    return {
      id: t.id,
      nome: t.name,
      local: formatLocalidade(t.localidades, t.regiao),
      tom,
      resumo: partes.join(' · '),
    }
  })

  linhas.sort((a, b) => ORDEM[a.tom] - ORDEM[b.tom] || a.nome.localeCompare(b.nome, 'pt-BR'))
  const visiveis = linhas.slice(0, MAX_LINHAS)

  return (
    <section style={{ marginBottom: 20 }}>
      <span style={TITULO}>Suas trilhas agora</span>
      <div style={CARD}>
        {visiveis.map((l, i) => (
          <Link key={l.id} href={`/trilhas/${l.id}`} style={{
            display: 'flex', alignItems: 'center', gap: 12, padding: '12px 16px',
            textDecoration: 'none', borderTop: i === 0 ? 'none' : '1px solid rgba(0,0,0,.06)',
          }}>
            <span aria-hidden style={{ width: 10, height: 10, borderRadius: '50%', background: COR[l.tom], flexShrink: 0 }} />
            <span style={{ flex: 1, minWidth: 0 }}>
              <span style={{ display: 'block', fontSize: 14, fontWeight: 600, color: '#1A1D18', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                {l.nome}
              </span>
              <span style={{ display: 'block', fontSize: 12, color: '#6B7066', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                {l.resumo}{l.local ? ` — ${l.local}` : ''}
              </span>
            </span>
            <IconChevronRight size={16} style={{ color: '#9AA093', flexShrink: 0 }} />
          </Link>
        ))}
        {linhas.length > MAX_LINHAS && (
          <Link href="/favoritas" style={{
            display: 'block', textAlign: 'center', padding: '10px 16px', fontSize: 12,
            color: '#6d745f', textDecoration: 'none', borderTop: '1px solid rgba(0,0,0,.06)',
            fontFamily: 'var(--font-dm-mono)',
          }}>
            Ver todas as {linhas.length} favoritas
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
      <div style={{ ...CARD, height: 132, opacity: 0.6 }} />
    </section>
  )
}

const CARD: React.CSSProperties = {
  background: '#FFFFFF', border: '1px solid rgba(0,0,0,.07)', borderRadius: 16,
  boxShadow: '0 2px 10px rgba(0,0,0,.05)', overflow: 'hidden',
}

const TITULO: React.CSSProperties = {
  fontFamily: 'var(--font-dm-mono)', fontSize: 11, letterSpacing: '1.5px',
  textTransform: 'uppercase', color: '#9AA093', display: 'block', marginBottom: 10,
}
