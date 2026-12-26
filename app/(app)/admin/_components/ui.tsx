'use client'

// Peças do /admin no padrão novo (26/12/2026): hero escuro com curvas de nível (igual ao
// /perfil), números em blocos escuros e botões no molde das abas do perfil e dos chips do
// /trilhas (ícone num quadrado, rótulo em mono, título, seta).

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { IconChevronRight, type Icon } from '@tabler/icons-react'
import { supabase, getClientUser } from '@/lib/supabase'
import { TOPO_URI } from '@/lib/heroTopo'

export const FUNDO = '#F5F6F2'

// Só admin entra: sem login vai para /login, sem is_admin vai para /feed.
export function useAdmin(): { pronto: boolean; userId: string | null } {
  const router = useRouter()
  const [estado, setEstado] = useState<{ pronto: boolean; userId: string | null }>({ pronto: false, userId: null })
  useEffect(() => {
    let vivo = true
    ;(async () => {
      const user = await getClientUser()
      if (!user) { window.location.href = '/login'; return }
      const { data } = await supabase.from('profiles').select('is_admin').eq('id', user.id).single()
      if (!data?.is_admin) { router.replace('/feed'); return }
      if (vivo) setEstado({ pronto: true, userId: user.id })
    })()
    return () => { vivo = false }
  }, [router])
  return estado
}

export function Carregando() {
  return (
    <div style={{ minHeight: '100vh', background: FUNDO, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
      <div style={{ width: 32, height: 32, border: '2px solid rgba(0,0,0,.08)', borderTopColor: '#6d745f', borderRadius: '50%', animation: 'adm-spin 0.8s linear infinite' }} />
      <style>{'@keyframes adm-spin { to { transform: rotate(360deg) } }'}</style>
    </div>
  )
}

export type Tile = { label: string; valor: string; sub?: string; href?: string; destaque?: boolean }

export function AdminHero({ rotulo, titulo, tiles = [] }: { rotulo: string; titulo: string; tiles?: Tile[] }) {
  return (
    <div style={{ position: 'relative', overflow: 'hidden', background: '#141612', padding: '64px 20px 24px' }}>
      <div aria-hidden style={{
        position: 'absolute', inset: 0, pointerEvents: 'none',
        backgroundImage: TOPO_URI, backgroundSize: 'cover', backgroundPosition: 'right center',
      }} />
      <div style={{ position: 'relative', maxWidth: 760, margin: '0 auto' }}>
        <div style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 11, letterSpacing: '1.2px', textTransform: 'uppercase', color: '#9AA093', marginBottom: 6 }}>
          {rotulo}
        </div>
        <h1 style={{
          fontFamily: 'var(--font-barlow-condensed)', fontSize: 'clamp(30px, 7vw, 40px)', fontWeight: 800,
          textTransform: 'uppercase', color: '#F4F3EF', lineHeight: 0.95, margin: 0,
        }}>
          {titulo}
        </h1>
        {tiles.length > 0 && (
          <div style={{ display: 'grid', gridTemplateColumns: `repeat(${tiles.length}, minmax(0, 1fr))`, gap: 8, marginTop: 20 }}>
            {tiles.map(t => {
              const inner = (
                <div style={{
                  background: 'rgba(255,255,255,.04)', borderRadius: 14, padding: '10px 12px', height: '100%',
                  border: `1px solid ${t.destaque ? 'rgba(251,191,36,.55)' : 'rgba(255,255,255,.09)'}`,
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
        )}
      </div>
    </div>
  )
}

export function Secao({ titulo, children }: { titulo: string; children: React.ReactNode }) {
  return (
    <section style={{ marginBottom: 22 }}>
      <div style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, letterSpacing: '1.5px', textTransform: 'uppercase', color: '#9AA093', margin: '0 4px 10px' }}>
        {titulo}
      </div>
      {children}
    </section>
  )
}

export const GRADE: React.CSSProperties = {
  display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))', gap: 10,
}

// Botão do admin: link (href) ou ação (onClick), no molde das abas do /perfil.
export function BotaoAdmin({ Icone, rotulo, titulo, descricao, href, onClick, ocupado, cor = '#6d745f' }: {
  Icone: Icon; rotulo: string; titulo: string; descricao?: string
  href?: string; onClick?: () => void; ocupado?: boolean; cor?: string
}) {
  const conteudo = (
    <>
      <span style={{
        display: 'inline-flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
        width: 40, height: 40, borderRadius: 12, background: `${cor}1A`, color: cor,
      }}>
        <Icone size={19} stroke={1.8} />
      </span>
      <span style={{ display: 'flex', flexDirection: 'column', gap: 2, flex: 1, minWidth: 0, lineHeight: 1.25 }}>
        <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 9, letterSpacing: '1px', textTransform: 'uppercase', color: '#9AA093' }}>{rotulo}</span>
        <span style={{ fontSize: 14, fontWeight: 600, color: '#1A1D18' }}>{ocupado ? 'Processando…' : titulo}</span>
        {descricao && <span style={{ fontSize: 12, color: '#6B7280' }}>{descricao}</span>}
      </span>
      <IconChevronRight size={16} stroke={2} style={{ color: '#9AA093', flexShrink: 0 }} />
    </>
  )
  const estilo: React.CSSProperties = {
    display: 'flex', alignItems: 'center', gap: 12, textAlign: 'left', width: '100%', boxSizing: 'border-box',
    padding: '12px 14px', borderRadius: 14, background: '#FFFFFF', border: '1px solid rgba(0,0,0,.09)',
    boxShadow: '0 1px 4px rgba(0,0,0,.04)', textDecoration: 'none', font: 'inherit',
    cursor: ocupado ? 'wait' : 'pointer', opacity: ocupado ? 0.6 : 1,
  }
  if (href) return <Link href={href} className="adm-botao" style={estilo}>{conteudo}</Link>
  return <button type="button" className="adm-botao" onClick={onClick} disabled={ocupado} style={estilo}>{conteudo}</button>
}

