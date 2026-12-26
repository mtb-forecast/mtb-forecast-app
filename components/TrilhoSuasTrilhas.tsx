'use client'

import Link from 'next/link'
import CarrosselTrilho from './CarrosselTrilho'
import { CardTrilhaAgora, CARD_BASE, CARD_ALTURA, type CardTrilha } from './CardTrilhaAgora'
import { useMemo } from 'react'
import { useChuvaRecente } from './useChuvaRecente'
import { useAlertasRisco } from './useAlertasRisco'
import type { PontoChuva } from '@/lib/chuvaRecente'

// Trilho de cards do "Suas trilhas agora" (Feed). Client só por causa da chuva desde o
// último report (useChuvaRecente) e dos alertas de calor e fogo (useAlertasRisco): os cards
// e a ordem vêm prontos do servidor.
export default function TrilhoSuasTrilhas({ cards, pontos, sobra, largura }: {
  cards: CardTrilha[]
  pontos: PontoChuva[]
  sobra: number
  largura: number
}) {
  const chuvaRecente = useChuvaRecente(pontos)
  const ids = useMemo(() => cards.map(c => c.id), [cards])
  const alertas = useAlertasRisco(ids)
  return (
    <CarrosselTrilho style={{
      display: 'flex', gap: 10, overflowX: 'auto', scrollSnapType: 'x mandatory',
      scrollbarWidth: 'none', padding: '2px 2px 10px', margin: '0 -2px',
      WebkitOverflowScrolling: 'touch',
    }}>
      {cards.map(l => (
        <CardTrilhaAgora
          key={l.id} card={l} chuvaRecente={chuvaRecente[l.id]} alertas={alertas[l.id]}
          style={{ flex: `0 0 ${largura}px`, scrollSnapAlign: 'start' }}
        />
      ))}
      {sobra > 0 && (
        <Link href="/favoritas" className="sta-card" style={{
          ...CARD_BASE, flex: '0 0 112px', scrollSnapAlign: 'start', textDecoration: 'none',
          display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
          gap: 4, minHeight: CARD_ALTURA, background: '#F8F9F5', color: '#6d745f',
        }}>
          <span style={{ fontFamily: 'var(--font-barlow-condensed)', fontSize: 30, fontWeight: 600, lineHeight: 1 }}>+{sobra}</span>
          <span style={{ fontSize: 10, fontFamily: 'var(--font-dm-mono)', letterSpacing: '.9px', textTransform: 'uppercase' }}>ver todas</span>
        </Link>
      )}
    </CarrosselTrilho>
  )
}
