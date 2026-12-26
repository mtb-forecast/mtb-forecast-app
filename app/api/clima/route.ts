import { NextResponse, type NextRequest } from 'next/server'
import { buscarWeatherAPIComoOM, lerParams } from '@/lib/clima/weatherapiComoOM'

// Reserva do Open-Meteo para o navegador. O app chama o Open-Meteo direto (cada usuário com o
// seu IP) e, no primeiro erro, chama esta rota com os MESMOS parâmetros. A resposta vem da
// WeatherAPI no formato do OM (lib/clima/weatherapiComoOM.ts), com `fonte: "weatherapi"`.
// A chave da WeatherAPI fica no servidor. Ver lib/clima/openMeteo.ts.

export const maxDuration = 60

const MAX_PONTOS = 100

function coords(v: string | null): number[] {
  return (v ?? '').split(',').filter(Boolean).map(Number)
}

export async function GET(req: NextRequest) {
  const chave = process.env.WEATHERAPI_KEY
  if (!chave) return NextResponse.json({ error: 'reserva indisponível' }, { status: 503 })

  const sp = req.nextUrl.searchParams
  const lats = coords(sp.get('latitude'))
  const lons = coords(sp.get('longitude'))
  const valido = lats.length > 0 && lats.length === lons.length && lats.length <= MAX_PONTOS
    && lats.every(l => Number.isFinite(l) && Math.abs(l) <= 90)
    && lons.every(l => Number.isFinite(l) && Math.abs(l) <= 180)
  if (!valido) return NextResponse.json({ error: 'coordenadas inválidas' }, { status: 400 })

  const params = lerParams(sp)
  if (!params.current.length && !params.hourly.length && !params.daily.length) {
    return NextResponse.json({ error: 'nenhuma variável pedida' }, { status: 400 })
  }

  try {
    const corpo = await buscarWeatherAPIComoOM(chave, lats, lons, params)
    return NextResponse.json(corpo, {
      headers: { 'Cache-Control': 'public, s-maxage=600, stale-while-revalidate=1200', 'X-Fonte': 'weatherapi' },
    })
  } catch {
    return NextResponse.json({ error: 'sem dados de tempo agora' }, { status: 502 })
  }
}
