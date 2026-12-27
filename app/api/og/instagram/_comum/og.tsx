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

// ── Temas de fundo (26/12/2026) ─────────────────────────────────────────────
// Os posts alternam o fundo para o perfil não parecer o mesmo post repetido:
// verde-floresta e noite (escuros), bege, off-white, lilás, sálvia, névoa e argila
// (claros; os 4 últimos entraram em 26/12/2026 à tarde). Só o fundo
// muda: nos claros o texto fica escuro e as cores de destaque ganham o tom
// forte (as mesmas famílias de cor), para nenhuma informação perder contraste.
export type NomeTema = 'floresta' | 'bege' | 'offwhite' | 'lilas' | 'salvia' | 'nevoa' | 'argila' | 'noite'
export interface Tema {
  nome: NomeTema
  claro: boolean
  fundo: string        // cor de base
  fundoRgb: string
  fundo2: string       // ponta do degradê
  texto: string
  textoRgb: string
  texto70: string
  texto45: string
  linha: string
  cartao: string       // cartão translúcido sobre as curvas (listas)
  cartaoSolido: string // caixa de status
  realce: string       // pílula dentro de cartão
  realceFraco: string  // caixinhas de números
}

function montarTema(nome: NomeTema, claro: boolean, fundo: string, fundoRgb: string, fundo2: string,
  texto: string, textoRgb: string, cartao: string, cartaoSolido: string): Tema {
  return {
    nome, claro, fundo, fundoRgb, fundo2, texto, textoRgb,
    texto70: `rgba(${textoRgb},${claro ? 0.78 : 0.74})`,
    texto45: `rgba(${textoRgb},${claro ? 0.58 : 0.46})`,
    linha: `rgba(${textoRgb},${claro ? 0.16 : 0.12})`,
    cartao, cartaoSolido,
    realce: `rgba(${textoRgb},${claro ? 0.08 : 0.10})`,
    realceFraco: claro ? 'rgba(255,255,255,0.62)' : 'rgba(244,247,240,0.06)',
  }
}

export const TEMAS: Record<NomeTema, Tema> = {
  floresta: montarTema('floresta', false, FUNDO, '14,19,11', FLORESTA, AREIA, '244,247,240', 'rgba(14,19,11,0.74)', '#10150d'),
  bege: montarTema('bege', true, '#f1e9d8', '241,233,216', '#e5d7bb', '#2b2416', '43,36,22', 'rgba(255,251,242,0.80)', '#fbf6ea'),
  offwhite: montarTema('offwhite', true, '#f7f6f1', '247,246,241', '#e9e7dd', '#1c2117', '28,33,23', 'rgba(255,255,255,0.84)', '#ffffff'),
  lilas: montarTema('lilas', true, '#ece7f8', '236,231,248', '#dcd2f1', '#221b36', '34,27,54', 'rgba(255,255,255,0.74)', '#f8f6fd'),
  salvia: montarTema('salvia', true, '#e3ebdd', '227,235,221', '#d2dfca', '#1b2616', '27,38,22', 'rgba(255,255,255,0.76)', '#f6f9f3'),
  nevoa: montarTema('nevoa', true, '#e2ecf3', '226,236,243', '#cfdfea', '#16212b', '22,33,43', 'rgba(255,255,255,0.76)', '#f5f9fc'),
  argila: montarTema('argila', true, '#f6e3d6', '246,227,214', '#ecd0bd', '#2e1c12', '46,28,18', 'rgba(255,250,246,0.80)', '#fdf6f1'),
  noite: montarTema('noite', false, '#0f1724', '15,23,36', '#1b2a44', '#f4f6fb', '244,246,251', 'rgba(15,23,36,0.74)', '#111a29'),
}
// Escuros intercalados com claros: posts vizinhos nunca saem em tons parecidos.
const ORDEM_TEMAS: NomeTema[] = ['floresta', 'bege', 'nevoa', 'argila', 'noite', 'offwhite', 'salvia', 'lilas']

