import { redirect } from 'next/navigation'
import Link from 'next/link'
import { Suspense } from 'react'
import { IconSparkles, IconChevronRight, IconPinned, IconBellOff, IconUserExclamation } from '@tabler/icons-react'
import { createSupabaseServerClient } from '@/lib/supabase-server'
import FeedEventCard from '@/components/FeedEventCard'
import FeedLoadMore from './FeedLoadMore'
import SuasTrilhasAgora, { SuasTrilhasAgoraSkeleton } from '@/components/SuasTrilhasAgora'
import PWAInstallPrompt from '@/components/PWAInstallPrompt'
import { getFeedContext, fetchFeedItems, brtDayRange } from '@/lib/feed'

const TOPO_SVG = `
<svg xmlns='http://www.w3.org/2000/svg' width='900' height='500' viewBox='0 0 900 500'>
  <g fill='none' stroke='%236d745f' stroke-opacity='0.18' stroke-width='1.3'>
    <path d='M700,60 C820,50 900,140 900,250 C900,360 830,440 720,455 C610,470 520,420 500,320 C480,220 540,120 630,80 C660,67 680,63 700,60 Z'/>
    <path d='M700,10 C860,0 950,120 950,250 C950,380 850,470 720,490 C590,510 470,440 445,320 C420,200 500,90 620,40 C650,25 675,15 700,10 Z'/>
    <path d='M700,-40 C900,-55 1000,100 1000,250 C1000,400 870,500 720,525 C570,550 420,460 390,320 C360,180 460,55 610,0 C640,-13 670,-35 700,-40 Z'/>
    <path d='M700,-90 C940,-110 1050,80 1050,250 C1050,420 890,530 720,560 C550,590 370,480 335,320 C300,160 420,20 600,-40 C630,-53 665,-83 700,-90 Z'/>
  </g>
</svg>
`.replace(/\s+/g, ' ').trim()

const TOPO_DATA_URI = `url("data:image/svg+xml,${TOPO_SVG}")`

