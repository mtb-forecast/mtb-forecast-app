import Link from 'next/link'
import { redirect } from 'next/navigation'
import type { SupabaseClient } from '@supabase/supabase-js'
import {
  IconArrowUpRight,
  IconBolt,
  IconClock,
  IconCloudRain,
  IconDroplet,
  IconMail,
  IconMap2,
  IconMapPin,
  IconMessage2,
  IconPlus,
  IconRoute,
  IconSparkles,
} from '@tabler/icons-react'
import { createSupabaseServerClient } from '@/lib/supabase-server'
import { buscarAlertasRisco, type AlertaRisco } from '@/lib/alertasRisco'
import { condicoesArray } from '@/lib/display'
import { fetchStatusAtivoPorTrilha } from '@/lib/statusTrilha'
import { REPORT_SCHEDULE } from '@/lib/schedule'
import { LIMITE_FAVORITAS } from '@/lib/limites'
import CarrosselTrilho from '@/components/CarrosselTrilho'
import {
  CardTrilhaAgora, CardTrilhaEstilos, resumirTrilha, COR, TEXTO_TOM, FUNDO_TOM,
  type CardTrilha, type Tom,
} from '@/components/CardTrilhaAgora'

// Curvas de nível dos heros (mesmo desenho de antes, agora inline no SVG)
const TOPO_PATHS = [
  'M450,120 C560,110 650,180 660,290 C670,400 620,500 520,560 C420,620 300,600 240,510 C180,420 190,300 270,220 C330,160 390,130 450,120 Z',
  'M450,80 C590,65 700,150 715,290 C730,430 665,555 545,625 C425,695 285,670 205,565 C130,465 145,315 240,220 C310,150 380,95 450,80 Z',
  'M450,40 C620,20 750,120 770,290 C790,460 705,610 560,690 C420,770 250,735 155,610 C65,490 85,310 200,200 C290,110 370,60 450,40 Z',
  'M450,0 C650,-25 800,90 825,290 C850,490 745,665 575,755 C415,845 220,800 110,655 C0,515 25,300 155,175 C265,70 360,25 450,0 Z',
  'M450,-40 C680,-70 850,60 880,290 C910,520 785,720 590,820 C410,915 190,865 65,700 C-55,540 -25,290 110,150 C240,10 350,-10 450,-40 Z',
]

function Topo({ style, opacidade }: { style: React.CSSProperties; opacidade: number }) {
  return (
    <svg aria-hidden viewBox="0 0 900 900" fill="none" stroke="#6d745f" strokeOpacity={opacidade} strokeWidth={1.4}
      style={{ position: 'absolute', pointerEvents: 'none', ...style }}>
      {TOPO_PATHS.map(d => <path key={d} d={d} />)}
    </svg>
  )
}

// ── Vitrine do topo: trilhas reais com análise da última rodada ──────────────

type Vitrine = { cards: CardTrilha[]; alertas: Record<string, AlertaRisco[]>; analise: { id: string; nome: string; texto: string } | null; geradoEm: string | null }

const MAX_CARDS = 6

