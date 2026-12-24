'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { IconChevronLeft, IconChevronRight } from '@tabler/icons-react'

// Trilho horizontal do "Suas trilhas agora". No celular o dedo desliza (scroll-snap
// nativo); no desktop não há gesto óbvio, então aparecem setas ‹ › nas laterais —
// só em dispositivos com mouse (@media (hover:hover)) e só quando dá pra andar
// naquele sentido.
export default function CarrosselTrilho({ children, style }: { children: React.ReactNode; style?: React.CSSProperties }) {
  const ref = useRef<HTMLDivElement>(null)
  const [podeEsq, setPodeEsq] = useState(false)
  const [podeDir, setPodeDir] = useState(false)

  const atualizar = useCallback(() => {
    const el = ref.current
    if (!el) return
    setPodeEsq(el.scrollLeft > 4)
    setPodeDir(el.scrollLeft + el.clientWidth < el.scrollWidth - 4)
  }, [])

  useEffect(() => {
    const el = ref.current
    if (!el) return
    atualizar()
    el.addEventListener('scroll', atualizar, { passive: true })
    const ro = new ResizeObserver(atualizar)
    ro.observe(el)
    return () => { el.removeEventListener('scroll', atualizar); ro.disconnect() }
  }, [atualizar])

  function andar(sentido: 1 | -1) {
    const el = ref.current
    if (!el) return
    el.scrollBy({ left: sentido * Math.max(180, el.clientWidth * 0.8), behavior: 'smooth' })
  }

  return (
    <div style={{ position: 'relative' }}>
      <style>{`
        .ct-seta{display:none;position:absolute;top:calc(50% - 22px);z-index:2;width:36px;height:36px;border-radius:50%;
          align-items:center;justify-content:center;cursor:pointer;color:#1A1D18;background:#FFFFFF;
          border:1px solid rgba(0,0,0,.08);box-shadow:0 4px 14px rgba(0,0,0,.14);transition:transform .15s}
        .ct-seta:hover{transform:scale(1.08)}
        @media (hover:hover){.ct-seta.ativa{display:inline-flex}}
      `}</style>
      <div ref={ref} className="sta-trilho" style={style}>{children}</div>
      <button type="button" aria-label="Trilhas anteriores" onClick={() => andar(-1)}
        className={`ct-seta${podeEsq ? ' ativa' : ''}`} style={{ left: -12 }}>
        <IconChevronLeft size={18} stroke={2.2} />
      </button>
      <button type="button" aria-label="Mais trilhas" onClick={() => andar(1)}
        className={`ct-seta${podeDir ? ' ativa' : ''}`} style={{ right: -12 }}>
        <IconChevronRight size={18} stroke={2.2} />
      </button>
    </div>
  )
}
