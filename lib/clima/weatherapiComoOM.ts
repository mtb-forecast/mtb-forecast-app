// Reserva do Open-Meteo: monta, a partir da WeatherAPI, uma resposta no MESMO formato do
// /v1/forecast do Open-Meteo (timezone=America/Sao_Paulo), para quem consome o OM não mudar
// nada quando a reserva entra. Usado só no servidor (a chave da WeatherAPI nunca vai ao
// navegador): rota /api/clima e lib/previsaoEstendida.ts.
//
// Regras (as mesmas do pipeline Python, _weatherapi_hist_horario):
// - Horário sempre pelo time_epoch, convertido para BRT (UTC-3, sem horário de verão). O campo
//   `time` da WeatherAPI vem no fuso do local e não serve para trilhas fora de BRT.
// - Dias passados vêm do history.json; hoje e os próximos do forecast.json (plano grátis: 3 dias).
// - Janela igual à do OM: past_hours/forecast_hours contam a partir da hora corrente; sem eles,
//   de hoje 00h até o fim do último dia de forecast_days.
// - Variável sem equivalente na WeatherAPI volta como lista de null (o consumidor trata como falta).

const WA_BASE = 'https://api.weatherapi.com/v1'
const BRT_MS = 3 * 3_600_000
const DIAS_WEATHERAPI = 3

type HoraWA = Record<string, unknown> & { time_epoch: number }
type DiaWA = {
  date: string
  day?: Record<string, unknown>
  astro?: { sunrise?: string; sunset?: string }
  hour?: HoraWA[]
}
type LocalWA = { localtime_epoch?: number; localtime?: string }
export type CorpoWA = {
  location?: LocalWA
  current?: Record<string, unknown>
  forecast?: { forecastday?: DiaWA[] }
}

const HORARIO: Record<string, string> = {
  precipitation: 'precip_mm',
  rain: 'precip_mm',
  precipitation_probability: 'chance_of_rain',
  temperature_2m: 'temp_c',
  apparent_temperature: 'feelslike_c',
  relative_humidity_2m: 'humidity',
  cloud_cover: 'cloud',
  wind_speed_10m: 'wind_kph',
  wind_gusts_10m: 'gust_kph',
  wind_direction_10m: 'wind_degree',
  dew_point_2m: 'dewpoint_c',
  uv_index: 'uv',
}
const ATUAL: Record<string, string> = {
  precipitation: 'precip_mm',
  rain: 'precip_mm',
  temperature_2m: 'temp_c',
  apparent_temperature: 'feelslike_c',
  relative_humidity_2m: 'humidity',
  cloud_cover: 'cloud',
  wind_speed_10m: 'wind_kph',
  wind_gusts_10m: 'gust_kph',
  wind_direction_10m: 'wind_degree',
  uv_index: 'uv',
}
const DIARIO: Record<string, string> = {
  temperature_2m_max: 'maxtemp_c',
  temperature_2m_min: 'mintemp_c',
  precipitation_sum: 'totalprecip_mm',
  rain_sum: 'totalprecip_mm',
  precipitation_probability_max: 'daily_chance_of_rain',
  wind_speed_10m_max: 'maxwind_kph',
  uv_index_max: 'uv',
}

export type ParamsClima = {
  current: string[]
  hourly: string[]
  daily: string[]
  pastHours: number | null
  forecastHours: number | null
  forecastDays: number | null
  pastDays: number
}

function lista(v: string | null): string[] {
  return (v ?? '').split(',').map(s => s.trim()).filter(s => /^[a-z0-9_]+$/.test(s)).slice(0, 20)
}
function inteiro(v: string | null, min: number, max: number): number | null {
  if (v == null || v === '') return null
  const n = Number(v)
  if (!Number.isInteger(n) || n < min || n > max) return null
  return n
}

export function lerParams(sp: URLSearchParams): ParamsClima {
  return {
    current: lista(sp.get('current')),
    hourly: lista(sp.get('hourly')),
    daily: lista(sp.get('daily')),
    pastHours: inteiro(sp.get('past_hours'), 0, 96),
    forecastHours: inteiro(sp.get('forecast_hours'), 0, 384),
    forecastDays: inteiro(sp.get('forecast_days'), 0, 16),
    pastDays: inteiro(sp.get('past_days'), 0, 3) ?? 0,
  }
}

