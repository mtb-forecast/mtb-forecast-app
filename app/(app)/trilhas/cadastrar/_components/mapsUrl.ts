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

export function isWikiloc(url: string): boolean {
  return /wikiloc\.com/.test(url)
}

export function wikilockGpxUrl(url: string): string | null {
  // Extrai o ID numérico do final da URL: /trail-name-12345678
  const m = url.match(/[-/](\d{5,})(?:[?#]|$)/)
  if (!m) return null
  return `https://www.wikiloc.com/wikiloc/spatialArtifacts.do?event=download&id=${m[1]}&filetype=gpx`
}
