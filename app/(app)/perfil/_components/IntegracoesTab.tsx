import Link from 'next/link'
import { IconBrandStrava, IconSparkles, IconChevronRight } from '@tabler/icons-react'
import { T } from './ui'

const INTEGRACOES = [
  {
    nome: 'Strava',
    sub: 'Segmentos favoritos e histórico de atividades',
    icon: <IconBrandStrava size={22} style={{ color: '#FC4C02' }} />,
    bg: 'rgba(252,76,2,0.10)',
    border: 'rgba(252,76,2,0.20)',
    color: '#FC4C02',
  },
  {
    nome: 'Garmin Connect',
    sub: 'Sincronizar treinos e dados de performance',
    icon: (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
        <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2z" fill="#006BBD"/>
        <path d="M8 12a4 4 0 1 1 8 0 4 4 0 0 1-8 0z" fill="#fff"/>
        <path d="M12 8v4l3 2" stroke="#006BBD" strokeWidth="1.5" strokeLinecap="round"/>
      </svg>
    ),
    bg: 'rgba(0,107,189,0.10)',
    border: 'rgba(0,107,189,0.20)',
    color: '#006BBD',
  },
  {
    nome: 'Zepp / Amazfit',
    sub: 'Monitoramento de saúde e métricas de treino',
    icon: (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
        <rect x="2" y="2" width="20" height="20" rx="6" fill="#00BCD4"/>
        <path d="M7 17L12 7l5 10" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
        <path d="M9 13h6" stroke="#fff" strokeWidth="2" strokeLinecap="round"/>
      </svg>
    ),
    bg: 'rgba(0,188,212,0.10)',
    border: 'rgba(0,188,212,0.20)',
    color: '#00BCD4',
  },
]

export default function IntegracoesTab() {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      {/* Agentes de IA (Duet, Muse, Dots, Gemini): leem o report por e-mail e montam o painel de trilhas */}
      <Link
        href="/agentes"
        style={{
          background: '#FFFFFF', borderRadius: 18, boxShadow: '0 2px 10px rgba(0,0,0,.05)',
          border: '1px solid rgba(124,58,237,.22)', padding: '18px 20px',
          display: 'flex', alignItems: 'center', gap: 16, textDecoration: 'none',
        }}
      >
        <div style={{
          width: 48, height: 48, borderRadius: 14, flexShrink: 0, background: 'rgba(124,58,237,.10)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
        }}>
          <IconSparkles size={22} style={{ color: '#7C3AED' }} />
        </div>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 3 }}>
            <span style={{ fontSize: 14, fontWeight: 700, color: T.text }}>Agentes de IA</span>
            <span style={{
              fontSize: 9, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.5px',
              color: '#7C3AED', background: 'rgba(124,58,237,.12)', padding: '2px 7px', borderRadius: 999,
            }}>
              IA
            </span>
          </div>
          <div style={{ fontSize: 12, color: T.muted, lineHeight: 1.4 }}>Claude Duet, Muse, Dots ou Gemini: o report por e-mail vira um painel das suas trilhas</div>
        </div>
        <span style={{
          display: 'inline-flex', alignItems: 'center', gap: 2,
          fontSize: 10, fontWeight: 800, letterSpacing: '0.8px',
          background: 'rgba(124,58,237,.10)', color: '#7C3AED',
          borderRadius: 20, padding: '4px 6px 4px 10px', whiteSpace: 'nowrap', flexShrink: 0,
        }}>
          CONECTAR <IconChevronRight size={12} />
        </span>
      </Link>

      {INTEGRACOES.map(integ => (
        <div
          key={integ.nome}
          style={{
            background: '#FFFFFF',
            borderRadius: 18, boxShadow: '0 2px 10px rgba(0,0,0,.05)',
            border: '1px solid rgba(0,0,0,.07)',
            padding: '18px 20px',
            display: 'flex',
            alignItems: 'center',
            gap: 16,
            opacity: 0.55,
            cursor: 'not-allowed',
            filter: 'grayscale(0.4)',
          }}
        >
          <div style={{
            width: 48, height: 48, borderRadius: 14, flexShrink: 0,
            background: 'rgba(0,0,0,.05)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
          }}>
            {integ.icon}
          </div>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ fontSize: 14, fontWeight: 700, color: T.text, marginBottom: 3 }}>{integ.nome}</div>
            <div style={{ fontSize: 12, color: T.muted, lineHeight: 1.4 }}>{integ.sub}</div>
          </div>
          <span style={{
            fontSize: 10, fontWeight: 800, letterSpacing: '0.8px',
            background: 'rgba(0,0,0,.06)',
            color: '#9AA093',
            borderRadius: 20, padding: '4px 10px',
            whiteSpace: 'nowrap', flexShrink: 0,
          }}>
            EM BREVE
          </span>
        </div>
      ))}

      <p style={{ fontSize: 12, color: T.muted, padding: '4px 4px 0', lineHeight: 1.7 }}>
        As integrações vão permitir importar atividades, segmentos e métricas de performance diretamente para o MTB Forecaster.
      </p>
    </div>
  )
}
