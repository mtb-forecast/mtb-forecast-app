// Envio de e-mail com reserva (server-only: usa env vars). Todo e-mail do app passa por aqui:
// a rota /api/send-email (report, status do check de APIs…) e as notificações (seleção,
// trilha aprovada), que até 26/12/2026 chamavam o Resend direto, sem reserva.
//
// Provedor principal: Resend. No primeiro erro dele (cota 429, 5xx, sem resposta, chave
// inválida 401/403…) o mesmo e-mail vai pelo Brevo (25/12/2026: o Resend bateu o limite
// diário e 34 usuários ficaram sem o report). Só 400/422 (e-mail ou conteúdo inválido) não
// vão para o Brevo: falhariam igual. Sem BREVO_API_KEY, devolve o erro do Resend.
//
// Pegadinha (25/12/2026): no limite, o Resend às vezes ACEITA o envio (200 + id) e descarta o
// e-mail depois ("failed"). Toda resposta traz `x-resend-daily-quota` com o uso do dia (conta
// destinatários); se ele passar do limite, o mesmo e-mail vai também pelo Brevo. Pode duplicar
// para algum destinatário, mas não some.
import { logApiUsage } from '@/lib/api-usage-log'

export const RESEND_LIMITE_DIA = Number(process.env.RESEND_LIMITE_DIA) || 200

const REMETENTE_NOME = 'MTB Forecaster'
const REMETENTE_EMAIL = 'noreply@mtbforecaster.com.br'

export type Email = { to: string[]; subject: string; html: string; text?: string }
type Envio = { ok: true; id: string; usoDia?: number } | { ok: false; status: number; erro: string }
export type ResultadoEmail =
  | { ok: true; id: string; provedor: 'resend' | 'brevo'; aviso?: string }
  | { ok: false; status: number; erro: string }

async function enviarResend(email: Email, chave: string): Promise<Envio> {
  try {
    const res = await fetch('https://api.resend.com/emails', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${chave}` },
      body: JSON.stringify({
        from: `${REMETENTE_NOME} <${REMETENTE_EMAIL}>`,
        to: email.to,
        subject: email.subject,
        html: email.html,
        ...(email.text ? { text: email.text } : {}),
      }),
    })
    if (!res.ok) return { ok: false, status: res.status, erro: await res.text() }
    const data = await res.json()
    const uso = Number(res.headers.get('x-resend-daily-quota'))
    return { ok: true, id: String(data.id ?? ''), ...(Number.isFinite(uso) && uso > 0 ? { usoDia: uso } : {}) }
  } catch (e) {
    return { ok: false, status: 0, erro: `sem resposta do Resend: ${e instanceof Error ? e.message : e}` }
  }
}

async function enviarBrevo(email: Email, chave: string): Promise<Envio> {
  try {
    const res = await fetch('https://api.brevo.com/v3/smtp/email', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', accept: 'application/json', 'api-key': chave },
      body: JSON.stringify({
        sender: { name: REMETENTE_NOME, email: REMETENTE_EMAIL },
        to: email.to.map((e) => ({ email: e })),
        subject: email.subject,
        htmlContent: email.html,
        ...(email.text ? { textContent: email.text } : {}),
      }),
    })
    if (!res.ok) return { ok: false, status: res.status, erro: await res.text() }
    const data = await res.json()
    return { ok: true, id: String(data.messageId ?? '') }
  } catch (e) {
    return { ok: false, status: 0, erro: `sem resposta do Brevo: ${e instanceof Error ? e.message : e}` }
  }
}

/** Vale tentar o outro provedor em todo erro, menos e-mail/conteúdo inválido. */
export function deveTentarFallback(status: number): boolean {
  return status !== 400 && status !== 422
}

export async function enviarEmail(email: Email): Promise<ResultadoEmail> {
  const resendKey = process.env.RESEND_API_KEY
  const brevoKey = process.env.BREVO_API_KEY
  if (!resendKey && !brevoKey) return { ok: false, status: 500, erro: 'Email service not configured' }

  let falhaResend: Extract<Envio, { ok: false }> | null = null
  if (resendKey) {
    const r = await enviarResend(email, resendKey)
    if (r.ok && !(brevoKey && r.usoDia && r.usoDia > RESEND_LIMITE_DIA)) {
      await logApiUsage('resend', 'emails')
      return { ok: true, id: r.id, provedor: 'resend' }
    }
    if (r.ok) {
      // Aceito acima do limite: o Resend deve descartar. Segue para o Brevo.
      console.warn(`[email] Resend aceitou com uso ${r.usoDia}/${RESEND_LIMITE_DIA}; reenviando pelo Brevo`)
      await logApiUsage('resend', 'emails', { sucesso: 0, falhas: 1 })
      const b = await enviarBrevo(email, brevoKey as string)
      if (b.ok) {
        await logApiUsage('brevo', 'emails')
        return { ok: true, id: b.id, provedor: 'brevo' }
      }
      console.error(`[email] Brevo erro ${b.status}:`, b.erro)
      await logApiUsage('brevo', 'emails', { sucesso: 0, falhas: 1 })
      return { ok: true, id: r.id, provedor: 'resend', aviso: 'acima da cota do Resend e Brevo falhou' }
    }
    falhaResend = r
    console.error(`[email] Resend erro ${r.status}:`, r.erro)
    await logApiUsage('resend', 'emails', { sucesso: 0, falhas: 1 })
    if (!brevoKey || !deveTentarFallback(r.status)) {
      return { ok: false, status: r.status || 502, erro: r.erro }
    }
  }

  const b = await enviarBrevo(email, brevoKey as string)
  if (b.ok) {
    if (falhaResend) console.warn(`[email] enviado pelo Brevo (reserva; Resend ${falhaResend.status})`)
    await logApiUsage('brevo', 'emails')
    return { ok: true, id: b.id, provedor: 'brevo' }
  }
  console.error(`[email] Brevo erro ${b.status}:`, b.erro)
  await logApiUsage('brevo', 'emails', { sucesso: 0, falhas: 1 })
  const erro = falhaResend ? `Resend ${falhaResend.status}: ${falhaResend.erro} | Brevo ${b.status}: ${b.erro}` : b.erro
  return { ok: false, status: (falhaResend?.status || b.status) || 502, erro }
}
