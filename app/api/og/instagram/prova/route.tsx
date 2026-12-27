import { ImageResponse } from 'next/og'
import { type NextRequest } from 'next/server'
import {
  carregarFontes, F_TITULO, F_TEXTO, FundoTopo, TEMAS, Marca, Rodape, cortar, tamanhoPorComprimento, escolherTema, acento, type Tema, SEM_CACHE, sbGet, TIPO_POST,
} from '../_comum/og'
import { buscarWeatherAPIComoOM, lerParams } from '@/lib/clima/weatherapiComoOM'

export const dynamic = 'force-dynamic'

// Stories de provas de Enduro e Downhill (1080×1920), postados por scripts/post_instagram_provas.py:
//   ?id=<uuid>&tipo=semana   contagem regressiva (toda segunda, de 6 semanas antes até a semana da prova)
//   ?id=<uuid>&tipo=clima    tempo no local (um por dia, de 3 dias antes até o último dia)
//   &hoje=YYYY-MM-DD         dia de referência (o script manda o dia BRT da postagem)
// Dados: tabela `provas`. Tempo: Open-Meteo hora a hora no ponto da prova e, no primeiro erro,
// WeatherAPI no mesmo formato (lib/clima/weatherapiComoOM.ts; só alcança 3 dias à frente: dia
// fora do alcance sai como "sem previsão"). Sem nenhuma das duas: 503, e o script não posta.
// Zonas seguras do Stories: o Instagram cobre ~200px no topo e ~230px na base.
// Fora de produção, ?exemplo=mendanha|dinossauros|flowripa mostra exemplos fixos (prévia de visual).

const L = 1080
const A = 1920

type Modalidade = 'Downhill' | 'Enduro' | 'Downhill + Enduro' | 'Mountain Bike'
interface Prova {
  nome: string
  modalidade: Modalidade
  foto_arquivo?: string | null
  foto_desligada?: boolean | null
  data_inicio: string   // YYYY-MM-DD
  data_fim: string | null
  cidade: string | null
  uf: string | null
  local: string | null
  organizador: string | null
  instagram: string[]   // usernames sem @ (também vão marcados no Story)
  status: string | null
  lat?: number | null
  lon?: number | null
}
interface DiaClima {
  data: string          // YYYY-MM-DD
  ok: boolean           // false = sem previsão para o dia (fora do alcance da fonte)
  chuva_mm: number
  prob_pct: number
  tmax: number
  tmin: number
  vento_kmh: number
  rajada_kmh: number
}
interface Clima {
  dias: DiaClima[]               // dias da prova
  chuva_antes_mm: number | null  // chuva dos 3 dias antes da prova (o que já caiu + o previsto); null = sem dado
  gerado_em: string
}

// Cor por modalidade (tons claros; `acento` troca pelo tom forte nos fundos claros)
const COR_MOD: Record<Modalidade, { cor: string; rgb: string }> = {
  'Downhill': { cor: '#fb923c', rgb: '251,146,60' },
  'Enduro': { cor: '#7dd3fc', rgb: '125,211,252' },
  'Downhill + Enduro': { cor: '#c4b5fd', rgb: '196,181,253' },
  'Mountain Bike': { cor: '#5eead4', rgb: '94,234,212' },
}

// Tempo do dia, com os limiares do pipeline: rajada ≥ 40 km/h alerta, ≥ 50 MELHOR ESPERAR;
// chuva ≥ 10 mm no dia = chuva forte; ≥ 1 mm ou probabilidade ≥ 50% = pode chover.
type Tom = 'verde' | 'amarelo' | 'vermelho'
const TOM: Record<Tom, { cor: string; rgb: string }> = {
  verde: { cor: '#4ade80', rgb: '74,222,128' },
  amarelo: { cor: '#fbbf24', rgb: '251,191,36' },
  vermelho: { cor: '#f87171', rgb: '248,113,113' },
}
function tempoDoDia(d: DiaClima): { tom: Tom; rotulo: string } {
  if (d.chuva_mm >= 10) return { tom: 'vermelho', rotulo: 'Chuva forte' }
  if (d.rajada_kmh >= 50) return { tom: 'vermelho', rotulo: 'Vento forte' }
  if (d.chuva_mm >= 1 || d.prob_pct >= 50) return { tom: 'amarelo', rotulo: 'Pode chover' }
  if (d.rajada_kmh >= 40) return { tom: 'amarelo', rotulo: 'Ventania' }
  return { tom: 'verde', rotulo: 'Tempo firme' }
}

