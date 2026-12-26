'use client'

import { useState } from 'react'
import dynamic from 'next/dynamic'
import {
  IconWind, IconCloud, IconChevronDown, IconSun, IconCloudRain, IconCloudStorm, IconUmbrella,
} from '@tabler/icons-react'
import type { Condicao } from '@/lib/types'
import { TZ, SEC, CARD, type TablerIcon } from './helpers'
import { classificarVeredicto, type Tom } from '@/components/CardTrilhaAgora'

const COR_TOM_DIA: Record<Tom, string> = { verde: '#22C55E', amarelo: '#F59E0B', vermelho: '#EF4444', azul: '#7CB3E8', cinza: '#C4C8BE' }
const TEXTO_TOM_DIA: Record<Tom, string> = { verde: '#15803D', amarelo: '#B45309', vermelho: '#B91C1C', azul: '#2B6CB0', cinza: '#6B7066' }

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

type SelectedDay = {
  date: Date
  label: string
  rain: number | null
  wind: number | null
  tmax: number | null
  tmin: number | null
}

// Cartão "Próximos 3 dias" do CondicaoCard + modal de detalhe hora a hora.
// soClima: trilha sem monitoramento (sem modelo de solo) — mostra o tempo sem veredicto do dia.
export default function ProximosDias({ condicao, lat, lon, soClima }: {
  condicao: Condicao; lat?: number; lon?: number; soClima?: boolean
}) {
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
  const hasFds    = soClima ? fdsDias.some(d => d.rain != null || d.tmax != null) : fdsDias.some(d => d.v)
  if (!hasFds) return null

  return (
    <>
      <section style={{ ...CARD, padding: '16px 18px 18px' }}>
        <div style={{ ...SEC, marginBottom: 10 }}>
          Próximos 3 dias
          {lat && lon && (
            <span style={{ fontSize: 9, color: '#B5BAAE', fontWeight: 400, marginLeft: 6, textTransform: 'none' as const, letterSpacing: 0 }}>
              toque para ver hora a hora
            </span>
          )}
        </div>
        <style>{'.pd-dia{transition:background .15s}.pd-dia:not(:disabled):hover{background:#EEF0EA!important}'}</style>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 6 }}>
          {fdsDias.map(({ label, v, rain, wind, pop, tmax, tmin }, idx) => {
            const wi = weatherIconName(rain, pop)
            const iconMap: Record<string, TablerIcon> = {
              IconSun:        IconSun        as TablerIcon,
              IconCloud:      IconCloud      as TablerIcon,
              IconCloudRain:  IconCloudRain  as TablerIcon,
              IconCloudStorm: IconCloudStorm as TablerIcon,
            }
            const WeatherIcon = iconMap[wi.icon] ?? (IconCloud as TablerIcon)
            const diaDate = [d1, d2, d3][idx]
            const clickable = !!(lat && lon)

            const { tom, label: vLabel } = classificarVeredicto(v ?? null)
            return (
              <button
                type="button"
                key={label}
                disabled={!clickable}
                onClick={clickable ? () => setSelectedDay({ date: diaDate, label, rain: rain ?? null, wind: wind ?? null, tmax: tmax ?? null, tmin: tmin ?? null }) : undefined}
                className="pd-dia"
                style={{
                  background: '#F8F9F5', border: '1px solid rgba(0,0,0,.05)', borderRadius: 12,
                  padding: '12px 8px 10px', cursor: clickable ? 'pointer' : 'default', minWidth: 0,
                  display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 4,
                  font: 'inherit', color: 'inherit', textAlign: 'center',
                }}
              >
                <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, color: '#6B7066', whiteSpace: 'nowrap' }}>{label}</span>
                <span style={{ display: 'inline-flex', color: wi.color, marginTop: 2 }}><WeatherIcon size={22} /></span>
                <span style={{ whiteSpace: 'nowrap', lineHeight: 1 }}>
                  <span style={{ fontFamily: 'var(--font-barlow-condensed)', fontWeight: 600, fontSize: 26, color: '#161914' }}>
                    {tmax != null ? `${tmax}°` : '—'}
                  </span>
                  <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 11, color: '#9AA093', marginLeft: 3 }}>
                    {tmin != null ? `${tmin}°` : ''}
                  </span>
                </span>
                {/* Veredicto do dia: ponto + texto curto, mesma regra/cores dos cards */}
                {!soClima && <span style={{
                  display: 'inline-flex', alignItems: 'center', gap: 5, marginTop: 2, maxWidth: '100%',
                  fontFamily: 'var(--font-dm-mono)', fontSize: 9.5, fontWeight: 500, letterSpacing: '.6px',
                  textTransform: 'uppercase', color: TEXTO_TOM_DIA[tom], lineHeight: 1.25,
                }}>
                  <span style={{ width: 6, height: 6, borderRadius: '50%', background: COR_TOM_DIA[tom], flexShrink: 0 }} />
                  <span>{v ? vLabel : 'Sem dados'}</span>
                </span>}
                <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 11, fontWeight: 500, marginTop: 4, color: rain != null && rain > 5 ? '#DC2626' : rain != null && rain >= 0.1 ? '#2563EB' : '#B5BAAE' }}>
                  {rain != null ? `${rain.toFixed(1)}mm` : '—'}
                </span>
                <span title="Probabilidade de chuva" style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, color: '#9AA093', display: 'inline-flex', alignItems: 'center', gap: 3 }}>
                  <IconUmbrella size={11} style={{ flexShrink: 0 }} />{pop != null ? `${pop}%` : '—'}
                </span>
                <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, color: '#6B7066', display: 'inline-flex', alignItems: 'center', gap: 3, whiteSpace: 'nowrap' }}>
                  <IconWind size={11} style={{ flexShrink: 0 }} />{wind != null ? `${(wind * 3.6).toFixed(0)}km/h` : '—'}
                </span>
                {clickable && <span style={{ display: 'inline-flex', color: '#B5BAAE', marginTop: 2 }}><IconChevronDown size={12} /></span>}
              </button>
            )
          })}
        </div>
      </section>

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