// Posição de cada tipo de post na rodada: posts do mesmo dia caem em fundos diferentes.
export const TIPO_POST = { dica: 0, noticiaExterna: 1, trilha: 2, panorama: 3, fogo: 1, calor: 2, prova: 4, mapa: 5 } as const

function hashTexto(s: string): number {
  let h = 0
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0
  return h
}

// Tema do post. `?tema=bege` (ou outro nome de TEMAS) força (prévia e testes). Sem ele, gira pelo dia e pelo
// bloco de 6h (horário BRT) e desloca pelo tipo do post: no mesmo dia, dica, notícia,
// trilha e panorama saem em fundos diferentes, e no dia seguinte tudo anda uma cor.
// `chave` (ex.: id da trilha) separa vários posts do mesmo tipo na mesma rodada.
// `soClaros` restringe aos fundos claros (o Mapa: o desenho dos estados lê melhor no claro).
export function escolherTema(params: URLSearchParams, tipo: number, chave = '', soClaros = false): Tema {
  const pedido = params.get('tema') as NomeTema | null
  if (pedido && pedido in TEMAS) return TEMAS[pedido]
  const brt = new Date(Date.now() - 3 * 3600 * 1000)
  const dia = Math.floor(brt.getTime() / 86400000)
  const bloco = Math.floor(brt.getUTCHours() / 6)
  const ordem = soClaros ? ORDEM_TEMAS.filter(n => TEMAS[n].claro) : ORDEM_TEMAS
  const i = (dia + bloco + tipo + (chave ? hashTexto(chave) : 0)) % ordem.length
  return TEMAS[ordem[i]]
}

// Cor de destaque no tema: nos fundos claros, o tom claro vira o tom forte da mesma cor.
const ACENTOS: [string, string, string, string][] = [
  // claro (hex, rgb) → forte (hex, rgb)
  ['#4ade80', '74,222,128', '#15803d', '21,128,61'],
  ['#86efac', '134,239,172', '#15803d', '21,128,61'],
  ['#fbbf24', '251,191,36', '#b45309', '180,83,9'],
  ['#f87171', '248,113,113', '#b91c1c', '185,28,28'],
  ['#fca5a5', '252,165,165', '#be123c', '190,18,60'],
  ['#fb923c', '251,146,60', '#c2410c', '194,65,12'],
  ['#7dd3fc', '125,211,252', '#0369a1', '3,105,161'],
  ['#bef264', '190,242,100', '#4d7c0f', '77,124,15'],
  ['#c4b5fd', '196,181,253', '#6d28d9', '109,40,217'],
  ['#5eead4', '94,234,212', '#0f766e', '15,118,110'],
  ['#c4c8be', '196,200,190', '#57534e', '87,83,78'],
  ['#e7e5e4', '214,211,209', '#57534e', '87,83,78'],
]
export function acento(cor: string, rgb: string, tema: Tema): { cor: string; rgb: string } {
  if (!tema.claro) return { cor, rgb }
  const a = ACENTOS.find(x => x[0] === cor.toLowerCase() || x[1] === rgb)
  return a ? { cor: a[2], rgb: a[3] } : { cor, rgb }
}

// ── Cache ────────────────────────────────────────────────────────────────────
// O ImageResponse sai com "immutable, max-age=1 ano", e a CDN da Vercel guardava cada URL
// até o próximo deploy: a mesma trilha sorteada de novo ia para o Instagram com o status
// antigo, e a mesma dica repetia o fundo. Imagem de post é sempre gerada na hora.
export const SEM_CACHE = { 'Cache-Control': 'no-store, max-age=0' }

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