async function buscarVitrine(sb: SupabaseClient): Promise<Vitrine | null> {
  try {
    // Só trilhas monitoradas têm análise (texto_dinamico); as demais ficam com
    // "Favorite esta trilha…" e não servem de vitrine.
    const { data: conds } = await sb
      .from('condicoes')
      .select(`
        trilha_id, veredicto, veredicto_12h,
        aderencia_status, aderencia_futura_status, aderencia_futura_label,
        rajada_max_kmh, alerta_vento_nivel, texto_dinamico, gerado_em
      `)
      .not('texto_dinamico', 'is', null)
      .order('gerado_em', { ascending: false })
      .limit(120)
    const lista = condicoesArray(conds)
    if (!lista.length) return null
    const ids = [...new Set(lista.map((c: { trilha_id: string }) => c.trilha_id))]

    // Duas queries em vez de embed (embeds aninhados podem falhar em silêncio)
    const [{ data: trilhas }, { data: blocos }, status] = await Promise.all([
      sb.from('trilhas')
        .select('id, name, regiao, exposicao, localidades(cidade, estado, localidade)')
        .in('id', ids)
        .eq('aprovada', true),
      sb.from('previsao_blocos')
        .select('trilha_id, bloco, rain_mm')
        .in('trilha_id', ids),
      fetchStatusAtivoPorTrilha(sb, ids).catch(() => ({} as Record<string, string[]>)),
    ])
    if (!trilhas?.length) return null

    const blocosPor: Record<string, { bloco: number; rain_mm: number }[]> = {}
    for (const b of blocos ?? []) (blocosPor[b.trilha_id] ??= []).push(b)
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const condPor: Record<string, any> = {}
    for (const c of lista) if (!condPor[c.trilha_id]) condPor[c.trilha_id] = c

    const itens = trilhas.map(t => {
      const cond = { ...condPor[t.id], previsao_24h: blocosPor[t.id] ?? null }
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const card = resumirTrilha(t as any, cond, status[t.id])
      return { card, texto: cond.texto_dinamico as string, geradoEm: cond.gerado_em as string }
    }).filter(i => i.card.tom !== 'cinza')
    if (!itens.length) return null

    // Uma de cada cor (verde, amarelo, vermelho) e o resto completando; a escolha
    // gira de hora em hora para a vitrine não ficar sempre igual.
    const giro = Math.floor(Date.now() / 3_600_000)
    const porTom = (tom: Tom) => itens.filter(i => i.card.tom === tom)
    const escolhidos: typeof itens = []
    for (const tom of ['verde', 'amarelo', 'vermelho'] as Tom[]) {
      const grupo = porTom(tom)
      if (grupo.length) escolhidos.push(grupo[giro % grupo.length])
    }
    const resto = itens.filter(i => !escolhidos.includes(i))
    for (let k = 0; escolhidos.length < MAX_CARDS && resto.length; k++) {
      escolhidos.push(resto.splice((giro + k * 7) % resto.length, 1)[0])
    }

    const destaque = escolhidos[0]
    const geradoEm = escolhidos.map(i => i.geradoEm).sort().at(-1) ?? null
    // Calor e fogo nos cards da vitrine, como no app (falha = sem chip)
    const alertas = await buscarAlertasRisco(sb, escolhidos.map(i => i.card.id))
    return {
      cards: escolhidos.map(i => i.card),
      alertas,
      analise: destaque.texto ? { id: destaque.card.id, nome: destaque.card.nome, texto: destaque.texto } : null,
      geradoEm,
    }
  } catch {
    return null
  }
}

function tempoAtras(iso: string | null): string | null {
  if (!iso) return null
  const min = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60_000))
  if (min < 60) return `há ${min} min`
  const h = Math.round(min / 60)
  return h < 48 ? `há ${h}h` : null
}

// ── Conteúdo fixo ─────────────────────────────────────────────────────────────

const VEREDICTOS: { tom: Tom; nome: string; desc: string }[] = [
  { tom: 'verde', nome: 'Liberado', desc: 'Solo firme e nada de chuva forte chegando. Pode ir.' },
  { tom: 'amarelo', nome: 'Com alerta', desc: 'Dá pra pedalar, mas tem um porém: chuva nas próximas horas, vento forte ou trecho úmido. Veja os alertas antes.' },
  { tom: 'vermelho', nome: 'Melhor esperar', desc: 'Solo encharcado ou temporal a caminho. Poupa a trilha (e o seu câmbio).' },
]

const PASSOS = [
  {
    Icon: IconCloudRain, fundo: 'rgba(37,99,235,.08)', cor: '#1D4ED8',
    titulo: 'A chuva que caiu de verdade',
    desc: 'Cruzamos mais de uma fonte de dados de chuva no ponto exato de cada trilha, incluindo a pancada da madrugada que os modelos demoram a enxergar.',
  },
  {
    Icon: IconDroplet, fundo: '#F2F3EE', cor: '#4A5045',
    titulo: 'Quanto tempo o solo leva pra secar',
    desc: 'Terra, areia ou pedra; mata fechada ou trilha aberta; inverno ou verão. Cada trilha tem o seu ritmo, e o modelo leva em conta a região.',
  },
  {
    Icon: IconClock, fundo: 'rgba(34,197,94,.14)', cor: '#15803D',
    titulo: 'O veredicto e a hora certa',
    desc: 'Somamos a previsão das próximas horas e dias e entregamos a cor, a análise em português claro e o melhor horário pra sair.',
  },
]