// "2026-12-26T14:00" em BRT a partir de um instante (ms).
export function horaBrt(ms: number): string {
  return new Date(ms - BRT_MS).toISOString().slice(0, 13) + ':00'
}
function dataBrt(ms: number): string {
  return new Date(ms - BRT_MS).toISOString().slice(0, 10)
}
function somarDias(data: string, n: number): string {
  const d = new Date(`${data}T12:00:00Z`)
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}

// Janela horária [inicio, fim] (ms, início de cada hora) e dias diários, igual ao OM.
export function janela(p: ParamsClima, agora: number) {
  const horaAtual = Math.floor(agora / 3_600_000) * 3_600_000
  const hoje = dataBrt(agora)
  const hoje00 = Date.parse(`${hoje}T00:00:00-03:00`)
  const dias = p.forecastDays ?? 7
  const inicio = p.pastHours != null
    ? horaAtual - p.pastHours * 3_600_000
    : hoje00 - p.pastDays * 86_400_000
  const fim = p.forecastHours != null
    ? horaAtual + (p.forecastHours - 1) * 3_600_000
    : hoje00 + Math.max(1, dias) * 86_400_000 - 3_600_000
  const diarios: string[] = []
  for (let i = -p.pastDays; i < Math.max(1, dias); i++) diarios.push(somarDias(hoje, i))
  return { inicio, fim, diarios, hoje }
}

// Datas BRT que a janela toca: as passadas pedem history.json, hoje em diante forecast.json.
export function datasNecessarias(p: ParamsClima, agora: number) {
  const { inicio, fim, diarios, hoje } = janela(p, agora)
  const datas = new Set<string>()
  if (p.hourly.length) {
    for (let t = Math.floor(inicio / 3_600_000) * 3_600_000; t <= fim; t += 3_600_000) datas.add(dataBrt(t))
  }
  if (p.daily.length) diarios.forEach(d => datas.add(d))
  const passadas = [...datas].filter(d => d < hoje).sort()
  const futuras = [...datas].filter(d => d >= hoje).sort()
  const ultimo = futuras.length ? futuras[futuras.length - 1] : hoje
  let diasForecast = 1
  while (diasForecast < DIAS_WEATHERAPI && somarDias(hoje, diasForecast) <= ultimo) diasForecast++
  return { passadas, diasForecast }
}

function num(v: unknown): number | null {
  const n = typeof v === 'number' ? v : Number(v)
  return Number.isFinite(n) ? n : null
}

// "05:12 AM" no fuso do local → "AAAA-MM-DDTHH:MM" em BRT.
export function astroParaBrt(data: string, valor: string | undefined, offsetLocalMin: number): string | null {
  const m = /^(\d{1,2}):(\d{2})\s*(AM|PM)$/i.exec((valor ?? '').trim())
  if (!m) return null
  let h = Number(m[1]) % 12
  if (m[3].toUpperCase() === 'PM') h += 12
  const localMs = Date.parse(`${data}T00:00:00Z`) + (h * 60 + Number(m[2])) * 60_000
  const utcMs = localMs - offsetLocalMin * 60_000
  return new Date(utcMs - BRT_MS).toISOString().slice(0, 16)
}

// Fuso do local em minutos (ex.: -180), pela diferença entre localtime e localtime_epoch.
export function offsetLocal(loc: LocalWA | undefined): number {
  if (!loc?.localtime || !loc.localtime_epoch) return -180
  const comoUtc = Date.parse(`${loc.localtime.replace(' ', 'T')}:00Z`)
  if (!Number.isFinite(comoUtc)) return -180
  return Math.round((comoUtc / 1000 - loc.localtime_epoch) / 60 / 15) * 15
}

