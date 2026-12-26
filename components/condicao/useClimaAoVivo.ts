'use client'

import { useEffect, useState } from 'react'
import { buscarOpenMeteo } from '@/lib/clima/openMeteo'

// Fase da lua calculada localmente — sem API, sempre disponível.
// Retorna 0–1: 0 = lua nova, 0.5 = lua cheia.
function calcMoonPhase(date: Date): number {
  const known = new Date(2000, 0, 6, 18, 14, 0) // lua nova conhecida: 6 jan 2000
  const synodic = 29.530588853                   // mês sinódico em dias
  const diff = (date.getTime() - known.getTime()) / 86400000
  return (((diff % synodic) + synodic) % synodic) / synodic
}

export type Solar = { sunrise: string; sunset: string; moonPhase: number }
export type LiveWeather = { precipitation: number; cloudCover: number; tempC: number }

// Clima ao vivo do Open-Meteo (reserva: WeatherAPI via /api/clima) para o CondicaoCard: nascer/pôr do sol, condição atual
// e chuva acumulada desde o último report do pipeline (gerado_em).
export function useClimaAoVivo(lat: number | undefined, lon: number | undefined, geradoEmIso: string) {
  const [solar, setSolar] = useState<Solar | null>(null)
  const [liveWeather, setLiveWeather] = useState<LiveWeather | null>(null)
  const [rainSincePipeline, setRainSincePipeline] = useState<number | null>(null)

  useEffect(() => {
    if (!lat || !lon) return
    const ctrl = new AbortController()
    const geradoEm = new Date(geradoEmIso)
    const horasSince = Math.max(1, Math.ceil((Date.now() - geradoEm.getTime()) / 3600000))
    const pastHours = Math.min(horasSince + 1, 72)
    // Open-Meteo e, no primeiro erro, a reserva (WeatherAPI via /api/clima), no mesmo formato
    buscarOpenMeteo<any>({ // eslint-disable-line @typescript-eslint/no-explicit-any
      latitude: lat, longitude: lon,
      current: 'precipitation,cloud_cover,temperature_2m', daily: 'sunrise,sunset',
      hourly: 'precipitation', past_hours: pastHours, forecast_days: 1,
    }, ctrl.signal)
      .then(data => {
        const sr = (data.daily?.sunrise?.[0] as string | undefined)?.split('T')[1]?.slice(0, 5)
        const ss = (data.daily?.sunset?.[0] as string | undefined)?.split('T')[1]?.slice(0, 5)
        if (sr && ss) setSolar({ sunrise: sr, sunset: ss, moonPhase: calcMoonPhase(new Date()) })
        const precip = data.current?.precipitation   ?? null
        const cloud  = data.current?.cloud_cover     ?? null
        const temp   = data.current?.temperature_2m  ?? null
        if (precip !== null && cloud !== null && temp !== null) {
          setLiveWeather({ precipitation: precip, cloudCover: cloud, tempC: Math.round(temp) })
        }

        // Accumulate rain that fell after the last pipeline run, up to now only.
        // OM timestamps are in BRT (America/Sao_Paulo = UTC-3, no DST).
        // Must exclude future forecast hours — forecast_days=1 appends tomorrow's data.
        const times   = data.hourly?.time        as string[] | undefined
        const precips = data.hourly?.precipitation as number[] | undefined
        if (times && precips) {
          const now = new Date()
          let acc = 0
          for (let i = 0; i < times.length; i++) {
            // Append BRT offset so Date.parse is timezone-aware
            const t = new Date(times[i] + ':00.000-03:00')
            if (t > geradoEm && t <= now) acc += precips[i] ?? 0
          }
          setRainSincePipeline(Math.round(acc * 10) / 10)
        }
      })
      .catch(() => {})
    return () => ctrl.abort()
  }, [lat, lon, geradoEmIso])

  return { solar, liveWeather, rainSincePipeline }
}
