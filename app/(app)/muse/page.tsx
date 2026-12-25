import Link from 'next/link'
import { IconMail, IconChartBar, IconMicrophone, IconSparkles, IconLock } from '@tabler/icons-react'
import MusePromptBox from '@/components/MusePromptBox'

export const metadata = {
  title: 'Conecte o Muse ao seu report | MTB Forecaster',
  description: 'Transforme o e-mail de report do MTB Forecaster num dashboard pessoal com resumo em áudio, usando o Muse (agente de IA da Meta).',
}

// Dentro do grupo (app) desde 24/12/2026: ganha o BackButton e segue o padrão das
// páginas do app (hero escuro com curvas de nível + cartões brancos).

const TOPO_SVG = `
<svg xmlns='http://www.w3.org/2000/svg' width='900' height='500' viewBox='0 0 900 500'>
  <g fill='none' stroke='%236d745f' stroke-opacity='0.18' stroke-width='1.3'>
    <path d='M700,60 C820,50 900,140 900,250 C900,360 830,440 720,455 C610,470 520,420 500,320 C480,220 540,120 630,80 C660,67 680,63 700,60 Z'/>
    <path d='M700,10 C860,0 950,120 950,250 C950,380 850,470 720,490 C590,510 470,440 445,320 C420,200 500,90 620,40 C650,25 675,15 700,10 Z'/>
    <path d='M700,-40 C900,-55 1000,100 1000,250 C1000,400 870,500 720,525 C570,550 420,460 390,320 C360,180 460,55 610,0 C640,-13 670,-35 700,-40 Z'/>
  </g>
</svg>
`.replace(/\s+/g, ' ').trim()

const PROMPT_MUSE = `Quero criar um espaço sobre MTB, só com o painel de trilhas.

Conecte meu Gmail e leia os e-mails do MTB Forecaster (noreply@mtbforecaster.com.br). Cada e-mail traz uma ficha por trilha com rótulos fixos — use esses campos: Status (Liberado / Com alerta / Melhor esperar / Trilha fechada), Solo agora, Solo bom, Chuva de ontem e hoje, Última chuva, Chuva prevista 24h, Rajada máxima prevista 24h, Alertas, Status dos riders e Próximos dias. Mostre cada trilha com esses dados, as liberadas primeiro.

No topo do painel, deixe sempre o áudio do último report, com botão para ouvir, e logo abaixo o link www.mtbforecaster.com.br (site oficial do MTB Forecaster).

Atualize o painel a cada 1 hora com o report mais recente e me avise no chat quando chegar um report novo, resumindo quais trilhas estão liberadas, quais é melhor esperar e como proceder.

Envie o resumo também em áudio, como uma mensagem de voz em português narrando o resumo, junto com o texto para eu conferir os detalhes.`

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
    title: 'Cole o prompt no Muse',
    desc: 'Abra o Muse (app, muse.ai ou WhatsApp) e cole o prompt abaixo — ele conecta ao seu Gmail e lê os e-mails do MTB Forecaster.',
  },
  {
    Icon: IconChartBar,
    title: 'Painel sempre atualizado',
    desc: 'O Muse monta um painel só com suas trilhas, atualizado a cada report novo, e te avisa no chat quando chegar um.',
  },
  {
    Icon: IconMicrophone,
    title: 'Resumo em áudio',
    desc: 'Além do texto, o Muse manda um resumo falado em português, tipo um recado rápido antes de pedalar.',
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

export default function MusePage() {
  return (
    <div style={{ minHeight: '100vh', background: '#F5F6F2' }}>
      <style>{`
        .muse-passos { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
        @media (max-width: 640px) { .muse-passos { grid-template-columns: 1fr; } }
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
            <IconSparkles size={13} /> Integração · Muse (Meta AI)
          </span>
          <h1 style={{
            fontFamily: 'var(--font-barlow-condensed)', fontWeight: 800, fontSize: 'clamp(32px, 6vw, 50px)',
            textTransform: 'uppercase', color: '#F4F3EF', margin: 0, lineHeight: 0.98,
          }}>
            Seu report vira um painel e uma mensagem de voz
          </h1>
          <p style={{ fontSize: 14.5, color: 'rgba(209,213,219,.8)', lineHeight: 1.65, margin: '14px 0 0', maxWidth: 600 }}>
            Com o <strong style={{ color: '#F4F3EF' }}>Muse</strong>, o agente de IA pessoal da Meta, o e-mail
            das suas trilhas vira um painel sempre atualizado, com resumo falado em português a cada report novo.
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
            Tudo roda do seu lado, no seu Muse — o MTB Forecaster não acessa seu Gmail nem seus dados pessoais.
          </p>
        </div>

        <p style={SEC}>Como funciona</p>
        <div className="muse-passos" style={{ marginBottom: 26 }}>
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

        <p style={SEC}>O prompt pronto</p>
        <MusePromptBox prompt={PROMPT_MUSE} />
        <p style={{ fontSize: 12, color: '#9AA093', margin: '12px 2px 0', lineHeight: 1.6 }}>
          Cole exatamente assim no Muse. Ele mesmo pede a autorização de acesso ao seu Gmail na hora de conectar.
        </p>
      </div>
    </div>
  )
}