// Junta os corpos (history de dias passados + forecast) numa resposta no formato do OM.
export function montarRespostaOM(
  p: ParamsClima, corpos: CorpoWA[], lat: number, lon: number, agora: number,
): Record<string, unknown> {
  const { inicio, fim, diarios } = janela(p, agora)
  const horas = new Map<string, HoraWA>()
  const dias = new Map<string, DiaWA>()
  let local: LocalWA | undefined
  let atual: Record<string, unknown> | undefined
  for (const c of corpos) {
    local = local ?? c.location
    if (c.current) atual = c.current
    for (const d of c.forecast?.forecastday ?? []) {
      dias.set(d.date, d)
      for (const h of d.hour ?? []) {
        if (Number.isFinite(h.time_epoch)) horas.set(horaBrt(h.time_epoch * 1000), h)
      }
    }
  }
  const offset = offsetLocal(local)
  const resp: Record<string, unknown> = {
    latitude: lat, longitude: lon,
    timezone: 'America/Sao_Paulo', timezone_abbreviation: 'GMT-3', utc_offset_seconds: -10800,
    fonte: 'weatherapi',
  }

  if (p.current.length) {
    const cur: Record<string, unknown> = { time: horaBrt(agora).slice(0, 13) + ':' + new Date(agora).toISOString().slice(14, 16), interval: 900 }
    for (const v of p.current) cur[v] = atual && ATUAL[v] ? num(atual[ATUAL[v]]) : null
    resp.current = cur
  }

  if (p.hourly.length) {
    const time: string[] = []
    const cols: Record<string, (number | null)[]> = Object.fromEntries(p.hourly.map(v => [v, []]))
    for (let t = Math.floor(inicio / 3_600_000) * 3_600_000; t <= fim; t += 3_600_000) {
      const chave = horaBrt(t)
      const h = horas.get(chave)
      // Hora sem dado da WeatherAPI (além dos 3 dias do plano, dia que falhou) fica de fora,
      // como o OM faz quando a janela passa do alcance.
      if (!h) continue
      time.push(chave)
      for (const v of p.hourly) cols[v].push(HORARIO[v] ? num(h[HORARIO[v]]) : null)
    }
    resp.hourly = { time, ...cols }
  }

  if (p.daily.length) {
    const time: string[] = []
    const cols: Record<string, (string | number | null)[]> = Object.fromEntries(p.daily.map(v => [v, []]))
    for (const data of diarios) {
      const d = dias.get(data)
      if (!d) continue
      time.push(data)
      for (const v of p.daily) {
        if (v === 'sunrise') cols[v].push(astroParaBrt(data, d.astro?.sunrise, offset))
        else if (v === 'sunset') cols[v].push(astroParaBrt(data, d.astro?.sunset, offset))
        else cols[v].push(DIARIO[v] ? num(d.day?.[DIARIO[v]]) : null)
      }
    }
    resp.daily = { time, ...cols }
  }
  return resp
}

async function getWA(caminho: string, timeoutMs: number): Promise<CorpoWA> {
  const r = await fetch(`${WA_BASE}/${caminho}`, { cache: 'no-store', signal: AbortSignal.timeout(timeoutMs) })
  if (!r.ok) throw new Error(`WeatherAPI HTTP ${r.status}`)
  return r.json() as Promise<CorpoWA>
}

// Uma coordenada: 1 forecast.json + 1 history.json por dia passado da janela.
// A WeatherAPI é a última fonte da cadeia, então aqui vale uma nova tentativa.
export async function buscarPontoWeatherAPI(
  chave: string, lat: number, lon: number, p: ParamsClima, agora: number = Date.now(),
): Promise<Record<string, unknown>> {
  const q = `key=${encodeURIComponent(chave)}&q=${lat},${lon}&aqi=no&alerts=no`
  const { passadas, diasForecast } = datasNecessarias(p, agora)
  const pedir = async (caminho: string) => {
    try { return await getWA(caminho, 8000) } catch { return await getWA(caminho, 8000) }
  }
  const [forecast, ...historicos] = await Promise.all([
    pedir(`forecast.json?${q}&days=${diasForecast}`),
    ...passadas.map(d => pedir(`history.json?${q}&dt=${d}`).catch(() => null)),
  ])
  const corpos = [...historicos.filter((c): c is CorpoWA => c != null), forecast]
  return montarRespostaOM(p, corpos, lat, lon, agora)
}

// Várias coordenadas (mesma regra do OM: 1 → objeto, várias → array). Ponto que falhar
// volta como objeto vazio; se todos falharem, levanta.
export async function buscarWeatherAPIComoOM(
  chave: string, lats: number[], lons: number[], p: ParamsClima, agora: number = Date.now(),
): Promise<Record<string, unknown> | Record<string, unknown>[]> {
  const resultados: (Record<string, unknown> | null)[] = new Array(lats.length).fill(null)
  let proximo = 0
  const trabalhador = async () => {
    while (proximo < lats.length) {
      const i = proximo++
      try { resultados[i] = await buscarPontoWeatherAPI(chave, lats[i], lons[i], p, agora) } catch { resultados[i] = null }
    }
  }
  await Promise.all(Array.from({ length: Math.min(8, lats.length) }, trabalhador))
  if (resultados.every(r => r == null)) throw new Error('WeatherAPI sem resposta para nenhum ponto')
  const itens = resultados.map(r => r ?? {})
  return itens.length === 1 ? itens[0] : itens
}
