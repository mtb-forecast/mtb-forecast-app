'use client'

import { useState } from 'react'
import dynamic from 'next/dynamic'
import { IconMapPin, IconExternalLink } from '@tabler/icons-react'
import { CARD, SEC } from './condicao/helpers'

// Mapa + perfil de elevação da página /trilhas/[id]. O Leaflet só carrega quando o
// cartão aparece. Trilha sem traçado (só o ponto de partida) ganha um cartão compacto,
// com o mapa sob demanda, em vez de um mapa grande com um alfinete só.
const TrailMapWithProfile = dynamic(() => import('./TrailMapWithProfile'), {
  ssr: false,
  loading: () => <div style={{ height: 220, background: '#E4E8DD' }} />,
})

type Props = React.ComponentProps<typeof import('./TrailMapWithProfile').default>

export default function MapaTrilhaSecao(props: Props) {
  const { polyline, elevationProfile, lat, lon } = props
  const temTracado = !!polyline || (elevationProfile?.length ?? 0) >= 2
  const [mostrarMapa, setMostrarMapa] = useState(false)

  if (temTracado) {
    return (
      <section style={{ ...CARD, overflow: 'hidden', marginBottom: 12 }}>
        <TrailMapWithProfile {...props} />
      </section>
    )
  }

  if (lat == null || lon == null) return null

  const mapsUrl = `https://www.google.com/maps?q=${lat},${lon}`
  const botao: React.CSSProperties = {
    display: 'inline-flex', alignItems: 'center', gap: 5, padding: '7px 12px', borderRadius: 999,
    fontFamily: 'var(--font-dm-mono)', fontSize: 11, fontWeight: 500, textDecoration: 'none',
    cursor: 'pointer', whiteSpace: 'nowrap',
  }

  return (
    <section style={{ ...CARD, overflow: 'hidden', marginBottom: 12 }}>
      <div style={{ padding: '16px 18px', display: 'flex', alignItems: 'center', gap: 14 }}>
        <span style={{
          display: 'inline-flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
          width: 40, height: 40, borderRadius: 12, background: '#F1F3EC', color: '#6d745f',
        }}>
          <IconMapPin size={20} stroke={1.8} />
        </span>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={SEC}>Percurso</div>
          <div style={{ fontSize: 14, fontWeight: 500, color: '#1A1D18', marginTop: 3 }}>Sem traçado ainda</div>
          <div style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10.5, color: '#9AA093', marginTop: 2 }}>
            só o ponto de partida · {lat.toFixed(4)}, {lon.toFixed(4)}
          </div>
        </div>
      </div>
      <div style={{ padding: '0 18px 16px', display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        <a href={mapsUrl} target="_blank" rel="noopener noreferrer" style={{ ...botao, background: '#1A1D18', color: '#F4F3EF' }}>
          Abrir no Google Maps <span style={{ display: 'inline-flex' }}><IconExternalLink size={12} /></span>
        </a>
        <button
          type="button"
          onClick={() => setMostrarMapa(v => !v)}
          aria-expanded={mostrarMapa}
          style={{ ...botao, background: '#FFFFFF', color: '#4A5042', border: '1px solid rgba(0,0,0,.12)' }}
        >
          {mostrarMapa ? 'Esconder mapa' : 'Ver no mapa'}
        </button>
      </div>
      {mostrarMapa && (
        <div style={{ borderTop: '1px solid rgba(0,0,0,.07)' }}>
          <TrailMapWithProfile {...props} />
        </div>
      )}
    </section>
  )
}
