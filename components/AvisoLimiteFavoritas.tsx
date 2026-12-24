'use client'

import { useEffect } from 'react'
import Link from 'next/link'
import { IconStarOff, IconX } from '@tabler/icons-react'
import { LIMITE_FAVORITAS } from '@/lib/limites'

// Aviso flutuante quando favoritarTrilha() recusa por limite (LIMITE_FAVORITAS).
// Quem chama guarda o estado: `aviso` = { total, precisa } do resultado, ou null.
export default function AvisoLimiteFavoritas({
  aviso, onFechar,
}: {
  aviso: { total: number; precisa: number } | null
  onFechar: () => void
}) {
  useEffect(() => {
    if (!aviso) return
    const t = setTimeout(onFechar, 8000)
    return () => clearTimeout(t)
  }, [aviso, onFechar])

  if (!aviso) return null

  const composta = aviso.precisa > 1
  const texto = composta
    ? `Essa trilha tem ${aviso.precisa - 1} trecho${aviso.precisa > 2 ? 's' : ''} e ocupa ${aviso.precisa} vagas — você monitora ${aviso.total} de ${LIMITE_FAVORITAS}.`
    : `Você já monitora ${aviso.total} trilhas, o máximo é ${LIMITE_FAVORITAS}. Remova uma favorita pra adicionar esta.`

  return (
    <div
      role="alert"
      style={{
        position: 'fixed', left: 16, right: 16, bottom: 92, zIndex: 60,
        maxWidth: 440, margin: '0 auto', display: 'flex', alignItems: 'flex-start', gap: 12,
        background: '#1A1D18', color: '#F4F3EF', borderRadius: 16, padding: '14px 14px 14px 16px',
        boxShadow: '0 10px 32px rgba(0,0,0,.28)',
      }}
    >
      <span style={{ display: 'inline-flex', color: '#FBBF24', marginTop: 1 }}><IconStarOff size={18} /></span>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontSize: 13.5, fontWeight: 600, marginBottom: 3 }}>Limite de trilhas monitoradas</div>
        <div style={{ fontSize: 12.5, lineHeight: 1.45, color: 'rgba(244,243,239,.8)' }}>{texto}</div>
        <Link href="/favoritas" style={{
          display: 'inline-block', marginTop: 8, fontFamily: 'var(--font-dm-mono)', fontSize: 11.5,
          color: '#FBBF24', textDecoration: 'none',
        }}>
          Gerenciar favoritas →
        </Link>
      </div>
      <button type="button" onClick={onFechar} aria-label="Fechar aviso" style={{
        display: 'inline-flex', background: 'none', border: 'none', padding: 2, cursor: 'pointer', color: '#9AA093',
      }}>
        <IconX size={16} />
      </button>
    </div>
  )
}
