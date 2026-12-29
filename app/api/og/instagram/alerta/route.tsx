import { ImageResponse } from 'next/og'
import { type NextRequest } from 'next/server'
import {
  carregarFontes, F_TITULO, F_TEXTO, FundoTopo, Marca, Selo, Rodape, cortar, primeirasFrases, tamanhoPorComprimento, dataBRT, sbGet, nomeSemLocal, escolherTema, acento, TIPO_POST, type Tema, SEM_CACHE,
} from '../_comum/og'

export const dynamic = 'force-dynamic'

// Stories de alerta (1080×1920), postados por scripts/post_instagram_alertas.py:
//   ?tipo=fogo&trilha_id=<uuid>      um Story por trilha com fogo perto ou focos na região
//   ?tipo=calor&ids=<uuid>,<uuid>…   um Story com a lista das trilhas em calor extremo
// O texto vem pronto de alertas_trilha (scripts/alertas_risco.py), o mesmo do card do app.
// Zonas seguras do Stories: o Instagram cobre ~200px no topo e ~230px na base.

const L = 1080
const A = 1920
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const MAX_CALOR = 5  // mais que isso invade a zona coberta pela UI do Instagram na base

type Loc = { cidade: string; estado: string } | { cidade: string; estado: string }[] | null
type Trilha = { id: string; name: string; regiao: string | null; localidades: Loc }
type Foco = { km: number; rumo: number; horas: number }
type Alerta = {
  trilha_id: string; tipo: 'calor' | 'incendio'; nivel: 'forte' | 'extremo' | 'regiao' | 'perto'
  titulo: string; chip: string; texto: string; atualizado_em: string
  dados: { fonte?: string; focos?: Foco[]; risco?: string | null; dias_sem_chuva?: number | null
           sens_max?: number | null; temp_max?: number | null; dia?: string; data?: string }
}

const FOGO = { cor: '#f87171', rgb: '248,113,113' }
const REGIAO = { cor: '#e7e5e4', rgb: '214,211,209' }
const CALOR = { cor: '#fb923c', rgb: '251,146,60' }

function local(t: Trilha): { cidade: string | null; uf: string | null; texto: string } {
  const loc = Array.isArray(t.localidades) ? t.localidades[0] : t.localidades
  const texto = loc?.cidade ? `${loc.cidade}${loc.estado ? ` · ${loc.estado}` : ''}` : (t.regiao ?? '')
  return { cidade: loc?.cidade ?? null, uf: loc?.estado ?? null, texto }
}

const AGORA = () => encodeURIComponent(new Date().toISOString())
const CAMPOS_TRILHA = 'id,name,regiao,localidades(cidade,estado)'

// Mapa de distância: trilha no centro, anel de 5 km (o alcance do alerta desde 29/12/2026) e
// anel tracejado de 2,5 km, focos pelo rumo e pela distância.
function MapaFocos({ focos, cor, t }: { focos: Foco[]; cor: string; t: Tema }) {
  const R = 300
  const c = R + 20
  const esc = R / 5
  const rMeio = 2.5 * esc
  const vermelho = acento(FOGO.cor, FOGO.rgb, t)
  return (
    <svg width={c * 2} height={c * 2} viewBox={`0 0 ${c * 2} ${c * 2}`}>
      <circle cx={c} cy={c} r={R} fill={`rgba(${vermelho.rgb},0.12)`} stroke={vermelho.cor} strokeWidth="3" />
      <circle cx={c} cy={c} r={rMeio} fill="none" stroke={`rgba(${vermelho.rgb},0.45)`} strokeWidth="3" strokeDasharray="12 12" />
      {focos.map((f, i) => {
        const ang = (f.rumo * Math.PI) / 180
        const d = Math.min(f.km, 5) * esc
        return (
          <circle key={i} cx={c + Math.sin(ang) * d} cy={c - Math.cos(ang) * d} r={16}
            fill={f.km <= 5 ? (t.claro ? '#dc2626' : '#ef4444') : (t.claro ? '#78716c' : '#a8a29e')} stroke={t.fundo} strokeWidth="5" />
        )
      })}
      <path d={`M${c} ${c - 26}l22 40h-44z`} fill={cor} />
    </svg>
  )
}

