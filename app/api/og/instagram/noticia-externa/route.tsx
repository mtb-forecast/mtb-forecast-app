import { ImageResponse } from 'next/og'
import { type NextRequest } from 'next/server'
import {
  carregarFontes, F_TITULO, F_TEXTO, FundoTopo, Marca, Selo, Rodape, cortar, tamanhoPorComprimento, dataBRT, escolherTema, acento, TIPO_POST, TEMAS, SEM_CACHE,
} from '../_comum/og'

export const dynamic = 'force-dynamic'

interface Fonte {
  titulo: string
  url: string
}

interface Bullet {
  regiao: string
  texto: string
}

interface NoticiaExterna {
  id: number
  frase_destaque: string
  bullets: Bullet[]
  fontes: Fonte[]
  created_at: string
}

async function fetchNoticia(id: number | null): Promise<NoticiaExterna | null> {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL
  const key = process.env.SUPABASE_SERVICE_ROLE_KEY
  if (!url || !key) return null

  const headers = { apikey: key, Authorization: `Bearer ${key}` }
  const filtro = id ? `id=eq.${id}&` : ''
  const res = await fetch(
    `${url}/rest/v1/noticias_externas?${filtro}select=id,frase_destaque,bullets,fontes,created_at&order=created_at.desc&limit=1`,
    { headers, cache: 'no-store' },
  )
  if (!res.ok) return null
  const rows = await res.json()
  return rows[0] ?? null
}

// Base fixa do Pollinations — a rota NUNCA recebe uma URL de fora (era isso
// que o CodeQL js/request-forgery (CWE-918) reclamava, mesmo depois de várias
// tentativas de validar host/porta/path de uma URL vinda do query string: o
// analisador estático considera qualquer fetch que reaproveite qualquer parte
// de uma URL externa como request forgery, mesmo com allowlist). Fix
// definitivo: a rota recebe só um PROMPT (texto) e uma SEED (número) — nunca
// uma URL — e monta o endereço inteiro a partir dessa constante. Não existe
// `new URL(valorExterno)` em nenhum ponto deste arquivo.
const POLLINATIONS_BASE = 'https://image.pollinations.ai/prompt/'

// Fundo opcional gerado por IA (Pollinations.ai, gratuito/sem chave) — usado
// pelo Reels (scripts/post_reels_clima_extremo.py) pra deixar o vídeo mais
// vivo. Busca server-side e embute como data URI (mesmo padrão de
// fontes/textura) porque next/og (Satori) não aceita <img src> remoto.
// Nunca deixa o Stories quebrar: sem `bgPrompt`, ou se a busca falhar, cai de
// volta no gradiente atual — comportamento 100% inalterado.
async function loadBackgroundDataUri(bgPrompt: string | null, bgSeed: string | null): Promise<string | null> {
  if (!bgPrompt) return null
  const prompt = bgPrompt.slice(0, 300) // teto de tamanho, nunca usado em URL/path traversal
  const seed = Math.abs(parseInt(bgSeed ?? '0', 10) || 0)
  const url = `${POLLINATIONS_BASE}${encodeURIComponent(prompt)}?width=1080&height=1920&nologo=true&seed=${seed}`
  try {
    const res = await fetch(url, { signal: AbortSignal.timeout(15000), redirect: 'error' })
    if (!res.ok || !res.headers.get('content-type')?.startsWith('image/')) return null
    const buf = Buffer.from(await res.arrayBuffer())
    const contentType = res.headers.get('content-type') || 'image/jpeg'
    return `data:${contentType};base64,${buf.toString('base64')}`
  } catch {
    return null
  }
}

