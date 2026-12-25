import { notFound } from 'next/navigation'
import Link from 'next/link'
import { Suspense } from 'react'
import { createClient } from '@supabase/supabase-js'
import {
  IconArrowsUpDown, IconArrowUpRight, IconBolt, IconCalendarEvent, IconClock, IconCloudRain,
  IconLock, IconMapPin, IconMessage2, IconPlant2, IconRoute, IconSun,
} from '@tabler/icons-react'
import { formatLocalidade } from '@/lib/geocoding'
import { condicoesArray } from '@/lib/display'
import { fetchStatusAtivoPorTrilha } from '@/lib/statusTrilha'
import { LogoMantenedor } from '@/components/LogoMantenedor'
import { resumirTrilha, COR, TEXTO_TOM, FUNDO_TOM } from '@/components/CardTrilhaAgora'

// Página pública da trilha (landing e links compartilhados no WhatsApp).
// Mesmo topo da página real (/trilhas/[id]); a condição aparece borrada atrás de
// um convite pra criar conta. Sem cookies, sem auth → cacheada via ISR.
export const revalidate = 3600

function createAnonClient() {
  return createClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!
  )
}

const TOPO_PATHS = [
  'M750,80 C820,120 870,200 850,300 C830,400 760,450 670,440 C580,430 520,370 530,280 C540,190 620,100 700,80 Z',
  'M750,40 C840,90 910,190 885,310 C860,430 775,490 670,475 C565,460 490,385 505,275 C520,165 620,60 715,42 Z',
  'M750,115 C800,148 835,215 818,295 C800,375 743,415 668,406 C593,397 548,346 556,276 C564,206 630,138 692,118 Z',
  'M750,0 C870,60 950,180 920,320 C890,460 790,530 670,512 C550,494 460,400 480,270 C500,140 610,20 730,0 Z',
]

const CSS = `
.tp, .tp * { box-sizing: border-box; }
.tp a:focus-visible { outline: 3px solid #C5CDA8; outline-offset: 2px; }
.tp-btn { display: inline-flex; align-items: center; justify-content: center; gap: 10px; text-decoration: none; font-weight: 700; white-space: nowrap; transition: transform .15s, box-shadow .15s; }
.tp-btn:hover { transform: translateY(-1px); box-shadow: 0 8px 20px rgba(0,0,0,.16); }
.tp-nav-link { display: inline-flex; align-items: center; height: 44px; padding: 0 16px; border-radius: 12px; border: 1px solid rgba(244,243,239,.28); background: rgba(244,243,239,.06); color: #F4F3EF; text-decoration: none; font-size: 14px; font-weight: 600; white-space: nowrap; }
.tp-nav-link:hover { background: rgba(244,243,239,.12); border-color: rgba(244,243,239,.5); }
.tp-card { background: #fff; border: 1px solid rgba(0,0,0,.07); border-radius: 18px; box-shadow: 0 2px 10px rgba(0,0,0,.05); }
.tp-rot { font-family: var(--font-dm-mono); font-size: 10px; letter-spacing: 1.2px; text-transform: uppercase; color: #6B7066; }
.tp-barra { height: 10px; border-radius: 6px; background: #E6E8E1; }
@media (max-width: 640px) { .tp-hide-sm { display: none !important; } }
`

// Esqueleto da condição (não usa dado real: só a forma dos cartões da página da trilha)
function CondicaoBorrada() {
  const horas = ['06h', '09h', '12h', '15h', '18h', '21h']
  return (
    <div aria-hidden style={{ filter: 'blur(5px)', userSelect: 'none', pointerEvents: 'none', display: 'flex', flexDirection: 'column', gap: 12 }}>
      <div className="tp-card" style={{ padding: 20 }}>
        <div className="tp-rot">Condição agora</div>
        <div className="tp-barra" style={{ width: '92%', marginTop: 16 }} />
        <div className="tp-barra" style={{ width: '86%', marginTop: 10 }} />
        <div className="tp-barra" style={{ width: '64%', marginTop: 10 }} />
        <div style={{ height: 12, borderRadius: 8, marginTop: 20, background: 'linear-gradient(90deg,#EF4444,#F59E0B,#22C55E)', opacity: 0.7 }} />
        <div style={{ display: 'flex', gap: 8, marginTop: 16 }}>
          <span style={{ height: 26, width: 120, borderRadius: 8, background: '#F2F3EE' }} />
          <span style={{ height: 26, width: 96, borderRadius: 8, background: 'rgba(37,99,235,.1)' }} />
        </div>
      </div>
      <div className="tp-card" style={{ padding: 20 }}>
        <div className="tp-rot">Próximas 24h</div>
        <div style={{ display: 'grid', gridTemplateColumns: `repeat(${horas.length}, minmax(0,1fr))`, gap: 8, marginTop: 16 }}>
          {horas.map((h, i) => (
            <div key={h} style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8 }}>
              <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 11, color: '#6B7066' }}>{h}</span>
              <span style={{ width: 26, height: 26, borderRadius: '50%', background: i % 3 === 1 ? 'rgba(37,99,235,.18)' : 'rgba(245,158,11,.25)' }} />
              <span className="tp-barra" style={{ width: '70%' }} />
            </div>
          ))}
        </div>
      </div>
      <div className="tp-card" style={{ padding: 20 }}>
        <div className="tp-rot">Próximos 3 dias</div>
        {[0, 1, 2].map(i => (
          <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 12, marginTop: 14 }}>
            <span style={{ width: 8, height: 8, borderRadius: '50%', background: [COR.verde, COR.amarelo, COR.verde][i] }} />
            <span className="tp-barra" style={{ width: 90 }} />
            <span className="tp-barra" style={{ flex: 1 }} />
          </div>
        ))}
      </div>
    </div>
  )
}

