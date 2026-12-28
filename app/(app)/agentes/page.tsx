import Link from 'next/link'
import { IconMail, IconChartBar, IconSparkles, IconLock, IconMessageCircle } from '@tabler/icons-react'
import SeletorAgentes from './_components/SeletorAgentes'

export const metadata = {
  title: 'Agentes de IA · Painel de trilhas | MTB Forecaster',
  description: 'Transforme o report por e-mail do MTB Forecaster num painel das suas trilhas com o Claude Duet, o Muse, o Dots ou o Gemini Agent.',
}

// Substituiu o /muse em 28/12/2026 (redirect em next.config.mjs). Dentro do grupo (app):
// BackButton e o padrão das páginas do app (hero escuro com curvas de nível + cartões brancos).
// Os prompts ficam em lib/promptsAgentes.ts e dependem dos rótulos do report (mtb_email_html.py).

const TOPO_SVG = `
<svg xmlns='http://www.w3.org/2000/svg' width='900' height='500' viewBox='0 0 900 500'>
  <g fill='none' stroke='%236d745f' stroke-opacity='0.18' stroke-width='1.3'>
    <path d='M700,60 C820,50 900,140 900,250 C900,360 830,440 720,455 C610,470 520,420 500,320 C480,220 540,120 630,80 C660,67 680,63 700,60 Z'/>
    <path d='M700,10 C860,0 950,120 950,250 C950,380 850,470 720,490 C590,510 470,440 445,320 C420,200 500,90 620,40 C650,25 675,15 700,10 Z'/>
    <path d='M700,-40 C900,-55 1000,100 1000,250 C1000,400 870,500 720,525 C570,550 420,460 390,320 C360,180 460,55 610,0 C640,-13 670,-35 700,-40 Z'/>
  </g>
</svg>
`.replace(/\s+/g, ' ').trim()

const ROXO = '#7C3AED'

const PASSOS = [
  {
    Icon: IconMail,
    title: 'Report por e-mail',
    desc: (
      <>
        Ele já vem ligado e chega a cada atualização da previsão. Confira em{' '}
        <Link href="/perfil?aba=report" style={{ color: '#4A5045', fontWeight: 700 }}>Perfil → Conta</Link>.
      </>
    ),
  },
  {
    Icon: IconSparkles,
    title: 'Cole o prompt no agente',
    desc: 'Escolha o seu agente abaixo, siga os passos e cole o prompt pronto. Ele lê os e-mails do MTB Forecaster na sua caixa de entrada.',
  },
  {
    Icon: IconChartBar,
    title: 'Painel das suas trilhas',
    desc: 'Status de cada trilha, o que mudou desde o último report e os próximos 3 dias, atualizado a cada report novo.',
  },
  {
    Icon: IconMessageCircle,
    title: 'Resumo narrado',
    desc: 'Um recado curto em português, como um amigo avisando antes do pedal. No Muse, chega também em áudio.',
  },
]

// Compatibilidade de e-mail por agente (guias e imprensa de 28/12/2026; os conectores mudam rápido,
// revisar de tempos em tempos). 'sim' = conector oficial; 'talvez' = fontes divergem; 'nao' = só com
// conector de terceiros ou nada.
type Compat = 'sim' | 'talvez' | 'nao'
const PROVEDORES = ['Gmail', 'Outlook / Hotmail', 'iCloud'] as const
const COMPAT: { agente: string; v: [Compat, Compat, Compat] }[] = [
  { agente: 'Claude Duet', v: ['sim', 'talvez', 'nao'] },
  { agente: 'Muse', v: ['sim', 'sim', 'nao'] },
  { agente: 'Dots', v: ['sim', 'talvez', 'sim'] },
  { agente: 'Gemini Agent', v: ['sim', 'nao', 'nao'] },
]
const SELO: Record<Compat, { txt: string; cor: string; fundo: string }> = {
  sim: { txt: 'Sim', cor: '#15803D', fundo: 'rgba(34,197,94,.12)' },
  talvez: { txt: 'Talvez', cor: '#B45309', fundo: 'rgba(245,158,11,.14)' },
  nao: { txt: 'Não', cor: '#9AA093', fundo: 'rgba(0,0,0,.05)' },
}

