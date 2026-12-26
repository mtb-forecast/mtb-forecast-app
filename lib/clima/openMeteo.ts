// Consulta ao Open-Meteo /v1/forecast com reserva no primeiro erro (regra do app: toda API tem
// reserva). No navegador: Open-Meteo direto e, se falhar (429, 5xx, rede), a rota /api/clima,
// que responde no mesmo formato a partir da WeatherAPI. Quem chama não muda nada: recebe o
// JSON do OM (1 coordenada → objeto, várias → array). Sem nova tentativa no Open-Meteo.

const OM_BASE = 'https://api.open-meteo.com/v1/forecast'

export function queryOpenMeteo(params: Record<string, string | number>): string {
  const sp = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) sp.set(k, String(v))
  if (!sp.has('timezone')) sp.set('timezone', 'America/Sao_Paulo')
  return sp.toString()
}

export async function buscarOpenMeteo<T = unknown>(
  params: Record<string, string | number>, signal?: AbortSignal,
): Promise<T> {
  const query = queryOpenMeteo(params)
  try {
    const r = await fetch(`${OM_BASE}?${query}`, { signal })
    if (r.ok) return (await r.json()) as T
  } catch (e) {
    if ((e as Error)?.name === 'AbortError') throw e
  }
  const r = await fetch(`/api/clima?${query}`, { signal })
  if (!r.ok) throw new Error(`clima indisponível (${r.status})`)
  return (await r.json()) as T
}
