import { ImageResponse } from 'next/og'
import { type NextRequest } from 'next/server'
import { readFileSync } from 'fs'
import { join } from 'path'
import { resumirTrilha, type Tom as TomCard } from '@/components/CardTrilhaAgora'
import {
  carregarFontes, tamanhoPorComprimento, F_TITULO, F_TEXTO, TOM_COR, TOM_RGB, type Tom, type Tema,
  FundoTopo, Marca, Selo, Rodape, dataBRT, sbGet, escolherTema, acento, TIPO_POST, SEM_CACHE,
} from '../_comum/og'

export const dynamic = 'force-dynamic'

// Mapa das trilhas de uma região (Stories 1080×1920), postado por scripts/post_instagram_mapa.py
// (uma região sorteada por rodada).   /api/og/instagram/mapa?regiao=sp-leste[&tema=bege]
// Cor de cada ponto = a mesma do pino do /mapa (resumirTrilha, de components/CardTrilhaAgora):
// pior veredicto entre 12h e 48h, escalado pelos alertas visíveis; relato "fechada" vence;
// trilha sem favorito (só previsão do tempo) fica azul, como no app ("Previsão climática");
// cinza só para monitorada ainda sem report. Pump tracks em roxo.
// Contorno dos estados: malha do IBGE em public/geo/ufs-br.json (qualidade intermediária).
// Zonas seguras do Stories: ~200px no topo e ~230px na base ficam sob a UI do Instagram.

const L = 1080
const A = 1920
const MAPA_L = 912
const MAPA_A = 860

type Regiao = {
  nome: string
  subtitulo: string
  // [oeste, sul, leste, norte] em graus
  bbox: [number, number, number, number]
  cidades: [string, number, number][] // nome, lat, lon
}

// Regiões em public/geo/regioes-mapa.json: o script de post (scripts/post_instagram_mapa.py) sorteia
// a partir da mesma lista.
let _regioes: Record<string, Regiao> | null = null
function regioes(): Record<string, Regiao> {
  if (!_regioes) _regioes = JSON.parse(readFileSync(join(process.cwd(), 'public', 'geo', 'regioes-mapa.json'), 'utf8')).regioes
  return _regioes as Record<string, Regiao>
}

type Cond = {
  veredicto: string | null; veredicto_12h: string | null; aderencia_status: string | null
  aderencia_futura_status: string | null; aderencia_futura_label: string | null
  rajada_max_kmh: number | null; alerta_vento_nivel: number | null; gerado_em: string | null
}
type Trilha = { id: string; name: string; lat: number; lon: number; exposicao: string | null; condicoes: Cond[] | Cond | null }

let _ufs: Record<string, number[][][]> | null = null
function ufs(): Record<string, number[][][]> {
  if (!_ufs) _ufs = JSON.parse(readFileSync(join(process.cwd(), 'public', 'geo', 'ufs-br.json'), 'utf8')).ufs
  return _ufs as Record<string, number[][][]>
}

// Projeção equiretangular com a escala de longitude corrigida pela latitude do centro:
// na escala de uma região, a distorção é desprezível.
function projetor(bbox: Regiao['bbox']) {
  const [o, s, l, n] = bbox
  const k = Math.cos((((s + n) / 2) * Math.PI) / 180)
  const largura = (l - o) * k
  const altura = n - s
  const escala = Math.min(MAPA_L / largura, MAPA_A / altura)
  const dx = (MAPA_L - largura * escala) / 2
  const dy = (MAPA_A - altura * escala) / 2
  return (lat: number, lon: number): [number, number] => [dx + (lon - o) * k * escala, dy + (n - lat) * escala]
}

function dentro(bbox: Regiao['bbox'], lat: number, lon: number) {
  return lon >= bbox[0] && lon <= bbox[2] && lat >= bbox[1] && lat <= bbox[3]
}

const ROXO = { cor: '#a78bfa', rgb: '167,139,250' }
// Azul da trilha sem favorito: o azul claro do app (#7CB3E8) some sobre os fundos claros, que são
// os únicos do mapa; este é um pouco mais forte. Ponto menor que o das monitoradas (assunto do post).
const AZUL = { claro: '#5b9bd5', escuro: '#7cb3e8' }
const ORDEM_DESENHO: Record<TomCard, number> = { cinza: 0, azul: 0, verde: 1, amarelo: 2, vermelho: 3 }

