'use client'

import { useState } from 'react'
import dynamic from 'next/dynamic'
import {
  IconAlertTriangle, IconWind, IconDroplet, IconCloud, IconChevronDown,
  IconSun, IconCloudRain, IconCloudStorm, IconCircleCheck, IconClockPause, IconUmbrella,
} from '@tabler/icons-react'
import type { Condicao } from '@/lib/types'
import { TZ, SEC, DIV, type TablerIcon } from './helpers'

// Modal hora a hora: só baixa o código quando o rider toca num dia.
const DiaDetalheModal = dynamic(() => import('@/components/DiaDetalheModal'), { ssr: false })

function weatherIconName(rain: number | null | undefined, pop: number | null | undefined): { icon: string; color: string } {
  const r = rain ?? 0
  const p = pop ?? 0
  if (r >= 10 || (r >= 5 && p >= 70)) return { icon: 'IconCloudStorm', color: '#64748B' }
  if (r >= 2  || p >= 60)             return { icon: 'IconCloudRain',  color: '#64748B' }
  if (r >= 0.5 || p >= 35)            return { icon: 'IconCloudRain',  color: '#94A3B8' }
  if (p < 20  && r < 0.5)             return { icon: 'IconSun',        color: '#E6A817' }
  return { icon: 'IconCloud', color: '#94A3B8' }
}

function verdictIcon(v: string | null | undefined): { Icon: TablerIcon | null; color: string; label: string } {
  if (!v)                           return { Icon: null,             color: '#9CA3AF', label: 'Sem dados' }
  if (v.trim() === 'DROP LIBERADO') return { Icon: IconCircleCheck  as TablerIcon, color: '#16A34A', label: 'Drop liberado' }
  if (v.includes('Veja os alertas'))return { Icon: IconAlertTriangle as TablerIcon, color: '#D97706', label: 'Veja os alertas' }
  if (v.includes('MELHOR ESPERAR')) return { Icon: IconClockPause   as TablerIcon, color: '#DC2626', label: 'Melhor esperar' }
  return { Icon: null, color: '#9CA3AF', label: v }
}

type SelectedDay = {
  date: Date
  label: string
  rain: number | null
  wind: number | null
  tmax: number | null
  tmin: number | null
}

