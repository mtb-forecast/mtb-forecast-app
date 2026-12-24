'use client'

import { IconWind, IconUmbrella, IconSun, IconCloud, IconCloudRain, IconCloudStorm, IconCalendar } from '@tabler/icons-react'
import type { Condicao } from '@/lib/types'
import { SEC } from './helpers'

// Seção "Próximas 24h" do CondicaoCard: 4 colunas (blocos de 6h) com ícone do tempo,
// temperatura, barra de chuva, probabilidade e vento + horários de chuva.
// Ícones sempre dentro de inline-flex: o preflight do Tailwind deixa <svg> como block.

function iconeTempo(rain: number, pop: number) {
  if (rain >= 5) return { Icon: IconCloudStorm, cor: '#64748B' }
  if (rain >= 0.5 || pop >= 60) return { Icon: IconCloudRain, cor: '#5B7BC4' }
  if (pop >= 25) return { Icon: IconCloud, cor: '#94A3B8' }
  return { Icon: IconSun, cor: '#E6A817' }
}

function corChuva(mm: number): string {
  return mm > 5 ? '#DC2626' : mm > 1 ? '#D97706' : mm >= 0.1 ? '#2563EB' : '#B5BAAE'
}

export default function Previsao24h({ condicao }: { condicao: Condicao }) {
  const blocos = condicao.previsao_24h ?? []
  const hasPrev24 = blocos.length > 0
  const maxRain = Math.max(5, ...blocos.map(b => b.rain_mm))

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '4px 10px', marginBottom: 10 }}>
        <div style={SEC}>Próximas 24h</div>
        {(() => {
          const blocoTs = blocos[0]?.gerado_em
          if (!blocoTs) return null
          const mins = Math.round((Date.now() - new Date(blocoTs).getTime()) / 60000)
          const label = mins < 2 ? 'agora mesmo' : mins < 60 ? `há ${mins} min` : `há ${Math.round(mins / 60)}h`
          return (
            // O job horário (mtb-forecast-only.py) regrava estes blocos a cada hora.
            <span title="A previsão do tempo é atualizada de hora em hora" style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, color: '#16A34A', display: 'inline-flex', alignItems: 'center', gap: 5, whiteSpace: 'nowrap' }}>
              <span style={{ display: 'inline-block', width: 6, height: 6, borderRadius: '50%', background: '#22C55E', animation: 'cc-pulse 1.8s ease-in-out infinite' }} />
              {label}
              <span style={{ color: '#9AA093' }}>· atualiza de hora em hora</span>
            </span>
          )
        })()}
      </div>

      {hasPrev24 && (
        <div style={{ display: 'grid', gridTemplateColumns: `repeat(${blocos.length}, minmax(0, 1fr))`, gap: 6, marginBottom: condicao.horarios_chuva ? 10 : 0 }}>
          {blocos.map(b => {
            const { Icon, cor } = iconeTempo(b.rain_mm, b.pop_max)
            const altura = b.rain_mm > 0.05 ? Math.max(8, Math.round((b.rain_mm / maxRain) * 100)) : 0
            return (
              <div key={b.label} style={{
                background: '#F8F9F5', border: '1px solid rgba(0,0,0,.05)', borderRadius: 12,
                padding: '10px 6px 8px', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 4, minWidth: 0,
              }}>
                <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, color: '#6B7066', whiteSpace: 'nowrap' }}>
                  {b.label.split('→')[0]}
                </span>
                <span style={{ display: 'inline-flex', color: cor, marginTop: 2 }}><Icon size={22} stroke={1.6} /></span>
                <span style={{ fontFamily: 'var(--font-barlow-condensed)', fontSize: 22, fontWeight: 600, lineHeight: 1, color: '#161914' }}>
                  {Math.round(b.temp_med)}°
                </span>
                {/* Barra de chuva (escala ≥5mm pra 1mm não parecer tempestade) */}
                <span style={{ width: '70%', height: 26, display: 'flex', alignItems: 'flex-end', marginTop: 4, borderBottom: '1px solid rgba(0,0,0,.08)' }}>
                  <span style={{ width: '100%', height: `${altura}%`, borderRadius: '3px 3px 0 0', background: 'rgba(88,120,200,.7)' }} />
                </span>
                <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 11, fontWeight: 500, color: corChuva(b.rain_mm) }}>
                  {b.rain_mm.toFixed(1)}mm
                </span>
                <span title="Probabilidade de chuva" style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, color: '#9AA093', display: 'inline-flex', alignItems: 'center', gap: 3 }}>
                  <IconUmbrella size={11} style={{ flexShrink: 0 }} />{b.pop_max}%
                </span>
                <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, color: '#6B7066', display: 'inline-flex', alignItems: 'center', gap: 3, whiteSpace: 'nowrap' }}>
                  <IconWind size={11} style={{ flexShrink: 0 }} />{(b.wind_max * 3.6).toFixed(0)}km/h
                </span>
              </div>
            )
          })}
        </div>
      )}

      {condicao.horarios_chuva && (
        <div style={{ fontSize: 12, color: '#6B7066', lineHeight: 1.6, display: 'flex', alignItems: 'flex-start', gap: 6 }}>
          <IconCalendar size={13} style={{ flexShrink: 0, marginTop: 3 }} />
          <span>{condicao.horarios_chuva}</span>
        </div>
      )}

      {!hasPrev24 && !condicao.horarios_chuva && (
        <p style={{ fontSize: 12, color: '#9AA093', fontStyle: 'italic', margin: 0 }}>Sem dados de previsão disponíveis.</p>
      )}
    </div>
  )
}