export async function GET(req: NextRequest) {
  try {
    const params = new URL(req.url).searchParams
    const chave = params.get('regiao') ?? 'sp-leste'
    const regiao = regioes()[chave]
    if (!regiao) return new Response(`regiao must be one of: ${Object.keys(regioes()).join(', ')}`, { status: 400 })
    const [o, s, l, n] = regiao.bbox

    const seteDias = encodeURIComponent(new Date(Date.now() - 7 * 24 * 3600 * 1000).toISOString())
    const [trilhas, favoritos, pumps] = await Promise.all([
      sbGet<Trilha>(
        `trilhas?aprovada=eq.true&lat=gte.${s}&lat=lte.${n}&lon=gte.${o}&lon=lte.${l}` +
        `&select=id,name,lat,lon,exposicao,condicoes(veredicto,veredicto_12h,aderencia_status,aderencia_futura_status,aderencia_futura_label,rajada_max_kmh,alerta_vento_nivel,gerado_em)`,
      ),
      sbGet<{ trilha_id: string }>('favoritos?select=trilha_id&limit=10000'),
      sbGet<{ id: string; latitude: number | null; longitude: number | null }>(
        `trilhas_pumptrack?latitude=gte.${s}&latitude=lte.${n}&longitude=gte.${o}&longitude=lte.${l}&select=id,latitude,longitude`,
      ),
    ])
    if (!trilhas.length) return new Response('Nenhuma trilha na regiao', { status: 404 })

    const ids = trilhas.map(t => t.id).join(',')
    const [blocos, relatos] = await Promise.all([
      sbGet<{ trilha_id: string; rain_mm: number | null }>(`previsao_blocos?trilha_id=in.(${ids})&select=trilha_id,rain_mm`),
      sbGet<{ trilha_id: string; status_trilha: string[] | null }>(
        `observacoes_trilha?trilha_id=in.(${ids})&status_trilha=not.is.null&created_at=gte.${seteDias}&select=trilha_id,status_trilha&order=created_at.desc`,
      ),
    ])
    const monitoradas = new Set(favoritos.map(f => f.trilha_id))
    const chuvaPorTrilha = new Map<string, { rain_mm: number }[]>()
    for (const b of blocos) {
      const lista = chuvaPorTrilha.get(b.trilha_id) ?? []
      lista.push({ rain_mm: b.rain_mm ?? 0 })
      chuvaPorTrilha.set(b.trilha_id, lista)
    }
    const statusPorTrilha = new Map<string, string[]>()
    for (const r of relatos) if (!statusPorTrilha.has(r.trilha_id)) statusPorTrilha.set(r.trilha_id, r.status_trilha ?? [])

    // Cada região anda uma casa à frente da anterior (ordem do regioes-mapa.json): no mesmo bloco de 6h,
    // regiões diferentes nunca saem na mesma cor (com o hash do nome, saíam em pares iguais).
    const indice = Object.keys(regioes()).indexOf(chave)
    const t: Tema = escolherTema(params, TIPO_POST.mapa + indice, '', true)
    const cor = (tom: Tom) => acento(TOM_COR[tom], TOM_RGB[tom], t)
    const roxo = t.claro ? { cor: '#6d28d9', rgb: '109,40,217' } : ROXO
    const proj = projetor(regiao.bbox)

    const pontos = trilhas
      .filter(tr => dentro(regiao.bbox, tr.lat, tr.lon))
      .map(tr => {
        const conds = Array.isArray(tr.condicoes) ? tr.condicoes : tr.condicoes ? [tr.condicoes] : []
        const c = [...conds].sort((a, b) => (b.gerado_em ?? '').localeCompare(a.gerado_em ?? ''))[0]
        const ativa = monitoradas.has(tr.id) && !!c
        const card = resumirTrilha(
          { id: tr.id, name: tr.name, exposicao: tr.exposicao },
          ativa ? { ...c, previsao_24h: chuvaPorTrilha.get(tr.id) ?? [] } : null,
          statusPorTrilha.get(tr.id),
        )
        const [x, y] = proj(tr.lat, tr.lon)
        // Sem favorito e não fechada: só previsão do tempo (mesma regra do pino do /mapa)
        const tom: TomCard = !monitoradas.has(tr.id) && card.tom === 'cinza' ? 'azul' : card.tom
        return { x, y, tom }
      })
      .sort((a, b) => ORDEM_DESENHO[a.tom] - ORDEM_DESENHO[b.tom])

    const pumpPontos = pumps
      .filter(p => p.latitude != null && p.longitude != null && dentro(regiao.bbox, p.latitude, p.longitude))
      .map(p => proj(p.latitude as number, p.longitude as number))

    const conta = (tom: TomCard) => pontos.filter(p => p.tom === tom).length
    const azul = t.claro ? AZUL.claro : AZUL.escuro
    const corPonto = (tom: TomCard) =>
      tom === 'azul' ? azul : tom === 'cinza' ? `rgba(${t.textoRgb},0.30)` : cor(tom).cor
    const placar = [
      { tom: 'verde' as Tom, n: conta('verde'), rotulo: 'LIBERADAS' },
      { tom: 'amarelo' as Tom, n: conta('amarelo'), rotulo: 'COM ALERTA' },
      { tom: 'vermelho' as Tom, n: conta('vermelho'), rotulo: 'MELHOR ESPERAR' },
    ]

    // Contornos: todos os estados (os vizinhos aparecem cortados na borda do quadro)
    const caminhos = Object.entries(ufs()).map(([uf, aneis]) => ({
      uf,
      d: aneis.map(anel => anel.map(([lon, lat], i) => {
        const [x, y] = proj(lat, lon)
        return `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`
      }).join('') + 'Z').join(''),
    }))

    // Mar azulado e terra lisa: no escuro, a terra fica mais clara que o mar para o litoral aparecer
    const agua = t.claro ? 'rgba(96,140,184,0.18)' : 'rgba(40,90,160,0.30)'
    const terra = t.claro ? t.cartaoSolido : `rgba(${t.textoRgb},0.09)`
    const destaque = cor('verde')

    return new ImageResponse(
      (
        <div style={{ width: L, height: A, display: 'flex', position: 'relative', fontFamily: F_TEXTO }}>
          <FundoTopo tema={t} largura={L} altura={A} cor={destaque.cor} rgb={destaque.rgb} brilhoX="12%" brilhoY="6%" opacTopo={0.7} />

          <div style={{ position: 'absolute', top: 0, left: 0, width: L, height: A, display: 'flex', flexDirection: 'column', padding: '200px 84px 230px 84px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <Marca tema={t} />
              <div style={{ display: 'flex', fontWeight: 800, fontSize: 26, color: t.texto70, padding: '8px 18px', borderRadius: 999, border: `1.5px solid ${t.linha}` }}>
                {dataBRT(null, true)}
              </div>
            </div>

            <div style={{ display: 'flex', marginTop: 48 }}>
              <Selo texto="MAPA DAS TRILHAS" cor={destaque.cor} rgb={destaque.rgb} />
            </div>
            <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: tamanhoPorComprimento(regiao.nome, [[20, 92], [24, 80], [28, 72]], 64), lineHeight: 0.98, color: t.texto, textTransform: 'uppercase', marginTop: 22, letterSpacing: -1 }}>
              {regiao.nome}
            </div>
            <div style={{ display: 'flex', fontSize: tamanhoPorComprimento(regiao.subtitulo, [[56, 28]], 24), fontWeight: 500, color: t.texto70, marginTop: 14 }}>
              {regiao.subtitulo}
            </div>

            {/* Mapa */}
            <div style={{
              display: 'flex', position: 'relative', width: MAPA_L, height: MAPA_A, marginTop: 36,
              borderRadius: 36, overflow: 'hidden', background: agua, border: `1.5px solid ${t.linha}`,
            }}>
              <svg width={MAPA_L} height={MAPA_A} viewBox={`0 0 ${MAPA_L} ${MAPA_A}`} style={{ position: 'absolute', top: 0, left: 0 }}>
                {caminhos.map(c => (
                  <path key={c.uf} d={c.d} fill={terra} stroke={`rgba(${t.textoRgb},0.22)`} strokeWidth="2" strokeLinejoin="round" />
                ))}
                {regiao.cidades.map(([nome, lat, lon]) => {
                  const [x, y] = proj(lat, lon)
                  return <rect key={nome} x={x - 5} y={y - 5} width={10} height={10} fill={`rgba(${t.textoRgb},0.55)`} />
                })}
                {pumpPontos.map(([x, y], i) => (
                  <circle key={`p${i}`} cx={x} cy={y} r={9} fill={roxo.cor} stroke={t.claro ? '#ffffff' : t.fundo} strokeWidth="3" />
                ))}
                {pontos.map((p, i) => (
                  <circle key={i} cx={p.x} cy={p.y} r={p.tom === 'cinza' || p.tom === 'azul' ? 9 : 13}
                    fill={corPonto(p.tom)}
                    stroke={t.claro ? '#ffffff' : t.fundo} strokeWidth="3.5" />
                ))}
              </svg>
              {regiao.cidades.map(([nome, lat, lon]) => {
                const [x, y] = proj(lat, lon)
                return (
                  // Rótulo em pílula, acima e à direita do ponto da cidade: legível mesmo sobre os pontos
                  <div key={nome} style={{
                    position: 'absolute', left: x + 10, top: y - 44, display: 'flex',
                    padding: '3px 12px', borderRadius: 999, background: t.claro ? 'rgba(255,255,255,0.86)' : 'rgba(15,20,28,0.78)',
                    fontSize: 20, fontWeight: 800, color: t.texto, letterSpacing: 0.3,
                  }}>
                    {nome}
                  </div>
                )
              })}
            </div>

            {/* Placar */}
            <div style={{ display: 'flex', gap: 14, marginTop: 24 }}>
              {placar.map(g => (
                <div key={g.tom} style={{
                  display: 'flex', flexDirection: 'column', flex: 1, padding: '18px 22px', borderRadius: 24,
                  background: `rgba(${cor(g.tom).rgb},0.12)`, border: `1.5px solid rgba(${cor(g.tom).rgb},0.35)`,
                }}>
                  <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: 72, lineHeight: 1, color: cor(g.tom).cor }}>{g.n}</div>
                  <div style={{ display: 'flex', fontWeight: 800, fontSize: 18, letterSpacing: 2, color: t.texto70, marginTop: 6 }}>{g.rotulo}</div>
                </div>
              ))}
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 26, marginTop: 18, marginBottom: 26 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <div style={{ display: 'flex', width: 16, height: 16, borderRadius: 999, background: azul }} />
                <div style={{ display: 'flex', fontSize: 22, fontWeight: 500, color: t.texto70 }}>{`${conta('azul')} com previsão climática`}</div>
              </div>
              {conta('cinza') ? (
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <div style={{ display: 'flex', width: 16, height: 16, borderRadius: 999, background: `rgba(${t.textoRgb},0.30)` }} />
                  <div style={{ display: 'flex', fontSize: 22, fontWeight: 500, color: t.texto70 }}>{`${conta('cinza')} aguardando dados`}</div>
                </div>
              ) : null}
              {pumpPontos.length ? (
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <div style={{ display: 'flex', width: 16, height: 16, borderRadius: 999, background: roxo.cor }} />
                  <div style={{ display: 'flex', fontSize: 22, fontWeight: 500, color: t.texto70 }}>{`${pumpPontos.length} pump ${pumpPontos.length === 1 ? 'track' : 'tracks'}`}</div>
                </div>
              ) : null}
            </div>

            <Rodape tema={t} chamada="Sua trilha no app →" cor={destaque.cor} />
          </div>
        </div>
      ),
      { width: L, height: A, fonts: carregarFontes(), headers: SEM_CACHE }
    )
  } catch (err) {
    const msg = err instanceof Error ? err.message + '\n' + err.stack : String(err)
    return new Response('OG mapa error: ' + msg, { status: 500 })
  }
}