const SEMANA = ['DOM', 'SEG', 'TER', 'QUA', 'QUI', 'SEX', 'SÁB']
const MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']
function partes(iso: string) {
  const [y, m, d] = iso.split('-').map(Number)
  const dt = new Date(Date.UTC(y, m - 1, d))
  return { dia: d, mes: MESES[m - 1], semana: SEMANA[dt.getUTCDay()], ts: dt.getTime() }
}
// "23 e 24 de jan" / "27 a 30 de mai" / "30 de jan a 1 de fev"
function periodo(p: Prova): string {
  const a = partes(p.data_inicio), b = partes(p.data_fim || p.data_inicio)
  if (a.ts === b.ts) return `${a.dia} de ${a.mes}`
  if (a.mes !== b.mes) return `${a.dia} de ${a.mes} a ${b.dia} de ${b.mes}`
  const dias = Math.round((b.ts - a.ts) / 86400000)
  return `${a.dia} ${dias === 1 ? 'e' : 'a'} ${b.dia} de ${a.mes}`
}
function diasPara(iso: string, hoje: string): number {
  return Math.round((partes(iso).ts - partes(hoje).ts) / 86400000)
}
function arrobas(us: string[]): string {
  return us.slice(0, 2).map(u => `@${u.replace(/^@/, '')}`).join('  ')
}
function hojeBRT(): string {
  return new Date(Date.now() - 3 * 3600 * 1000).toISOString().slice(0, 10)
}

// ── Exemplos da prévia (do CSV do calendário 2027) ──────────────────────────
const EXEMPLOS: Record<string, { prova: Prova; hoje: string; clima?: Clima }> = {
  mendanha: {
    hoje: '2026-12-26',
    prova: {
      nome: 'Corrida do Mendanha Downhill', modalidade: 'Downhill + Enduro',
      data_inicio: '2027-01-23', data_fim: '2027-01-24', cidade: 'Goiânia', uf: 'GO', local: null,
      organizador: null, instagram: ['corridadomendanha'], status: 'Anunciado',
    },
  },
  dinossauros: {
    hoje: '2027-03-04',
    prova: {
      nome: '6º Downhill dos Dinossauros — De Volta às Origens', modalidade: 'Downhill',
      data_inicio: '2027-03-06', data_fim: '2027-03-07', cidade: 'São Vendelino', uf: 'RS',
      local: 'Trilha do Morro da Antena', organizador: 'ATM Bike / ASVDH', instagram: ['colombo.dh'], status: 'Anunciado',
    },
    clima: {
      gerado_em: '2027-03-04T10:00:00Z', chuva_antes_mm: 14.2,
      dias: [
        { data: '2027-03-06', ok: true, chuva_mm: 3.4, prob_pct: 60, tmax: 27, tmin: 17, vento_kmh: 14, rajada_kmh: 31 },
        { data: '2027-03-07', ok: true, chuva_mm: 0.2, prob_pct: 15, tmax: 29, tmin: 16, vento_kmh: 11, rajada_kmh: 24 },
      ],
    },
  },
  flowripa: {
    hoje: '2027-05-30',
    prova: {
      nome: 'Flowripa Enduro Fest — 10 anos', modalidade: 'Enduro',
      data_inicio: '2027-05-27', data_fim: '2027-05-30', cidade: 'Florianópolis', uf: 'SC', local: null,
      organizador: 'Flowripa', instagram: ['flowripaendurofest'], status: 'Festival sem cronômetro',
    },
    clima: {
      gerado_em: '2027-05-30T10:00:00Z', chuva_antes_mm: 0.4,
      dias: [
        { data: '2027-05-30', ok: true, chuva_mm: 0, prob_pct: 5, tmax: 22, tmin: 14, vento_kmh: 18, rajada_kmh: 42 },
      ],
    },
  },
}

// ── Peças ────────────────────────────────────────────────────────────────────
function Topo({ t, direita }: { t: Tema; direita: string }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
      <Marca tema={t} />
      <div style={{
        display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 26, color: t.texto70,
        padding: '8px 18px', borderRadius: 999, border: `1.5px solid ${t.linha}`,
      }}>
        {direita}
      </div>
    </div>
  )
}

