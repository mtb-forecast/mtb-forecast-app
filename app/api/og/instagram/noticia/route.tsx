import { ImageResponse } from 'next/og'
import { type NextRequest } from 'next/server'
import {
  carregarFontes, F_TITULO, F_TEXTO, MINT, TOM_COR, TOM_RGB, FundoTopo, Marca, Selo, Rodape, cortar, tamanhoPorComprimento, dataBRT, escolherTema, acento, TIPO_POST, type Tema, type Tom, SEM_CACHE,
} from '../_comum/og'

export const dynamic = 'force-dynamic'

// Panorama das trilhas (Stories 1080×1920), postado por scripts/post_noticia_clima.py.
// Contagens liberado/alerta/evitar vêm calculadas em Python (não do LLM).
// Zonas seguras do Stories: ~200px no topo e ~230px na base ficam sob a UI do Instagram.

const L = 1080
const A = 1920

interface Bullet {
  regiao: string
  texto: string
  liberado?: number
  alerta?: number
  evitar?: number
}

interface Noticia {
  id: number
  frase_destaque: string
  bullets: Bullet[]
  created_at: string
}

async function fetchNoticia(id: number | null): Promise<Noticia | null> {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL
  const key = process.env.SUPABASE_SERVICE_ROLE_KEY
  if (!url || !key) return null
  const headers = { apikey: key, Authorization: `Bearer ${key}` }
  const filtro = id ? `id=eq.${id}&` : ''
  const res = await fetch(
    `${url}/rest/v1/noticias_clima?${filtro}select=id,frase_destaque,bullets,created_at&order=created_at.desc&limit=1`,
    { headers, cache: 'no-store' },
  )
  if (!res.ok) return null
  const rows = await res.json()
  return rows[0] ?? null
}

const GRUPOS = [
  { chave: 'liberado' as const, rotulo: 'LIBERADAS', tom: 'verde' as const },
  { chave: 'alerta' as const, rotulo: 'COM ALERTA', tom: 'amarelo' as const },
  { chave: 'evitar' as const, rotulo: 'MELHOR ESPERAR', tom: 'vermelho' as const },
]

function tomCor(tom: Tom, t: Tema) {
  return acento(TOM_COR[tom], TOM_RGB[tom], t)
}

// Barra segmentada verde/âmbar/vermelho proporcional às contagens
function Barra({ b, altura, t }: { b: Pick<Bullet, 'liberado' | 'alerta' | 'evitar'>; altura: number; t: Tema }) {
  const total = (b.liberado ?? 0) + (b.alerta ?? 0) + (b.evitar ?? 0)
  if (total <= 0) return null
  return (
    <div style={{ display: 'flex', width: '100%', height: altura, borderRadius: 999, overflow: 'hidden', gap: 4 }}>
      {GRUPOS.filter(g => (b[g.chave] ?? 0) > 0).map(g => (
        <div key={g.chave} style={{ display: 'flex', flexGrow: b[g.chave] ?? 0, flexBasis: 0, background: tomCor(g.tom, t).cor }} />
      ))}
    </div>
  )
}

