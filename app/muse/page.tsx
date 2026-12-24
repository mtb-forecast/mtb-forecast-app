import Link from 'next/link'
import { IconBolt, IconMail, IconChartBar, IconMicrophone, IconSparkles } from '@tabler/icons-react'
import MusePromptBox from '@/components/MusePromptBox'

export const metadata = {
  title: 'Conecte o Muse ao seu report | MTB Forecaster',
  description: 'Transforme o e-mail de report do MTB Forecaster num dashboard pessoal com resumo em áudio, usando o Muse (agente de IA da Meta).',
}

const PROMPT_MUSE = `Quero criar um espaço sobre MTB, só com o painel de trilhas.

Conecte meu Gmail e leia os e-mails do MTB Forecaster (noreply@mtbforecaster.com.br). Cada e-mail traz uma ficha por trilha com rótulos fixos — use esses campos: Status (Liberado / Com alerta / Melhor esperar / Trilha fechada), Solo agora, Solo bom, Chuva últimas 48h, Última chuva, Chuva prevista 24h, Rajada máxima prevista 24h, Alertas, Status dos riders e Próximos dias. Mostre cada trilha com esses dados, as liberadas primeiro.

No topo do painel, deixe sempre o áudio do último report, com botão para ouvir, e logo abaixo o link www.mtbforecaster.com.br (site oficial do MTB Forecaster).

Atualize o painel a cada 1 hora com o report mais recente e me avise no chat quando chegar um report novo, resumindo quais trilhas estão liberadas, quais é melhor esperar e como proceder.

Envie o resumo também em áudio, como uma mensagem de voz em português narrando o resumo, junto com o texto para eu conferir os detalhes.`

const PASSOS = [
  {
    icon: <IconMail size={22} color="#F4F3EF" stroke={1.8} />,
    title: '1. Ative o report por e-mail',
    desc: (
      <>
        No seu <Link href="/perfil" style={{ color: '#F4F3EF', fontWeight: 700 }}>perfil</Link>, em
        Notificações, ative o &quot;Report diário por e-mail&quot; das suas trilhas favoritas.
      </>
    ),
  },
  {
    icon: <IconSparkles size={22} color="#F4F3EF" stroke={1.8} />,
    title: '2. Cole o prompt no Muse',
    desc: 'Abra o Muse (app, muse.ai ou WhatsApp) e cole o prompt abaixo — ele vai conectar ao seu Gmail e ler os e-mails do MTB Forecaster.',
  },
  {
    icon: <IconChartBar size={22} color="#F4F3EF" stroke={1.8} />,
    title: '3. Pronto: painel sempre atualizado',
    desc: 'O Muse monta um painel só com suas trilhas, atualizado a cada report novo, e te avisa no chat quando chegar um.',
  },
  {
    icon: <IconMicrophone size={22} color="#F4F3EF" stroke={1.8} />,
    title: '4. Resumo também em áudio',
    desc: 'Além do texto, o Muse manda um resumo falado em português, tipo um recado rápido antes de pedalar.',
  },
]

