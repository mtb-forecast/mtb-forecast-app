import Link from 'next/link'
import { IconMail, IconSparkles, IconChevronRight } from '@tabler/icons-react'
import { REPORT_SCHEDULE } from '@/lib/schedule'
import { T, DIAS_SEMANA, Spinner, Toggle, ProfileSection } from './ui'

export default function AlertasTab({
  email, alertsSaving, alertsSaved, notifDias, notifHorarios, handleToggleDia, handleToggleHorario, handleSaveAlertas, isAlertasDirty,
}: {
  email: string
  alertsSaving: boolean
  alertsSaved: boolean
  notifDias: number[]
  notifHorarios: string[]
  handleToggleDia: (dia: number) => void
  handleToggleHorario: (hora: string) => void
  handleSaveAlertas: () => void
  isAlertasDirty: boolean
}) {
  // O report é obrigatório para todos (24/12/2026): não há toggle, só a escolha de
  // dias e janelas, com pelo menos um de cada.
  const semEscolha = notifDias.length === 0 || notifHorarios.length === 0
  return (
    <div>
      <ProfileSection title="Notificações">
        <div style={{ display: 'flex', alignItems: 'center', gap: 14, padding: '16px 0' }}>
          <div style={{
            width: 40, height: 40, borderRadius: 12, background: 'rgba(109,116,95,.1)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
          }}>
            <IconMail size={18} style={{ color: T.primary }} />
          </div>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 3 }}>
              <span style={{ fontSize: 14, fontWeight: 600, color: T.text }}>Report por e-mail</span>
              <span style={{
                fontSize: 9, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.5px',
                color: T.primary, background: 'rgba(109,116,95,.12)', padding: '2px 7px', borderRadius: 999,
              }}>
                Incluso
              </span>
            </div>
            <span style={{ fontSize: 12, color: T.muted, overflowWrap: 'anywhere' }}>
              Condição das suas trilhas monitoradas{email ? <> em <strong style={{ color: T.text }}>{email}</strong></> : null}
            </span>
          </div>
        </div>

        <div style={{ background: '#F8F9F5', borderRadius: 12, padding: '14px 16px', marginBottom: 16, border: '1px solid rgba(0,0,0,.06)' }}>
          <p style={{ fontSize: 12, color: T.muted, margin: 0, lineHeight: 1.7 }}>
            <span style={{ color: T.text, fontWeight: 600 }}>Horários (BRT):</span><br />
            {REPORT_SCHEDULE.map((s, i) => (
              <span key={s.hora}>
                {s.dias} às <strong style={{ color: T.text }}>{s.hora}</strong>
                {i < REPORT_SCHEDULE.length - 1 ? ' · ' : ''}
              </span>
            ))}
          </p>
        </div>

        <Link href="/muse" style={{
          display: 'flex', alignItems: 'center', gap: 12, textDecoration: 'none',
          background: 'rgba(124,58,237,.06)', border: '1px solid rgba(124,58,237,.25)',
          borderRadius: 12, padding: '14px 16px',
        }}>
          <div style={{
            width: 36, height: 36, borderRadius: 10, flexShrink: 0,
            background: 'rgba(124,58,237,.15)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
          }}>
            <IconSparkles size={17} style={{ color: '#7C3AED' }} />
          </div>
          <div style={{ flex: 1 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <span style={{ fontSize: 13, fontWeight: 700, color: T.text }}>Novo: conecte o Muse</span>
              <span style={{
                fontSize: 9, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.5px',
                color: '#7C3AED', background: 'rgba(124,58,237,.15)', padding: '2px 7px', borderRadius: 999,
              }}>
                IA
              </span>
            </div>
            <span style={{ fontSize: 12, color: T.muted }}>
              Transforme esse report num painel com resumo em áudio
            </span>
          </div>
          <IconChevronRight size={16} style={{ color: T.muted, flexShrink: 0 }} />
        </Link>
      </ProfileSection>

      {/* ── Preferências de dia/horário do report por e-mail ── */}
      <ProfileSection title="Quando você quer receber">
        <div style={{ padding: '16px 0' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
            <span style={{ fontSize: 12, fontWeight: 600, color: T.muted, textTransform: 'uppercase', letterSpacing: '0.5px' }}>Dias da semana</span>
          </div>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 20 }}>
            {DIAS_SEMANA.map(d => {
              const ativo = notifDias.includes(d.value)
              return (
                <button key={d.value} type="button" disabled={alertsSaving}
                  onClick={() => handleToggleDia(d.value)}
                  style={{
                    width: 44, height: 36, borderRadius: 10,
                    border: `1px solid ${ativo ? T.primary : T.border}`,
                    background: ativo ? T.primary : '#fff',
                    color: ativo ? '#fff' : T.muted,
                    fontSize: 12, fontWeight: 700, cursor: alertsSaving ? 'not-allowed' : 'pointer',
                    transition: 'background 0.15s, border-color 0.15s',
                  }}>
                  {d.label}
                </button>
              )
            })}
          </div>

          <span style={{ fontSize: 12, fontWeight: 600, color: T.muted, textTransform: 'uppercase', letterSpacing: '0.5px' }}>Janelas de envio (BRT)</span>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 12 }}>
            {REPORT_SCHEDULE.map(s => {
              const ativo = notifHorarios.includes(s.hora)
              return (
                <button key={s.hora} type="button" disabled={alertsSaving}
                  onClick={() => handleToggleHorario(s.hora)}
                  style={{
                    padding: '9px 16px', borderRadius: 10,
                    border: `1px solid ${ativo ? T.primary : T.border}`,
                    background: ativo ? T.primary : '#fff',
                    color: ativo ? '#fff' : T.muted,
                    fontSize: 13, fontWeight: 700, cursor: alertsSaving ? 'not-allowed' : 'pointer',
                    transition: 'background 0.15s, border-color 0.15s',
                  }}>
                  {s.hora}
                </button>
              )
            })}
          </div>
          <p style={{ fontSize: 11, color: T.dim, marginTop: 14, lineHeight: 1.6 }}>
            O sistema só gera reports nessas janelas — fora delas você não recebe nada mesmo com o dia/horário marcado.
          </p>

          {semEscolha && (
            <p style={{ fontSize: 11, color: '#d97706', marginTop: 8, lineHeight: 1.6 }}>
              Marque pelo menos um {notifDias.length === 0 ? 'dia' : 'horário'} — o report é obrigatório, só dá pra escolher quando ele chega.
            </p>
          )}

          <button
            type="button"
            onClick={handleSaveAlertas}
            disabled={alertsSaving || !isAlertasDirty || semEscolha}
            style={{
              marginTop: 16, width: '100%',
              background: alertsSaved ? '#22C55E' : (alertsSaving || !isAlertasDirty || semEscolha) ? 'rgba(0,0,0,.06)' : '#6d745f',
              color: (alertsSaving || !isAlertasDirty || semEscolha) ? '#9AA093' : '#fff',
              border: 'none', borderRadius: 12, padding: '13px',
              fontSize: 14, fontWeight: 700, cursor: (alertsSaving || !isAlertasDirty || semEscolha) ? 'not-allowed' : 'pointer',
              transition: 'background 0.2s',
              display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8,
            }}
          >
            {alertsSaving && <Spinner size={14} />}
            {alertsSaved ? '✓ Salvo!' : alertsSaving ? 'Salvando…' : isAlertasDirty ? 'Salvar preferências' : 'Nada para salvar'}
          </button>
        </div>
      </ProfileSection>

    </div>
  )
}
