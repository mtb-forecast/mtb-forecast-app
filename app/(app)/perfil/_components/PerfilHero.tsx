import Link from 'next/link'
import {
  IconUser, IconMapPin, IconDeviceMobile, IconBrandInstagram, IconArrowRight,
} from '@tabler/icons-react'
import { Profile, Trilha } from '@/lib/types'
import { T, estadoLabel, Spinner, TrilhaCadastrada } from './ui'

// Cabeçalho escuro (avatar + dados) e grade de números do /perfil.
export default function PerfilHero({
  profile, displayName, initials, avatarUrl, avatarUploading, avatarError, handleAvatarUpload, nome, regiao, telefone, telefoneWhatsapp, instagram, trilhasFavoritas, minhasTrilhas, receberEmail,
}: {
  profile: Profile | null
  displayName: string
  initials: string
  avatarUrl: string | null
  avatarUploading: boolean
  avatarError: string | null
  handleAvatarUpload: (e: React.ChangeEvent<HTMLInputElement>) => void
  nome: string
  regiao: string
  telefone: string
  telefoneWhatsapp: boolean
  instagram: string
  trilhasFavoritas: Trilha[]
  minhasTrilhas: TrilhaCadastrada[]
  receberEmail: boolean
}) {
  return (
    <>
        {/* ── HERO ── */}
        <div style={{ padding: '20px 16px 0' }}>
          <div style={{
            background: 'linear-gradient(160deg, #1C1F19, #131510)',
            borderRadius: 20, border: '1px solid rgba(109,116,95,.22)',
            padding: '24px 20px 20px', position: 'relative', overflow: 'hidden',
          }}>
            {/* Glow */}
            <div style={{ position: 'absolute', top: -60, right: -60, width: 220, height: 220, borderRadius: '50%', background: 'radial-gradient(circle, rgba(109,116,95,0.07) 0%, transparent 65%)', pointerEvents: 'none' }} />

            {/* Avatar + identity */}
            <div style={{ display: 'flex', alignItems: 'center', gap: 16, marginBottom: 20 }}>
              <div style={{ position: 'relative', flexShrink: 0 }}>
                <div style={{ width: 88, height: 88, borderRadius: '50%', background: '#2a2e25', border: '2.5px solid rgba(109,116,95,.35)', overflow: 'hidden', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  {avatarUploading
                    ? <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', width: '100%', height: '100%' }}><Spinner size={24} /></div>
                    : avatarUrl
                      ? <img src={avatarUrl} alt="Avatar" style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
                      : <span style={{ fontSize: 32, fontWeight: 900, color: '#F4F3EF' }}>{initials}</span>}
                </div>
                <label style={{
                  position: 'absolute', bottom: 2, right: 2,
                  width: 28, height: 28, borderRadius: '50%',
                  background: '#6d745f', border: '2.5px solid #131510',
                  cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center',
                  fontSize: 13, fontWeight: 700, color: '#fff',
                }} title="Trocar foto">
                  ✎
                  <input type="file" accept="image/jpeg,image/png,image/webp" style={{ display: 'none' }} onChange={handleAvatarUpload} disabled={avatarUploading} />
                </label>
              </div>

              <div style={{ flex: 1, minWidth: 0 }}>
                <h1 style={{ fontSize: 22, fontWeight: 900, color: '#F4F3EF', margin: '0 0 2px', letterSpacing: '-0.03em', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {displayName}
                </h1>
                {profile?.apelido && (
                  <p style={{ fontSize: 13, color: '#9AA093', margin: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    @{profile.apelido}
                  </p>
                )}
              </div>
            </div>

            {/* Info grid */}
            <div style={{ height: 1, background: 'rgba(109,116,95,.25)', marginBottom: 16 }} />
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginBottom: 16 }}>
              {nome && (
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <IconUser size={14} style={{ color: '#9AA093', width: 16, flexShrink: 0 }} />
                  <span style={{ fontSize: 13, color: '#F4F3EF', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{nome}</span>
                </div>
              )}
              {regiao && (
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <IconMapPin size={14} style={{ color: '#9AA093', width: 16, flexShrink: 0 }} />
                  <span style={{ fontSize: 13, color: '#F4F3EF' }}>{estadoLabel(regiao)}</span>
                </div>
              )}
              {telefone && (
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <IconDeviceMobile size={14} style={{ color: '#9AA093', width: 16, flexShrink: 0 }} />
                  <span style={{ fontSize: 13, color: '#F4F3EF' }}>{telefone}</span>
                  {telefoneWhatsapp && <span style={{ fontSize: 10, background: 'rgba(37,211,102,0.12)', color: '#25D366', borderRadius: 20, padding: '2px 8px', fontWeight: 600 }}>WhatsApp</span>}
                </div>
              )}
              {instagram && (
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <IconBrandInstagram size={14} style={{ color: '#9AA093', width: 16, flexShrink: 0 }} />
                  <span style={{ fontSize: 13, color: '#F4F3EF' }}>{instagram.startsWith('@') ? instagram : `@${instagram}`}</span>
                </div>
              )}
            </div>

            {avatarError && <p style={{ fontSize: 11, color: '#f87171', marginTop: 10, margin: 0 }}>{avatarError}</p>}
          </div>
        </div>

        {/* ── STATS ── */}
        <div style={{ padding: '12px 16px 0' }}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
            {[
              { label: 'Favoritas',    value: trilhasFavoritas.length, href: '/trilhas' },
              { label: 'Cadastradas',  value: minhasTrilhas.length,    href: '/perfil/minhas-trilhas' },
              { label: 'Alertas ativos', value: receberEmail ? 1 : 0, href: undefined },
              { label: 'Segmentos',    value: 0,                       href: undefined },
            ].map(s => {
              const inner = (
                <div style={{
                  background: T.card2, borderRadius: 16, padding: '16px 18px',
                  border: `1px solid ${s.href ? 'rgba(109,116,95,0.25)' : T.border}`,
                  transition: 'border-color 0.15s',
                }}>
                  <div style={{ fontSize: 26, fontWeight: 900, color: s.value > 0 ? T.text : T.dim, letterSpacing: '-0.04em', lineHeight: 1, marginBottom: 6 }}>
                    {s.value > 0 ? s.value : '—'}
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                    <span style={{ fontSize: 11, color: T.muted, fontWeight: 500 }}>{s.label}</span>
                    {s.href && <IconArrowRight size={10} style={{ color: T.dim }} />}
                  </div>
                </div>
              )
              return s.href
                ? <Link key={s.label} href={s.href} style={{ textDecoration: 'none', display: 'block' }}>{inner}</Link>
                : <div key={s.label}>{inner}</div>
            })}
          </div>
        </div>
    </>
  )
}
