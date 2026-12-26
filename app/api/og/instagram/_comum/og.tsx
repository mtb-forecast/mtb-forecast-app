// Peças compartilhadas pelos templates de imagem do Instagram (next/og / Satori).
// Pasta com "_" fica fora do roteamento do App Router.
//
// Satori só entende flexbox: todo <div> com mais de um filho precisa de
// display:flex, e não há JS/canvas. Fontes e texturas são lidas do disco e
// embutidas (data URI), como antes.
import { readFileSync } from 'fs'
import { join } from 'path'

// ── Fontes ───────────────────────────────────────────────────────────────────
type Peso = 400 | 500 | 700 | 800
export type FonteOG = { name: string; data: ArrayBuffer; weight: Peso; style: 'normal' }

function lerFonte(arquivo: string): ArrayBuffer | null {
  try {
    const buf = readFileSync(join(process.cwd(), 'public', 'fonts', arquivo))
    return buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength) as ArrayBuffer
  } catch {
    return null
  }
}

// Títulos em Barlow Condensed (mesma fonte dos cards do app), texto em DM Sans,
// rótulos em DM Sans 800 (DM Mono saiu: pedido do usuário, 25/12/2026). Se um arquivo faltar, o Satori cai na próxima família.
export function carregarFontes(): FonteOG[] {
  const lista: [string, string, Peso][] = [
    ['Barlow Condensed', 'barlow-condensed-700.ttf', 700],
    ['Barlow Condensed', 'barlow-condensed-800.ttf', 800],
    ['DM Sans', 'dm-sans-500.ttf', 500],
    ['DM Sans', 'dm-sans-800.ttf', 800],
    ['Noto Sans', 'noto-sans-regular.ttf', 400],
  ]
  const fontes: FonteOG[] = []
  for (const [name, arquivo, weight] of lista) {
    const data = lerFonte(arquivo)
    if (data) fontes.push({ name, data, weight, style: 'normal' })
  }
  return fontes
}

export const F_TITULO = "'Barlow Condensed', 'DM Sans', 'Noto Sans'"
export const F_TEXTO = "'DM Sans', 'Noto Sans'"

// ── Paleta ───────────────────────────────────────────────────────────────────
export const FUNDO = '#0e130b'
export const FLORESTA = '#1a2a17'
export const AREIA = '#fbfbf6'
export const AREIA_70 = 'rgba(244,247,240,0.74)'
export const AREIA_45 = 'rgba(244,247,240,0.46)'
export const LINHA = 'rgba(244,247,240,0.12)'
export const MINT = '#86efac'

// Cores de veredicto: mesmas de COR em components/CardTrilhaAgora.tsx, em tom
// mais claro (o fundo aqui é escuro, lá é branco).
export type Tom = 'verde' | 'amarelo' | 'vermelho' | 'cinza'
export const TOM_COR: Record<Tom, string> = {
  verde: '#4ade80', amarelo: '#fbbf24', vermelho: '#f87171', cinza: '#c4c8be',
}
export const TOM_RGB: Record<Tom, string> = {
  verde: '74,222,128', amarelo: '251,191,36', vermelho: '248,113,113', cinza: '196,200,190',
}

// ── Curvas de nível ──────────────────────────────────────────────────────────
// public/textures/topo-mint.svg (1080×1080) com o traço trocado pela cor pedida.
let _topoCache: string | null | undefined
export function topoDataUri(cor: string, opacidade = 1): string | null {
  if (_topoCache === undefined) {
    try {
      _topoCache = readFileSync(join(process.cwd(), 'public', 'textures', 'topo-mint.svg'), 'utf8')
    } catch {
      _topoCache = null
    }
  }
  if (!_topoCache) return null
  let svg = _topoCache.split('#a7cda7').join(cor)
  if (opacidade !== 1) {
    svg = svg.replace(/stroke-opacity="([\d.]+)"/g, (_, o) => `stroke-opacity="${Math.min(1, parseFloat(o) * opacidade).toFixed(3)}"`)
  }
  return `data:image/svg+xml;base64,${Buffer.from(svg).toString('base64')}`
}