function hostname(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

export async function GET(req: NextRequest) {
  try {
    const { searchParams } = new URL(req.url)
    const idParam = searchParams.get('id')
    const id = idParam ? parseInt(idParam, 10) : null
    const bgPrompt = searchParams.get('bgPrompt')
    const bgSeed = searchParams.get('bgSeed')

    const noticia = await fetchNoticia(id)
    if (!noticia) throw new Error('Nenhuma noticia_externa encontrada')

    const bgDataUri = await loadBackgroundDataUri(bgPrompt, bgSeed)

    const fontes = Array.from(new Set((noticia.fontes ?? []).map(f => hostname(f.url)))).slice(0, 4)
    const bullets = (noticia.bullets ?? []).slice(0, 4)
    const manchete = cortar(noticia.frase_destaque, 170)
    const tamManchete = tamanhoPorComprimento(manchete, [[80, 72], [120, 62], [150, 56]], 50)
    const limiteTexto = bullets.length >= 4 ? 125 : 150

    // Âmbar = aviso de tempo severo (mesma cor de "com alerta" no app)
    // Com foto de fundo (Reels) o tema é sempre o escuro: o texto claro depende do véu
    const t = bgDataUri ? TEMAS.floresta : escolherTema(searchParams, TIPO_POST.noticiaExterna)
    const { cor: COR, rgb: RGB } = acento('#fbbf24', '251,191,36', t)

    return new ImageResponse(
      (
        <div style={{ width: 1080, height: 1920, display: 'flex', position: 'relative', fontFamily: F_TEXTO }}>
          <FundoTopo tema={t} largura={1080} altura={1920} cor={COR} rgb={RGB} brilhoX="12%" brilhoY="6%" opacTopo={0.7} imagem={bgDataUri} />

          <div style={{
            position: 'absolute', top: 0, left: 0, width: 1080, height: 1920, display: 'flex', flexDirection: 'column',
            padding: '200px 84px 230px 84px',
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <Marca tema={t} />
              <div style={{
                display: 'flex', fontWeight: 800, fontSize: 26, color: t.texto70,
                padding: '8px 18px', borderRadius: 999, border: `1.5px solid ${t.linha}`,
              }}>
                {dataBRT(noticia.created_at)}
              </div>
            </div>

            <div style={{ display: 'flex', marginTop: 56 }}>
              <Selo texto="CLIMA EXTREMO NO BRASIL" cor={COR} rgb={RGB} />
            </div>

            <div style={{
              display: 'flex', fontWeight: 800, fontSize: tamManchete, lineHeight: 1.14, color: t.texto,
              marginTop: 26, letterSpacing: -1,
            }}>
              {manchete}
            </div>

            <div style={{ display: 'flex', flex: 1, minHeight: 30 }} />

            <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              {bullets.map((b, i) => (
                <div key={i} style={{
                  display: 'flex', gap: 24, padding: '26px 28px', borderRadius: 28,
                  backgroundColor: bgDataUri ? 'rgba(14,19,11,0.78)' : t.cartao, border: `1.5px solid ${t.linha}`,
                }}>
                  <div style={{
                    display: 'flex', alignItems: 'center', justifyContent: 'center', width: 62, height: 62, flexShrink: 0,
                    borderRadius: 18, background: `rgba(${RGB},0.16)`,
                    fontFamily: F_TITULO, fontWeight: 800, fontSize: 38, color: COR,
                  }}>
                    {i + 1}
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', flex: 1, gap: 8 }}>
                    <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: 40, lineHeight: 1, color: t.texto, textTransform: 'uppercase' }}>
                      {cortar(b.regiao, 30)}
                    </div>
                    <div style={{ display: 'flex', fontSize: 28, fontWeight: 500, lineHeight: 1.35, color: t.texto70 }}>
                      {cortar(b.texto, limiteTexto)}
                    </div>
                  </div>
                </div>
              ))}
            </div>

            {fontes.length ? (
              <div style={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 10, marginTop: 24, marginBottom: 28 }}>
                <div style={{ display: 'flex', fontWeight: 800, fontSize: 18, letterSpacing: 2, color: t.texto45, marginRight: 4 }}>FONTES</div>
                {fontes.map(h => (
                  <div key={h} style={{
                    display: 'flex', fontSize: 20, fontWeight: 500, color: t.texto70, padding: '6px 16px',
                    borderRadius: 999, border: `1.5px solid ${t.linha}`,
                  }}>
                    {h}
                  </div>
                ))}
              </div>
            ) : <div style={{ display: 'flex', height: 28 }} />}

            <Rodape tema={t} chamada="Sua trilha no app →" cor={COR} />
          </div>
        </div>
      ),
      { width: 1080, height: 1920, fonts: carregarFontes(), headers: SEM_CACHE }
    )
  } catch (err) {
    const msg = err instanceof Error ? err.message + '\n' + err.stack : String(err)
    return new Response('OG Noticia Externa error: ' + msg, { status: 500 })
  }
}