const ENCAMINHAR = [
  {
    nome: 'Outlook / Hotmail (outlook.com)',
    passos: 'Configurações → E-mail → Regras → Adicionar nova regra. Condição: "De" noreply@mtbforecaster.com.br. Ação: "Encaminhar para" o seu Gmail.',
  },
  {
    nome: 'iCloud (icloud.com/mail)',
    passos: 'Engrenagem → Regras → Adicionar regra. Se a mensagem "é de" noreply@mtbforecaster.com.br, "Encaminhar para" o seu Gmail.',
  },
]

const CARD: React.CSSProperties = {
  background: '#FFFFFF', border: '1px solid rgba(0,0,0,.07)', borderRadius: 18,
  boxShadow: '0 2px 10px rgba(0,0,0,.05)',
}
const SEC: React.CSSProperties = {
  fontFamily: 'var(--font-dm-mono)', fontSize: 10, letterSpacing: '1.5px', color: '#9AA093',
  fontWeight: 500, textTransform: 'uppercase', margin: '0 0 12px',
}

export default function AgentesPage() {
  return (
    <div style={{ minHeight: '100vh', background: '#F5F6F2' }}>
      <style>{`
        .ag-passos { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
        @media (max-width: 640px) { .ag-passos { grid-template-columns: 1fr; } }
      `}</style>

      {/* ── Hero ── */}
      <div style={{ position: 'relative', overflow: 'hidden', background: '#141612', padding: '64px 20px 30px' }}>
        <div aria-hidden style={{
          position: 'absolute', inset: 0, zIndex: 0, pointerEvents: 'none',
          backgroundImage: `url("data:image/svg+xml,${TOPO_SVG}")`, backgroundSize: 'cover', backgroundPosition: 'right center',
        }} />
        <div style={{ position: 'relative', zIndex: 1, maxWidth: 760, margin: '0 auto' }}>
          <span style={{
            display: 'inline-flex', alignItems: 'center', gap: 6,
            fontFamily: 'var(--font-dm-mono)', fontSize: 11, textTransform: 'uppercase', letterSpacing: '.8px',
            color: '#C4B5FD', background: 'rgba(124,58,237,.18)', border: '1px solid rgba(167,139,250,.25)',
            padding: '4px 11px 4px 8px', borderRadius: 999, marginBottom: 14,
          }}>
            <IconSparkles size={13} /> Agentes de IA · Painel de trilhas
          </span>
          <h1 style={{
            fontFamily: 'var(--font-barlow-condensed)', fontWeight: 800, fontSize: 'clamp(32px, 6vw, 50px)',
            textTransform: 'uppercase', color: '#F4F3EF', margin: 0, lineHeight: 0.98,
          }}>
            Seu report vira um painel das suas trilhas
          </h1>
          <p style={{ fontSize: 14.5, color: 'rgba(209,213,219,.8)', lineHeight: 1.65, margin: '14px 0 0', maxWidth: 600 }}>
            Use o seu agente de IA (<strong style={{ color: '#F4F3EF' }}>Claude Duet</strong>,{' '}
            <strong style={{ color: '#F4F3EF' }}>Muse</strong>, <strong style={{ color: '#F4F3EF' }}>Dots</strong> ou{' '}
            <strong style={{ color: '#F4F3EF' }}>Gemini Agent</strong>) para transformar o e-mail das suas trilhas
            num painel sempre atualizado, com um resumo narrado em português.
          </p>
        </div>
      </div>

      <div style={{ maxWidth: 760, margin: '0 auto', padding: '20px 20px 48px' }}>
        {/* Privacidade */}
        <div style={{
          ...CARD, display: 'flex', alignItems: 'flex-start', gap: 12, padding: '14px 16px', marginBottom: 22,
        }}>
          <span style={{
            display: 'inline-flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
            width: 32, height: 32, borderRadius: 10, background: 'rgba(109,116,95,.10)', color: '#6d745f',
          }}>
            <IconLock size={16} />
          </span>
          <p style={{ fontSize: 13, color: '#4A5045', lineHeight: 1.6, margin: 0 }}>
            Tudo roda do seu lado, no seu agente. O MTB Forecaster não acessa seu e-mail nem seus dados pessoais,
            e não tem ligação com essas empresas.
          </p>
        </div>

        <p style={SEC}>Como funciona</p>
        <div className="ag-passos" style={{ marginBottom: 26 }}>
          {PASSOS.map(({ Icon, title, desc }, i) => (
            <div key={title} style={{ ...CARD, padding: '16px 18px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10 }}>
                <span style={{
                  display: 'inline-flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
                  width: 36, height: 36, borderRadius: 11, background: 'rgba(124,58,237,.10)', color: ROXO,
                }}>
                  <Icon size={18} stroke={1.8} />
                </span>
                <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, letterSpacing: '1px', color: '#9AA093' }}>
                  PASSO {i + 1}
                </span>
              </div>
              <h3 style={{
                fontFamily: 'var(--font-barlow-condensed)', fontWeight: 700, fontSize: 19,
                textTransform: 'uppercase', color: '#161914', margin: '0 0 5px', lineHeight: 1.05,
              }}>
                {title}
              </h3>
              <p style={{ fontSize: 13, color: '#6B7066', lineHeight: 1.6, margin: 0 }}>{desc}</p>
            </div>
          ))}
        </div>

        <p style={SEC}>Qual e-mail cada agente lê</p>
        <div style={{ ...CARD, padding: '6px 4px 4px', marginBottom: 12, overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13, minWidth: 340 }}>
            <thead>
              <tr>
                <th style={{ textAlign: 'left', padding: '10px 12px', fontSize: 11, fontWeight: 600, color: '#9AA093' }}>Agente</th>
                {PROVEDORES.map(p => (
                  <th key={p} style={{ textAlign: 'center', padding: '10px 8px', fontSize: 11, fontWeight: 600, color: '#9AA093' }}>{p}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {COMPAT.map(({ agente, v }) => (
                <tr key={agente} style={{ borderTop: '1px solid rgba(0,0,0,.06)' }}>
                  <td style={{ padding: '10px 12px', fontWeight: 700, color: '#161914', whiteSpace: 'nowrap' }}>{agente}</td>
                  {v.map((c, i) => (
                    <td key={i} style={{ textAlign: 'center', padding: '10px 8px' }}>
                      <span style={{
                        display: 'inline-block', minWidth: 52, padding: '3px 9px', borderRadius: 999,
                        fontSize: 11.5, fontWeight: 700, color: SELO[c].cor, background: SELO[c].fundo,
                      }}>
                        {SELO[c].txt}
                      </span>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p style={{ fontSize: 12, color: '#9AA093', margin: '0 2px 16px', lineHeight: 1.6 }}>
          &quot;Talvez&quot;: depende do tipo de conta ou ainda está sendo liberado. Os agentes mudam rápido;
          se o seu não conectar, use o encaminhamento.
        </p>

        <div style={{ ...CARD, padding: '16px 18px', marginBottom: 26 }}>
          <h3 style={{
            fontFamily: 'var(--font-barlow-condensed)', fontWeight: 700, fontSize: 19,
            textTransform: 'uppercase', color: '#161914', margin: '0 0 6px', lineHeight: 1.05,
          }}>
            Usa Outlook ou iCloud? Encaminhe para um Gmail
          </h3>
          <p style={{ fontSize: 13, color: '#6B7066', lineHeight: 1.6, margin: '0 0 12px' }}>
            Crie uma regra que encaminha o report para um Gmail e conecte esse Gmail ao agente. Assim
            funciona com qualquer um dos quatro. O prompt já reconhece o report encaminhado.
          </p>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {ENCAMINHAR.map(e => (
              <div key={e.nome} style={{ background: '#F5F6F2', borderRadius: 12, padding: '11px 13px' }}>
                <div style={{ fontSize: 13, fontWeight: 700, color: '#161914', marginBottom: 3 }}>{e.nome}</div>
                <div style={{ fontSize: 12.5, color: '#4A5045', lineHeight: 1.6 }}>{e.passos}</div>
              </div>
            ))}
          </div>
          <p style={{ fontSize: 12, color: '#9AA093', lineHeight: 1.6, margin: '12px 0 0' }}>
            Conta de trabalho ou escola pode bloquear o encaminhamento automático. Nesse caso, fale com o
            suporte de TI ou use outro agente.
          </p>
        </div>

        <SeletorAgentes />
      </div>
    </div>
  )
}
