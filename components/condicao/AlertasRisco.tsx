'use client'

import { IconFlame, IconTemperature } from '@tabler/icons-react'
import { ESTILO_ALERTA, type AlertaRisco } from '@/lib/alertasRisco'
import { SEC } from './helpers'

// Alertas de calor e de fogo no cartão "Condição agora" da página da trilha
// (lib/alertasRisco.ts). Mesmo texto do chip do card, com os detalhes: mapa de distância
// dos focos e sensação térmica por hora no dia do calor.

const RAIO_PX = 58
const RAIO_KM = 15

function MapaFocos({ alerta }: { alerta: AlertaRisco }) {
  const focos = alerta.dados.focos ?? []
  const c = RAIO_PX + 6
  const escala = RAIO_PX / RAIO_KM
  const r5 = 5 * escala
  return (
    <svg width={c * 2} height={c * 2} viewBox={`0 0 ${c * 2} ${c * 2}`} role="img" style={{ flexShrink: 0 }}
      aria-label={`Trilha no centro; ${focos.length} foco(s) de fogo até 15 km`}>
      <circle cx={c} cy={c} r={RAIO_PX} fill="#FFFFFF" stroke="#D6D3D1" strokeDasharray="3 3" />
      <circle cx={c} cy={c} r={r5} fill="rgba(220,38,38,.07)" stroke="#F87171" />
      <text x={c} y={c - r5 - 3} textAnchor="middle" fontSize="8" fill="#B91C1C">5 km</text>
      <text x={c} y={10} textAnchor="middle" fontSize="8" fill="#A8A29E">15 km</text>
      {focos.map((f, i) => {
        const ang = (f.rumo * Math.PI) / 180
        const d = Math.min(f.km, RAIO_KM) * escala
        return (
          <circle key={i} cx={c + Math.sin(ang) * d} cy={c - Math.cos(ang) * d} r={3.5}
            fill={f.km <= 5 ? '#DC2626' : '#78716C'} stroke="#FFFFFF" strokeWidth="1" />
        )
      })}
      <path d={`M${c} ${c - 7}l6 11h-12z`} fill="#161914" />
    </svg>
  )
}

function HorasCalor({ alerta }: { alerta: AlertaRisco }) {
  // De 2 em 2 horas, para caber no celular
  const horas = (alerta.dados.horas ?? []).filter(h => h.h % 2 === 0 && h.sens != null)
  if (horas.length < 3) return null
  const max = Math.max(...horas.map(h => h.sens as number), 40)
  const min = Math.min(...horas.map(h => h.sens as number), 20) - 4
  return (
    <div style={{ display: 'flex', gap: 4, alignItems: 'flex-end', height: 86 }} aria-label="Sensação térmica por hora">
      {horas.map(h => {
        const s = h.sens as number
        const cor = s >= 40 ? '#C2410C' : s >= 35 ? '#EA580C' : s >= 30 ? '#FB923C' : '#FDBA74'
        return (
          <div key={h.h} style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 3 }}>
            <span className="font-mono" style={{ fontSize: 10, color: '#7C2D12', fontWeight: s >= 35 ? 700 : 400 }}>{s}°</span>
            <div style={{ width: '100%', height: Math.max(8, ((s - min) / (max - min)) * 52), background: cor, borderRadius: 3 }} />
            <span className="font-mono" style={{ fontSize: 10, color: '#9AA093' }}>{h.h}h</span>
          </div>
        )
      })}
    </div>
  )
}

export default function AlertasRisco({ alertas }: { alertas: AlertaRisco[] }) {
  if (!alertas.length) return null
  return (
    <div>
      <div style={{ ...SEC, marginBottom: 10 }}>Calor e fogo</div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        {alertas.map(a => {
          const e = ESTILO_ALERTA[a.nivel]
          const Icone = a.tipo === 'incendio' ? IconFlame : IconTemperature
          const extras: string[] = []
          if (a.tipo === 'incendio') {
            if (a.dados.risco) extras.push(`Risco de fogo na área: ${a.dados.risco}`)
            if (a.dados.dias_sem_chuva) extras.push(`${a.dados.dias_sem_chuva} dias sem chuva`)
          }
          return (
            <div key={a.tipo} style={{ background: e.fundo, border: `1px solid ${e.borda}`, borderRadius: 10, padding: '10px 12px', display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
                {a.tipo === 'incendio' && (a.dados.focos?.length ?? 0) > 0 && <MapaFocos alerta={a} />}
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4, minWidth: 0 }}>
                  <span style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13, fontWeight: 700, color: e.titulo }}>
                    <Icone size={15} style={{ color: e.icone, flexShrink: 0 }} />
                    {a.titulo}
                  </span>
                  <span style={{ fontSize: 12, lineHeight: 1.5, color: e.texto }}>{a.texto}</span>
                  {extras.length > 0 && <span style={{ fontSize: 12, color: e.texto }}>{extras.join(' · ')}.</span>}
                  {a.tipo === 'incendio' && (
                    <span style={{ fontSize: 11, color: '#9AA093' }}>Foco de satélite pode ser queimada controlada. Fonte: INPE.</span>
                  )}
                </div>
              </div>
              {a.tipo === 'calor' && <HorasCalor alerta={a} />}
            </div>
          )
        })}
      </div>
    </div>
  )
}
