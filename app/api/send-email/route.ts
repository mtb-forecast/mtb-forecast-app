import { NextResponse } from 'next/server'
import { logApiUsage } from '@/lib/api-usage-log'

// Todo e-mail do app passa por aqui (report, status do check de APIs, seleções…).
// Provedor principal: Resend. Se ele recusar por cota (429), cair (5xx) ou não responder, o mesmo
// e-mail vai pelo Brevo (fallback, 25/12/2026: o Resend bateu o limite diário e 34 usuários ficaram
// sem o report). Sem BREVO_API_KEY o comportamento é o antigo: devolve o erro do Resend.
// Erros 4xx que não são cota (e-mail inválido, payload ruim) não vão para o Brevo: falhariam igual.
//
// Pegadinha (25/12/2026): no limite, o Resend às vezes ACEITA o envio (200 + id) e descarta o e-mail
// depois ("failed"). Foi o caso de um e-mail com 2 destinatários e o uso do dia em 199 de 200. Toda resposta traz
// `x-resend-daily-quota` com o uso do dia (conta destinatários); se ele passar do limite, o mesmo
// e-mail vai também pelo Brevo. Pode duplicar para algum destinatário, mas não some.
const RESEND_LIMITE_DIA = Number(process.env.RESEND_LIMITE_DIA) || 200

const REMETENTE_NOME = 'MTB Forecaster'
const REMETENTE_EMAIL = 'noreply@mtbforecaster.com.br'

type Email = { to: string[]; subject: string; html: string; text?: string }
type Envio = { ok: true; id: string; usoDia?: number } | { ok: false; status: number; erro: string }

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

/** Cota esgotada, provedor fora do ar ou sem resposta: vale tentar outro provedor. */
function deveTentarFallback(status: number): boolean {
  return status === 0 || status === 429 || status >= 500
}

export async function POST(request: Request) {
  const authHeader = request.headers.get('Authorization')
  const secret = process.env.SEND_EMAIL_SECRET

  if (!secret || authHeader !== `Bearer ${secret}`) {
    return NextResponse.json({ error: 'Unauthorized' }, { status: 401 })
  }

  try {
    // text: versão em texto puro (opcional) — lida por agentes de IA e clientes sem HTML
    const { to, subject, html, text } = await request.json()

    if (!to || !subject || !html) {
      return NextResponse.json({ error: 'Missing required fields: to, subject, html' }, { status: 400 })
    }

    const resendKey = process.env.RESEND_API_KEY
    const brevoKey = process.env.BREVO_API_KEY
    if (!resendKey && !brevoKey) {
      return NextResponse.json({ error: 'Email service not configured' }, { status: 500 })
    }

    const email: Email = {
      to: Array.isArray(to) ? to : [to],
      subject,
      html,
      ...(typeof text === 'string' && text.trim() ? { text } : {}),
    }

    let falhaResend: Extract<Envio, { ok: false }> | null = null
    if (resendKey) {
      const r = await enviarResend(email, resendKey)
      if (r.ok && !(brevoKey && r.usoDia && r.usoDia > RESEND_LIMITE_DIA)) {
        await logApiUsage('resend', 'emails')
        return NextResponse.json({ ok: true, id: r.id, provedor: 'resend' })
      }
      if (r.ok) {
        // Aceito acima do limite: o Resend deve descartar. Segue para o Brevo.
        console.warn(`[send-email] Resend aceitou com uso ${r.usoDia}/${RESEND_LIMITE_DIA}; reenviando pelo Brevo`)
        await logApiUsage('resend', 'emails', { sucesso: 0, falhas: 1 })
        const b = await enviarBrevo(email, brevoKey as string)
        if (b.ok) {
          await logApiUsage('brevo', 'emails')
          return NextResponse.json({ ok: true, id: b.id, provedor: 'brevo' })
        }
        console.error(`[send-email] Brevo erro ${b.status}:`, b.erro)
        await logApiUsage('brevo', 'emails', { sucesso: 0, falhas: 1 })
        return NextResponse.json({ ok: true, id: r.id, provedor: 'resend', aviso: 'acima da cota do Resend e Brevo falhou' })
      }
      falhaResend = r
      console.error(`[send-email] Resend erro ${r.status}:`, r.erro)
      await logApiUsage('resend', 'emails', { sucesso: 0, falhas: 1 })
      if (!brevoKey || !deveTentarFallback(r.status)) {
        return NextResponse.json({ error: r.erro }, { status: r.status || 502 })
      }
    }

    const b = await enviarBrevo(email, brevoKey as string)
    if (b.ok) {
      if (falhaResend) console.warn(`[send-email] enviado pelo Brevo (fallback; Resend ${falhaResend.status})`)
      await logApiUsage('brevo', 'emails')
      return NextResponse.json({ ok: true, id: b.id, provedor: 'brevo' })
    }
    console.error(`[send-email] Brevo erro ${b.status}:`, b.erro)
    await logApiUsage('brevo', 'emails', { sucesso: 0, falhas: 1 })
    const erro = falhaResend ? `Resend ${falhaResend.status}: ${falhaResend.erro} | Brevo ${b.status}: ${b.erro}` : b.erro
    return NextResponse.json({ error: erro }, { status: (falhaResend?.status || b.status) || 502 })
  } catch (error) {
    console.error('[send-email] Erro interno:', error)
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 })
  }
}
