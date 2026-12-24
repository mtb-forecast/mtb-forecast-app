// Helpers de URL do Google Maps / Wikiloc usados no cadastro.

export function extrairCoordenadas(url: string): { lat: number; lon: number } | null {
  const patterns = [
    /@(-?\d+\.\d+),(-?\d+\.\d+)/,
    /[?&]q=(-?\d+\.\d+),(-?\d+\.\d+)/,
    /[?&]ll=(-?\d+\.\d+),(-?\d+\.\d+)/,
    /maps\/place\/[^/]+\/@(-?\d+\.\d+),(-?\d+\.\d+)/,
    /[?&]center=(-?\d+\.\d+)%2C(-?\d+\.\d+)/,
  ]
  for (const re of patterns) {
    const m = url.match(re)
    if (m) return { lat: parseFloat(m[1]), lon: parseFloat(m[2]) }
  }
  return null
}

export function isShortUrl(url: string): boolean {
  return /maps\.app\.goo\.gl|goo\.gl\/maps|g\.co\/maps/.test(url)
}

/**
 * Link seguro para a trilha no Wikiloc, ou null se a URL não for do Wikiloc.
 * Esquema e host vêm de constante (só caminho e query são aproveitados), então
 * texto como "javascript:...//wikiloc.com" nunca vira href.
 */
export function wikilocLink(url: string): string | null {
  const bruto = url.trim()
  if (!bruto) return null
  let u: URL
  try {
    u = new URL(/^[a-z][a-z0-9+.-]*:/i.test(bruto) ? bruto : `https://${bruto}`)
  } catch {
    return null
  }
  if (u.protocol !== 'https:' && u.protocol !== 'http:') return null
  const host = u.hostname.toLowerCase()
  if (host !== 'wikiloc.com' && !host.endsWith('.wikiloc.com')) return null
  return `https://www.wikiloc.com${u.pathname}${u.search}`
}

export function wikilockGpxUrl(url: string): string | null {
  // Extrai o ID numérico do final da URL: /trail-name-12345678
  const m = url.match(/[-/](\d{5,})(?:[?#]|$)/)
  if (!m) return null
  return `https://www.wikiloc.com/wikiloc/spatialArtifacts.do?event=download&id=${m[1]}&filetype=gpx`
}
