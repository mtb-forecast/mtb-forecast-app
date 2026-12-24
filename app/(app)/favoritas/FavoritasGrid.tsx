'use client'

import { useState, useCallback, useRef, useMemo } from 'react'
import Link from 'next/link'
import { IconStarFilled } from '@tabler/icons-react'
import { favoritarTrilha, desfavoritarTrilha } from '@/lib/favoritos'
import { CardTrilhaAgora, CardTrilhaEstilos, resumirTrilha, ordenarCards } from '@/components/CardTrilhaAgora'
import type { TrilhaComCondicao } from '@/lib/types'

type Props = {
  initialTrilhas: TrilhaComCondicao[]
  initialFavIds: string[]
  userId: string
}

export default function FavoritasGrid({ initialTrilhas, initialFavIds, userId }: Props) {
  const [favoritos, setFavoritos] = useState<Set<string>>(new Set(initialFavIds))
  const [trilhas, setTrilhas] = useState<TrilhaComCondicao[]>(initialTrilhas)

  // Ref estável para evitar re-renders em todos os cards ao alterar qualquer favorito
  const favoritosRef = useRef(favoritos)
  favoritosRef.current = favoritos

  const toggleFavorito = useCallback(async (trilhaId: string) => {
    if (favoritosRef.current.has(trilhaId)) {
      // Optimistic: remove imediatamente da UI
      setFavoritos(prev => { const s = new Set(prev); s.delete(trilhaId); return s })
      setTrilhas(prev => prev.filter(t => t.id !== trilhaId))
      await desfavoritarTrilha(userId, trilhaId)
    } else {
      await favoritarTrilha(userId, trilhaId)
      setFavoritos(prev => new Set([...prev, trilhaId]))
    }
  }, [userId]) // estável — lê favoritos via ref

  // Mesmo card e mesma ordem do carrossel "Suas trilhas agora" do Feed
  const cards = useMemo(
    () => ordenarCards(trilhas.map(t => resumirTrilha(t, t.condicao, t.status_ativo))),
    [trilhas],
  )

  if (trilhas.length === 0) {
    return (
      <div style={{
        background: '#FFFFFF', border: '1px solid rgba(0,0,0,.07)', borderRadius: 16,
        padding: '40px 24px', textAlign: 'center', boxShadow: '0 2px 10px rgba(0,0,0,.05)',
      }}>
        <p style={{ fontFamily: 'var(--font-dm-sans)', fontSize: 14, color: '#9AA093', marginBottom: 16 }}>
          Você ainda não tem trilhas favoritas.
        </p>
        <Link href="/trilhas" style={{
          background: '#1A1D18', color: '#F4F3EF', fontWeight: 700,
          borderRadius: 999, padding: '8px 20px', fontSize: 13,
          textDecoration: 'none', display: 'inline-block',
        }}>
          Explorar trilhas
        </Link>
      </div>
    )
  }

  return (
    <>
      <CardTrilhaEstilos />
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-3">
        {cards.map(c => (
          <div key={c.id} className="sta-cel" style={{ position: 'relative', display: 'flex' }}>
            <CardTrilhaAgora card={c} semSeta style={{ flex: 1, minWidth: 0 }} />
            <button
              type="button"
              onClick={() => toggleFavorito(c.id)}
              aria-label={favoritos.has(c.id) ? `Remover ${c.nome} das favoritas` : `Favoritar ${c.nome}`}
              title={favoritos.has(c.id) ? 'Remover das favoritas' : 'Favoritar'}
              style={{
                position: 'absolute', top: 8, right: 8, zIndex: 2,
                width: 28, height: 28, borderRadius: '50%', cursor: 'pointer',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                background: 'rgba(255,255,255,.85)', border: '1px solid rgba(0,0,0,.06)',
                color: favoritos.has(c.id) ? '#E5B800' : '#C4C8BE',
              }}
            >
              <IconStarFilled size={14} />
            </button>
          </div>
        ))}
      </div>
    </>
  )
}
