import { ImageResponse } from 'next/og'
import { type NextRequest } from 'next/server'
import { selecionarVeredicto } from '@/lib/veredicto'
import {
  carregarFontes, F_TITULO, F_TEXTO, AREIA, AREIA_70, AREIA_45, LINHA,
  TOM_COR, TOM_RGB, type Tom, FundoTopo, Marca, Rodape, cortar, primeirasFrases,
  tamanhoPorComprimento, dataBRT,
} from '../_comum/og'

export const dynamic = 'force-dynamic'

// Story de condição de uma trilha (1080×1920), postado por scripts/post_instagram.py.
// Mesma regra de exibição do app: pior veredicto entre 12h e 48h
// (selecionarVeredicto) e status "fechada" dos riders vence o modelo.
// Não depende de foto: fundo = brilho da cor do veredicto + curvas de nível.
// Zonas seguras do Stories: o Instagram cobre ~200px no topo e ~220px na base.

const L = 1080
const A = 1920

// Mesmos rótulos de SOLO_CURTO em components/CardTrilhaAgora.tsx (lá é módulo client).
const SOLO_CURTO: Record<string, string> = {
  'SECO': 'Solo seco',
  'GRIP PERFEITO': 'Grip perfeito',
  'BOA ADERÊNCIA - ÚMIDO': 'Solo úmido',
  'BAIXA ADERÊNCIA': 'Escorregadio',
}

function classificar(v: string | null): { tom: Tom; label: string } {
  if (!v) return { tom: 'cinza', label: 'SEM DADOS' }
  const u = v.toUpperCase()
  if (u.includes('ESPERAR') || u.includes('EVITAR')) return { tom: 'vermelho', label: 'MELHOR ESPERAR' }
  if (u.includes('ALERTA')) return { tom: 'amarelo', label: 'COM ALERTA' }
  if (u.includes('LIBERADO')) return { tom: 'verde', label: 'LIBERADO' }
  return { tom: 'cinza', label: 'SEM DADOS' }
}

function decodePolyline(encoded: string): [number, number][] {
  const coords: [number, number][] = []
  let index = 0, lat = 0, lng = 0
  while (index < encoded.length) {
    let b, shift = 0, result = 0
    do { b = encoded.charCodeAt(index++) - 63; result |= (b & 0x1f) << shift; shift += 5 } while (b >= 0x20)
    lat += result & 1 ? ~(result >> 1) : result >> 1
    shift = 0; result = 0
    do { b = encoded.charCodeAt(index++) - 63; result |= (b & 0x1f) << shift; shift += 5 } while (b >= 0x20)
    lng += result & 1 ? ~(result >> 1) : result >> 1
    coords.push([lat / 1e5, lng / 1e5])
  }
  return coords
}

function polylineToSvgPath(coords: [number, number][], w: number, h: number, pad = 40): string {
  if (coords.length < 2) return ''
  const lats = coords.map(c => c[0])
  const lngs = coords.map(c => c[1])
  const minLat = Math.min(...lats), maxLat = Math.max(...lats)
  const minLng = Math.min(...lngs), maxLng = Math.max(...lngs)
  const latRange = maxLat - minLat || 1e-5
  const lngRange = maxLng - minLng || 1e-5
  const scale = Math.min((w - pad * 2) / lngRange, (h - pad * 2) / latRange)
  const offsetX = (w - lngRange * scale) / 2
  const offsetY = (h - latRange * scale) / 2
  return coords.map((c, i) => {
    const x = (offsetX + (c[1] - minLng) * scale).toFixed(1)
    const y = (offsetY + (maxLat - c[0]) * scale).toFixed(1)
    return `${i === 0 ? 'M' : 'L'}${x},${y}`
  }).join(' ')
}

type NivelAlertaRisco = 'forte' | 'extremo' | 'regiao' | 'perto'
// RGB por nível, legível sobre o fundo escuro do Story (mesma família de cor do chip do app)
const COR_RISCO: Record<NivelAlertaRisco, string> = {
  perto: '248,113,113', regiao: '214,211,209', extremo: '251,146,60', forte: '251,191,36',
}