function Cabecalho({ p, t, cor, selo }: { p: Prova; t: Tema; cor: string; selo: string }) {
  const nome = cortar(p.nome.replace(/\s+[—–]\s+/g, ' · '), 60)
  const tam = tamanhoPorComprimento(nome, [[16, 128], [24, 112], [32, 96], [44, 84]], 74)
  return (
    <div style={{ display: 'flex', flexDirection: 'column' }}>
      <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 24, letterSpacing: 4, color: cor }}>
        {selo}
      </div>
      <div style={{
        display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: tam, lineHeight: 0.98,
        color: t.texto, textTransform: 'uppercase', marginTop: 18, letterSpacing: -1,
      }}>
        {nome}
      </div>
      <div style={{ display: 'flex', fontSize: 34, fontWeight: 500, color: t.texto70, marginTop: 22 }}>
        {[periodo(p), p.cidade, p.uf].filter(Boolean).join(' · ')}
      </div>
    </div>
  )
}

function Linha({ rotulo, valor, t, destaque, primeira }: { rotulo: string; valor: string; t: Tema; destaque?: string; primeira?: boolean }) {
  return (
    <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 24, padding: '22px 0', borderTop: primeira ? 'none' : `1.5px solid ${t.linha}` }}>
      <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 21, letterSpacing: 2, color: t.texto45 }}>{rotulo}</div>
      <div style={{ display: 'flex', fontSize: 33, fontWeight: 700, color: destaque ?? t.texto, textAlign: 'right' }}>{valor}</div>
    </div>
  )
}

// Crédito da foto de fundo (a licença das fotos do Commons exige o autor)
function Credito({ foto, t }: { foto?: Foto | null; t: Tema }) {
  return foto ? <div style={{ display: 'flex', fontSize: 18, color: t.texto45, marginTop: -14, marginBottom: 22 }}>{cortar(foto.credito, 95)}</div> : null
}

// ── Story semanal: contagem regressiva ──────────────────────────────────────
function StorySemana({ p, hoje, t, foto }: { p: Prova; hoje: string; t: Tema; foto?: Foto | null }) {
  const { cor, rgb } = acento(COR_MOD[p.modalidade].cor, COR_MOD[p.modalidade].rgb, t)
  const faltam = diasPara(p.data_inicio, hoje)
  const semanas = Math.floor(faltam / 7)
  const conta = faltam >= 14 ? { n: String(semanas), u: 'SEMANAS' } : { n: String(faltam), u: faltam === 1 ? 'DIA' : 'DIAS' }
  const a = partes(p.data_inicio)
  const confirmar = /confirma/i.test(p.status ?? '')
  const amarelo = acento(TOM.amarelo.cor, TOM.amarelo.rgb, t)

  return (
    <div style={{ width: L, height: A, display: 'flex', position: 'relative', fontFamily: F_TEXTO }}>
      <FundoTopo tema={t} largura={L} altura={A} cor={cor} rgb={rgb} brilhoX="90%" brilhoY="10%" opacTopo={1.1} imagem={foto?.src} />
      <div style={{ position: 'absolute', top: 0, left: 0, width: L, height: A, display: 'flex', flexDirection: 'column', padding: '200px 84px 230px 84px' }}>
        <Topo t={t} direita="PROVAS 2027" />

        <div style={{ display: 'flex', marginTop: 72 }}>
          <Cabecalho p={p} t={t} cor={cor} selo={`${p.modalidade.toUpperCase()} · CONTAGEM REGRESSIVA`} />
        </div>

        <div style={{ display: 'flex', flex: 1 }} />

        {/* Contagem + data */}
        <div style={{
          display: 'flex', alignItems: 'center', justifyContent: 'space-between', borderRadius: 40, padding: '40px 48px',
          backgroundColor: t.cartaoSolido,
          backgroundImage: `linear-gradient(160deg, rgba(${rgb},${t.claro ? 0.14 : 0.26}) 0%, rgba(${rgb},0.04) 70%)`,
          border: `2px solid rgba(${rgb},0.45)`,
        }}>
          <div style={{ display: 'flex', flexDirection: 'column' }}>
            <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 24, letterSpacing: 3, color: t.texto70 }}>FALTAM</div>
            <div style={{ display: 'flex', alignItems: 'flex-end', gap: 16, marginTop: 4 }}>
              <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: 210, lineHeight: 0.9, color: cor }}>{conta.n}</div>
              <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: 60, color: t.texto, marginBottom: 18 }}>{conta.u}</div>
            </div>
          </div>
          {/* Folhinha de calendário */}
          <div style={{
            display: 'flex', flexDirection: 'column', alignItems: 'center', width: 210, borderRadius: 28, overflow: 'hidden',
            border: `2px solid rgba(${rgb},0.5)`, background: t.claro ? '#ffffff' : 'rgba(244,247,240,0.05)',
          }}>
            <div style={{ display: 'flex', justifyContent: 'center', width: '100%', padding: '12px 0', background: cor, fontFamily: F_TEXTO, fontWeight: 800, fontSize: 26, letterSpacing: 3, color: t.claro ? '#ffffff' : '#10150d' }}>
              {a.mes.toUpperCase()}
            </div>
            <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: 112, lineHeight: 1, color: t.texto, marginTop: 10 }}>{a.dia}</div>
            <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 22, letterSpacing: 3, color: t.texto45, marginBottom: 16 }}>{a.semana}</div>
          </div>
        </div>

        {/* Detalhes */}
        <div style={{ display: 'flex', flexDirection: 'column', marginTop: 22, padding: '6px 40px 4px 40px', borderRadius: 32, background: t.cartao, border: `1.5px solid ${t.linha}` }}>
          <div style={{ display: 'flex', flexDirection: 'column' }}>
            {[
              p.local ? { r: 'PISTA', v: cortar(p.local, 30) } : null,
              p.organizador ? { r: 'ORGANIZAÇÃO', v: cortar(p.organizador, 30) } : null,
              p.instagram.length ? { r: 'INSCRIÇÕES E NOVIDADES', v: arrobas(p.instagram), d: cor } : null,
              p.status ? { r: 'SITUAÇÃO', v: cortar(p.status, 30), d: confirmar ? amarelo.cor : undefined } : null,
            ].filter((x): x is { r: string; v: string; d?: string } => !!x).map((x, i) => (
              <Linha key={x.r} rotulo={x.r} valor={x.v} t={t} destaque={x.d} primeira={i === 0} />
            ))}
          </div>
        </div>

        <div style={{ display: 'flex', fontSize: 27, fontWeight: 500, color: t.texto70, lineHeight: 1.4, marginTop: 26, marginBottom: 30 }}>
          {confirmar
            ? 'Data ainda em confirmação. Acompanhe a organização antes de se programar.'
            : 'A partir de 3 dias antes, a gente posta aqui a previsão do tempo no local da prova.'}
        </div>
        <Credito foto={foto} t={t} />

        <Rodape tema={t} chamada="Calendário de provas →" cor={cor} />
      </div>
    </div>
  )
}

