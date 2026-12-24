'use client'

import { useState, useCallback, useRef } from 'react'
import Link from 'next/link'
import { favoritarTrilha, desfavoritarTrilha } from '@/lib/favoritos'
import GridTrilhasAgora from '@/components/GridTrilhasAgora'
import AvisoLimiteFavoritas from '@/components/AvisoLimiteFavoritas'
import type { TrilhaComCondicao } from '@/lib/types'

type Props = {
  initialTrilhas: TrilhaComCondicao[]
  initialFavIds: string[]
  userId: string
}

export default function FavoritasGrid({ initialTrilhas, initialFavIds, userId }: Props) {
  const [favoritos, setFavoritos] = useState<Set<string>>(new Set(initialFavIds))
  const [trilhas, setTrilhas] = useState<TrilhaComCondicao[]>(initialTrilhas)
  const [avisoLimite, setAvisoLimite] = useState<{ total: number; precisa: number } | null>(null)
  const fecharAviso = useCallback(() => setAvisoLimite(null), [])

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
      const r = await favoritarTrilha(userId, trilhaId)
      if (r.ok) setFavoritos(prev => new Set([...prev, trilhaId]))
      else if (r.motivo === 'limite') setAvisoLimite({ total: r.total, precisa: r.precisa })
    }
  }, [userId]) // estável — lê favoritos via ref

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

  // Mesmo card e mesma ordem do carrossel "Suas trilhas agora" do Feed
  return (
    <>
      <GridTrilhasAgora trilhas={trilhas} favoritos={favoritos} onToggleFavorito={toggleFavorito} />
      <AvisoLimiteFavoritas aviso={avisoLimite} onFechar={fecharAviso} />
    </>
  )
}
