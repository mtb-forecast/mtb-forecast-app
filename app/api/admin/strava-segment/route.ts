export const dynamic = 'force-dynamic'

import { NextRequest, NextResponse } from 'next/server'
import { createServerClient } from '@supabase/ssr'
import { cookies } from 'next/headers'

export async function GET(request: NextRequest) {
  const cookieStore = await cookies()
  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    {
      cookies: {
        getAll() { return cookieStore.getAll() },
        setAll(cookiesToSet) {
          try { cookiesToSet.forEach(({ name, value, options }) => cookieStore.set(name, value, options)) } catch {}
        },
      },
    }
  )

  const { data: { user } } = await supabase.auth.getUser()
  if (!user) return NextResponse.json({ error: 'Não autenticado' }, { status: 401 })

  const { data: profile } = await supabase
    .from('profiles')
    .select('is_admin')
    .eq('id', user.id)
    .single()

  if (!profile?.is_admin) {
    return NextResponse.json({ error: 'Acesso negado' }, { status: 403 })
  }

  const token = request.cookies.get('strava_admin_token')?.value
  if (!token) {
    return NextResponse.json({ error: 'no_token' }, { status: 401 })
  }

  // Só id numérico: o valor vai no caminho da URL do Strava, e um "../athlete" chamaria
  // outro endpoint com o token do admin (CodeQL js/request-forgery, alerta #10).
  const idBruto = request.nextUrl.searchParams.get('id') ?? ''
  const segmentId = /^\d{1,15}$/.test(idBruto) ? Number(idBruto) : NaN
  if (!Number.isSafeInteger(segmentId) || segmentId <= 0) {
    return NextResponse.json({ error: 'id inválido' }, { status: 400 })
  }

  const res = await fetch(
    `https://www.strava.com/api/v3/segments/${segmentId}`,
    { headers: { Authorization: `Bearer ${token}` } }
  )

  if (res.status === 429) {
    return NextResponse.json({ error: 'rate_limit' }, { status: 429 })
  }
  if (!res.ok) {
    return NextResponse.json({ error: 'strava_error' }, { status: res.status })
  }

  const data = await res.json()
  const polyline: string | null = data.map?.polyline ?? null
  const altitude_m: number | null = data.elevation_high != null ? Math.round(data.elevation_high) : null

  return NextResponse.json({ polyline, altitude_m })
}
