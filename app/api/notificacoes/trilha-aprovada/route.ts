import { createClient } from '@supabase/supabase-js'
import { createServerClient } from '@supabase/ssr'
import { cookies } from 'next/headers'
import { NextResponse } from 'next/server'
import { logApiUsage } from '@/lib/api-usage-log'

export async function POST(request: Request) {
  try {
    const cookieStore = await cookies()
    const supabaseAuth = createServerClient(
      process.env.NEXT_PUBLIC_SUPABASE_URL!,
      process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
      { cookies: { getAll: () => cookieStore.getAll(), setAll: () => {} } }
    )

    const { data: { user } } = await supabaseAuth.auth.getUser()
    if (!user) return NextResponse.json({ error: 'Unauthorized' }, { status: 401 })

    const supabase = createClient(
      process.env.NEXT_PUBLIC_SUPABASE_URL!,
      process.env.SUPABASE_SERVICE_ROLE_KEY!
    )

    const { data: adminProfile } = await supabase
      .from('profiles')
      .select('is_admin')
      .eq('id', user.id)
      .single()

    if (!adminProfile?.is_admin) return NextResponse.json({ error: 'Forbidden' }, { status: 403 })

    const { user_id, trail_name } = await request.json()
    if (!user_id || !trail_name) return NextResponse.json({ ok: true })

    const { data: profile } = await supabase
      .from('profiles')
      .select('nome, apelido, email')
      .eq('id', user_id)
      .single()

    if (!profile) return NextResponse.json({ ok: true })

    const nome = profile.apelido || profile.nome || 'ciclista'

    if (profile.email) {
      const resendKey = process.env.RESEND_API_KEY
      if (resendKey) {
        const emailRes = await fetch('https://api.resend.com/emails', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${resendKey}`,
          },
          body: JSON.stringify({
            from: 'MTB Forecaster <noreply@mtbforecaster.com.br>',
            to: [profile.email],
            subject: `✅ Sua trilha "${trail_name}" foi aprovada!`,
            html: `
              <img src="https://www.mtbforecaster.com.br/brand/horizontal-fundo-claro-1600.png" width="156" height="45" alt="MTB Forecaster" style="display:block;border:0;width:156px;height:45px;margin:0 0 20px">
              <p>Olá, ${nome}!</p>
              <p>Sua trilha <strong>${trail_name}</strong> foi aprovada e já está disponível no MTB Forecaster.</p>
              <p><a href="https://mtbforecaster.com.br/trilhas">Ver trilhas →</a></p>
              <br>
              <p>Abraços,<br>Equipe MTB Forecaster</p>
            `,
          }),
        })
        await logApiUsage('resend', 'emails', { sucesso: emailRes.ok ? 1 : 0, falhas: emailRes.ok ? 0 : 1 })
      }
    }

    return NextResponse.json({ ok: true })
  } catch (error) {
    console.error('Erro ao enviar notificação de aprovação:', error)
    return NextResponse.json({ ok: true })
  }
}
