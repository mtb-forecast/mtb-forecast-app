'use client'

import { useState } from 'react'
import { IconMail, IconMailOff, IconChevronDown } from '@tabler/icons-react'
import { REPORT_SCHEDULE } from '@/lib/schedule'
import { T, DIAS_SEMANA, Spinner } from './ui'

// Report por e-mail na aba Conta (a antiga aba Alertas saiu em 24/12/2026).
// Ligado por padrão para todos; botão explícito para desligar/religar que salva na hora.
// Dias e janelas ficam recolhidos — ligado, exigem pelo menos 1 de cada.
export default function ReportEmailCard({
  email, receberEmail, emailToggleSaving, handleReceberEmail,
  alertsSaving, alertsSaved, notifDias, notifHorarios, handleToggleDia, handleToggleHorario, handleSaveAlertas, isAlertasDirty,
}: {
  email: string
  receberEmail: boolean
  emailToggleSaving: boolean
  handleReceberEmail: (v: boolean) => void
  alertsSaving: boolean
  alertsSaved: boolean
  notifDias: number[]
  notifHorarios: string[]
  handleToggleDia: (dia: number) => void
  handleToggleHorario: (hora: string) => void
  handleSaveAlertas: () => void
  isAlertasDirty: boolean
}) {
  const [prefsAbertas, setPrefsAbertas] = useState(false)
  const semEscolha = notifDias.length === 0 || notifHorarios.length === 0
  const todosDias = notifDias.length === DIAS_SEMANA.length
  const todasJanelas = notifHorarios.length === REPORT_SCHEDULE.length
  const resumoPrefs = todosDias && todasJanelas
    ? 'Todos os dias, em todas as janelas'
    : `${todosDias ? 'Todos os dias' : `${notifDias.length} dia${notifDias.length !== 1 ? 's' : ''}`} · ${todasJanelas ? 'todas as janelas' : notifHorarios.slice().sort().join(', ') || 'nenhuma janela'}`

  const bloqueado = alertsSaving || !isAlertasDirty || semEscolha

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
              ? <>{email && <>Chega em <strong style={{ color: T.text }}>{email}</strong> · </>}{resumoPrefs}</>
              : 'Você não está recebendo o report das suas trilhas monitoradas.'}
          </span>
        </div>
      </div>

      {/* Dias e janelas — recolhido */}
      {receberEmail && (
        <div style={{ marginTop: 14, border: '1px solid rgba(0,0,0,.07)', borderRadius: 12, overflow: 'hidden' }}>
          <button
            type="button"
            onClick={() => setPrefsAbertas(v => !v)}
            aria-expanded={prefsAbertas}
            style={{
              width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8,
              background: '#F8F9F5', border: 'none', padding: '11px 14px', cursor: 'pointer',
              fontSize: 13, fontWeight: 600, color: T.text,
            }}
          >
            Escolher dias e horários
            <span style={{ display: 'inline-flex', color: T.muted, transform: prefsAbertas ? 'rotate(180deg)' : 'none', transition: 'transform .15s' }}>
              <IconChevronDown size={16} />
            </span>
          </button>

          {prefsAbertas && (
            <div style={{ padding: '14px' }}>
              <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, letterSpacing: '1px', color: '#9AA093', textTransform: 'uppercase' }}>Dias da semana</span>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', margin: '10px 0 16px' }}>
                {DIAS_SEMANA.map(d => {
                  const ativo = notifDias.includes(d.value)
                  return (
                    <button key={d.value} type="button" disabled={alertsSaving} aria-pressed={ativo}
                      onClick={() => handleToggleDia(d.value)}
                      style={{
                        minWidth: 42, height: 34, padding: '0 8px', borderRadius: 10,
                        border: `1px solid ${ativo ? T.primary : T.border}`,
                        background: ativo ? T.primary : '#fff', color: ativo ? '#fff' : T.muted,
                        fontSize: 12, fontWeight: 700, cursor: alertsSaving ? 'not-allowed' : 'pointer',
                      }}>
                      {d.label}
                    </button>
                  )
                })}
              </div>

              <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, letterSpacing: '1px', color: '#9AA093', textTransform: 'uppercase' }}>Janelas de envio (BRT)</span>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 10 }}>
                {REPORT_SCHEDULE.map(s => {
                  const ativo = notifHorarios.includes(s.hora)
                  return (
                    <button key={s.hora} type="button" disabled={alertsSaving} aria-pressed={ativo}
                      onClick={() => handleToggleHorario(s.hora)}
                      title={s.dias}
                      style={{
                        padding: '8px 14px', borderRadius: 10,
                        border: `1px solid ${ativo ? T.primary : T.border}`,
                        background: ativo ? T.primary : '#fff', color: ativo ? '#fff' : T.muted,
                        fontSize: 13, fontWeight: 700, cursor: alertsSaving ? 'not-allowed' : 'pointer',
                      }}>
                      {s.hora}
                    </button>
                  )
                })}
              </div>
              <p style={{ fontSize: 11, color: T.dim, margin: '10px 0 0', lineHeight: 1.6 }}>
                {REPORT_SCHEDULE.map(s => `${s.hora}: ${s.dias}`).join(' · ')}
              </p>

              {semEscolha && (
                <p style={{ fontSize: 11, color: '#d97706', margin: '8px 0 0', lineHeight: 1.6 }}>
                  Marque pelo menos um {notifDias.length === 0 ? 'dia' : 'horário'}. Para parar de receber, use “Desativar report por e-mail”.
                </p>
              )}

              <button
                type="button"
                onClick={handleSaveAlertas}
                disabled={bloqueado}
                style={{
                  marginTop: 14, width: '100%', border: 'none', borderRadius: 12, padding: '12px',
                  background: alertsSaved ? '#22C55E' : bloqueado ? 'rgba(0,0,0,.06)' : '#6d745f',
                  color: bloqueado && !alertsSaved ? '#9AA093' : '#fff',
                  fontSize: 14, fontWeight: 700, cursor: bloqueado ? 'not-allowed' : 'pointer',
                  display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8,
                }}
              >
                {alertsSaving && <Spinner size={14} />}
                {alertsSaved ? '✓ Salvo!' : alertsSaving ? 'Salvando…' : isAlertasDirty ? 'Salvar dias e horários' : 'Nada para salvar'}
              </button>
            </div>
          )}
        </div>
      )}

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
