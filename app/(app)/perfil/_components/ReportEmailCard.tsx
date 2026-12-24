'use client'

import { IconMail, IconMailOff, IconClock } from '@tabler/icons-react'
import { REPORT_SCHEDULE } from '@/lib/schedule'
import { T, Spinner } from './ui'

// Report por e-mail na aba Conta (a antiga aba Alertas saiu em 24/12/2026).
// Ligado por padrão para todos; botão explícito para desligar/religar que salva na hora.
// Não há escolha de dias/horários: o report sai em toda rodada do pipeline, e o card só
// informa quando (REPORT_SCHEDULE espelha os horários do cron-job.org).

const DIAS_EXTENSO: Record<string, string> = {
  'Seg–Dom': 'todos os dias',
  'Sex–Dom': 'sexta a domingo',
  'Sex–Sáb': 'sexta e sábado',
}

export default function ReportEmailCard({ email, receberEmail, emailToggleSaving, handleReceberEmail }: {
  email: string
  receberEmail: boolean
  emailToggleSaving: boolean
  handleReceberEmail: (v: boolean) => void
}) {
  return (
    <div id="report" style={{ background: '#FFFFFF', border: '1px solid rgba(0,0,0,.07)', borderRadius: 18, boxShadow: '0 2px 10px rgba(0,0,0,.05)', padding: '20px', marginBottom: 12 }}>
      <p style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, letterSpacing: '1.5px', color: '#9AA093', fontWeight: 500, textTransform: 'uppercase', margin: '0 0 16px' }}>
        Report por e-mail
      </p>

      <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
        <div style={{
          width: 40, height: 40, borderRadius: 12, flexShrink: 0,
          background: receberEmail ? 'rgba(109,116,95,.1)' : 'rgba(0,0,0,.05)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
        }}>
          {receberEmail
            ? <IconMail size={18} style={{ color: T.primary }} />
            : <IconMailOff size={18} style={{ color: T.muted }} />}
        </div>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 3 }}>
            <span style={{ fontSize: 14, fontWeight: 600, color: T.text }}>Condição das suas trilhas</span>
            <span style={{
              fontSize: 9, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.5px',
              color: receberEmail ? '#15803D' : T.muted,
              background: receberEmail ? 'rgba(34,197,94,.12)' : 'rgba(0,0,0,.06)',
              padding: '2px 7px', borderRadius: 999,
            }}>
              {receberEmail ? 'Ativo' : 'Desativado'}
            </span>
          </div>
          <span style={{ fontSize: 12, color: T.muted, overflowWrap: 'anywhere' }}>
            {receberEmail
              ? (email ? <>Chega em <strong style={{ color: T.text }}>{email}</strong></> : 'Chega no seu e-mail de cadastro')
              : 'Você não está recebendo o report das suas trilhas monitoradas.'}
          </span>
        </div>
      </div>

      {/* Quando chega — horários das rodadas do pipeline */}
      <div style={{ marginTop: 14, background: '#F8F9F5', border: '1px solid rgba(0,0,0,.06)', borderRadius: 12, padding: '12px 14px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 10 }}>
          <span style={{ display: 'inline-flex', color: T.primary }}><IconClock size={14} /></span>
          <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, letterSpacing: '1px', color: '#6B7066', textTransform: 'uppercase' }}>
            Quando chega (horário de Brasília)
          </span>
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(120px, 1fr))', gap: 6 }}>
          {REPORT_SCHEDULE.map(s => (
            <div key={s.hora} style={{
              background: '#FFFFFF', border: '1px solid rgba(0,0,0,.06)', borderRadius: 10, padding: '8px 10px',
            }}>
              <div style={{ fontFamily: 'var(--font-barlow-condensed)', fontSize: 20, fontWeight: 700, color: T.text, lineHeight: 1 }}>
                {s.hora}
              </div>
              <div style={{ fontSize: 11, color: T.muted, marginTop: 3 }}>{DIAS_EXTENSO[s.dias] ?? s.dias}</div>
            </div>
          ))}
        </div>
        <p style={{ fontSize: 11, color: T.dim, margin: '10px 0 0', lineHeight: 1.6 }}>
          Sai depois de cada rodada completa, que recalcula o solo, só com as trilhas que você monitora.
          A previsão do tempo no app é atualizada de hora em hora.
        </p>
      </div>

      {/* Botão explícito de desligar/religar — salva na hora */}
      <button
        type="button"
        onClick={() => handleReceberEmail(!receberEmail)}
        disabled={emailToggleSaving}
        style={{
          width: '100%', marginTop: 12, padding: '12px', borderRadius: 12,
          fontSize: 14, fontWeight: 700, cursor: emailToggleSaving ? 'not-allowed' : 'pointer',
          display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8,
          ...(receberEmail
            ? { background: '#fff', color: '#DC2626', border: '1px solid rgba(220,38,38,.35)' }
            : { background: '#6d745f', color: '#fff', border: '1px solid #6d745f' }),
        }}
      >
        {emailToggleSaving
          ? <><Spinner size={14} /> Salvando…</>
          : receberEmail
            ? <><IconMailOff size={16} /> Desativar report por e-mail</>
            : <><IconMail size={16} /> Reativar report por e-mail</>}
      </button>
    </div>
  )
}
