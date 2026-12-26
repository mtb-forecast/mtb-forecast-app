import Link from 'next/link'
import { IconPencil } from '@tabler/icons-react'
import { Profile } from '@/lib/types'
import { LIMITE_FAVORITAS } from '@/lib/limites'
import { estadoLabel, Spinner } from './ui'
import { TOPO_URI } from '@/lib/heroTopo'

// Hero escuro do /perfil no padrão da página da trilha (24/12/2026): ponta a ponta,
// curvas de nível, região em cima, nome em Barlow e os números em blocos escuros.
// Nome, telefone e Instagram não aparecem aqui — já estão na aba Conta.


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
