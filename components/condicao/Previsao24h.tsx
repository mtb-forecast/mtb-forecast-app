'use client'

import { IconWind, IconDroplet, IconCloud, IconCalendar } from '@tabler/icons-react'
import type { Condicao } from '@/lib/types'
import { SEC } from './helpers'

// Seção "Previsão — próximas 24h" do CondicaoCard (blocos de 6h + horários de chuva).
export default function Previsao24h({ condicao }: { condicao: Condicao }) {
  const hasPrev24 = (condicao.previsao_24h?.length ?? 0) > 0

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
        <div style={SEC}>Previsão — próximas 24h</div>
        {(() => {
          const blocoTs = condicao.previsao_24h?.[0]?.gerado_em
          if (!blocoTs) return null
          const mins = Math.round((Date.now() - new Date(blocoTs).getTime()) / 60000)
          const label = mins < 2 ? 'agora mesmo' : mins < 60 ? `há ${mins} min` : `há ${Math.round(mins/60)}h`
          return (
            <span style={{ fontSize: 10, color: '#16A34A', fontWeight: 500, display: 'flex', alignItems: 'center', gap: 3 }}>
              <span style={{ display: 'inline-block', width: 6, height: 6, borderRadius: '50%', background: '#22C55E', animation: 'cc-pulse 1.8s ease-in-out infinite' }} />
              {label}
            </span>
          )
        })()}
      </div>

      {hasPrev24 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4, marginBottom: condicao.horarios_chuva ? 8 : 0 }}>
          {condicao.previsao_24h!.map(b => (
            <div key={b.label} style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 12, padding: '5px 10px', borderRadius: 6, background: '#F9FAFB' }}>
              <span style={{ fontSize: 11, fontWeight: 600, color: '#374151', minWidth: 70 }}>{b.label}</span>
              <span style={{ color: b.rain_mm > 5 ? '#EF4444' : b.rain_mm > 1 ? '#F59E0B' : '#22C55E' }} className="font-mono">
                <IconDroplet size={11} /> {b.rain_mm.toFixed(1)}mm
              </span>
              <span style={{ color: '#9CA3AF' }} className="font-mono">
                <IconCloud size={11} /> {b.pop_max}%
              </span>
              <span style={{ color: '#6B7280' }} className="font-mono">
                <IconWind size={11} /> {(b.wind_max * 3.6).toFixed(0)}km/h
              </span>
              <span style={{ color: '#9CA3AF', marginLeft: 'auto' }} className="font-mono">{b.temp_med}°C</span>
            </div>
          ))}
        </div>
      )}

      {condicao.horarios_chuva && (
        <div style={{ fontSize: 11, color: '#6B7280', lineHeight: 1.6 }}>
          <IconCalendar size={11} style={{ marginRight: 4 }} />
          {condicao.horarios_chuva}
        </div>
      )}

      {!hasPrev24 && !condicao.horarios_chuva && (
        <p style={{ fontSize: 12, color: '#9CA3AF', fontStyle: 'italic', margin: 0 }}>Sem dados de previsão disponíveis.</p>
      )}
    </div>
  )
}