export default function MusePage() {
  return (
    <div style={{ position: 'relative', minHeight: '100vh', background: '#0E0F0D' }}>
      <div style={{ position: 'relative', zIndex: 1 }}>
        <nav style={{
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          padding: '20px 48px', borderBottom: '1px solid rgba(244,243,239,.07)',
        }}>
          <Link href="/" style={{ display: 'flex', alignItems: 'center', gap: 10, textDecoration: 'none' }}>
            <span style={{
              width: 26, height: 26, borderRadius: 6, background: '#F4F3EF',
              display: 'inline-flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
            }}>
              <IconBolt size={16} stroke={2.4} color="#0E0F0D" />
            </span>
            <span style={{
              fontFamily: 'var(--font-barlow-condensed)', fontWeight: 800,
              textTransform: 'uppercase', letterSpacing: '1px', color: '#F4F3EF', fontSize: 16,
            }}>
              MTB Forecaster
            </span>
          </Link>
          <Link href="/perfil" style={{
            fontFamily: 'var(--font-dm-sans)', fontSize: 14, color: '#9AA093', textDecoration: 'none',
          }}>
            Meu perfil
          </Link>
        </nav>

        <section style={{ padding: '64px 48px 24px', maxWidth: 820, margin: '0 auto' }}>
          <span style={{
            display: 'inline-block', fontFamily: 'var(--font-dm-mono)', fontSize: 11,
            textTransform: 'uppercase', letterSpacing: 1.5, color: '#A78BFA',
            background: 'rgba(124,58,237,.18)', padding: '4px 10px', borderRadius: 999,
            marginBottom: 18,
          }}>
            Novo — integração com Muse (Meta AI)
          </span>
          <h1 style={{
            fontFamily: 'var(--font-barlow-condensed)', fontWeight: 800,
            fontSize: 'clamp(32px, 5vw, 52px)', textTransform: 'uppercase',
            color: '#F4F3EF', margin: '0 0 16px', lineHeight: 1.05,
          }}>
            Seu report virou um painel — e uma mensagem de voz
          </h1>
          <p style={{
            fontFamily: 'var(--font-dm-sans)', fontSize: 16, color: '#9AA093',
            lineHeight: 1.7, margin: '0 0 8px', maxWidth: 620,
          }}>
            O MTB Forecaster já te manda o report das suas trilhas favoritas por e-mail. Agora,
            com o <strong style={{ color: '#F4F3EF' }}>Muse</strong> — o agente de IA pessoal da Meta —
            você pode transformar esse e-mail num painel sempre atualizado, com resumo falado em
            português toda vez que chegar um report novo.
          </p>
          <p style={{ fontFamily: 'var(--font-dm-sans)', fontSize: 13, color: '#6d745f', margin: 0 }}>
            Isso roda inteiramente do seu lado, no seu Muse — o MTB Forecaster não acessa seu Gmail
            nem seus dados pessoais.
          </p>
        </section>

        <section style={{ padding: '32px 48px', maxWidth: 820, margin: '0 auto' }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 16, marginBottom: 40 }}>
            {PASSOS.map(p => (
              <div key={p.title} style={{
                background: '#171914', border: '1px solid rgba(109,116,95,.28)',
                borderRadius: 16, padding: 24,
              }}>
                <span style={{
                  display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
                  width: 40, height: 40, background: 'rgba(244,243,239,.08)', borderRadius: 12,
                  marginBottom: 14,
                }}>
                  {p.icon}
                </span>
                <h3 style={{
                  fontFamily: 'var(--font-barlow-condensed)', fontWeight: 700, fontSize: 17,
                  textTransform: 'uppercase', color: '#F4F3EF', margin: '0 0 6px',
                }}>
                  {p.title}
                </h3>
                <p style={{ fontFamily: 'var(--font-dm-sans)', fontSize: 13, color: '#9AA093', lineHeight: 1.6, margin: 0 }}>
                  {p.desc}
                </p>
              </div>
            ))}
          </div>

          <h2 style={{
            fontFamily: 'var(--font-barlow-condensed)', fontWeight: 700, fontSize: 20,
            textTransform: 'uppercase', color: '#F4F3EF', margin: '0 0 14px',
          }}>
            O prompt pronto
          </h2>
          <MusePromptBox prompt={PROMPT_MUSE} />
          <p style={{ fontFamily: 'var(--font-dm-sans)', fontSize: 12, color: '#6d745f', margin: '14px 0 0', lineHeight: 1.6 }}>
            Cole exatamente assim no Muse. Ele mesmo vai pedir a autorização de acesso ao seu Gmail
            na hora de conectar.
          </p>
        </section>

        <footer style={{
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          flexWrap: 'wrap', gap: 12, padding: '28px 48px',
          borderTop: '1px solid rgba(244,243,239,.07)',
        }}>
          <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 13, color: '#9AA093' }}>
            © 2026 MTB Forecaster
          </span>
          <Link href="/" style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 13, color: '#9AA093' }}>
            mtbforecaster.com.br
          </Link>
        </footer>
      </div>
    </div>
  )
}
