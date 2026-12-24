'use client'

import { useCallback, useState } from 'react'
import AvisoLimiteFavoritas from '@/components/AvisoLimiteFavoritas'
import { favoritarTrilha, desfavoritarTrilha } from '@/lib/favoritos'
import { IconStar, IconStarFilled } from '@tabler/icons-react'

type Props = {
  trilhaId: string
  trilhaNome: string
  initialIsFavorito: boolean
  userId: string
}

export default function TrilhaAcoes({ trilhaId, trilhaNome, initialIsFavorito, userId }: Props) {
  const [isFavorito, setIsFavorito] = useState(initialIsFavorito)
  const [salvando, setSalvando] = useState(false)
  const [avisoLimite, setAvisoLimite] = useState<{ total: number; precisa: number } | null>(null)
  const fecharAviso = useCallback(() => setAvisoLimite(null), [])

  async function toggleFavorito() {
    if (salvando) return
    setSalvando(true)
    try {
      await alternar()
    } finally {
      setSalvando(false)
    }
  }

  async function alternar() {
    if (isFavorito) {
      await desfavoritarTrilha(userId, trilhaId)
      setIsFavorito(false)
    } else {
      const r = await favoritarTrilha(userId, trilhaId)
      if (r.ok) setIsFavorito(true)
      else if (r.motivo === 'limite') setAvisoLimite({ total: r.total, precisa: r.precisa })
    }
  }

  function compartilharWhatsApp() {
    const url = `https://www.mtbforecaster.com.br/t/${trilhaId}`
    const msg = `🚵 Confira as condições da trilha *${trilhaNome}* no MTB Forecaster!\n\nVeja solo, chuva, vento e o melhor horário para pedalar:\n${url}`
    window.open(`https://wa.me/?text=${encodeURIComponent(msg)}`, '_blank')
  }

  // Botões redondos discretos sobre o hero escuro (24/12/2026): o par verde/amarelo
  // grande brigava com o veredicto logo abaixo.
  const base: React.CSSProperties = {
    width: 38, height: 38, borderRadius: '50%', display: 'inline-flex',
    alignItems: 'center', justifyContent: 'center', cursor: 'pointer', flexShrink: 0,
    background: 'rgba(255,255,255,.07)', border: '1px solid rgba(255,255,255,.12)',
    transition: 'background .15s',
  }

  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexShrink: 0 }}>
      <button
        type="button"
        onClick={compartilharWhatsApp}
        aria-label="Compartilhar no WhatsApp"
        title="Compartilhar no WhatsApp"
        style={base}
      >
        <svg width="17" height="17" viewBox="0 0 24 24" fill="#25D366">
          <path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347z" />
          <path d="M12 0C5.373 0 0 5.373 0 12c0 2.122.554 4.118 1.524 5.855L.054 23.454a.75.75 0 00.914.914l5.599-1.47A11.955 11.955 0 0012 24c6.627 0 12-5.373 12-12S18.627 0 12 0zm0 22c-1.891 0-3.667-.5-5.2-1.373l-.374-.22-3.878 1.018 1.018-3.878-.22-.374A9.956 9.956 0 012 12C2 6.477 6.477 2 12 2s10 4.477 10 10-4.477 10-10 10z" />
        </svg>
      </button>
      <button
        type="button"
        onClick={toggleFavorito}
        disabled={salvando}
        aria-pressed={isFavorito}
        aria-label={isFavorito ? 'Remover dos favoritos' : 'Adicionar aos favoritos'}
        title={isFavorito ? 'Favoritada — toque pra remover' : 'Favoritar'}
        style={{
          ...base,
          ...(isFavorito ? { background: 'rgba(255,224,0,.14)', border: '1px solid rgba(255,224,0,.55)' } : null),
          opacity: salvando ? 0.6 : 1,
        }}
      >
        {isFavorito
          ? <IconStarFilled size={18} style={{ color: '#FFE000' }} />
          : <IconStar size={18} stroke={1.8} style={{ color: '#D1D5CB' }} />}
      </button>
      <AvisoLimiteFavoritas aviso={avisoLimite} onFechar={fecharAviso} />
    </div>
  )
}
