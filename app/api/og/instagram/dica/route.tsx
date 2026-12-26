import { ImageResponse } from 'next/og'
import { type NextRequest } from 'next/server'
import {
  carregarFontes, F_TITULO, F_TEXTO, FundoTopo, Marca, Selo, Rodape, cortar, tamanhoPorComprimento, escolherTema, acento, TIPO_POST, SEM_CACHE,
} from '../_comum/og'

export const dynamic = 'force-dynamic'

// Dica do dia — post de FEED (scripts/post_instagram_dica.py), conteúdo em instagram_dicas.
// 1080×1350 (4:5): o grid do perfil mostra miniaturas 3:4, que cortavam as laterais
// do antigo quadrado. Margem lateral de 96px fica fora do corte (~34px de cada lado).
// Cada dica ganha uma cor de destaque (pelo id) e o fundo alterna entre os temas
// (escolherTema) para o grid não virar um bloco só.

const L = 1080
const A = 1350

const DESTAQUES: { cor: string; rgb: string }[] = [
  { cor: '#86efac', rgb: '134,239,172' }, // mint
  { cor: '#fbbf24', rgb: '251,191,36' },  // âmbar
  { cor: '#7dd3fc', rgb: '125,211,252' }, // céu
  { cor: '#fca5a5', rgb: '252,165,165' }, // coral
  { cor: '#bef264', rgb: '190,242,100' }, // lima
  { cor: '#c4b5fd', rgb: '196,181,253' }, // lilás
]

interface Dica {
  id: number
  titulo: string
  subtitulo: string
  itens: { emoji: string; texto: string }[]
  rodape?: string | null
}

// `posicao` = lugar da dica entre as ativas (por id). O id não serve de número: dicas
// desativadas deixam buracos, e saía "DICA 29/25".
async function fetchDica(id: number): Promise<{ dica: Dica | null; total: number; posicao: number }> {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL
  const key = process.env.SUPABASE_SERVICE_ROLE_KEY
  if (!url || !key) return { dica: null, total: 0, posicao: 0 }
  const headers = { apikey: key, Authorization: `Bearer ${key}` }
  const [dicaRes, totalRes] = await Promise.all([
    fetch(`${url}/rest/v1/instagram_dicas?id=eq.${id}&ativo=eq.true&select=id,titulo,subtitulo,itens,rodape`, { headers, cache: 'no-store' }),
    fetch(`${url}/rest/v1/instagram_dicas?ativo=eq.true&select=id&order=id.asc`, { headers, cache: 'no-store' }),
  ])
  const rows = dicaRes.ok ? await dicaRes.json() : []
  const all = totalRes.ok ? await totalRes.json() : []
  const dica: Dica | null = rows[0] ?? null
  const posicao = dica ? (all as { id: number }[]).findIndex(r => r.id === dica.id) + 1 : 0
  return { dica, total: all.length, posicao }
}

export async function GET(req: NextRequest) {
  try {
    const id = parseInt(new URL(req.url).searchParams.get('id') ?? '1', 10) || 1

    let { dica, total, posicao } = await fetchDica(id)
    if (!dica) ({ dica, total, posicao } = await fetchDica(1))
    if (!dica) throw new Error('Nenhuma dica encontrada no banco')

    const t = escolherTema(new URL(req.url).searchParams, TIPO_POST.dica)
    const d = DESTAQUES[(dica.id - 1) % DESTAQUES.length]
    const { cor, rgb } = acento(d.cor, d.rgb, t)
    const numero = String(posicao || dica.id).padStart(2, '0')
    // Título inteiro: a fonte diminui em vez de cortar (o mais longo hoje tem 53 caracteres)
    const titulo = cortar(dica.titulo, 90)
    const tamTitulo = tamanhoPorComprimento(titulo, [[16, 132], [24, 116], [34, 100], [44, 88], [56, 80], [70, 72]], 64)
    const itens = (dica.itens ?? []).slice(0, 4)
    const tamItem = Math.max(...itens.map(i => i.texto.length)) > 64 ? 28 : 31

    return new ImageResponse(
      (
        <div style={{ width: L, height: A, display: 'flex', position: 'relative', fontFamily: F_TEXTO }}>
          <FundoTopo tema={t} largura={L} altura={A} cor={cor} rgb={rgb} brilhoX="96%" brilhoY="4%" opacTopo={0.8} />

          {/* Número gigante da dica, ao fundo */}
          <div style={{
            position: 'absolute', top: 40, right: 70, display: 'flex',
            fontFamily: F_TITULO, fontWeight: 800, fontSize: 340, lineHeight: 1, color: `rgba(${rgb},${t.claro ? 0.10 : 0.13})`,
          }}>
            {numero}
          </div>

          <div style={{
            position: 'absolute', top: 0, left: 0, width: L, height: A, display: 'flex', flexDirection: 'column',
            padding: '76px 96px 64px 96px',
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <Marca tema={t} altura={40} />
              <div style={{ display: 'flex', fontWeight: 800, fontSize: 22, letterSpacing: 3, color: t.texto45 }}>
                DICA {numero}/{String(total).padStart(2, '0')}
              </div>
            </div>

            <div style={{ display: 'flex', marginTop: 120 }}>
              <Selo texto="GUIA DO APP" cor={cor} rgb={rgb} />
            </div>

            <div style={{
              display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: tamTitulo, lineHeight: 0.98,
              color: t.texto, textTransform: 'uppercase', marginTop: 26, letterSpacing: -1,
            }}>
              {titulo}
            </div>
            <div style={{ display: 'flex', fontSize: 34, fontWeight: 500, lineHeight: 1.35, color: t.texto70, marginTop: 20 }}>
              {cortar(dica.subtitulo, 90)}
            </div>

            <div style={{ display: 'flex', flex: 1 }} />

            <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              {itens.map((item, i) => (
                <div key={i} style={{
                  display: 'flex', alignItems: 'center', gap: 24, padding: '20px 26px', borderRadius: 26,
                  backgroundColor: t.cartao, border: `1.5px solid ${t.linha}`,
                }}>
                  <div style={{
                    display: 'flex', alignItems: 'center', justifyContent: 'center', width: 64, height: 64, flexShrink: 0,
                    borderRadius: 18, background: `rgba(${rgb},0.16)`, fontSize: 34,
                  }}>
                    {item.emoji}
                  </div>
                  <div style={{ display: 'flex', flex: 1, fontSize: tamItem, fontWeight: 500, lineHeight: 1.3, color: t.texto }}>
                    {cortar(item.texto, 96)}
                  </div>
                </div>
              ))}
            </div>

            {dica.rodape ? (
              <div style={{ display: 'flex', fontSize: 22, fontWeight: 500, lineHeight: 1.35, color: t.texto45, marginTop: 22 }}>
                {cortar(dica.rodape, 120)}
              </div>
            ) : null}

            <div style={{ display: 'flex', marginTop: 26 }}>
              <div style={{ display: 'flex', flex: 1, flexDirection: 'column' }}>
                <Rodape tema={t} chamada="Salve pra consultar depois" cor={cor} />
              </div>
            </div>
          </div>
        </div>
      ),
      { width: L, height: A, fonts: carregarFontes(), headers: SEM_CACHE }
    )
  } catch (err) {
    const msg = err instanceof Error ? err.message + '\n' + err.stack : String(err)
    return new Response('OG Dica error: ' + msg, { status: 500 })
  }
}
