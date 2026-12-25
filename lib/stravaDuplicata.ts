// Detecta se um segmento do Strava parece ser uma trilha já cadastrada.
//
// A importação (/admin/importar-strava) só escondia segmentos cujo
// strava_segment_id já estava no banco. Trilhas cadastradas à mão não têm esse
// campo, e em 01/09/2026 22 delas entraram de novo como trilhas novas (limpas
// em 25/12/2026). A tela usa esta função para avisar e oferecer "vincular à
// trilha existente" em vez de criar outra.
//
// É só um aviso, nunca esconde o segmento: no mesmo parque há trilhas
// diferentes, perto uma da outra e com extensão parecida (ex.: linhas do DH42,
// a 38 m e 1,04 / 1,07 km).

export type TrilhaParaComparar = {
  id: string
  name: string
  lat: number | null
  lon: number | null
  extensao_km: number | null
  strava_segment_id: number | null
}

export type SegmentoParaComparar = {
  name: string
  lat: number | null
  lon: number | null
  distance_km: number
}

export type PossivelDuplicata = {
  trilha: TrilhaParaComparar
  distanciaM: number
  motivo: 'nome' | 'local'
}

// Raio para o ponto inicial. O par Atibaia Crew / ATIBAIA TRAIL CREW 2025
// estava a 179 m com a mesma extensão, então 150 m não bastaria.
export const RAIO_LOCAL_M = 250
// Mesmo nome (sem acento/caixa/espaços) conta até esta distância.
export const RAIO_NOME_M = 2000
// Extensão "parecida": até 0,15 km ou 15% de diferença, o que for maior.
const TOL_KM_ABS = 0.15
const TOL_KM_REL = 0.15

export function normalizarNome(nome: string): string {
  return nome
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/\s+/g, ' ')
    .trim()
}

export function distanciaM(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const R = 6371000
  const rad = Math.PI / 180
  const dLat = (lat2 - lat1) * rad
  const dLon = (lon2 - lon1) * rad
  const a = Math.sin(dLat / 2) ** 2 +
    Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(dLon / 2) ** 2
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(a)))
}

function extensaoParecida(a: number | null, b: number | null): boolean {
  if (a == null || b == null || a <= 0 || b <= 0) return false
  const dif = Math.abs(a - b)
  return dif <= Math.max(TOL_KM_ABS, TOL_KM_REL * Math.max(a, b))
}

// Devolve a trilha mais provável, ou null. Nome igual vence local parecido;
// entre empates, a mais próxima.
export function acharPossivelDuplicata(
  seg: SegmentoParaComparar,
  trilhas: TrilhaParaComparar[],
): PossivelDuplicata | null {
  if (seg.lat == null || seg.lon == null) return null
  const nomeSeg = normalizarNome(seg.name)

  let melhor: PossivelDuplicata | null = null
  for (const t of trilhas) {
    if (t.lat == null || t.lon == null) continue
    const d = distanciaM(seg.lat, seg.lon, t.lat, t.lon)

    let motivo: PossivelDuplicata['motivo'] | null = null
    if (d <= RAIO_NOME_M && normalizarNome(t.name) === nomeSeg) motivo = 'nome'
    else if (d <= RAIO_LOCAL_M && extensaoParecida(seg.distance_km, t.extensao_km)) motivo = 'local'
    if (!motivo) continue

    const ehMelhor = !melhor ||
      (motivo === 'nome' && melhor.motivo !== 'nome') ||
      (motivo === melhor.motivo && d < melhor.distanciaM)
    if (ehMelhor) melhor = { trilha: t, distanciaM: d, motivo }
  }
  return melhor
}