const O_QUE_TEM = [
  { Icon: IconPlant2, texto: 'Solo agora e quando seca' },
  { Icon: IconCloudRain, texto: 'Chuva e vento nas próximas 24h' },
  { Icon: IconCalendarEvent, texto: 'Próximos 3 dias' },
  { Icon: IconMessage2, texto: 'Avaliações de quem pedalou' },
]

async function TrilhaPreviewContent({ id }: { id: string }) {
  const sb = createAnonClient()
  const [{ data: t }, { data: conds }, { data: blocos }, status] = await Promise.all([
    sb.from('trilhas')
      .select(`
        id, name, trail_type, regiao, bioma, lat, lon, desnivel_m, extensao_km, solo_type, exposicao,
        localidades(cidade, estado, localidade),
        mantenedor:mantenedores(id,nome,nome_primario,nome_secundario,cor_primaria,cor_secundaria,logo_url,site_url)
      `)
      .eq('id', id)
      .maybeSingle(),
    sb.from('condicoes')
      .select('veredicto, veredicto_12h, aderencia_status, aderencia_futura_status, aderencia_futura_label, rajada_max_kmh, alerta_vento_nivel, gerado_em')
      .eq('trilha_id', id)
      .order('gerado_em', { ascending: false })
      .limit(1),
    sb.from('previsao_blocos').select('bloco, rain_mm').eq('trilha_id', id),
    fetchStatusAtivoPorTrilha(createAnonClient(), [id]).catch(() => ({} as Record<string, string[]>)),
  ])

  if (!t) notFound()

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const trilha = t as any
  const cond = condicoesArray(conds)[0] ?? null
  const card = resumirTrilha(trilha, cond ? { ...cond, previsao_24h: blocos ?? null } : null, status[id])
  const monitorada = card.tom !== 'cinza'
  const mantenedor = Array.isArray(trilha.mantenedor) ? trilha.mantenedor[0] : trilha.mantenedor
  const isQuadrilatero = trilha.solo_type === 'ferro' || trilha.solo_type === 'misto_mg'
  const mapsUrl = `https://www.google.com/maps?q=${trilha.lat},${trilha.lon}`
  const cadastroHref = `/cadastro?ref=trilha&trilha=${id}`

  return (
    <>
      {/* ── Topo: igual ao da página da trilha ── */}
      <div style={{ position: 'relative', zIndex: 1, maxWidth: 720, margin: '0 auto', padding: '8px 24px 32px' }}>
        <div style={{
          fontFamily: 'var(--font-dm-mono)', fontSize: 11, letterSpacing: 1.2,
          textTransform: 'uppercase', color: '#9AA093', marginBottom: 8,
        }}>
          {formatLocalidade(trilha.localidades, trilha.regiao)}
        </div>
        <h1 style={{
          fontFamily: 'var(--font-barlow-condensed)', fontSize: 'clamp(30px, 6vw, 44px)',
          fontWeight: 800, textTransform: 'uppercase', color: '#F4F3EF', lineHeight: 0.95, margin: 0,
        }}>
          {trilha.name}
        </h1>
        <div style={{
          display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '4px 14px', marginTop: 12,
          fontFamily: 'var(--font-dm-mono)', fontSize: 11.5, color: 'rgba(209,213,219,.8)',
        }}>
          <span>{trilha.trail_type === 'bikepark' ? 'Bike Park' : 'Trilha natural'}</span>
          {trilha.bioma && <span>{trilha.bioma}</span>}
          {isQuadrilatero && <span style={{ color: '#c4b5fd' }}>⛏ Quadrilátero Ferrífero</span>}
          {trilha.desnivel_m != null && (
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
              <IconArrowsUpDown size={12} color="#9AA093" />{trilha.desnivel_m}m
            </span>
          )}
          {trilha.extensao_km != null && (
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
              <IconRoute size={12} color="#9AA093" />{trilha.extensao_km}km
            </span>
          )}
        </div>
        {mantenedor && (
          <div style={{ marginTop: 10 }}>
            <LogoMantenedor mantenedor={mantenedor} contexto="pagina" />
          </div>
        )}

        {/* Status de agora (o mesmo do card que trouxe a pessoa até aqui) */}
        <div style={{
          display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 12, marginTop: 22,
          padding: '14px 16px', borderRadius: 16, background: 'rgba(244,243,239,.06)', border: '1px solid rgba(244,243,239,.1)',
        }}>
          <span style={{
            display: 'inline-flex', alignItems: 'center', gap: 8, padding: '6px 12px', borderRadius: 999,
            background: '#FFFFFF', fontFamily: 'var(--font-dm-mono)', fontSize: 11, fontWeight: 500,
            letterSpacing: 1, textTransform: 'uppercase', color: TEXTO_TOM[card.tom],
          }}>
            <span style={{ width: 8, height: 8, borderRadius: '50%', background: COR[card.tom], boxShadow: `0 0 0 3px ${FUNDO_TOM[card.tom]}` }} />
            {monitorada ? card.status : 'Sem monitoramento'}
          </span>
          <span style={{ fontSize: 13, color: '#B5BAAE', lineHeight: 1.5, flex: '1 1 220px' }}>
            {monitorada
              ? 'Crie sua conta pra ver por quê: solo, chuva, vento e a melhor hora pra ir.'
              : 'Monitore esta trilha na sua conta e ela passa a ter veredicto a cada rodada.'}
          </span>
        </div>
      </div>

      {/* ── Condição borrada + convite ── */}
      <div style={{ background: '#F5F6F2', position: 'relative' }}>
        <div style={{ maxWidth: 720, margin: '0 auto', padding: '24px 24px 48px' }}>
          <div style={{ position: 'relative', minHeight: 540 }}>
            <CondicaoBorrada />
            {/* Sombreamento por cima da condição */}
            <div aria-hidden style={{
              position: 'absolute', inset: -2,
              background: 'linear-gradient(180deg, rgba(245,246,242,.1) 0%, rgba(245,246,242,.5) 55%, #F5F6F2 100%)',
            }} />
            <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'flex-start', justifyContent: 'center', padding: '28px 4px 0' }}>
              <div className="tp-card" style={{ width: '100%', maxWidth: 460, padding: 24, boxShadow: '0 18px 40px rgba(0,0,0,.12)' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                  <span style={{ width: 40, height: 40, borderRadius: 12, background: '#1A1D18', color: '#C5CDA8', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                    <IconLock size={20} />
                  </span>
                  <h2 style={{ fontFamily: 'var(--font-barlow-condensed)', fontWeight: 800, fontSize: 26, lineHeight: 1.05, textTransform: 'uppercase', margin: 0, color: '#161914' }}>
                    Continue vendo esta trilha
                  </h2>
                </div>
                <p style={{ margin: '12px 0 14px', fontSize: 14, lineHeight: 1.6, color: '#4A5045' }}>
                  A condição completa é grátis pra quem tem conta. Leva menos de um minuto.
                </p>
                <ul style={{ listStyle: 'none', padding: 0, margin: '0 0 18px', display: 'grid', gap: 8 }}>
                  {O_QUE_TEM.map(({ Icon, texto }) => (
                    <li key={texto} style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 14, color: '#161914' }}>
                      <span style={{ width: 28, height: 28, borderRadius: 8, background: '#F2F3EE', color: '#4A5045', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                        <Icon size={15} />
                      </span>
                      {texto}
                    </li>
                  ))}
                </ul>
                <Link href={cadastroHref} className="tp-btn" style={{ width: '100%', height: 52, padding: '0 20px 0 8px', borderRadius: 14, background: '#1A1D18', color: '#F4F3EF', fontSize: 15 }}>
                  <span style={{ width: 36, height: 36, borderRadius: 10, background: '#6d745f', display: 'inline-flex', alignItems: 'center', justifyContent: 'center' }}>
                    <IconArrowUpRight size={18} color="#F4F3EF" />
                  </span>
                  Criar conta grátis
                </Link>
                <div style={{ textAlign: 'center', marginTop: 14, fontSize: 13, color: '#6B7066' }}>
                  Já tem conta?{' '}
                  <Link href={`/login?redirect=/trilhas/${id}`} style={{ color: '#161914', fontWeight: 700 }}>Entrar</Link>
                </div>
              </div>
            </div>
          </div>

          {/* ── Onde fica ── */}
          <div className="tp-card" style={{ overflow: 'hidden', marginTop: 16 }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, padding: '14px 18px' }}>
              <span className="tp-rot" style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                <IconMapPin size={13} /> Onde fica
              </span>
              <a href={mapsUrl} target="_blank" rel="noopener noreferrer" style={{ fontSize: 13, fontWeight: 600, color: '#4A5045', textDecoration: 'none' }}>
                Abrir no Google Maps ↗
              </a>
            </div>
            <iframe
              title={`Mapa de ${trilha.name}`}
              src={`https://maps.google.com/maps?q=${trilha.lat},${trilha.lon}&z=15&output=embed&t=k`}
              width="100%"
              height="220"
              style={{ border: 'none', display: 'block' }}
              loading="lazy"
              referrerPolicy="no-referrer-when-downgrade"
            />
          </div>

          <p style={{ textAlign: 'center', fontFamily: 'var(--font-dm-mono)', fontSize: 11, color: '#9AA093', marginTop: 24, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6, flexWrap: 'wrap' }}>
            <IconSun size={13} /> MTB Forecaster · condição de trilhas MTB e pump tracks
            <IconClock size={13} /> previsão atualizada a cada 4 horas
          </p>
        </div>
      </div>
    </>
  )
}

function PreviewSkeleton() {
  return (
    <div style={{ maxWidth: 720, margin: '0 auto', padding: '8px 24px 32px' }}>
      <div style={{ height: 12, width: 160, borderRadius: 6, background: 'rgba(244,243,239,.1)' }} />
      <div style={{ height: 40, width: '60%', borderRadius: 8, background: 'rgba(244,243,239,.12)', marginTop: 12 }} />
      <div style={{ height: 54, borderRadius: 16, background: 'rgba(244,243,239,.06)', marginTop: 22 }} />
    </div>
  )
}

export default async function TrilhaPreviewPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  return (
    <div className="tp" style={{ minHeight: '100vh', background: '#F5F6F2', fontFamily: 'var(--font-dm-sans)' }}>
      <style>{CSS}</style>
      <div style={{ position: 'relative', overflow: 'hidden', background: '#141612' }}>
        <svg aria-hidden viewBox="0 0 900 500" preserveAspectRatio="xMaxYMid slice" fill="none" stroke="#6d745f" strokeOpacity={0.18} strokeWidth={1.3}
          style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none' }}>
          {TOPO_PATHS.map(d => <path key={d} d={d} />)}
        </svg>

        {/* Navbar no padrão da página inicial — sem dados, pinta no primeiro flush */}
        <nav style={{ position: 'relative', zIndex: 2, maxWidth: 1200, margin: '0 auto', padding: '18px 24px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
          <Link href="/" style={{ display: 'flex', alignItems: 'center', gap: 10, textDecoration: 'none', color: '#F4F3EF' }}>
            <span style={{ width: 30, height: 30, borderRadius: 9, background: '#F4F3EF', display: 'inline-flex', alignItems: 'center', justifyContent: 'center' }}>
              <IconBolt size={17} stroke={2.4} color="#141612" />
            </span>
            <span style={{ fontFamily: 'var(--font-barlow-condensed)', fontWeight: 800, fontSize: 18, letterSpacing: 1, textTransform: 'uppercase', whiteSpace: 'nowrap' }}>
              MTB Forecaster
            </span>
          </Link>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Link href={`/login?redirect=/trilhas/${id}`} className="tp-nav-link">Entrar</Link>
            <Link href={`/cadastro?ref=trilha&trilha=${id}`} className="tp-btn tp-hide-sm" style={{ height: 44, padding: '0 18px', borderRadius: 12, background: '#F4F3EF', color: '#141612', fontSize: 14 }}>
              Criar conta grátis
            </Link>
          </div>
        </nav>

        <Suspense fallback={<PreviewSkeleton />}>
          <TrilhaPreviewContent id={id} />
        </Suspense>
      </div>
    </div>
  )
}