// Marca: logo oficial horizontal (public/brand/, sem recolorir), embutido como data URI
// porque o Satori não busca arquivo local por caminho. Fundo claro usa o mono-preto,
// os escuros (verde-floresta e noite) usam o mono-branco.
const _logoCache: Record<string, string | null> = {}
function logoDataUri(arquivo: string): string | null {
  if (!(arquivo in _logoCache)) {
    try {
      const svg = readFileSync(join(process.cwd(), 'public', 'brand', arquivo))
      _logoCache[arquivo] = `data:image/svg+xml;base64,${svg.toString('base64')}`
    } catch {
      _logoCache[arquivo] = null
    }
  }
  return _logoCache[arquivo]
}
export function Marca({ altura = 46, tema = TEMAS.floresta }: { altura?: number; tema?: Tema }) {
  const src = logoDataUri(tema.claro ? 'horizontal-mono-preto.svg' : 'horizontal-mono-branco.svg')
  const largura = Math.round(altura * (316.69 / 91.6))
  if (!src) {
    return <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: altura * 0.55, letterSpacing: 4, color: tema.texto }}>MTB FORECASTER</div>
  }
  // eslint-disable-next-line @next/next/no-img-element -- o Satori só aceita <img>
  return <img alt="MTB Forecaster" src={src} width={largura} height={altura} style={{ width: largura, height: altura }} />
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

// Fundo do tema com brilho radial da cor de destaque e curvas de nível coloridas.
// Com `imagem` (foto da cidade no Story de prova), fica sempre escuro: o texto claro precisa do véu.
export function FundoTopo({
  largura, altura, cor, rgb, brilhoX = '100%', brilhoY = '0%', opacTopo = 1.6, imagem, tema = TEMAS.floresta,
}: {
  largura: number; altura: number; cor: string; rgb: string
  brilhoX?: string; brilhoY?: string; opacTopo?: number; imagem?: string | null; tema?: Tema
}) {
  const t = imagem ? TEMAS.floresta : tema
  // Nos fundos claros as curvas e o brilho ficam mais leves: decoração, não competição com o texto
  const topo = topoDataUri(cor, t.claro ? opacTopo * 0.5 : opacTopo)
  const brilho = t.claro ? [0.18, 0.06] : [0.30, 0.10]
  const veu = t.claro ? [0.6, 0.85] : [0.55, 0.8]
  // A textura é quadrada: em formato vertical, uma cópia só, ampliada até cobrir
  // a altura e centralizada (empilhar cópias deixava emenda visível).
  const lado = Math.max(largura, altura)
  return (
    <div style={{ position: 'absolute', top: 0, left: 0, width: largura, height: altura, display: 'flex', background: t.fundo }}>
      {imagem ? (
        <img alt="" src={imagem} width={largura} height={altura} style={{ position: 'absolute', top: 0, left: 0, objectFit: 'cover' }} />
      ) : null}
      <div style={{
        position: 'absolute', top: 0, left: 0, width: largura, height: altura, display: 'flex',
        background: imagem
          ? 'linear-gradient(180deg, rgba(9,12,7,0.62) 0%, rgba(9,12,7,0.38) 30%, rgba(9,12,7,0.72) 62%, rgba(9,12,7,0.94) 100%)'
          : `radial-gradient(circle at ${brilhoX} ${brilhoY}, rgba(${rgb},${brilho[0]}) 0%, rgba(${rgb},${brilho[1]}) 34%, rgba(${t.fundoRgb},0) 62%), linear-gradient(165deg, ${t.fundo2} 0%, ${t.fundo} 58%)`,
      }} />
      {topo ? (
        <img alt="" src={topo} width={lado} height={lado}
          style={{ position: 'absolute', top: (altura - lado) / 2, left: (largura - lado) / 2, opacity: imagem ? 0.35 : 1 }} />
      ) : null}
      {/* Véu na base: as curvas somem onde fica o texto denso */}
      <div style={{
        position: 'absolute', top: 0, left: 0, width: largura, height: altura, display: 'flex',
        background: `linear-gradient(180deg, rgba(${t.fundoRgb},0) 0%, rgba(${t.fundoRgb},0) 45%, rgba(${t.fundoRgb},${veu[0]}) 80%, rgba(${t.fundoRgb},${veu[1]}) 100%)`,
      }} />
    </div>
  )
}

// Rodapé com o site e uma chamada
export function Rodape({ chamada, cor = MINT, tema = TEMAS.floresta }: { chamada?: string; cor?: string; tema?: Tema }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', borderTop: `1.5px solid ${tema.linha}`, paddingTop: 26 }}>
      <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 26, color: tema.texto70 }}>mtbforecaster.com.br</div>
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
