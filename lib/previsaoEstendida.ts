// Previsão do tempo BRUTA (sem análise de solo/aderência — isso só existe pra
// D+1/D+2/D+3 via condicoes.fds_dN, calculado pelo pipeline Python) pra datas
// mais distantes, usada quando uma seleção de trilhas (feature isolada) tem
// data além do alcance do pipeline. Chamada direta e isolada ao Open-Meteo
// forecast diário (reserva: WeatherAPI) — não toca em nenhuma lógica de chuva histórica/veredicto.
import { buscarPontoWeatherAPI, lerParams } from './clima/weatherapiComoOM'

const DIARIO = 'temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max'

// Open-Meteo e, no primeiro erro, a WeatherAPI no mesmo formato (só 3 dias: data mais distante
// fica sem previsão, como já acontece além dos 16 dias do OM).
// eslint-disable-next-line @typescript-eslint/no-explicit-any
async function buscarDiario(lat: number, lon: number): Promise<any | null> {
  const query = `latitude=${lat}&longitude=${lon}&daily=${DIARIO}&timezone=America%2FSao_Paulo&forecast_days=16`
  try {
    const res = await fetch(`https://api.open-meteo.com/v1/forecast?${query}`, { next: { revalidate: 3600 } })
    if (res.ok) return await res.json()
  } catch {
    // vai para a reserva
  }
  const chave = process.env.WEATHERAPI_KEY
  if (!chave) return null
  try {
    return await buscarPontoWeatherAPI(chave, lat, lon, lerParams(new URLSearchParams(query)))
  } catch {
    return null
  }
}

export type PrevisaoDiaExtendida = {
  data: string
  tmax: number | null
  tmin: number | null
  rain: number | null
  pop: number | null
  windKmh: number | null
}

export async function buscarPrevisaoEstendida(
  lat: number,
  lon: number,
  dataAlvo: string
): Promise<PrevisaoDiaExtendida | null> {
  try {
    const json = await buscarDiario(lat, lon)
    if (!json) return null

    const dias: string[] | undefined = json?.daily?.time
    const idx = dias?.indexOf(dataAlvo) ?? -1
    if (idx < 0) return null

    return {
      data: dataAlvo,
      tmax: json.daily.temperature_2m_max?.[idx] ?? null,
      tmin: json.daily.temperature_2m_min?.[idx] ?? null,
      rain: json.daily.precipitation_sum?.[idx] ?? null,
      pop: json.daily.precipitation_probability_max?.[idx] ?? null,
      windKmh: json.daily.wind_speed_10m_max?.[idx] ?? null,
    }
  } catch {
    return null
  }
}