// ── Texto ────────────────────────────────────────────────────────────────────
// Corta no fim de palavra e põe reticências. Satori não tem line-clamp confiável.
export function cortar(texto: string, max: number): string {
  const t = (texto ?? '').trim().replace(/\s+/g, ' ')
  if (t.length <= max) return semQuebraNaBarra(t)
  const corte = t.slice(0, max - 1)
  const ultimoEspaco = corte.lastIndexOf(' ')
  return semQuebraNaBarra((ultimoEspaco > max * 0.6 ? corte.slice(0, ultimoEspaco) : corte).replace(/[\s,;:.–—-]+$/, '') + '…')
}

// O Satori quebra linha depois de "/": "km/h" virava "km/" + "h". A barra de fração (U+2044)
// não quebra entre letras (UAX #14, classe IS). O word joiner (U+2060) aparecia como espaço.
function semQuebraNaBarra(t: string): string {
  return t.replace(/(\w)\/(\w)/g, '$1\u2044$2')
}

// Primeiras frases inteiras que caibam em `max` caracteres (no mínimo a primeira, cortada).
export function primeirasFrases(texto: string, max: number): string {
  const t = (texto ?? '').trim().replace(/\s+/g, ' ')
  // Fim de frase = pontuação seguida de espaço. "4.5mm" (decimal) não corta.
  const frases = t.split(/(?<=[.!?…])\s+/).filter(Boolean)
  let saida = ''
  for (const f of frases) {
    const prox = saida ? `${saida} ${f}` : f
    if (prox.length > max) break
    saida = prox
  }
  return saida ? semQuebraNaBarra(saida) : cortar(frases[0] ?? t, max)
}

// Tamanho de fonte que cabe: escolhe o primeiro degrau cujo limite de caracteres comporta o texto.
export function tamanhoPorComprimento(texto: string, degraus: [number, number][], minimo: number): number {
  const n = (texto ?? '').length
  for (const [limite, tamanho] of degraus) if (n <= limite) return tamanho
  return minimo
}

export function dataBRT(iso: string | null | undefined, comHora = false): string {
  const d = iso ? new Date(iso) : new Date()
  const fmt = new Intl.DateTimeFormat('pt-BR', {
    timeZone: 'America/Sao_Paulo', day: '2-digit', month: '2-digit',
    ...(comHora ? { hour: '2-digit', hourCycle: 'h23' as const } : {}),
  }).formatToParts(d)
  const p = (t: string) => fmt.find(x => x.type === t)?.value ?? ''
  return comHora ? `${p('day')}/${p('month')} · ${p('hour')}h` : `${p('day')}/${p('month')}`
}

// ── Componentes ──────────────────────────────────────────────────────────────

// Marca: ponto de cor + "MTB FORECASTER"
export function Marca({ cor = MINT, tamanho = 26 }: { cor?: string; tamanho?: number }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
      <div style={{ display: 'flex', width: tamanho * 0.55, height: tamanho * 0.55, borderRadius: 999, background: cor }} />
      <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: tamanho, letterSpacing: 4, color: AREIA }}>
        MTB FORECASTER
      </div>
    </div>
  )
}

// Selo pequeno em caixa alta (ex.: "CLIMA EXTREMO NO BRASIL")
export function Selo({ texto, cor = MINT, rgb = '134,239,172' }: { texto: string; cor?: string; rgb?: string }) {
  return (
    <div style={{
      display: 'flex', alignSelf: 'flex-start', padding: '10px 22px', borderRadius: 999,
      background: `rgba(${rgb},0.14)`, border: `1.5px solid rgba(${rgb},0.38)`,
      fontFamily: F_TEXTO, fontWeight: 800, fontSize: 22, letterSpacing: 3, color: cor,
    }}>
      {texto}
    </div>
  )
}