// Dia fora do alcance da fonte (reserva WeatherAPI só vê 3 dias)
function DiaSemPrevisao({ data, t }: { data: string; t: Tema }) {
  const pd = partes(data)
  return (
    <div style={{
      display: 'flex', flexDirection: 'column', flex: 1, borderRadius: 36, padding: '30px 30px',
      backgroundColor: t.cartaoSolido, border: `2px dashed ${t.linha}`, justifyContent: 'center',
    }}>
      <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 24, letterSpacing: 3, color: t.texto70 }}>
        {`${pd.semana} ${pd.dia}`}
      </div>
      <div style={{ display: 'flex', fontSize: 30, fontWeight: 700, color: t.texto, marginTop: 18, lineHeight: 1.3 }}>
        Previsão ainda não disponível
      </div>
      <div style={{ display: 'flex', fontSize: 24, fontWeight: 500, color: t.texto45, marginTop: 10 }}>Atualiza no Story de amanhã</div>
    </div>
  )
}

// ── Story de clima: 3 dias antes até o dia ───────────────────────────────────
function StoryClima({ p, hoje, c, t, foto }: { p: Prova; hoje: string; c: Clima; t: Tema; foto?: Foto | null }) {
  const { cor, rgb } = acento(COR_MOD[p.modalidade].cor, COR_MOD[p.modalidade].rgb, t)
  const faltam = diasPara(p.data_inicio, hoje)
  const durante = faltam <= 0 && diasPara(p.data_fim || p.data_inicio, hoje) >= 0
  const chamada = durante ? 'É HOJE' : faltam === 1 ? 'É AMANHÃ' : `FALTAM ${faltam} DIAS`
  // No dia, só os dias que ainda não passaram
  const dias = c.dias.filter(d => diasPara(d.data, hoje) >= 0).slice(0, 3)
  const grande = dias.length === 1
  const hora = new Intl.DateTimeFormat('pt-BR', { timeZone: 'America/Sao_Paulo', hour: '2-digit', hourCycle: 'h23' }).format(new Date(c.gerado_em))
  const antes = c.chuva_antes_mm
  const notaAntes = antes == null ? ''
    : antes >= 10 ? 'Pista deve chegar úmida: choveu ou vai chover bem antes da prova.'
    : antes >= 3 ? 'Um pouco de chuva antes da prova: trechos podem estar escorregadios.'
    : 'Quase nada de chuva antes da prova: pista deve estar seca.'

  return (
    <div style={{ width: L, height: A, display: 'flex', position: 'relative', fontFamily: F_TEXTO }}>
      <FundoTopo tema={t} largura={L} altura={A} cor={cor} rgb={rgb} brilhoX="90%" brilhoY="10%" opacTopo={1.1} imagem={foto?.src} />
      <div style={{ position: 'absolute', top: 0, left: 0, width: L, height: A, display: 'flex', flexDirection: 'column', padding: '200px 84px 230px 84px' }}>
        <Topo t={t} direita={`PREVISÃO DAS ${hora}H`} />

        <div style={{ display: 'flex', marginTop: 64 }}>
          <Cabecalho p={p} t={t} cor={cor} selo={`TEMPO NA PROVA · ${chamada}`} />
        </div>
        {p.local ? (
          <div style={{ display: 'flex', fontSize: 28, fontWeight: 500, color: t.texto45, marginTop: 8 }}>{cortar(p.local, 48)}</div>
        ) : null}

        <div style={{ display: 'flex', flex: 1 }} />

        {/* Um cartão por dia de prova */}
        <div style={{ display: 'flex', gap: 18 }}>
          {dias.map(d => {
            if (!d.ok) return <DiaSemPrevisao key={d.data} data={d.data} t={t} />
            const tm = tempoDoDia(d)
            const tc = acento(TOM[tm.tom].cor, TOM[tm.tom].rgb, t)
            const pd = partes(d.data)
            return (
              <div key={d.data} style={{
                display: 'flex', flexDirection: 'column', flex: 1, borderRadius: 36, padding: grande ? '36px 44px' : '30px 30px',
                backgroundColor: t.cartaoSolido,
                backgroundImage: `linear-gradient(160deg, rgba(${tc.rgb},${t.claro ? 0.12 : 0.22}) 0%, rgba(${tc.rgb},0.03) 70%)`,
                border: `2px solid rgba(${tc.rgb},0.45)`,
              }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 24, letterSpacing: 3, color: t.texto70 }}>
                    {`${pd.semana} ${pd.dia}`}
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <div style={{ display: 'flex', width: 18, height: 18, borderRadius: 999, background: tc.cor }} />
                    <div style={{ display: 'flex', fontSize: 24, fontWeight: 800, color: tc.cor }}>{tm.rotulo}</div>
                  </div>
                </div>
                <div style={{ display: 'flex', alignItems: 'flex-end', gap: 8, marginTop: 18 }}>
                  <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: grande ? 150 : 118, lineHeight: 0.9, color: t.texto }}>
                    {d.chuva_mm >= 10 ? Math.round(d.chuva_mm) : d.chuva_mm.toFixed(1)}
                  </div>
                  <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 700, fontSize: 40, color: t.texto70, marginBottom: 10 }}>mm</div>
                </div>
                <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 20, letterSpacing: 2, color: t.texto45, marginTop: 8 }}>
                  {`CHUVA · ${d.prob_pct}% DE CHANCE`}
                </div>
                <div style={{ display: 'flex', gap: 12, marginTop: 24 }}>
                  {[
                    { v: `${Math.round(d.tmax)}°`, s: `${Math.round(d.tmin)}°`, r: 'MÁX · MÍN' },
                    { v: `${Math.round(d.rajada_kmh)}`, s: 'km⁄h', r: 'RAJADA' },
                  ].map(m => (
                    <div key={m.r} style={{ display: 'flex', flexDirection: 'column', flex: 1, padding: '18px 20px', borderRadius: 22, background: t.realceFraco, border: `1.5px solid ${t.linha}` }}>
                      <div style={{ display: 'flex', alignItems: 'flex-end', gap: 8 }}>
                        <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: 54, lineHeight: 1, color: t.texto }}>{m.v}</div>
                        <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 700, fontSize: 30, color: t.texto70, marginBottom: 3 }}>{m.s}</div>
                      </div>
                      <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 17, letterSpacing: 1, color: t.texto45, marginTop: 8 }}>{m.r}</div>
                    </div>
                  ))}
                </div>
              </div>
            )
          })}
        </div>

        {/* Chuva até a largada */}
        {!durante && antes != null ? (
          <div style={{ display: 'flex', alignItems: 'center', gap: 28, marginTop: 20, padding: '26px 36px', borderRadius: 30, background: t.cartao, border: `1.5px solid ${t.linha}` }}>
            <div style={{ display: 'flex', flexDirection: 'column', minWidth: 190 }}>
              <div style={{ display: 'flex', alignItems: 'flex-end', gap: 6 }}>
                <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 800, fontSize: 72, lineHeight: 1, color: t.texto }}>
                  {antes >= 10 ? Math.round(antes) : antes.toFixed(1)}
                </div>
                <div style={{ display: 'flex', fontFamily: F_TITULO, fontWeight: 700, fontSize: 32, color: t.texto70, marginBottom: 6 }}>mm</div>
              </div>
              <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 17, letterSpacing: 1, color: t.texto45, marginTop: 6 }}>NOS 3 DIAS ANTES</div>
            </div>
            <div style={{ display: 'flex', flex: 1, fontSize: 28, fontWeight: 500, lineHeight: 1.35, color: t.texto }}>{notaAntes}</div>
          </div>
        ) : null}

        {p.instagram.length ? (
          <div style={{ display: 'flex', alignItems: 'baseline', gap: 14, marginTop: 24, marginBottom: 28 }}>
            <div style={{ display: 'flex', fontFamily: F_TEXTO, fontWeight: 800, fontSize: 21, letterSpacing: 2, color: t.texto45 }}>ORGANIZAÇÃO</div>
            <div style={{ display: 'flex', fontSize: 31, fontWeight: 800, color: cor }}>{arrobas(p.instagram)}</div>
          </div>
        ) : <div style={{ display: 'flex', height: 28 }} />}
        <Credito foto={foto} t={t} />

        <Rodape tema={t} chamada="Previsão hora a hora no app →" cor={cor} />
      </div>
    </div>
  )
}