const DIAS_EXTENSO: Record<string, string> = {
  'Seg–Dom': 'todos os dias', 'Sex–Dom': 'sexta a domingo', 'Sex–Sáb': 'sexta e sábado',
}

const LEGENDA_MAPA: { cor: string; nome: string }[] = [
  { cor: COR.verde, nome: 'Liberado' },
  { cor: COR.amarelo, nome: 'Com alerta' },
  { cor: COR.vermelho, nome: 'Esperar' },
  { cor: '#7C3AED', nome: 'Pump track' },
]

const CSS = `
.lp, .lp * { box-sizing: border-box; }
.lp a:focus-visible { outline: 3px solid #C5CDA8; outline-offset: 2px; }
.lp-wrap { max-width: 1200px; margin: 0 auto; padding-left: 24px; padding-right: 24px; }
.lp-eyebrow { font-family: var(--font-dm-mono); font-size: 11px; letter-spacing: 1.4px; text-transform: uppercase; color: #6d745f; }
.lp-h2 { font-family: var(--font-barlow-condensed); font-weight: 800; font-size: clamp(34px, 4.6vw, 48px); line-height: 1; text-transform: uppercase; margin: 10px 0 28px; color: #161914; }
.lp-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; }
.lp-grid-3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px; }
.lp-box { background: #fff; border: 1px solid rgba(0,0,0,.07); border-radius: 18px; padding: 22px; }
.lp-p { margin: 12px 0 0; font-size: 15px; line-height: 1.6; color: #4A5045; }
.lp-ico { width: 40px; height: 40px; border-radius: 12px; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; }
.lp-h3 { font-family: var(--font-barlow-condensed); font-weight: 700; font-size: 22px; text-transform: uppercase; margin: 0; color: #161914; }
.lp-span2 { grid-column: span 2; }
.lp-btn { display: inline-flex; align-items: center; gap: 10px; text-decoration: none; font-weight: 700; white-space: nowrap; transition: transform .15s, box-shadow .15s; }
.lp-btn:hover { transform: translateY(-1px); box-shadow: 0 8px 20px rgba(0,0,0,.18); }
.lp-ghost { transition: border-color .15s; }
.lp-ghost:hover { border-color: rgba(244,243,239,.5) !important; }
.lp-nav-link { display: inline-flex; align-items: center; height: 44px; padding: 0 16px; border-radius: 12px; border: 1px solid rgba(244,243,239,.28); background: rgba(244,243,239,.06); color: #F4F3EF; text-decoration: none; font-size: 14px; font-weight: 600; white-space: nowrap; transition: background .15s, border-color .15s; }
.lp-nav-link:hover { background: rgba(244,243,239,.12); border-color: rgba(244,243,239,.5); }
.lp-analise { display: -webkit-box; -webkit-line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; }
.sta-trilho::-webkit-scrollbar { display: none; }
@media (max-width: 720px) {
  .lp-hide-sm { display: none !important; }
  .lp-span2 { grid-column: auto; }
}
`

