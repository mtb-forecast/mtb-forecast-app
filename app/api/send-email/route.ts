import { NextResponse } from 'next/server'
import { enviarEmail, type Email } from '@/lib/email'

// Todo e-mail do app passa por lib/email.ts (Resend, com o Brevo de reserva no primeiro erro).
// Esta rota é a porta para os scripts Python (report, status do check de APIs, alertas aos admins).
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

    const email: Email = {
      to: Array.isArray(to) ? to : [to],
      subject,
      html,
      ...(typeof text === 'string' && text.trim() ? { text } : {}),
    }

    const r = await enviarEmail(email)
    if (r.ok) {
      return NextResponse.json({ ok: true, id: r.id, provedor: r.provedor, ...(r.aviso ? { aviso: r.aviso } : {}) })
    }
    return NextResponse.json({ error: r.erro }, { status: r.status })
  } catch (error) {
    console.error('[send-email] Erro interno:', error)
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 })
  }
}
