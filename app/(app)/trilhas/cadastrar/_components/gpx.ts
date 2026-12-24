import { encodePolyline } from '@/lib/polyline'

export type PontoPerfil = { lat: number; lon: number; ele: number }

export type GpxLido = {
  polyline: string
  centLat: number
  centLon: number
  distKm: number
  /** Só quando o GPX tem <ele>. */
  altMedia: number | null
  ganho: number
  elevationProfile: PontoPerfil[] | null
  nome: string | null
}

function haversineKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const R = 6371
  const dLat = (lat2 - lat1) * Math.PI / 180
  const dLon = (lon2 - lon1) * Math.PI / 180
  const a = Math.sin(dLat / 2) ** 2 +
    Math.cos(lat1 * Math.PI / 180) * Math.cos(lat2 * Math.PI / 180) * Math.sin(dLon / 2) ** 2
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a))
}

/** Lê o texto de um GPX. Lança Error com mensagem pronta para o usuário se o arquivo não servir. */
export function lerGpx(text: string): GpxLido {
  const doc = new DOMParser().parseFromString(text, 'application/xml')
  if (doc.querySelector('parsererror')) throw new Error('Arquivo GPX inválido ou corrompido.')

  // Aceita tanto <trkpt> (track) quanto <rtept> (route)
  const pts = [
    ...Array.from(doc.querySelectorAll('trkpt')),
    ...Array.from(doc.querySelectorAll('rtept')),
  ]
  if (pts.length === 0) throw new Error('Nenhum ponto de trilha encontrado no arquivo GPX.')

  const lats: number[] = []
  const lons: number[] = []
  const eles: number[] = []

  pts.forEach(pt => {
    const lat = parseFloat(pt.getAttribute('lat') || '')
    const lon = parseFloat(pt.getAttribute('lon') || '')
    const ele = parseFloat(pt.querySelector('ele')?.textContent || '')
    if (!isNaN(lat) && !isNaN(lon)) { lats.push(lat); lons.push(lon) }
    if (!isNaN(ele)) eles.push(ele)
  })

  if (lats.length === 0) throw new Error('Pontos de GPS sem coordenadas válidas.')

  // Polyline codificada (Google Encoded Polyline) para exibição no mapa
  const polyline = encodePolyline(lats.map((la, i) => ({ lat: la, lng: lons[i] })))

  // Centróide da trilha
  const centLat = lats.reduce((s, v) => s + v, 0) / lats.length
  const centLon = lons.reduce((s, v) => s + v, 0) / lons.length

  // Distância total (soma de segmentos consecutivos)
  let distKm = 0
  for (let i = 1; i < lats.length; i++) {
    distKm += haversineKm(lats[i - 1], lons[i - 1], lats[i], lons[i])
  }

  // Ganho de altitude (soma de deltas positivos) e altitude média
  let ganho = 0
  let altMedia: number | null = null
  if (eles.length > 0) {
    altMedia = eles.reduce((s, v) => s + v, 0) / eles.length
    for (let i = 1; i < eles.length; i++) {
      const delta = eles[i] - eles[i - 1]
      if (delta > 0) ganho += delta
    }
  }

  // Amostrar máximo 200 pontos para elevation_profile
  let elevationProfile: PontoPerfil[] | null = null
  if (eles.length > 0 && lats.length > 0) {
    const total = lats.length
    const maxPts = 200
    const step = total <= maxPts ? 1 : total / maxPts
    const sampled: PontoPerfil[] = []
    for (let i = 0; i < maxPts && Math.round(i * step) < total; i++) {
      const idx = Math.round(i * step)
      sampled.push({ lat: lats[idx], lon: lons[idx], ele: eles[idx] ?? 0 })
    }
    // Garantir último ponto
    if (sampled[sampled.length - 1] !== undefined) {
      const last = total - 1
      if (sampled[sampled.length - 1].lat !== lats[last]) {
        sampled.push({ lat: lats[last], lon: lons[last], ele: eles[last] ?? 0 })
      }
    }
    elevationProfile = sampled
  }

  const nome = doc.querySelector('trk > name, rte > name')?.textContent?.trim() || null

  return { polyline, centLat, centLon, distKm, altMedia, ganho, elevationProfile, nome }
}