async function sbGet<T>(path: string): Promise<T[]> {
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
function nomeSemLocal(nome: string, cidade?: string | null, uf?: string | null): string {
  const partes = nome.split(/\s+[-–—]\s+/)
  while (partes.length > 1) {
    const ult = semAcento(partes[partes.length - 1])
    if ((uf && ult === semAcento(uf)) || (cidade && ult === semAcento(cidade))) partes.pop()
    else break
  }
  return partes.join(' - ')
}

// Horas desde a última chuva (>= 0.2 mm/h, regra do pipeline). Null = sem chuva na janela.
function ultimaChuva(h: number | null | undefined): { valor: string; unidade: string; rotulo: string } {
  const rotulo = 'ÚLTIMA CHUVA'
  if (h == null) return { valor: '48', unidade: 'h+', rotulo }
  if (h < 1) return { valor: '<1', unidade: 'h', rotulo }
  if (h >= 48) return { valor: String(Math.floor(h / 24)), unidade: 'dias', rotulo }
  return { valor: String(Math.round(h)), unidade: 'h', rotulo }
}

function fmtMm(v: number | null | undefined): string {
  if (v == null) return '–'
  if (v > 0 && v < 0.1) return '<0.1'
  return v >= 10 ? Math.round(v).toString() : v.toFixed(1)
}

export async function GET(req: NextRequest) {
  try {
    const trilhaId = new URL(req.url).searchParams.get('trilha_id')
    if (!trilhaId || !/^[0-9a-f-]{36}$/i.test(trilhaId)) return new Response('trilha_id required', { status: 400 })

    const seteDias = new Date(Date.now() - 7 * 24 * 3600 * 1000).toISOString()
    const agoraIso = encodeURIComponent(new Date().toISOString())
    const [trilhas, condicoes, blocos, relatos, alertasRisco] = await Promise.all([
      sbGet<{
        name: string; regiao: string | null; polyline: string | null
        localidades: { cidade: string; estado: string } | { cidade: string; estado: string }[] | null
      }>(`trilhas?id=eq.${trilhaId}&select=name,regiao,polyline,localidades(cidade,estado)&limit=1`),
      sbGet<{
        veredicto: string | null; veredicto_12h: string | null; aderencia_status: string | null
        ultima_chuva_h: number | null; temp_max: number | null; wind_ms: number | null
        texto_dinamico: string | null; gerado_em: string | null
      }>(`condicoes?trilha_id=eq.${trilhaId}&select=veredicto,veredicto_12h,aderencia_status,ultima_chuva_h,temp_max,wind_ms,texto_dinamico,gerado_em&limit=1`),
      sbGet<{ rain_mm: number | null }>(`previsao_blocos?trilha_id=eq.${trilhaId}&select=rain_mm`),
      sbGet<{ status_trilha: string[] | null }>(
        `observacoes_trilha?trilha_id=eq.${trilhaId}&status_trilha=not.is.null&created_at=gte.${encodeURIComponent(seteDias)}&select=status_trilha&order=created_at.desc&limit=1`,
      ),
      // Calor e fogo (alertas_trilha): o mesmo texto do chip do card do app
      sbGet<{ tipo: 'calor' | 'incendio'; nivel: NivelAlertaRisco; chip: string }>(
        `alertas_trilha?trilha_id=eq.${trilhaId}&valido_ate=gt.${agoraIso}&select=tipo,nivel,chip`,
      ),
    ])
    const riscos = [...alertasRisco].sort((a, b) => (a.nivel === 'perto' ? -1 : b.nivel === 'perto' ? 1 : 0))

    const trilha = trilhas[0]
    const cond = condicoes[0]
    if (!trilha) return new Response('Trilha nao encontrada', { status: 404 })
    if (!cond) return new Response('Condicao nao encontrada', { status: 404 })

    const fechada = !!relatos[0]?.status_trilha?.includes('fechada')
    const base = classificar(selecionarVeredicto(cond.veredicto, cond.veredicto_12h))
    const { tom, label } = fechada ? { tom: 'vermelho' as Tom, label: 'FECHADA' } : base
    const cor = TOM_COR[tom]
    const rgb = TOM_RGB[tom]

    const loc = Array.isArray(trilha.localidades) ? trilha.localidades[0] : trilha.localidades
    const local = loc?.cidade ? `${loc.cidade}${loc.estado ? ` · ${loc.estado}` : ''}` : (trilha.regiao ?? '')

    const nome = cortar(nomeSemLocal(trilha.name ?? '', loc?.cidade, loc?.estado), 46)
    const tamNome = tamanhoPorComprimento(nome, [[12, 156], [18, 132], [26, 112], [34, 96]], 84)

    const solo = cond.aderencia_status ? (SOLO_CURTO[cond.aderencia_status] ?? null) : null
    const chuvaPrevista = blocos.length ? blocos.reduce((s, b) => s + (b.rain_mm ?? 0), 0) : null
    const ventoKmh = cond.wind_ms != null ? Math.round(cond.wind_ms * 3.6) : null
    const analise = fechada
      ? 'Riders relataram a trilha fechada nos últimos dias. Confira antes de ir.'
      : (cond.texto_dinamico ? primeirasFrases(cond.texto_dinamico, 220) : '')

    const svgPath = trilha.polyline ? polylineToSvgPath(decodePolyline(trilha.polyline), 760, 640) : ''

    const metricas = [
      ultimaChuva(cond.ultima_chuva_h),
      { valor: fmtMm(chuvaPrevista), unidade: 'mm', rotulo: 'PREVISTO 24H' },
      { valor: ventoKmh != null ? String(ventoKmh) : '–', unidade: 'km/h', rotulo: 'VENTO' },
      { valor: cond.temp_max != null ? `${Math.round(cond.temp_max)}°` : '–', unidade: '', rotulo: 'MÁXIMA' },
    ]

    return new ImageResponse(
      (
        <div style={{ width: L, height: A, display: 'flex', position: 'relative', fontFamily: F_TEXTO }}>
          <FundoTopo largura={L} altura={A} cor={cor} rgb={rgb} brilhoX="92%" brilhoY="8%" opacTopo={0.9} />

          {/* Traçado da trilha, grande e discreto, atrás do conteúdo */}
          {svgPath ? (
            <div style={{ position: 'absolute', top: 640, left: 240, width: 760, height: 640, display: 'flex' }}>
              <svg width="760" height="640" viewBox="0 0 760 640">
                <path d={svgPath} fill="none" stroke={cor} strokeWidth="22" strokeOpacity="0.10" strokeLinecap="round" strokeLinejoin="round" />
                <path d={svgPath} fill="none" stroke={cor} strokeWidth="5" strokeOpacity="0.55" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </div>
          ) : null}

          <div style={{
            position: 'absolute', top: 0, left: 0, width: L, height: A, display: 'flex', flexDirection: 'column',
            padding: '200px 84px 230px 84px',
          }}>
            {/* Topo */}
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <Marca cor={cor} />
              <div style={{
                display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 26, color: AREIA_70,
                padding: '8px 18px', borderRadius: 999, border: `1.5px solid ${LINHA}`,
              }}>
                {dataBRT(cond.gerado_em, true)}
              </div>
            </div>

            {/* Nome */}
            <div style={{ display: 'flex', flexDirection: 'column', marginTop: 72 }}>
              <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 24, letterSpacing: 4, color: cor }}>
                CONDIÇÃO DA TRILHA
              </div>
              <div style={{
                display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: tamNome, lineHeight: 0.98,
                color: AREIA, textTransform: 'uppercase', marginTop: 18, letterSpacing: -1,
              }}>
                {nome}
              </div>
              {local ? (
                <div style={{ display: 'flex', fontSize: 32, fontWeight: 500, color: AREIA_70, marginTop: 20 }}>{local}</div>
              ) : null}
            </div>

            <div style={{ display: 'flex', flex: 1 }} />

            {/* Status */}
            <div style={{
              display: 'flex', flexDirection: 'column', borderRadius: 40, padding: '40px 44px',
              backgroundColor: '#10150d',
              backgroundImage: `linear-gradient(160deg, rgba(${rgb},0.24) 0%, rgba(${rgb},0.04) 65%)`,
              border: `2px solid rgba(${rgb},0.45)`,
            }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
                  <div style={{ display: 'flex', width: 26, height: 26, borderRadius: 999, background: cor, boxShadow: `0 0 0 10px rgba(${rgb},0.22)` }} />
                  <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 24, letterSpacing: 3, color: AREIA_70 }}>STATUS AGORA</div>
                </div>
                {solo && !fechada ? (
                  <div style={{
                    display: 'flex', fontSize: 26, fontWeight: 800, color: AREIA, padding: '10px 22px',
                    borderRadius: 999, background: 'rgba(244,247,240,0.10)',
                  }}>
                    {solo}
                  </div>
                ) : null}
              </div>
              <div style={{
                display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: label.length > 12 ? 118 : 136,
                lineHeight: 1, color: cor, marginTop: 22, letterSpacing: -1,
              }}>
                {label}
              </div>
              {analise ? (
                <div style={{
                  display: 'flex', fontSize: 31, fontWeight: 500, lineHeight: 1.4, color: AREIA,
                  marginTop: 26, paddingTop: 26, borderTop: `1.5px solid ${LINHA}`,
                }}>
                  {analise}
                </div>
              ) : null}
            </div>

            {/* Calor e fogo */}
            {riscos.length > 0 ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 12, marginTop: 20 }}>
                {riscos.map(r => {
                  const c = COR_RISCO[r.nivel]
                  return (
                    <div key={r.tipo} style={{
                      display: 'flex', alignItems: 'center', gap: 16, padding: '20px 28px', borderRadius: 26,
                      background: `rgba(${c},0.16)`, border: `2px solid rgba(${c},0.55)`,
                    }}>
                      <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 22, letterSpacing: 2, color: `rgb(${c})` }}>
                        {r.tipo === 'incendio' ? 'FOGO' : 'CALOR'}
                      </div>
                      <div style={{ display: 'flex', fontSize: 34, fontWeight: 700, color: AREIA }}>{cortar(r.chip, 40)}</div>
                    </div>
                  )
                })}
              </div>
            ) : null}

            {/* Números */}
            <div style={{ display: 'flex', gap: 14, marginTop: 20, marginBottom: 34 }}>
              {metricas.map(m => (
                <div key={m.rotulo} style={{
                  display: 'flex', flexDirection: 'column', flex: 1, padding: '24px 22px', borderRadius: 26,
                  background: 'rgba(244,247,240,0.06)', border: `1.5px solid ${LINHA}`,
                }}>
                  <div style={{ display: 'flex', alignItems: 'flex-end', gap: 6 }}>
                    <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: 64, lineHeight: 1, color: AREIA }}>{m.valor}</div>
                    {m.unidade && m.valor !== '–' ? (
                      <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 700, fontSize: 30, color: AREIA_70, marginBottom: 4 }}>{m.unidade}</div>
                    ) : null}
                  </div>
                  <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 18, letterSpacing: 1, color: AREIA_45, marginTop: 10 }}>{m.rotulo}</div>
                </div>
              ))}
            </div>

            <Rodape chamada="Análise completa no app →" cor={cor} />
          </div>
        </div>
      ),
      { width: L, height: A, fonts: carregarFontes() }
    )
  } catch (err) {
    const msg = err instanceof Error ? err.message + '\n' + err.stack : String(err)
    return new Response('OG Stories error: ' + msg, { status: 500 })
  }
}
