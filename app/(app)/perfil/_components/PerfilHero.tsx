import Link from 'next/link'
import { IconPencil } from '@tabler/icons-react'
import { Profile } from '@/lib/types'
import { LIMITE_FAVORITAS } from '@/lib/limites'
import { estadoLabel, Spinner } from './ui'

// Hero escuro do /perfil no padrão da página da trilha (24/12/2026): ponta a ponta,
// curvas de nível, região em cima, nome em Barlow e os números em blocos escuros.
// Nome, telefone e Instagram não aparecem aqui — já estão na aba Conta.

const TOPO_SVG = `
<svg xmlns='http://www.w3.org/2000/svg' width='900' height='500' viewBox='0 0 900 500'>
  <g fill='none' stroke='%236d745f' stroke-opacity='.16' stroke-width='1.3'>
    <path d='M750,80 C820,120 870,200 850,300 C830,400 760,450 670,440 C580,430 520,370 530,280 C540,190 620,100 700,80 Z'/>
    <path d='M750,40 C840,90 910,190 885,310 C860,430 775,490 670,475 C565,460 490,385 505,275 C520,165 620,60 715,42 Z'/>
    <path d='M750,115 C800,148 835,215 818,295 C800,375 743,415 668,406 C593,397 548,346 556,276 C564,206 630,138 692,118 Z'/>
    <path d='M750,150 C782,172 802,228 788,292 C774,355 728,386 668,378 C608,370 574,326 580,272 C586,218 636,170 682,155 Z'/>
  </g>
</svg>`.replace(/\s+/g, ' ').trim()
const TOPO_URI = `url("data:image/svg+xml,${encodeURIComponent(TOPO_SVG)}")`

export default function PerfilHero({
  profile, displayName, initials, avatarUrl, avatarUploading, avatarError, handleAvatarUpload,
  regiao, totalFavoritos, totalCadastradas, seguidores,
}: {
  profile: Profile | null
  displayName: string
  initials: string
  avatarUrl: string | null
  avatarUploading: boolean
  avatarError: string | null
  handleAvatarUpload: (e: React.ChangeEvent<HTMLInputElement>) => void
  regiao: string
  totalFavoritos: number
  totalCadastradas: number
  seguidores: number | null
}) {
  const tiles: { label: string; valor: string; sub?: string; href?: string; destaque?: boolean }[] = [
    {
      label: 'Monitoradas', valor: String(totalFavoritos), sub: `de ${LIMITE_FAVORITAS}`, href: '/favoritas',
      destaque: totalFavoritos >= LIMITE_FAVORITAS,
    },
    { label: 'Cadastradas', valor: String(totalCadastradas), href: '/perfil/minhas-trilhas' },
    ...(seguidores != null ? [{ label: 'Seguidores', valor: String(seguidores) }] : []),
  ]

  return (
    <div style={{ position: 'relative', overflow: 'hidden', background: '#141612', padding: '28px 20px 24px' }}>
      <div aria-hidden style={{
        position: 'absolute', inset: 0, pointerEvents: 'none',
        backgroundImage: TOPO_URI, backgroundSize: 'cover', backgroundPosition: 'right center',
      }} />

      <div style={{ position: 'relative', maxWidth: 640, margin: '0 auto' }}>
        {/* Avatar + identidade */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
          <div style={{ position: 'relative', flexShrink: 0 }}>
            <div style={{
              width: 76, height: 76, borderRadius: '50%', background: '#2a2e25',
              border: '2px solid rgba(255,255,255,.14)', overflow: 'hidden',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
            }}>
              {avatarUploading
                ? <Spinner size={22} />
                : avatarUrl
                  // eslint-disable-next-line @next/next/no-img-element
                  ? <img src={avatarUrl} alt="Avatar" style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
                  : <span style={{ fontFamily: 'var(--font-barlow-condensed)', fontSize: 32, fontWeight: 800, color: '#F4F3EF' }}>{initials}</span>}
            </div>
            <label title="Trocar foto" style={{
              position: 'absolute', bottom: 0, right: 0, width: 26, height: 26, borderRadius: '50%',
              background: '#F4F3EF', color: '#1A1D18', border: '2px solid #141612', cursor: 'pointer',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
            }}>
              <IconPencil size={13} stroke={2.2} />
              <input type="file" accept="image/jpeg,image/png,image/webp" style={{ display: 'none' }} onChange={handleAvatarUpload} disabled={avatarUploading} />
            </label>
          </div>

          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{
              fontFamily: 'var(--font-dm-mono)', fontSize: 11, letterSpacing: '1.2px', textTransform: 'uppercase',
              color: '#9AA093', marginBottom: 6, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
            }}>
              {regiao ? estadoLabel(regiao) : 'Rider'}
            </div>
            <h1 style={{
              fontFamily: 'var(--font-barlow-condensed)', fontSize: 'clamp(28px, 7vw, 38px)', fontWeight: 800,
              textTransform: 'uppercase', color: '#F4F3EF', lineHeight: 0.95, margin: 0,
              overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
            }}>
              {displayName}
            </h1>
            {profile?.apelido && profile?.nome && (
              <div style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 11.5, color: 'rgba(209,213,219,.7)', marginTop: 6 }}>
                @{profile.apelido}
              </div>
            )}
          </div>
        </div>

        {/* Números */}
        <div style={{ display: 'grid', gridTemplateColumns: `repeat(${tiles.length}, minmax(0, 1fr))`, gap: 8, marginTop: 20 }}>
          {tiles.map(t => {
            const inner = (
              <div style={{
                background: 'rgba(255,255,255,.04)', borderRadius: 14, padding: '10px 12px',
                border: `1px solid ${t.destaque ? 'rgba(251,191,36,.55)' : 'rgba(255,255,255,.09)'}`, height: '100%',
              }}>
                <div style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 9.5, letterSpacing: '1px', textTransform: 'uppercase', color: '#9AA093' }}>
                  {t.label}
                </div>
                <div style={{ marginTop: 6, lineHeight: 1, whiteSpace: 'nowrap' }}>
                  <span style={{ fontFamily: 'var(--font-barlow-condensed)', fontSize: 28, fontWeight: 700, color: t.destaque ? '#FBBF24' : '#F4F3EF' }}>{t.valor}</span>
                  {t.sub && <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 11, color: '#9AA093', marginLeft: 4 }}>{t.sub}</span>}
                </div>
              </div>
            )
            return t.href
              ? <Link key={t.label} href={t.href} style={{ textDecoration: 'none', display: 'block' }}>{inner}</Link>
              : <div key={t.label}>{inner}</div>
          })}
        </div>

        {avatarError && <p style={{ fontSize: 12, color: '#f87171', margin: '10px 0 0' }}>{avatarError}</p>}
      </div>
    </div>
  )
}