// Hover só com mouse (no toque o :hover fica preso)
export function EstilosAdmin() {
  return (
    <style>{`
      @media (hover: hover) {
        .adm-botao { transition: border-color .15s, box-shadow .15s; }
        .adm-botao:hover { border-color: rgba(109,116,95,.45) !important; box-shadow: 0 4px 12px rgba(20,22,18,.08) !important; }
      }
    `}</style>
  )
}

export function Aviso({ texto }: { texto: string }) {
  const erro = texto.startsWith('Erro')
  return (
    <div style={{
      background: erro ? 'rgba(239,68,68,.08)' : 'rgba(34,197,94,.08)',
      border: `1px solid ${erro ? 'rgba(239,68,68,.25)' : 'rgba(34,197,94,.25)'}`,
      color: erro ? '#DC2626' : '#166534', borderRadius: 12, padding: '10px 14px', margin: '0 0 16px', fontSize: 13,
    }}>
      {texto}
    </div>
  )
}

// Interruptor (mesmo visual do Toggle do /perfil)
export function Interruptor({ ligado, onChange, desativado, rotulo }: {
  ligado: boolean; onChange: (v: boolean) => void; desativado?: boolean; rotulo: string
}) {
  return (
    <button type="button" role="switch" aria-checked={ligado} aria-label={rotulo}
      onClick={() => !desativado && onChange(!ligado)}
      style={{
        width: 48, height: 28, borderRadius: 14, background: ligado ? '#6d745f' : 'rgba(0,0,0,.12)',
        border: 'none', cursor: desativado ? 'wait' : 'pointer', position: 'relative', flexShrink: 0,
        transition: 'background 0.2s', outline: 'none', opacity: desativado ? 0.6 : 1,
      }}>
      <span style={{
        position: 'absolute', top: 3, left: ligado ? 23 : 3, width: 22, height: 22, borderRadius: '50%',
        background: ligado ? '#fff' : '#9AA093', transition: 'left 0.2s', boxShadow: '0 1px 3px rgba(0,0,0,0.5)',
      }} />
    </button>
  )
}