// ── Tempo no local ───────────────────────────────────────────────────────────
// Hora a hora (BRT) de 3 dias atrás até 16 dias à frente, somado por dia. `precipitation` é o
// campo canônico do OM (rain + showers), nunca só `rain` (invariante 3).
const VARS_HORA = ['precipitation', 'precipitation_probability', 'temperature_2m', 'wind_speed_10m', 'wind_gusts_10m']
const MIN_HORAS_DIA = 18  // dia com menos horas que isso é tratado como sem previsão

type Horario = { time?: string[] } & Record<string, (number | null)[] | string[] | undefined>

async function buscarHorario(lat: number, lon: number): Promise<{ hourly: Horario; fonte: string }> {
  const q = new URLSearchParams({
    latitude: String(lat), longitude: String(lon), hourly: VARS_HORA.join(','),
    past_days: '3', forecast_days: '16', timezone: 'America/Sao_Paulo',
  })
  try {
    const r = await fetch(`https://api.open-meteo.com/v1/forecast?${q}`, { cache: 'no-store', signal: AbortSignal.timeout(12000) })
    if (r.ok) {
      const j = await r.json() as { hourly?: Horario }
      if (j.hourly?.time?.length) return { hourly: j.hourly, fonte: 'open-meteo' }
    }
  } catch { /* reserva abaixo, no primeiro erro */ }
  const chave = process.env.WEATHERAPI_KEY
  if (!chave) throw new Error('Open-Meteo falhou e WEATHERAPI_KEY ausente')
  const j = await buscarWeatherAPIComoOM(chave, [lat], [lon], lerParams(q)) as { hourly?: Horario }
  if (!j.hourly?.time?.length) throw new Error('WeatherAPI sem dados')
  return { hourly: j.hourly, fonte: 'weatherapi' }
}

