// Constantes, estilos e blocos visuais compartilhados pelo /trilhas/cadastrar.

export type TipoCadastro = 'trilha' | 'pumptrack'

export const SUPERFICIE_OPTIONS = [
  'Asfalto', 'Terra', 'Terra / Saibro', 'Concreto',
  'Asfalto / Terra', 'Terra / Madeira', 'Concreto / Asfalto',
]

export const ESTACIONAMENTO_OPTIONS = [
  'Sim', 'Não', 'Na Rua', 'Sim (Parque)', 'Sim (Privado)',
  'Sim (Camping)', 'Sim (Hotel)', 'Sim (Complexo)',
]

export const ILUMINACAO_OPTIONS = ['Sim', 'Não']

const TOPO_SVG = `
<svg xmlns='http://www.w3.org/2000/svg' width='900' height='500' viewBox='0 0 900 500'>
  <g fill='none' stroke='%236d745f' stroke-opacity='.18' stroke-width='1.3'>
    <path d='M750,80 C820,120 870,200 850,300 C830,400 760,450 670,440 C580,430 520,370 530,280 C540,190 620,100 700,80 C720,74 738,72 750,80 Z'/>
    <path d='M750,40 C840,90 910,190 885,310 C860,430 775,490 670,475 C565,460 490,385 505,275 C520,165 620,60 715,42 C728,39 740,37 750,40 Z'/>
    <path d='M750,115 C800,148 835,215 818,295 C800,375 743,415 668,406 C593,397 548,346 556,276 C564,206 630,138 692,118 C712,112 732,108 750,115 Z'/>
  </g>
</svg>
`.replace(/\s+/g, ' ').trim()

const TOPO_DATA_URI = `url("data:image/svg+xml,${encodeURIComponent(TOPO_SVG)}")`

export function Hero({ subtitle }: { subtitle: string }) {
  return (
    <div style={{
      position: 'relative', overflow: 'hidden', background: '#141612',
      borderBottom: '1px solid rgba(109,116,95,.25)', padding: '32px 28px 28px',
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
      <div style={{ position: 'relative', zIndex: 1, maxWidth: 640, margin: '0 auto' }}>
        <h1 style={{
          fontFamily: 'var(--font-barlow-condensed)', fontWeight: 800,
          fontSize: 'clamp(32px, 5vw, 44px)', textTransform: 'uppercase',
          color: '#F4F3EF', lineHeight: 0.95, margin: 0,
        }}>
          Cadastrar local
        </h1>
        <p style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 12, color: 'rgba(154,160,147,.7)', marginTop: 9 }}>
          {subtitle}
        </p>
      </div>
    </div>
  )
}

const sectionLabel: React.CSSProperties = {
  fontFamily: 'var(--font-dm-mono)', fontSize: 10, fontWeight: 500,
  letterSpacing: '1.5px', color: '#9AA093', textTransform: 'uppercase', marginBottom: 16,
}

export function SectionCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div style={{ background: '#FFFFFF', border: '1px solid rgba(0,0,0,.07)', borderRadius: 12, padding: 24, boxShadow: '0 2px 8px rgba(0,0,0,.04)' }}>
      <p style={sectionLabel}>{title}</p>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        {children}
      </div>
    </div>
  )
}

export function Field({ label, required, children }: { label: string; required?: boolean; children: React.ReactNode }) {
  return (
    <div>
      <label style={{
        fontFamily: 'var(--font-dm-mono)', fontSize: 11, letterSpacing: '1px',
        textTransform: 'uppercase', color: '#9AA093', display: 'block', marginBottom: 6,
      }}>
        {label} {required && <span style={{ color: '#EF4444' }}>*</span>}
      </label>
      {children}
    </div>
  )
}

export const inputStyle: React.CSSProperties = {
  width: '100%', boxSizing: 'border-box',
  border: '1px solid rgba(0,0,0,.1)', borderRadius: 8,
  padding: '9px 12px', fontSize: 13,
  background: '#FFFFFF', color: '#1A1D18', outline: 'none',
  fontFamily: 'inherit',
}
export const selectStyle: React.CSSProperties = { ...inputStyle, cursor: 'pointer' }