// Seção "Próximos 3 dias" do CondicaoCard + modal de detalhe hora a hora.
export default function ProximosDias({ condicao, lat, lon }: { condicao: Condicao; lat?: number; lon?: number }) {
  const [selectedDay, setSelectedDay] = useState<SelectedDay | null>(null)

  const brtYMD = (d: Date): [number, number, number] => {
    const parts = new Intl.DateTimeFormat('en-CA', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(d)
    return [
      Number(parts.find(p => p.type === 'year')!.value),
      Number(parts.find(p => p.type === 'month')!.value),
      Number(parts.find(p => p.type === 'day')!.value),
    ]
  }
  const [hy, hm, hd] = brtYMD(new Date())
  const hojeUTC = Date.UTC(hy, hm - 1, hd)
  const fmtDia = (d: Date) => {
    const ns = ['Dom', 'Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb']
    return `${String(d.getUTCDate()).padStart(2,'0')}/${String(d.getUTCMonth()+1).padStart(2,'0')} ${ns[d.getUTCDay()]}`
  }
  const d1 = new Date(hojeUTC + 86400000)
  const d2 = new Date(hojeUTC + 2 * 86400000)
  const d3 = new Date(hojeUTC + 3 * 86400000)
  const fdsDias = [
    { label: fmtDia(d1), v: condicao.fds_d1_veredicto, rain: condicao.fds_d1_rain, wind: condicao.fds_d1_wind, pop: condicao.fds_d1_pop, tmax: condicao.fds_d1_temp, tmin: condicao.fds_d1_temp_min },
    { label: fmtDia(d2), v: condicao.fds_d2_veredicto, rain: condicao.fds_d2_rain, wind: condicao.fds_d2_wind, pop: condicao.fds_d2_pop, tmax: condicao.fds_d2_temp, tmin: condicao.fds_d2_temp_min },
    { label: fmtDia(d3), v: condicao.fds_d3_veredicto, rain: condicao.fds_d3_rain, wind: condicao.fds_d3_wind, pop: condicao.fds_d3_pop, tmax: condicao.fds_d3_temp, tmin: condicao.fds_d3_temp_min },
  ]
  const hasFds    = fdsDias.some(d => d.v)
  if (!hasFds) return null

  return (
    <>
      <div style={DIV} />
      <div>
        <div style={{ ...SEC, marginBottom: 10 }}>
          Próximos 3 dias
          {lat && lon && (
            <span style={{ fontSize: 9, color: '#6B7280', fontWeight: 400, marginLeft: 6, textTransform: 'none' as const, letterSpacing: 0 }}>
              toque para ver hora a hora
            </span>
          )}
        </div>
        <div className="fds-grid" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 10 }}>
          {fdsDias.map(({ label, v, rain, wind, pop, tmax, tmin }, idx) => {
            const wi = weatherIconName(rain, pop)
            const vi = verdictIcon(v)
            const iconMap: Record<string, TablerIcon> = {
              IconSun:        IconSun        as TablerIcon,
              IconCloud:      IconCloud      as TablerIcon,
              IconCloudRain:  IconCloudRain  as TablerIcon,
              IconCloudStorm: IconCloudStorm as TablerIcon,
            }
            const WeatherIcon = iconMap[wi.icon] ?? (IconCloud as TablerIcon)
            const diaDate = [d1, d2, d3][idx]
            const clickable = !!(lat && lon)

            return (
              <div
                key={label}
                onClick={clickable ? () => setSelectedDay({ date: diaDate, label, rain: rain ?? null, wind: wind ?? null, tmax: tmax ?? null, tmin: tmin ?? null }) : undefined}
                style={{
                  background: '#F3F4F6',
                  borderRadius: 10,
                  padding: '14px 12px 10px',
                  cursor: clickable ? 'pointer' : 'default',
                  transition: 'background 0.15s',
                }}
              >
                {/* Dia */}
                <div style={{ fontSize: 11, color: '#9CA3AF', fontWeight: 500, letterSpacing: '0.03em', marginBottom: 12 }}>
                  {label}
                </div>

                {/* Ícone + Temperatura hero */}
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 10 }}>
                  <WeatherIcon size={22} style={{ color: wi.color, opacity: 0.7, flexShrink: 0 }} />
                  <div>
                    <span style={{ fontFamily: "var(--font-barlow-condensed), sans-serif", fontWeight: 800, fontSize: 32, lineHeight: 1, color: '#111', letterSpacing: '-0.02em' }}>
                      {tmax != null ? `${tmax}°` : '—'}
                    </span>
                    <span className="font-mono" style={{ fontSize: 13, fontWeight: 400, color: '#9CA3AF', marginLeft: 1 }}>
                      / {tmin != null ? `${tmin}°` : '—'}
                    </span>
                  </div>
                </div>

                {/* Veredicto */}
                <div style={{ fontSize: 11, fontWeight: 600, color: vi.color, marginBottom: 12, display: 'flex', alignItems: 'center', gap: 3 }}>
                  {vi.Icon && <vi.Icon size={12} />}
                  {vi.label}
                </div>

                {/* Dados secundários */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: 11, color: '#6B7280' }}>
                    <span style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                      <IconDroplet size={12} style={{ opacity: 0.6 }} />Chuva
                    </span>
                    <span className="font-mono" style={{ color: rain != null && rain > 5 ? '#DC2626' : '#6B7280' }}>
                      {rain != null ? `${rain.toFixed(1)}mm` : '—'}
                    </span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: 11, color: '#6B7280' }}>
                    <span style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                      <IconUmbrella size={12} style={{ opacity: 0.6 }} />Prob.
                    </span>
                    <span className="font-mono">{pop != null ? `${pop}%` : '—'}</span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: 11, color: '#6B7280' }}>
                    <span style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                      <IconWind size={12} style={{ opacity: 0.6 }} />Vento
                    </span>
                    <span className="font-mono">{wind != null ? `${(wind * 3.6).toFixed(0)} km/h` : '—'}</span>
                  </div>
                </div>

                {/* Chevron hint */}
                {clickable && (
                  <div style={{ textAlign: 'center', marginTop: 8 }}>
                    <IconChevronDown size={11} style={{ color: '#9CA3AF' }} />
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </div>

      {/* ── Modal hora a hora ── */}
      {selectedDay && lat && lon && (
        <DiaDetalheModal
          lat={lat}
          lon={lon}
          diaDate={selectedDay.date}
          summaryRain={selectedDay.rain}
          summaryTmax={selectedDay.tmax}
          summaryTmin={selectedDay.tmin}
          summaryWind={selectedDay.wind}
          onClose={() => setSelectedDay(null)}
        />
      )}
    </>
  )
}