export default async function FeedPage() {
  const sb = await createSupabaseServerClient()
  const { data: { session } } = await sb.auth.getSession()
  if (!session?.user) redirect('/login')

  const userId = session.user.id

  const [{ trilhaIds, followingIds }, { data: profile }] = await Promise.all([
    getFeedContext(sb, userId),
    sb.from('profiles').select('nome, apelido, telefone, regiao, receber_email').eq('id', userId).single(),
  ])
  const todayItems = await fetchFeedItems(sb, userId, trilhaIds, followingIds, brtDayRange(0))

  // Um aviso por vez (vieram do antigo /dashboard): notificações desligadas
  // têm prioridade sobre perfil incompleto.
  const perfilIncompleto = !(profile?.nome && profile?.apelido && profile?.telefone && profile?.regiao)
  const aviso = profile && !profile.receber_email
    ? { Icon: IconBellOff, titulo: 'Você não está recebendo alertas', texto: 'Ative para saber quando suas trilhas liberarem — antes de acordar cedo à toa.' }
    : perfilIncompleto
      ? { Icon: IconUserExclamation, titulo: 'Complete seu perfil', texto: 'Com sua região e contato, os alertas e recomendações ficam certeiros.' }
      : null

  const semRelacionamentos = trilhaIds.length === 0 && followingIds.length === 0

  return (
    <div style={{ minHeight: '100vh', background: '#F5F6F2' }}>

      {/* ── Hero ── */}
      <div style={{
        position: 'relative', overflow: 'hidden', background: '#141612',
        borderBottom: '1px solid rgba(109,116,95,.25)', padding: '28px 28px 22px',
      }}>
        <div
          aria-hidden
          style={{
            position: 'absolute', inset: 0, zIndex: 0, pointerEvents: 'none',
            backgroundImage: TOPO_DATA_URI,
            backgroundSize: 'cover',
            backgroundPosition: 'right center',
          }}
        />
        <div style={{ position: 'relative', zIndex: 1, maxWidth: 1200, margin: '0 auto' }}>
          <h1 style={{
            fontFamily: 'var(--font-barlow-condensed)', fontWeight: 800,
            fontSize: 'clamp(36px, 5vw, 50px)', textTransform: 'uppercase',
            lineHeight: 0.95, color: '#F4F3EF', margin: 0,
          }}>
            Feed
          </h1>
          <p style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 12, color: 'rgba(154,160,147,.7)', marginTop: 8, marginBottom: 0 }}>
            Como estão suas trilhas e o que rola com quem você segue
          </p>
          <div style={{ height: 1, background: 'rgba(109,116,95,.25)', marginTop: 20 }} />
        </div>
      </div>

      {/* ── Conteúdo ── */}
      <div style={{ padding: '24px 28px 48px', maxWidth: 760, margin: '0 auto' }}>

        {aviso && (
          <Link href="/perfil" style={{
            display: 'flex', alignItems: 'center', gap: 12, textDecoration: 'none',
            background: '#FFFFFF', border: '1px solid rgba(0,0,0,.07)', borderLeft: '3px solid #F59E0B',
            borderRadius: 16, padding: '14px 16px', marginBottom: 16,
            boxShadow: '0 2px 10px rgba(0,0,0,.05)',
          }}>
            <aviso.Icon size={18} style={{ color: '#B45309', flexShrink: 0 }} />
            <span style={{ flex: 1 }}>
              <span style={{ fontSize: 13, fontWeight: 700, color: '#1A1D18', display: 'block' }}>{aviso.titulo}</span>
              <span style={{ fontSize: 12, color: '#6B7066' }}>{aviso.texto}</span>
            </span>
            <IconChevronRight size={16} style={{ color: '#9AA093', flexShrink: 0 }} />
          </Link>
        )}

        {/* ── Condição atual das favoritas (substitui o antigo /dashboard) ──
            Sem favoritas e sem seguidos, o estado vazio do feed abaixo já convida. */}
        {!semRelacionamentos && (
          <Suspense fallback={trilhaIds.length ? <SuasTrilhasAgoraSkeleton /> : null}>
            <SuasTrilhasAgora favTrilhaIds={trilhaIds} />
          </Suspense>
        )}

        {/* ── Fixado: integração com o Muse ── */}
        <Link href="/muse" style={{
          display: 'flex', alignItems: 'center', gap: 12, textDecoration: 'none',
          background: '#FFFFFF', border: '1px solid #bfdbfe', borderLeft: '3px solid #2563EB',
          borderRadius: 16, padding: '14px 16px', marginBottom: 16,
          boxShadow: '0 2px 10px rgba(0,0,0,.05)',
        }}>
          <div style={{
            width: 36, height: 36, borderRadius: 10, flexShrink: 0,
            background: '#DBEAFE',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
          }}>
            <IconSparkles size={17} style={{ color: '#2563EB' }} />
          </div>
          <div style={{ flex: 1 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 2 }}>
              <IconPinned size={11} style={{ color: '#2563EB' }} />
              <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.5px', color: '#2563EB' }}>
                Fixado
              </span>
            </div>
            <span style={{ fontSize: 13, fontWeight: 700, color: '#1A1D18', display: 'block' }}>
              Conecte o Muse ao seu report
            </span>
            <span style={{ fontSize: 12, color: '#9AA093' }}>
              Painel pessoal das suas trilhas com resumo em áudio
            </span>
          </div>
          <IconChevronRight size={16} style={{ color: '#2563EB', flexShrink: 0 }} />
        </Link>

        {semRelacionamentos && todayItems.length === 0 ? (
          <div style={{
            background: '#FFFFFF', border: '1px solid rgba(0,0,0,.07)', borderRadius: 16,
            padding: '40px 24px', textAlign: 'center', boxShadow: '0 2px 10px rgba(0,0,0,.05)',
          }}>
            <p style={{ fontFamily: 'var(--font-dm-sans)', fontSize: 14, color: '#9AA093', marginBottom: 16 }}>
              Favorite trilhas ou siga outros riders para acompanhar a atividade deles por aqui.
            </p>
            <Link href="/trilhas" style={{
              background: '#1A1D18', color: '#F4F3EF', fontWeight: 700,
              fontFamily: 'var(--font-barlow-condensed)', textTransform: 'uppercase',
              letterSpacing: '.5px', fontSize: 14, borderRadius: 999,
              padding: '9px 22px', textDecoration: 'none', display: 'inline-block',
            }}>
              Explorar trilhas →
            </Link>
          </div>
        ) : (
          <>
            <span style={{
              fontFamily: 'var(--font-dm-mono)', fontSize: 11, letterSpacing: '1.5px',
              textTransform: 'uppercase', color: '#9AA093', display: 'block', marginBottom: 10,
            }}>
              Hoje
            </span>

            {todayItems.length === 0 ? (
              <p style={{ fontSize: 13, color: '#9AA093', marginBottom: 12 }}>
                Nenhuma atividade hoje.
              </p>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 12, marginBottom: 12 }}>
                {todayItems.map(item => (
                  <FeedEventCard key={`${item.kind}-${item.id}`} item={item} viewerId={userId} />
                ))}
              </div>
            )}

            <FeedLoadMore viewerId={userId} />
          </>
        )}
      </div>

      <PWAInstallPrompt />
    </div>
  )
}
