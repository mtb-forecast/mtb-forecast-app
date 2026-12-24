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

// Curvas de nível (mesmo traço oliva dos heros) desenhadas pro tamanho do card:
// um "morro" no canto. Vai uma vez só no <style>, não repetido por card.
// url() sem aspas e com ' ( ) codificados: o React escapa aspas no texto do <style>.
const TOPO_CARD = `url(data:image/svg+xml,${encodeURIComponent(
  "<svg xmlns='http://www.w3.org/2000/svg' width='200' height='200' viewBox='0 0 200 200'>" +
  "<g fill='none' stroke='#6d745f' stroke-opacity='0.2' stroke-width='1'>" +
  "<path d='M185 32Q188 34 187 37Q187 40 185 42Q183 44 180 45Q177 47 174 47Q171 47 168 47Q165 46 162 46Q159 46 155 45Q152 45 150 42Q148 40 150 37Q151 34 152 32Q153 30 154 27Q155 25 157 23Q159 22 162 20Q165 19 168 18Q172 18 175 19Q178 21 179 24Q180 26 181 28Q183 30 185 32Z'/><path d='M205 29Q209 34 207 39Q205 45 200 48Q195 52 190 54Q185 57 179 58Q174 59 168 59Q162 59 156 59Q149 60 142 57Q135 55 134 50Q133 44 135 39Q138 34 138 30Q138 25 139 21Q140 16 145 12Q149 9 155 7Q161 4 168 4Q175 4 180 7Q185 11 187 15Q190 20 195 22Q200 25 205 29Z'/><path d='M227 26Q232 34 226 42Q221 49 213 54Q206 59 199 63Q193 68 185 71Q177 73 168 74Q159 75 148 75Q138 75 129 70Q120 65 121 56Q121 47 122 41Q124 34 122 27Q119 20 121 12Q123 4 131 -0Q139 -5 149 -8Q158 -10 168 -9Q178 -9 185 -3Q192 2 197 7Q203 11 213 15Q222 19 227 26Z'/><path d='M251 23Q253 34 243 43Q233 52 225 59Q217 66 210 74Q203 82 192 86Q181 91 168 92Q155 93 140 92Q126 91 117 82Q108 73 109 62Q110 51 108 42Q106 34 100 24Q94 13 99 3Q104 -8 117 -13Q130 -18 142 -20Q155 -23 168 -22Q180 -20 190 -15Q200 -9 210 -5Q221 -1 235 5Q248 11 251 23Z'/><path d='M271 19Q268 34 255 45Q243 55 237 66Q232 76 224 88Q216 99 201 105Q185 111 168 111Q150 112 133 108Q116 104 108 92Q99 79 98 67Q96 54 88 44Q79 34 73 19Q66 5 76 -7Q87 -19 105 -24Q122 -28 137 -32Q153 -35 168 -34Q183 -33 197 -29Q211 -24 227 -20Q244 -16 259 -6Q274 4 271 19Z'/><path d='M286 16Q278 34 267 47Q256 59 254 74Q253 90 242 105Q232 121 211 125Q190 130 168 129Q147 128 128 121Q109 114 99 100Q89 86 82 73Q76 60 60 47Q45 34 41 15Q38 -3 56 -15Q75 -27 95 -32Q116 -37 133 -43Q149 -49 168 -50Q187 -51 206 -47Q225 -43 246 -37Q267 -31 281 -16Q294 -2 286 16Z'/><path d='M297 14Q286 34 282 50Q277 65 279 87Q281 108 264 125Q248 142 221 144Q193 146 169 143Q144 140 123 132Q101 124 88 110Q75 95 60 82Q46 69 27 51Q8 34 12 12Q16 -9 42 -21Q67 -32 88 -39Q109 -47 127 -57Q145 -68 169 -71Q192 -74 217 -69Q241 -64 264 -55Q288 -45 298 -25Q307 -6 297 14Z'/><path d='M309 13Q301 34 306 54Q310 75 311 102Q312 129 286 144Q261 160 228 158Q196 156 169 154Q142 151 117 145Q92 138 72 123Q53 109 31 94Q9 79 -8 57Q-26 34 -11 11Q3 -13 33 -24Q62 -36 80 -49Q97 -62 118 -79Q139 -95 169 -98Q198 -100 227 -92Q255 -84 279 -69Q303 -55 310 -32Q316 -8 309 13Z'/>" +
  "</g></svg>"
).replace(/'/g, '%27').replace(/\(/g, '%28').replace(/\)/g, '%29')})`

const CSS_CARDS = [
  '.sta-trilho::-webkit-scrollbar{display:none}',
  '.sta-card{transition:transform .15s,box-shadow .15s}',
  '.sta-card:hover{transform:translateY(-2px);box-shadow:0 8px 22px rgba(0,0,0,.09)}',
  '.sta-seta{transition:transform .15s,color .15s}',
  '.sta-card:hover .sta-seta{transform:translate(2px,-2px);color:#6d745f}',
  // Camadas: curvas de nível > brilho da cor do veredicto (--brilho) > branco
  `.sta-topo{background:${TOPO_CARD} no-repeat right -34px top -28px/230px 230px,` +
  'radial-gradient(130% 75% at 100% 0%,var(--brilho) 0%,rgba(255,255,255,0) 62%),#FFFFFF}',
  // Varia a posição do morro entre cards vizinhos
  '.sta-topo:nth-child(3n+2){background-position:right -70px top -60px,0 0,0 0}',
  '.sta-topo:nth-child(3n){background-position:right -10px top -5px,0 0,0 0;background-size:200px 200px,auto,auto}',
].join('')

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
      <style>{CSS_CARDS}</style>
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
            <Link key={l.id} href={`/trilhas/${l.id}`} className="sta-card sta-topo" style={{
              ...CARD, flex: '0 0 172px', scrollSnapAlign: 'start', textDecoration: 'none',
              display: 'flex', flexDirection: 'column', padding: '14px 14px 13px', minHeight: 168,
              // Fundo (curvas + brilho) vem da classe .sta-topo — o branco inline do
              // CARD venceria a classe, por isso é removido; aqui só vai a cor.
              background: undefined,
              ['--brilho' as string]: BRILHO[l.tom],
            } as React.CSSProperties}>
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