export async function GET(req: NextRequest) {
  try {
    const idParam = new URL(req.url).searchParams.get('id')
    const noticia = await fetchNoticia(idParam ? parseInt(idParam, 10) : null)
    if (!noticia) throw new Error('Nenhuma noticia_clima encontrada')

    const bullets = (noticia.bullets ?? []).slice(0, 4)
    const totais = {
      liberado: bullets.reduce((s, b) => s + (b.liberado ?? 0), 0),
      alerta: bullets.reduce((s, b) => s + (b.alerta ?? 0), 0),
      evitar: bullets.reduce((s, b) => s + (b.evitar ?? 0), 0),
    }
    const temTotais = totais.liberado + totais.alerta + totais.evitar > 0

    const manchete = cortar(noticia.frase_destaque, 170)
    const tamManchete = tamanhoPorComprimento(manchete, [[80, 70], [120, 60], [150, 54]], 50)
    const limiteTexto = bullets.length >= 4 ? 96 : 130
    const t = escolherTema(new URL(req.url).searchParams, TIPO_POST.panorama)
    const mint = acento(MINT, '134,239,172', t)

    return new ImageResponse(
      (
        <div style={{ width: L, height: A, display: 'flex', position: 'relative', fontFamily: F_TEXTO }}>
          <FundoTopo tema={t} largura={L} altura={A} cor={mint.cor} rgb={mint.rgb} brilhoX="10%" brilhoY="6%" opacTopo={0.9} />

          <div style={{
            position: 'absolute', top: 0, left: 0, width: L, height: A, display: 'flex', flexDirection: 'column',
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
              <Selo texto="PANORAMA DAS TRILHAS" cor={mint.cor} rgb={mint.rgb} />
            </div>

            <div style={{
              display: 'flex', fontWeight: 800, fontSize: tamManchete, lineHeight: 1.14, color: t.texto,
              marginTop: 26, letterSpacing: -1,
            }}>
              {manchete}
            </div>

            {/* Placar geral */}
            {temTotais ? (
              <div style={{ display: 'flex', flexDirection: 'column', marginTop: 44, gap: 20 }}>
                <div style={{ display: 'flex', gap: 14 }}>
                  {GRUPOS.map(g => (
                    <div key={g.chave} style={{
                      display: 'flex', flexDirection: 'column', flex: 1, padding: '22px 24px', borderRadius: 26,
                      background: `rgba(${tomCor(g.tom, t).rgb},0.12)`, border: `1.5px solid rgba(${tomCor(g.tom, t).rgb},0.35)`,
                    }}>
                      <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: 92, lineHeight: 1, color: tomCor(g.tom, t).cor }}>
                        {totais[g.chave]}
                      </div>
                      <div style={{ display: 'flex', fontWeight: 800, fontSize: 19, letterSpacing: 2, color: t.texto70, marginTop: 8 }}>
                        {g.rotulo}
                      </div>
                    </div>
                  ))}
                </div>
                <Barra b={totais} altura={14} t={t} />
              </div>
            ) : null}

            <div style={{ display: 'flex', flex: 1, minHeight: 30 }} />

            {/* Regiões */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: 14, marginBottom: 32 }}>
              {bullets.map((b, i) => {
                const contagens = GRUPOS.filter(g => (b[g.chave] ?? 0) > 0)
                return (
                  <div key={i} style={{
                    display: 'flex', flexDirection: 'column', gap: 12, padding: '24px 28px', borderRadius: 28,
                    backgroundColor: t.cartao, border: `1.5px solid ${t.linha}`,
                  }}>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                      <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: 44, lineHeight: 1, color: t.texto, textTransform: 'uppercase' }}>
                        {cortar(b.regiao, 22)}
                      </div>
                      <div style={{ display: 'flex', gap: 18 }}>
                        {contagens.map(g => (
                          <div key={g.chave} style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                            <div style={{ display: 'flex', width: 14, height: 14, borderRadius: 999, background: tomCor(g.tom, t).cor }} />
                            <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: 36, lineHeight: 1, color: tomCor(g.tom, t).cor }}>
                              {b[g.chave]}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                    <Barra b={b} altura={8} t={t} />
                    <div style={{ display: 'flex', fontSize: 27, fontWeight: 500, lineHeight: 1.35, color: t.texto70 }}>
                      {cortar(b.texto, limiteTexto)}
                    </div>
                  </div>
                )
              })}
            </div>

            <Rodape tema={t} chamada="Sua trilha no app →" cor={mint.cor} />
          </div>
        </div>
      ),
      { width: L, height: A, fonts: carregarFontes(), headers: SEM_CACHE }
    )
  } catch (err) {
    const msg = err instanceof Error ? err.message + '\n' + err.stack : String(err)
    return new Response('OG Noticia error: ' + msg, { status: 500 })
  }
}