// Fundo escuro com brilho radial da cor de destaque e curvas de nível coloridas.
export function FundoTopo({
  largura, altura, cor, rgb, brilhoX = '100%', brilhoY = '0%', opacTopo = 1.6, imagem,
}: {
  largura: number; altura: number; cor: string; rgb: string
  brilhoX?: string; brilhoY?: string; opacTopo?: number; imagem?: string | null
}) {
  const topo = topoDataUri(cor, opacTopo)
  // A textura é quadrada: em formato vertical, uma cópia só, ampliada até cobrir
  // a altura e centralizada (empilhar cópias deixava emenda visível).
  const lado = Math.max(largura, altura)
  return (
    <div style={{ position: 'absolute', top: 0, left: 0, width: largura, height: altura, display: 'flex', background: FUNDO }}>
      {imagem ? (
        <img alt="" src={imagem} width={largura} height={altura} style={{ position: 'absolute', top: 0, left: 0, objectFit: 'cover' }} />
      ) : null}
      <div style={{
        position: 'absolute', top: 0, left: 0, width: largura, height: altura, display: 'flex',
        background: imagem
          ? 'linear-gradient(180deg, rgba(9,12,7,0.62) 0%, rgba(9,12,7,0.38) 30%, rgba(9,12,7,0.72) 62%, rgba(9,12,7,0.94) 100%)'
          : `radial-gradient(circle at ${brilhoX} ${brilhoY}, rgba(${rgb},0.30) 0%, rgba(${rgb},0.10) 34%, rgba(14,19,11,0) 62%), linear-gradient(165deg, ${FLORESTA} 0%, ${FUNDO} 58%)`,
      }} />
      {topo ? (
        <img alt="" src={topo} width={lado} height={lado}
          style={{ position: 'absolute', top: (altura - lado) / 2, left: (largura - lado) / 2, opacity: imagem ? 0.35 : 1 }} />
      ) : null}
      {/* Véu na base: as curvas somem onde fica o texto denso */}
      <div style={{
        position: 'absolute', top: 0, left: 0, width: largura, height: altura, display: 'flex',
        background: 'linear-gradient(180deg, rgba(14,19,11,0) 0%, rgba(14,19,11,0) 45%, rgba(14,19,11,0.55) 80%, rgba(14,19,11,0.8) 100%)',
      }} />
    </div>
  )
}

// Rodapé com o site e uma chamada
export function Rodape({ chamada, cor = MINT }: { chamada?: string; cor?: string }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', borderTop: `1.5px solid ${LINHA}`, paddingTop: 26 }}>
      <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 26, color: AREIA_70 }}>mtbforecaster.com.br</div>
      {chamada ? (
        <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 24, color: cor, letterSpacing: 1 }}>{chamada}</div>
      ) : null}
    </div>
  )
}

// ── Dados ────────────────────────────────────────────────────────────────────
// Leitura pública (chave anon) do Supabase. Falha = lista vazia; a rota decide o 404.
export async function sbGet<T>(path: string): Promise<T[]> {
  const base = process.env.NEXT_PUBLIC_SUPABASE_URL
  const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY
  if (!base || !key) return []
  try {
    const res = await fetch(`${base}/rest/v1/${path}`, {
      headers: { apikey: key, Authorization: `Bearer ${key}`, Accept: 'application/json' },
      cache: 'no-store',
    })
    if (!res.ok) return []
    return await res.json() as T[]
  } catch {
    return []
  }
}

// "ZigZag - Campos do Jordao - SP" → "ZigZag": cidade e UF já aparecem na linha de baixo.
function semAcento(s: string): string {
  return s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim()
}
export function nomeSemLocal(nome: string, cidade?: string | null, uf?: string | null): string {
  const partes = nome.split(/\s+[-–—]\s+/)
  while (partes.length > 1) {
    const ult = semAcento(partes[partes.length - 1])
    if ((uf && ult === semAcento(uf)) || (cidade && ult === semAcento(cidade))) partes.pop()
    else break
  }
  return partes.join(' - ')
}