function somarDia(h: Horario, data: string): DiaClima & { horas: number } {
  const col = (v: string) => (h[v] ?? []) as (number | null)[]
  const idx = (h.time ?? []).flatMap((t, i) => (t.startsWith(data) ? [i] : []))
  const vals = (v: string) => idx.map(i => col(v)[i]).filter((x): x is number => typeof x === 'number')
  const chuva = vals('precipitation'), prob = vals('precipitation_probability'), temp = vals('temperature_2m')
  const vento = vals('wind_speed_10m'), rajada = vals('wind_gusts_10m')
  const ok = chuva.length >= MIN_HORAS_DIA && temp.length >= MIN_HORAS_DIA
  const max = (xs: number[]) => (xs.length ? Math.max(...xs) : 0)
  return {
    data, ok, horas: chuva.length,
    chuva_mm: Math.round(chuva.reduce((a, b) => a + b, 0) * 10) / 10,
    prob_pct: Math.round(max(prob)),
    tmax: max(temp), tmin: temp.length ? Math.min(...temp) : 0,
    vento_kmh: max(vento),
    // A reserva pode não ter rajada: usa o vento, para não mostrar 0
    rajada_kmh: rajada.length ? max(rajada) : max(vento),
  }
}

function somarDias(iso: string, n: number): string {
  const d = new Date(`${iso}T12:00:00Z`)
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}

