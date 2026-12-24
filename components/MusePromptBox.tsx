'use client'

import { useState } from 'react'
import { IconCopy, IconCheck } from '@tabler/icons-react'

export default function MusePromptBox({ prompt }: { prompt: string }) {
  const [copiado, setCopiado] = useState(false)

  async function copiar() {
    try {
      await navigator.clipboard.writeText(prompt)
      setCopiado(true)
      setTimeout(() => setCopiado(false), 2000)
    } catch {
      // clipboard indisponível (ex: http sem permissão) — usuário copia manualmente
    }
  }

  return (
    <div style={{
      background: '#1A1D18', border: '1px solid #1A1D18',
      borderRadius: 18, padding: '20px 20px 22px', position: 'relative',
      boxShadow: '0 2px 10px rgba(0,0,0,.08)',
    }}>
      <button
        type="button"
        onClick={copiar}
        style={{
          position: 'absolute', top: 16, right: 16,
          display: 'inline-flex', alignItems: 'center', gap: 6,
          background: copiado ? '#22C55E' : 'rgba(244,243,239,.08)',
          color: copiado ? '#0E0F0D' : '#F4F3EF',
          border: 'none', borderRadius: 999, padding: '8px 14px',
          fontFamily: 'var(--font-dm-sans)', fontSize: 12, fontWeight: 700,
          cursor: 'pointer', transition: 'background .15s',
        }}
      >
        {copiado ? <IconCheck size={14} /> : <IconCopy size={14} />}
        {copiado ? 'Copiado!' : 'Copiar prompt'}
      </button>
      <pre style={{
        margin: 0, paddingRight: 110, whiteSpace: 'pre-wrap', wordBreak: 'break-word',
        fontFamily: 'var(--font-dm-mono)', fontSize: 13, lineHeight: 1.7,
        color: '#C8CCC1',
      }}>
        {prompt}
      </pre>
    </div>
  )
}
