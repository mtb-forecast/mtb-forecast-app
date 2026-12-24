// Tokens, helpers e micro-componentes compartilhados pelas abas do /perfil.
import { IconLock, IconChevronRight } from '@tabler/icons-react'
import { ESTADOS_BRASIL } from '@/lib/types'

export type Tab = 'conta' | 'alertas' | 'plano' | 'integracoes' | 'equipamento'
export type TrilhaCadastrada = {
  id: string; name: string; regiao: string; created_at: string
}

// Segunda=0 ... Domingo=6 — mesma convenção de datetime.weekday() usada no agente Python
export const DIAS_SEMANA = [
  { value: 0, label: 'Seg' }, { value: 1, label: 'Ter' }, { value: 2, label: 'Qua' },
  { value: 3, label: 'Qui' }, { value: 4, label: 'Sex' }, { value: 5, label: 'Sáb' },
  { value: 6, label: 'Dom' },
]

// ── Design tokens ─────────────────────────────────────────────────────────────
export const T = {
  bg:      '#F5F6F2',
  card:    '#FFFFFF',
  card2:   '#F8F9F5',
  border:  'rgba(0,0,0,.08)',
  primary: '#6d745f',
  text:    '#1A1D18',
  muted:   '#6d745f',
  dim:     '#9AA093',
}

// ── Helpers ───────────────────────────────────────────────────────────────────
export function formatPhone(raw: string) {
  const d = raw.replace(/\D/g, '').slice(0, 13)
  if (!d) return ''
  if (d.length <= 2) return '+' + d
  if (d.length <= 4) return `+${d.slice(0, 2)} (${d.slice(2)}`
  if (d.length <= 9) return `+${d.slice(0, 2)} (${d.slice(2, 4)}) ${d.slice(4)}`
  return `+${d.slice(0, 2)} (${d.slice(2, 4)}) ${d.slice(4, 9)}-${d.slice(9)}`
}
export function estadoLabel(v: string) {
  return ESTADOS_BRASIL.find(e => e.value === v)?.label ?? v
}

// ── Micro-components ──────────────────────────────────────────────────────────
export function Spinner({ size = 16 }: { size?: number }) {
  return (
    <span style={{
      display: 'inline-block', width: size, height: size,
      border: '2px solid rgba(0,0,0,0.1)',
      borderTopColor: T.primary, borderRadius: '50%',
      animation: 'spin 0.65s linear infinite', flexShrink: 0,
    }} />
  )
}

export function Toggle({ checked, onChange, disabled }: { checked: boolean; onChange: (v: boolean) => void; disabled?: boolean }) {
  return (
    <button type="button" onClick={() => !disabled && onChange(!checked)}
      style={{
        width: 48, height: 28, borderRadius: 14,
        background: checked ? '#6d745f' : 'rgba(0,0,0,.12)',
        border: 'none', cursor: disabled ? 'not-allowed' : 'pointer',
        position: 'relative', flexShrink: 0, transition: 'background 0.2s', outline: 'none',
      }}>
      <span style={{
        position: 'absolute', top: 3, left: checked ? 23 : 3,
        width: 22, height: 22, background: checked ? '#fff' : '#9AA093',
        borderRadius: '50%', transition: 'left 0.2s',
        boxShadow: '0 1px 3px rgba(0,0,0,0.5)',
      }} />
    </button>
  )
}

export function Divider() {
  return <div style={{ height: 1, background: 'rgba(0,0,0,.07)', margin: '0 0 0 54px' }} />
}

// ── InfoRow — tap to edit ─────────────────────────────────────────────────────
export function InfoRow({
  icon, label, value, sub, locked, onTap,
}: {
  icon: React.ReactNode; label: string; value: string; sub?: string
  locked?: boolean; onTap?: () => void
}) {
  return (
    <button type="button" onClick={onTap} disabled={locked || !onTap}
      style={{
        display: 'flex', alignItems: 'center', gap: 14,
        width: '100%', background: 'transparent', border: 'none',
        padding: '14px 0', cursor: (locked || !onTap) ? 'default' : 'pointer',
        textAlign: 'left', WebkitTapHighlightColor: 'transparent',
      }}
    >
      <div style={{
        width: 40, height: 40, borderRadius: 12, background: 'rgba(0,0,0,.05)',
        display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
      }}>
        {icon}
      </div>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, letterSpacing: '0.5px', color: '#9AA093', fontWeight: 500, marginBottom: 2 }}>{label}</div>
        <div style={{ fontSize: 14, color: value ? '#1A1D18' : '#9AA093', fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
          {value || 'Não informado'}
        </div>
        {sub && <div style={{ fontSize: 11, color: T.muted, marginTop: 2 }}>{sub}</div>}
      </div>
      {locked && <IconLock size={14} style={{ color: T.dim, flexShrink: 0 }} />}
      {!locked && onTap && <IconChevronRight size={14} style={{ color: T.dim, flexShrink: 0 }} />}
    </button>
  )
}

// ── ProfileSection card ───────────────────────────────────────────────────────
export function ProfileSection({ title, children }: { title?: string; children: React.ReactNode }) {
  return (
    <div style={{
      background: '#FFFFFF', borderRadius: 18, border: '1px solid rgba(0,0,0,.07)',
      boxShadow: '0 2px 10px rgba(0,0,0,.05)', overflow: 'hidden', marginBottom: 12,
    }}>
      {title && (
        <div style={{ padding: '16px 20px 0', fontFamily: 'var(--font-dm-mono)', fontSize: 10, fontWeight: 500, color: '#9AA093', textTransform: 'uppercase', letterSpacing: '1.2px' }}>
          {title}
        </div>
      )}
      <div style={{ padding: '0 20px' }}>{children}</div>
    </div>
  )
}

// ── Input style (dark) ────────────────────────────────────────────────────────
export const inp: React.CSSProperties = {
  width: '100%', boxSizing: 'border-box',
  background: '#FFFFFF', border: '1px solid rgba(0,0,0,.1)',
  borderRadius: 12, padding: '13px 16px',
  fontSize: 15, color: '#1A1D18',
  outline: 'none', transition: 'border-color 0.15s',
}
export const sel: React.CSSProperties = { ...inp, cursor: 'pointer' }
