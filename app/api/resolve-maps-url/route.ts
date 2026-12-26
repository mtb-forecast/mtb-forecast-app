import { NextRequest, NextResponse } from 'next/server'
import { createSupabaseRouteClient } from '@/lib/supabase-server'
import { lerLinkCurto, proximoSalto } from './linkCurto'

// Resolve o link curto do Google Maps (maps.app.goo.gl/...) na URL completa, de onde o
// cadastro tira as coordenadas. O navegador não consegue por causa do CORS.
//
// SSRF (CodeQL js/request-forgery, alerta #11): a rota nunca busca a URL que recebe.
// Do texto enviado sai só o código do link; o endereço é montado com host fixo
// (`lerLinkCurto`), e cada redirecionamento só é seguido para host do Google, de novo
// montado com host fixo (`proximoSalto`). Exige login, porque /api fica fora do middleware.

const MAX_SALTOS = 5

export async function POST(req: NextRequest) {
  const supabase = await createSupabaseRouteClient()
  const { data: { user } } = await supabase.auth.getUser()
  if (!user) return NextResponse.json({ error: 'Não autenticado' }, { status: 401 })

  const body = await req.json().catch(() => null)
  const link = typeof body?.url === 'string' ? lerLinkCurto(body.url) : null
  if (!link) {
    return NextResponse.json({ error: 'URL inválida' }, { status: 400 })
  }

  try {
    let atual = link
    for (let i = 0; i < MAX_SALTOS; i++) {
      const res = await fetch(atual, {
        method: 'GET',
        redirect: 'manual',
        headers: { 'User-Agent': 'Mozilla/5.0' },
        signal: AbortSignal.timeout(8000),
      })
      const location = res.status >= 300 && res.status < 400 ? res.headers.get('location') : null
      if (!location) break
      const proximo = proximoSalto(location, atual)
      if (!proximo) break
      atual = proximo
    }
    if (atual === link) {
      return NextResponse.json({ error: 'Não foi possível resolver a URL' }, { status: 502 })
    }
    return NextResponse.json({ resolvedUrl: atual })
  } catch {
    return NextResponse.json({ error: 'Não foi possível resolver a URL' }, { status: 500 })
  }
}