export default async function LandingPage() {
  const supabase = await createSupabaseServerClient()
  const { data: { user } } = await supabase.auth.getUser()
  if (user) {
    redirect('/feed')
  }

  const vitrine = await buscarVitrine(supabase)
  const atualizado = tempoAtras(vitrine?.geradoEm ?? null)

  return (
    <div className="lp" style={{ fontFamily: 'var(--font-dm-sans)', color: '#161914', background: '#F5F6F2', minHeight: '100vh', overflowX: 'hidden' }}>
      <style>{CSS}</style>
      <CardTrilhaEstilos />

      {/* ── HERO ── */}
      <section style={{ position: 'relative', overflow: 'hidden', background: '#12140F', color: '#F4F3EF' }}>
        <Topo opacidade={0.22} style={{ right: -180, top: -220, width: 1100, height: 1100 }} />

        <nav className="lp-wrap" style={{ position: 'relative', paddingTop: 20, paddingBottom: 20, display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 16 }}>
          <Link href="/" style={{ display: 'flex', alignItems: 'center', gap: 10, textDecoration: 'none', color: '#F4F3EF' }}>
            <span style={{ width: 30, height: 30, borderRadius: 9, background: '#F4F3EF', display: 'inline-flex', alignItems: 'center', justifyContent: 'center' }}>
              <IconBolt size={17} stroke={2.4} color="#12140F" />
            </span>
            <span style={{ fontFamily: 'var(--font-barlow-condensed)', fontWeight: 800, fontSize: 18, letterSpacing: 1, textTransform: 'uppercase', whiteSpace: 'nowrap' }}>
              MTB Forecaster
            </span>
          </Link>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <a href="#como-funciona" className="lp-nav-link lp-hide-sm">Como funciona</a>
            <Link href="/login" className="lp-nav-link">Entrar</Link>
            <Link href="/cadastro" className="lp-btn lp-hide-sm" style={{ height: 44, fontSize: 14, color: '#12140F', background: '#F4F3EF', padding: '0 18px', borderRadius: 12 }}>
              Criar conta
            </Link>
          </div>
        </nav>

        <div className="lp-wrap" style={{ position: 'relative', paddingTop: 48, paddingBottom: 72, display: 'flex', flexWrap: 'wrap', gap: 48, alignItems: 'center' }}>
          <div style={{ flex: '1 1 440px', minWidth: 0 }}>
            <span style={{
              display: 'inline-flex', alignItems: 'center', gap: 8, padding: '7px 12px 7px 9px', borderRadius: 999,
              background: 'rgba(244,243,239,.08)', border: '1px solid rgba(244,243,239,.12)',
              fontFamily: 'var(--font-dm-mono)', fontSize: 11, letterSpacing: 1, textTransform: 'uppercase', color: '#C5CDA8',
            }}>
              <IconMapPin size={14} />
              Trilhas MTB e pump tracks · Brasil
            </span>
            <h1 style={{
              fontFamily: 'var(--font-barlow-condensed)', fontWeight: 800, fontSize: 'clamp(52px, 7vw, 88px)',
              lineHeight: 0.95, textTransform: 'uppercase', margin: '22px 0 20px', letterSpacing: 0.5,
            }}>
              Saiba antes<br />de pedalar.
            </h1>
            <p style={{ fontSize: 18, lineHeight: 1.6, color: '#B5BAAE', maxWidth: 480, margin: '0 0 30px' }}>
              A gente olha a chuva que caiu, o tipo de solo e a previsão pra cada trilha, e te diz em
              uma palavra se dá pra ir: <strong style={{ color: '#F4F3EF' }}>liberado</strong>,{' '}
              <strong style={{ color: '#F4F3EF' }}>com alerta</strong> ou{' '}
              <strong style={{ color: '#F4F3EF' }}>melhor esperar</strong>.
            </p>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12 }}>
              <Link href="/cadastro" className="lp-btn" style={{ height: 52, padding: '0 22px 0 8px', borderRadius: 14, background: '#F4F3EF', color: '#12140F', fontSize: 15 }}>
                <span style={{ width: 36, height: 36, borderRadius: 10, background: '#6d745f', display: 'inline-flex', alignItems: 'center', justifyContent: 'center' }}>
                  <IconArrowUpRight size={18} color="#F4F3EF" />
                </span>
                Criar conta grátis
              </Link>
              <Link href="/mapa" className="lp-btn lp-ghost" style={{ height: 52, padding: '0 20px', borderRadius: 14, border: '1px solid rgba(244,243,239,.22)', color: '#F4F3EF', fontSize: 15, fontWeight: 500 }}>
                <IconMap2 size={18} />
                Ver o mapa de trilhas
              </Link>
            </div>
            <p style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 12, color: '#8E9585', margin: '24px 0 0', lineHeight: 1.7 }}>
              Previsão atualizada a cada 4 horas · Report por e-mail das suas trilhas
            </p>
          </div>

          {vitrine && (
            <div style={{ flex: '1 1 460px', minWidth: 0 }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, marginBottom: 12 }}>
                <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 11, letterSpacing: 1.2, textTransform: 'uppercase', color: '#8E9585' }}>
                  Trilhas agora
                </span>
                {atualizado && (
                  <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 11, color: '#8E9585' }}>solo calculado {atualizado}</span>
                )}
              </div>
              <CarrosselTrilho style={{
                display: 'flex', gap: 12, overflowX: 'auto', scrollSnapType: 'x mandatory',
                scrollbarWidth: 'none', padding: '2px 2px 4px', margin: '0 -2px',
              }}>
                {vitrine.cards.map(c => (
                  <CardTrilhaAgora key={c.id} card={c} href={`/t/${c.id}`} alertas={vitrine.alertas[c.id]}
                    style={{ flex: '0 0 210px', scrollSnapAlign: 'start' }} />
                ))}
              </CarrosselTrilho>

              {vitrine.analise && (
                <div style={{ marginTop: 14, borderRadius: 18, padding: '16px 18px', background: 'rgba(244,243,239,.06)', border: '1px solid rgba(244,243,239,.1)' }}>
                  <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, letterSpacing: 1.2, textTransform: 'uppercase', color: '#C5CDA8' }}>
                    Análise · {vitrine.analise.nome}
                  </span>
                  <p className="lp-analise" style={{ margin: '8px 0 0', fontSize: 14, lineHeight: 1.6, color: '#D9DCD2' }}>
                    {vitrine.analise.texto}
                  </p>
                  <Link href={`/t/${vitrine.analise.id}`} style={{
                    display: 'inline-flex', alignItems: 'center', gap: 4, marginTop: 10, fontSize: 13, fontWeight: 600,
                    color: '#C5CDA8', textDecoration: 'none',
                  }}>
                    Ver a trilha <IconArrowUpRight size={14} />
                  </Link>
                </div>
              )}
            </div>
          )}
        </div>
      </section>

      {/* ── COMO LER O VEREDICTO ── */}
      <section className="lp-wrap" style={{ paddingTop: 72, paddingBottom: 24 }}>
        <span className="lp-eyebrow">Uma palavra, sem achismo</span>
        <h2 className="lp-h2">Três cores. Você decide em 5 segundos.</h2>
        <div className="lp-grid">
          {VEREDICTOS.map(v => (
            <div key={v.tom} className="lp-box">
              <span style={{
                display: 'inline-flex', alignItems: 'center', gap: 8, fontFamily: 'var(--font-dm-mono)', fontSize: 11,
                fontWeight: 500, letterSpacing: 1, textTransform: 'uppercase', color: TEXTO_TOM[v.tom],
              }}>
                <span style={{ width: 8, height: 8, borderRadius: '50%', background: COR[v.tom], boxShadow: `0 0 0 4px ${FUNDO_TOM[v.tom]}` }} />
                {v.nome}
              </span>
              <p className="lp-p">{v.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* ── COMO FUNCIONA ── */}
      <section id="como-funciona" className="lp-wrap" style={{ paddingTop: 56, paddingBottom: 24, scrollMarginTop: 16 }}>
        <span className="lp-eyebrow">Como funciona</span>
        <h2 className="lp-h2">Do céu até o chão da trilha</h2>
        <div className="lp-grid">
          {PASSOS.map(({ Icon, fundo, cor, titulo, desc }, i) => (
            <div key={titulo} className="lp-box">
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <span className="lp-ico" style={{ background: fundo, color: cor }}><Icon size={20} /></span>
                <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, letterSpacing: 1.2, textTransform: 'uppercase', color: '#6B7066' }}>
                  Passo {i + 1}
                </span>
              </div>
              <h3 className="lp-h3" style={{ fontSize: 24, margin: '16px 0 0' }}>{titulo}</h3>
              <p className="lp-p" style={{ marginTop: 8 }}>{desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* ── O QUE VEM JUNTO ── */}
      <section className="lp-wrap" style={{ paddingTop: 56, paddingBottom: 24 }}>
        <span className="lp-eyebrow">O que vem junto</span>
        <h2 className="lp-h2">Trilha, bike park e pump track</h2>
        <div className="lp-grid-3">
          <div className="lp-box">
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <span className="lp-ico" style={{ background: '#F2F3EE', color: '#4A5045' }}><IconMail size={20} /></span>
              <h3 className="lp-h3">Report por e-mail</h3>
            </div>
            <p className="lp-p" style={{ marginBottom: 14 }}>
              A condição das trilhas que você monitora chega na caixa de entrada, antes do grupo do pedal.
            </p>
            <div style={{ display: 'grid', gridTemplateColumns: `repeat(${REPORT_SCHEDULE.length}, minmax(0, 1fr))`, gap: 8 }}>
              {REPORT_SCHEDULE.map(r => (
                <div key={r.hora} style={{ background: '#F5F6F2', borderRadius: 12, padding: '10px 12px' }}>
                  <div style={{ fontFamily: 'var(--font-barlow-condensed)', fontWeight: 700, fontSize: 24, lineHeight: 1 }}>{r.hora}</div>
                  <div style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, color: '#6B7066', marginTop: 4 }}>
                    {DIAS_EXTENSO[r.dias] ?? r.dias}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="lp-box">
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <span className="lp-ico" style={{ background: '#F2F3EE', color: '#4A5045' }}><IconMap2 size={20} /></span>
              <h3 className="lp-h3">Mapa com tudo</h3>
            </div>
            <p className="lp-p" style={{ marginBottom: 14 }}>
              Cada trilha é um pino com a cor do veredicto. Toca e vê solo, última chuva e o caminho até lá.
            </p>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
              {LEGENDA_MAPA.map(l => (
                <span key={l.nome} style={{
                  display: 'inline-flex', alignItems: 'center', gap: 6, fontFamily: 'var(--font-dm-mono)', fontSize: 10,
                  textTransform: 'uppercase', letterSpacing: 0.6, color: '#4A5045', background: '#F5F6F2', borderRadius: 999, padding: '5px 9px',
                }}>
                  <span style={{ width: 7, height: 7, borderRadius: '50%', background: l.cor }} />
                  {l.nome}
                </span>
              ))}
            </div>
          </div>

          <div className="lp-box">
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <span className="lp-ico" style={{ background: '#F2F3EE', color: '#4A5045' }}><IconMessage2 size={20} /></span>
              <h3 className="lp-h3">Quem pedalou conta</h3>
            </div>
            <p className="lp-p">
              Avaliações e check-ins de quem acabou de voltar, e avisos da comunidade: trilha fechada,
              árvore caída, sem manutenção.
            </p>
          </div>

          <div className="lp-box" style={{ borderColor: 'rgba(124,58,237,.18)' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <span className="lp-ico" style={{ background: 'rgba(124,58,237,.1)', color: '#6D28D9' }}><IconRoute size={20} /></span>
              <h3 className="lp-h3">Pump tracks</h3>
            </div>
            <p className="lp-p">
              Previsão de chuva e vento, piso, extensão, fotos e reviews dos pump tracks — com pino roxo no mapa.
            </p>
          </div>

          <div className="lp-box lp-span2" style={{ background: '#1A1D18', borderColor: '#1A1D18', color: '#F4F3EF', minWidth: 0 }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 18 }}>
              <div style={{ flex: '1 1 320px', minWidth: 0 }}>
                <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 12 }}>
                  <span className="lp-ico" style={{ background: 'rgba(167,139,250,.18)', color: '#C4B5FD' }}><IconSparkles size={20} /></span>
                  <h3 className="lp-h3" style={{ color: '#F4F3EF' }}>Seu report vira painel e áudio</h3>
                  <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, textTransform: 'uppercase', color: '#C4B5FD', background: 'rgba(124,58,237,.28)', padding: '3px 8px', borderRadius: 999 }}>IA</span>
                </div>
                <p className="lp-p" style={{ color: '#B5BAAE' }}>
                  Conecte o Muse (agente de IA da Meta) ao seu Gmail e cada report vira um painel das suas
                  trilhas com resumo em voz.
                </p>
              </div>
              <Link href="/muse" className="lp-btn" style={{ height: 46, padding: '0 18px', borderRadius: 12, background: '#F4F3EF', color: '#12140F', fontSize: 14 }}>
                Ver como conectar
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* ── CADASTRE ── */}
      <section className="lp-wrap" style={{ paddingTop: 40, paddingBottom: 72 }}>
        <div className="lp-box" style={{ padding: 26, display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 18 }}>
          <div style={{ flex: '1 1 380px', minWidth: 0 }}>
            <h3 className="lp-h3" style={{ fontWeight: 800, fontSize: 30, lineHeight: 1.05, marginBottom: 8 }}>
              Sua trilha não está aqui? Cadastre.
            </h3>
            <p className="lp-p" style={{ marginTop: 0 }}>
              Suba o GPX: a gente tira traçado, distância e desnível do arquivo. No próximo ciclo ela já
              ganha veredicto pra todo mundo ver.
            </p>
          </div>
          <Link href="/trilhas/cadastrar" className="lp-btn" style={{ height: 50, padding: '0 20px 0 7px', borderRadius: 14, background: '#1A1D18', color: '#F4F3EF', fontSize: 15 }}>
            <span style={{ width: 36, height: 36, borderRadius: 10, background: '#6d745f', display: 'inline-flex', alignItems: 'center', justifyContent: 'center' }}>
              <IconPlus size={18} color="#F4F3EF" />
            </span>
            Cadastrar trilha
          </Link>
        </div>
      </section>

      {/* ── CTA FINAL + RODAPÉ ── */}
      <section style={{ position: 'relative', overflow: 'hidden', background: '#12140F', color: '#F4F3EF', textAlign: 'center' }}>
        <Topo opacidade={0.18} style={{ left: '50%', top: -260, width: 1000, height: 1000, marginLeft: -500 }} />
        <div style={{ position: 'relative', maxWidth: 760, margin: '0 auto', padding: '88px 24px 72px' }}>
          <h2 style={{
            fontFamily: 'var(--font-barlow-condensed)', fontWeight: 800, fontSize: 'clamp(42px, 6vw, 72px)',
            lineHeight: 0.98, textTransform: 'uppercase', margin: '0 0 18px',
          }}>
            Pare de adivinhar.<br />Cheque a trilha.
          </h2>
          <p style={{ fontSize: 17, lineHeight: 1.6, color: '#B5BAAE', margin: '0 auto 30px', maxWidth: 480 }}>
            Grátis pra começar. Monitore até {LIMITE_FAVORITAS} trilhas e receba o report delas por e-mail.
          </p>
          <Link href="/cadastro" className="lp-btn" style={{ height: 56, padding: '0 26px 0 9px', borderRadius: 16, background: '#F4F3EF', color: '#12140F', fontSize: 16 }}>
            <span style={{ width: 38, height: 38, borderRadius: 11, background: '#6d745f', display: 'inline-flex', alignItems: 'center', justifyContent: 'center' }}>
              <IconArrowUpRight size={18} color="#F4F3EF" />
            </span>
            Criar conta grátis
          </Link>
        </div>
        <footer className="lp-wrap" style={{
          position: 'relative', borderTop: '1px solid rgba(244,243,239,.08)', paddingTop: 24, paddingBottom: 24,
          display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: 10,
          fontFamily: 'var(--font-dm-mono)', fontSize: 12, color: '#8E9585',
        }}>
          <span>© 2026 MTB Forecaster</span>
          <span>mtbforecaster.com.br</span>
        </footer>
      </section>
    </div>
  )
}