async function storyFogo(trilhaId: string, params: URLSearchParams) {
  const [trilhas, alertas] = await Promise.all([
    sbGet<Trilha>(`trilhas?id=eq.${trilhaId}&select=${CAMPOS_TRILHA}&limit=1`),
    sbGet<Alerta>(`alertas_trilha?trilha_id=eq.${trilhaId}&tipo=eq.incendio&valido_ate=gt.${AGORA()}&select=*`),
  ])
  const trilha = trilhas[0]
  const a = alertas[0]
  if (!trilha || !a) return new Response('Alerta de fogo nao encontrado', { status: 404 })

  const perto = a.nivel === 'perto'
  const t = escolherTema(params, TIPO_POST.fogo, trilhaId)
  const { cor, rgb } = acento((perto ? FOGO : REGIAO).cor, (perto ? FOGO : REGIAO).rgb, t)
  const loc = local(trilha)
  const nome = cortar(nomeSemLocal(trilha.name ?? '', loc.cidade, loc.uf), 46)
  const tamNome = tamanhoPorComprimento(nome, [[12, 140], [18, 118], [26, 100], [34, 88]], 78)
  const extras = [
    a.dados.risco ? `Risco de fogo: ${a.dados.risco}` : null,
    a.dados.dias_sem_chuva ? `${a.dados.dias_sem_chuva} dias sem chuva` : null,
  ].filter(Boolean).join(' · ')

  return new ImageResponse(
    (
      <div style={{ width: L, height: A, display: 'flex', position: 'relative', fontFamily: F_TEXTO }}>
        <FundoTopo tema={t} largura={L} altura={A} cor={cor} rgb={rgb} brilhoX="50%" brilhoY="42%" opacTopo={0.8} />
        <div style={{ position: 'absolute', top: 0, left: 0, width: L, height: A, display: 'flex', flexDirection: 'column', padding: '200px 84px 230px 84px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <Marca tema={t} />
            <div style={{ display: 'flex', fontWeight: 800, fontSize: 26, color: t.texto70, padding: '8px 18px', borderRadius: 999, border: `1.5px solid ${t.linha}` }}>
              {dataBRT(a.atualizado_em, true)}
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', marginTop: 64 }}>
            <Selo texto={perto ? 'FOGO PERTO DA TRILHA' : 'FOCOS NA REGIÃO DA TRILHA'} cor={cor} rgb={rgb} />
            <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: tamNome, lineHeight: 0.98, color: t.texto, textTransform: 'uppercase', marginTop: 26, letterSpacing: -1 }}>
              {nome}
            </div>
            {loc.texto ? <div style={{ display: 'flex', fontSize: 32, fontWeight: 500, color: t.texto70, marginTop: 18 }}>{loc.texto}</div> : null}
          </div>

          <div style={{ display: 'flex', flex: 1, alignItems: 'center', justifyContent: 'center' }}>
            {(a.dados.focos?.length ?? 0) > 0 ? <MapaFocos focos={a.dados.focos ?? []} cor={t.texto} t={t} /> : null}
          </div>

          <div style={{
            display: 'flex', flexDirection: 'column', borderRadius: 40, padding: '36px 44px', backgroundColor: t.cartaoSolido,
            backgroundImage: `linear-gradient(160deg, rgba(${rgb},${t.claro ? 0.12 : 0.24}) 0%, rgba(${rgb},0.04) 65%)`, border: `2px solid rgba(${rgb},0.45)`,
          }}>
            <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: 96, lineHeight: 1, color: cor, letterSpacing: -1 }}>
              {cortar(a.chip, 30)}
            </div>
            <div style={{ display: 'flex', fontSize: 31, fontWeight: 500, lineHeight: 1.4, color: t.texto, marginTop: 22 }}>
              {primeirasFrases(a.texto, 230)}
            </div>
            {extras ? <div style={{ display: 'flex', fontSize: 26, fontWeight: 800, color: t.texto70, marginTop: 18 }}>{extras}</div> : null}
            <div style={{ display: 'flex', fontSize: 22, fontWeight: 500, color: t.texto45, marginTop: 18 }}>
              {`Foco de satélite pode ser queimada controlada. Fonte: ${a.dados.fonte === 'NASA FIRMS' ? 'NASA FIRMS' : 'INPE'}.`}
            </div>
          </div>

          <div style={{ display: 'flex', marginTop: 34 }}>
            <div style={{ display: 'flex', flexDirection: 'column', width: '100%' }}>
              <Rodape tema={t} chamada="Detalhes no app →" cor={cor} />
            </div>
          </div>
        </div>
      </div>
    ),
    { width: L, height: A, fonts: carregarFontes(), headers: SEM_CACHE }
  )
}

