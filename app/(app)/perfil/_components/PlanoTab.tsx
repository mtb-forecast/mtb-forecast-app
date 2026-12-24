import Link from 'next/link'
import { IconCircleCheck, IconExternalLink, IconRocket } from '@tabler/icons-react'
import { PLANOS } from '@/lib/stripe-config'
import { T, Spinner } from './ui'

export default function PlanoTab({
  isPago, plano, handlePortal, portalLoading,
}: {
  isPago: boolean
  plano: (typeof PLANOS)[keyof typeof PLANOS]
  handlePortal: () => void
  portalLoading: boolean
}) {
  return (
    <div>
      {/* Plan card */}
      <div style={{
        background: isPago
          ? 'linear-gradient(135deg, #1C1F19 0%, #131510 100%)'
          : '#FFFFFF',
        borderRadius: 24,
        border: isPago ? '1px solid rgba(109,116,95,.3)' : '1px solid rgba(0,0,0,.07)',
        padding: '28px 24px', marginBottom: 12, position: 'relative', overflow: 'hidden',
      }}>
        {isPago && (
          <div style={{ position: 'absolute', top: -40, right: -40, width: 160, height: 160, borderRadius: '50%', background: 'radial-gradient(circle, rgba(109,116,95,0.08) 0%, transparent 70%)', pointerEvents: 'none' }} />
        )}

        <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', marginBottom: 20 }}>
          <div>
            <div style={{ fontSize: 11, fontWeight: 700, color: isPago ? '#6d745f' : T.muted, textTransform: 'uppercase', letterSpacing: '1.5px', marginBottom: 6 }}>
              {isPago ? '⭐ Plano atual' : 'Plano atual'}
            </div>
            <div style={{ fontSize: 28, fontWeight: 900, color: isPago ? '#F4F3EF' : '#1A1D18', letterSpacing: '-0.04em' }}>{plano.nome.toUpperCase()}</div>
          </div>
          {isPago && (
            <div style={{ textAlign: 'right' }}>
              <div style={{ fontSize: 24, fontWeight: 800, color: '#6d745f', letterSpacing: '-0.03em' }}>R${plano.preco}</div>
              <div style={{ fontSize: 12, color: '#9AA093' }}>/mês</div>
            </div>
          )}
        </div>

        <p style={{ fontSize: 13, color: isPago ? '#9AA093' : T.muted, margin: '0 0 20px', lineHeight: 1.6 }}>{plano.descricao}</p>

        <div style={{ marginBottom: 24 }}>
          {plano.features.map(f => (
            <div key={f} style={{ display: 'flex', alignItems: 'flex-start', gap: 10, padding: '5px 0' }}>
              <IconCircleCheck size={16} style={{ color: isPago ? '#6d745f' : '#4ade80', flexShrink: 0, marginTop: 1 }} />
              <span style={{ fontSize: 13, color: isPago ? '#9AA093' : T.muted, lineHeight: 1.5 }}>{f}</span>
            </div>
          ))}
        </div>

        {isPago ? (
          <button onClick={handlePortal} disabled={portalLoading}
            style={{
              display: 'inline-flex', alignItems: 'center', gap: 8,
              background: 'rgba(244,243,239,.08)', color: '#F4F3EF',
              border: '1px solid rgba(244,243,239,.15)', borderRadius: 12,
              padding: '11px 20px', fontSize: 13, fontWeight: 600,
              cursor: portalLoading ? 'not-allowed' : 'pointer',
            }}>
            {portalLoading ? <Spinner size={13} /> : <IconExternalLink size={15} />}
            Gerenciar assinatura
          </button>
        ) : (
          <Link href="/planos" style={{
            display: 'inline-flex', alignItems: 'center', gap: 8,
            background: '#6d745f', color: '#fff',
            borderRadius: 12, padding: '13px 24px',
            fontSize: 14, fontWeight: 800, textDecoration: 'none',
            boxShadow: '0 4px 20px rgba(109,116,95,0.25)',
          }}>
            <IconRocket size={16} />
            Fazer upgrade
          </Link>
        )}
      </div>

      {/* Other plans teaser */}
      {!isPago && (
        <div style={{ background: T.card, borderRadius: 20, border: `1px solid ${T.border}`, padding: '20px 24px' }}>
          <p style={{ fontSize: 13, fontWeight: 700, color: T.text, margin: '0 0 14px' }}>Com o upgrade você ganha:</p>
          {['Escolha o horário do report', 'Integração com Strava', 'Histórico de condições'].map(item => (
            <div key={item} style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '5px 0' }}>
              <IconCircleCheck size={15} style={{ color: T.primary, flexShrink: 0 }} />
              <span style={{ fontSize: 13, color: T.muted }}>{item}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
