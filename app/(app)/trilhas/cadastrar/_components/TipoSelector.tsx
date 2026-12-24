import { IconRoute } from '@tabler/icons-react'
import { TipoCadastro } from './ui'

export default function TipoSelector({ tipo, setTipo, setErro }: {
  tipo: TipoCadastro
  setTipo: (t: TipoCadastro) => void
  setErro: (e: string | null) => void
}) {
  return (
    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
      {([
        { val: 'trilha',    label: 'Trilha MTB',  sub: 'DH, Enduro, XC, Natural, Bike Park', accent: '#6d745f', accentText: '#fff' },
        { val: 'pumptrack', label: 'Pump Track',  sub: 'Asfalto, Terra, Homologado',          accent: '#7C3AED', accentText: '#fff' },
      ] as const).map(opt => {
        const active = tipo === opt.val
        return (
          <button key={opt.val} type="button"
            onClick={() => { setTipo(opt.val); setErro(null) }}
            style={{
              background: active ? '#FFFFFF' : '#F8F9F5',
              border: active ? `2px solid ${opt.accent}` : '1px solid rgba(0,0,0,.08)',
              borderRadius: 10, padding: '14px 16px',
              cursor: 'pointer', textAlign: 'left', transition: 'all 0.15s',
            }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 6 }}>
              {opt.val === 'trilha' ? (
                <IconRoute size={18} color={active ? '#6d745f' : '#9AA093'} />
              ) : (
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke={active ? '#7C3AED' : '#9AA093'} strokeWidth="2">
                  <circle cx="12" cy="12" r="8" />
                </svg>
              )}
              <span style={{ fontFamily: 'var(--font-barlow-condensed)', fontWeight: 800, fontSize: 16, color: '#1A1D18' }}>{opt.label}</span>
              {active && (
                <span style={{ marginLeft: 'auto', background: opt.accent, color: opt.accentText, fontSize: 10, fontWeight: 700, borderRadius: 999, padding: '2px 8px' }}>
                  Selecionado
                </span>
              )}
            </div>
            <p style={{ fontSize: 11, color: '#9AA093', margin: 0, lineHeight: 1.4 }}>{opt.sub}</p>
          </button>
        )
      })}
    </div>
  )
}