async function storyCalor(ids: string[], params: URLSearchParams) {
  const lista = ids.join(',')
  const [trilhas, alertas] = await Promise.all([
    sbGet<Trilha>(`trilhas?id=in.(${lista})&select=${CAMPOS_TRILHA}`),
    sbGet<Alerta>(`alertas_trilha?trilha_id=in.(${lista})&tipo=eq.calor&valido_ate=gt.${AGORA()}&select=*`),
  ])
  const porId = new Map(trilhas.map(t => [t.id, t]))
  const linhas = alertas
    .filter(a => porId.has(a.trilha_id))
    .map(a => {
      const sens = a.dados.sens_max ?? null
      const temp = a.dados.temp_max ?? null
      const porSens = sens != null && (temp == null || sens >= temp)
      return { a, trilha: porId.get(a.trilha_id) as Trilha, valor: (porSens ? sens : temp) ?? 0, rotulo: porSens ? 'SENSAÇÃO' : 'MÁXIMA' }
    })
    .sort((x, y) => y.valor - x.valor)
  if (!linhas.length) return new Response('Alerta de calor nao encontrado', { status: 404 })

  const mostradas = linhas.slice(0, MAX_CALOR)
  const resto = linhas.length - mostradas.length
  const t = escolherTema(params, TIPO_POST.calor)
  const { cor, rgb } = acento(CALOR.cor, CALOR.rgb, t)
  // Título com o pico e o dia dele; linhas de outro dia dizem o dia ao lado da cidade
  const pico = Math.round(linhas[0].valor)
  const quando = linhas[0].a.dados.dia ?? 'hoje'

  return new ImageResponse(
    (
      <div style={{ width: L, height: A, display: 'flex', position: 'relative', fontFamily: F_TEXTO }}>
        <FundoTopo tema={t} largura={L} altura={A} cor={cor} rgb={rgb} brilhoX="88%" brilhoY="10%" opacTopo={0.9} />
        <div style={{ position: 'absolute', top: 0, left: 0, width: L, height: A, display: 'flex', flexDirection: 'column', padding: '200px 84px 230px 84px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <Marca tema={t} />
            <div style={{ display: 'flex', fontWeight: 800, fontSize: 26, color: t.texto70, padding: '8px 18px', borderRadius: 999, border: `1.5px solid ${t.linha}` }}>
              {dataBRT(null, true)}
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', marginTop: 64 }}>
            <Selo texto="CALOR EXTREMO NAS TRILHAS" cor={cor} rgb={rgb} />
            <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: 120, lineHeight: 0.96, color: t.texto, textTransform: 'uppercase', marginTop: 26, letterSpacing: -1 }}>
              {`Até ${pico}°C ${quando}`}
            </div>
            <div style={{ display: 'flex', fontSize: 32, fontWeight: 500, lineHeight: 1.4, color: t.texto70, marginTop: 22 }}>
              Pedale cedo ou no fim da tarde, pare na sombra e leve água a mais.
            </div>
          </div>

          <div style={{ display: 'flex', flex: 1 }} />

          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {mostradas.map(({ a, trilha, valor, rotulo }) => {
              const loc = local(trilha)
              return (
                <div key={a.trilha_id} style={{
                  display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 24, padding: '16px 28px',
                  borderRadius: 28, background: `rgba(${rgb},0.12)`, border: `2px solid rgba(${rgb},0.38)`,
                }}>
                  <div style={{ display: 'flex', flexDirection: 'column', minWidth: 0, flex: 1 }}>
                    <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: 44, lineHeight: 1.05, color: t.texto, textTransform: 'uppercase' }}>
                      {cortar(nomeSemLocal(trilha.name ?? '', loc.cidade, loc.uf), 26)}
                    </div>
                    <div style={{ display: 'flex', fontSize: 24, fontWeight: 500, color: t.texto70, marginTop: 6 }}>
                      {cortar([loc.texto, a.dados.dia && a.dados.dia !== 'hoje' ? a.dados.dia : null].filter(Boolean).join(' · '), 40)}
                    </div>
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end' }}>
                    <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: 64, lineHeight: 1, color: cor }}>{`${Math.round(valor)}°`}</div>
                    <div style={{ display: 'flex', fontSize: 18, fontWeight: 800, letterSpacing: 1, color: t.texto45, marginTop: 4 }}>{rotulo}</div>
                  </div>
                </div>
              )
            })}
            {resto > 0 ? (
              <div style={{ display: 'flex', fontSize: 28, fontWeight: 800, color: t.texto70, paddingLeft: 8 }}>
                {`+${resto} ${resto === 1 ? 'trilha' : 'trilhas'} com calor extremo`}
              </div>
            ) : null}
          </div>

          <div style={{ display: 'flex', marginTop: 34 }}>
            <div style={{ display: 'flex', flexDirection: 'column', width: '100%' }}>
              <Rodape tema={t} chamada="Melhor horário no app →" cor={cor} />
            </div>
          </div>
        </div>
      </div>
    ),
    { width: L, height: A, fonts: carregarFontes(), headers: SEM_CACHE }
  )
}

export async function GET(req: NextRequest) {
  try {
    const p = new URL(req.url).searchParams
    const tipo = p.get('tipo')
    if (tipo === 'fogo') {
      const id = p.get('trilha_id') ?? ''
      if (!UUID.test(id)) return new Response('trilha_id required', { status: 400 })
      return await storyFogo(id, p)
    }
    if (tipo === 'calor') {
      const ids = (p.get('ids') ?? '').split(',').map(s => s.trim()).filter(Boolean)
      if (!ids.length || ids.length > 40 || !ids.every(i => UUID.test(i))) return new Response('ids required', { status: 400 })
      return await storyCalor(ids, p)
    }
    return new Response('tipo must be fogo or calor', { status: 400 })
  } catch (err) {
    const msg = err instanceof Error ? err.message + '\n' + err.stack : String(err)
    return new Response('OG alerta error: ' + msg, { status: 500 })
  }
}