async function climaDaProva(p: Prova): Promise<Clima> {
  const { hourly } = await buscarHorario(p.lat as number, p.lon as number)
  const dias: DiaClima[] = []
  for (let d = p.data_inicio; d <= (p.data_fim || p.data_inicio); d = somarDias(d, 1)) dias.push(somarDia(hourly, d))
  const antes = [3, 2, 1].map(n => somarDia(hourly, somarDias(p.data_inicio, -n)))
  return {
    dias,
    chuva_antes_mm: antes.every(d => d.horas >= MIN_HORAS_DIA)
      ? Math.round(antes.reduce((a, d) => a + d.chuva_mm, 0) * 10) / 10
      : null,
    gerado_em: new Date().toISOString(),
  }
}

// ── Foto da cidade no fundo ─────────────────────────────────────────────────
// Arquivo do Wikimedia Commons escolhido em /admin/provas (`foto_arquivo`) ou, sem ele, a foto
// oficial do município no Wikidata (P18). Colagem é descartada. A foto vem minúscula (FOTO_LARGURA px)
// e é esticada até 1080×1920: o aumento desfoca (o Satori não tem filtro de blur). Os endereços
// são montados com hosts fixos; do banco só vem o nome do arquivo, nunca uma URL.
type Foto = { src: string; credito: string }
const FOTO_LARGURA = 120
const UA = { 'User-Agent': 'mtb-forecaster-provas/1.0 (https://www.mtbforecaster.com.br)' }
const HOSTS_MINIATURA = new Set(['upload.wikimedia.org', 'thumb.wikimedia.org'])
const COLAGEM = /collage|colagem|montagem|mosaico|montage/i

