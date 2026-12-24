import { IconBrandStrava } from '@tabler/icons-react'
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