async function arquivoDaCidade(cidade: string, estado: string): Promise<string | null> {
  const esc = (v: string) => v.replace(/["\\]/g, '')
  const sparql = `SELECT ?img WHERE { ?m wdt:P31 wd:Q3184121; rdfs:label "${esc(cidade)}"@pt; wdt:P131 ?e. ?e rdfs:label "${esc(estado)}"@pt. ?m wdt:P18 ?img } LIMIT 1`
  const r = await fetch('https://query.wikidata.org/sparql?format=json&query=' + encodeURIComponent(sparql), { headers: UA })
  if (!r.ok) return null
  const img: string | undefined = (await r.json()).results?.bindings?.[0]?.img?.value
  return img ? decodeURIComponent(img.split('/').pop() ?? '') : null
}

async function fotoDaProva(p: Prova): Promise<Foto | null> {
  if (p.foto_desligada) return null
  let arquivo = p.foto_arquivo?.trim() || null
  if (!arquivo) {
    const estado = p.uf ? UF_NOME[p.uf] : null
    if (!p.cidade || !estado || /a definir/i.test(p.cidade)) return null
    arquivo = await arquivoDaCidade(p.cidade, estado)
    if (!arquivo || COLAGEM.test(arquivo)) return null
  }
  const q = new URLSearchParams({ action: 'query', format: 'json', titles: 'File:' + arquivo, prop: 'imageinfo', iiprop: 'url|extmetadata', iiurlwidth: String(FOTO_LARGURA) })
  const m = await fetch('https://commons.wikimedia.org/w/api.php?' + q, { headers: UA })
  if (!m.ok) return null
  const pg = Object.values((await m.json()).query?.pages ?? {})[0] as { imageinfo?: { thumburl?: string; extmetadata?: Record<string, { value: string }> }[] }
  const info = pg?.imageinfo?.[0]
  if (!info?.thumburl) return null
  const thumb = new URL(info.thumburl)
  if (thumb.protocol !== 'https:' || !HOSTS_MINIATURA.has(thumb.hostname)) return null
  const bin = await fetch(thumb, { headers: UA })
  if (!bin.ok) return null
  const tipo = bin.headers.get('content-type') ?? 'image/jpeg'
  if (!/^image\/(jpeg|png|webp)$/.test(tipo)) return null
  const src = `data:${tipo};base64,${Buffer.from(await bin.arrayBuffer()).toString('base64')}`
  const limpo = (v?: string) => (v ?? '').replace(/<[^>]+>/g, '').replace(/\s+/g, ' ').trim()
  const autor = cortar(limpo(info.extmetadata?.Artist?.value) || 'autor desconhecido', 40)
  const lic = limpo(info.extmetadata?.LicenseShortName?.value)
  return { src, credito: `Foto: ${autor}${lic ? ` · ${lic}` : ''} · Wikimedia Commons` }
}
const UF_NOME: Record<string, string> = {
  AC: 'Acre', AL: 'Alagoas', AP: 'Amapá', AM: 'Amazonas', BA: 'Bahia', CE: 'Ceará', DF: 'Distrito Federal',
  ES: 'Espírito Santo', GO: 'Goiás', MA: 'Maranhão', MT: 'Mato Grosso', MS: 'Mato Grosso do Sul', MG: 'Minas Gerais',
  PA: 'Pará', PB: 'Paraíba', PR: 'Paraná', PE: 'Pernambuco', PI: 'Piauí', RJ: 'Rio de Janeiro', RN: 'Rio Grande do Norte',
  RS: 'Rio Grande do Sul', RO: 'Rondônia', RR: 'Roraima', SC: 'Santa Catarina', SP: 'São Paulo', SE: 'Sergipe', TO: 'Tocantins',
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const DATA = /^\d{4}-\d{2}-\d{2}$/

export async function GET(req: NextRequest) {
  try {
    const params = new URL(req.url).searchParams
    const tipo = params.get('tipo') === 'clima' ? 'clima' : 'semana'
    const hojeParam = params.get('hoje')
    const hojeValido = hojeParam && DATA.test(hojeParam) ? hojeParam : null
    let prova: Prova
    let hoje: string
    let clima: Clima | undefined

    const exemplo = params.get('exemplo')
    if (exemplo && process.env.NODE_ENV !== 'production') {
      // "aovivo": prova fictícia daqui a 2 dias em São Vendelino, com a previsão real (testa a busca)
      const ex = exemplo === 'aovivo'
        ? { hoje: hojeBRT(), prova: { ...EXEMPLOS.dinossauros.prova, data_inicio: somarDias(hojeBRT(), 2), data_fim: somarDias(hojeBRT(), 3), lat: -29.3689, lon: -51.3769 } }
        : EXEMPLOS[exemplo]
      if (!ex) return new Response('exemplo desconhecido', { status: 404 })
      prova = ex.prova
      hoje = hojeValido ?? ex.hoje
      clima = 'clima' in ex ? ex.clima : (tipo === 'clima' ? await climaDaProva(prova) : undefined)
    } else {
      const id = params.get('id')
      if (!id || !UUID.test(id)) return new Response('id required', { status: 400 })
      const linhas = await sbGet<Prova>(
        `provas?id=eq.${id}&select=nome,modalidade,data_inicio,data_fim,cidade,uf,local,organizador,instagram,status,lat,lon,foto_arquivo,foto_desligada&limit=1`,
      )
      if (!linhas[0]?.data_inicio) return new Response('Prova nao encontrada ou sem data', { status: 404 })
      prova = { ...linhas[0], instagram: linhas[0].instagram ?? [] }
      hoje = hojeValido ?? hojeBRT()
      if (tipo === 'clima') {
        if (prova.lat == null || prova.lon == null) return new Response('Prova sem coordenada', { status: 404 })
        try {
          clima = await climaDaProva(prova)
        } catch (e) {
          return new Response(`Sem previsão do tempo agora: ${e instanceof Error ? e.message : e}`, { status: 503 })
        }
      }
    }
    if (tipo === 'clima' && !clima) return new Response('sem clima', { status: 404 })
    // Com foto, o fundo é sempre o escuro (texto claro sobre o véu). Sem foto, nada muda.
    const foto = await fotoDaProva(prova).catch(() => null)
    const t = foto ? TEMAS.floresta : escolherTema(params, TIPO_POST.prova, prova.nome)

    return new ImageResponse(
      tipo === 'clima'
        ? <StoryClima p={prova} hoje={hoje} c={clima!} t={t} foto={foto} />
        : <StorySemana p={prova} hoje={hoje} t={t} foto={foto} />,
      { width: L, height: A, fonts: carregarFontes(), headers: SEM_CACHE },
    )
  } catch (err) {
    const msg = err instanceof Error ? err.message + '\n' + err.stack : String(err)
    return new Response('OG Prova error: ' + msg, { status: 500 })
  }
}
