import { createServerClient } from '@supabase/ssr'
import { NextResponse } from 'next/server'
import type { NextRequest } from 'next/server'

const PUBLIC_ROUTES = ['/login', '/cadastro', '/auth/callback', '/auth/nova-senha', '/t/', '/planos', '/manifest.json', '/sw.js', '/icons/', '/selecoes/convite/']

export async function middleware(req: NextRequest) {
  const pathname = req.nextUrl.pathname
  const isPublic = pathname === '/' || PUBLIC_ROUTES.some(route => pathname.startsWith(route))

  // Rotas públicas não precisam de sessão — evita o round-trip de rede do
  // getUser() (validação contra o servidor de Auth) no caminho crítico do FCP.
  if (isPublic) {
    return NextResponse.next()
  }

  if (!process.env.NEXT_PUBLIC_SUPABASE_URL || !process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY) {
    return NextResponse.next()
  }

  let supabaseResponse = NextResponse.next({ request: req })

  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    {
      cookies: {
        getAll() {
          return req.cookies.getAll()
        },
        setAll(cookiesToSet) {
          cookiesToSet.forEach(({ name, value }) => req.cookies.set(name, value))
          supabaseResponse = NextResponse.next({ request: req })
          cookiesToSet.forEach(({ name, value, options }) =>
            supabaseResponse.cookies.set(name, value, options)
          )
        },
      },
    }
  )

  const { data: { user } } = await supabase.auth.getUser()

  if (!user) {
    return NextResponse.redirect(new URL('/login', req.url))
  }

  return supabaseResponse
}

// Imagens e fontes de public/ ficam fora do middleware: sem isso, quem não
// está logado recebia redirect para /login ao pedir /bg-trail.jpg, e uma
// imagem de public/ numa página pública (landing, /t/[id]) não carregava.
export const config = {
  matcher: ['/((?!api|_next/static|_next/image|favicon\\.ico|manifest\\.json|sw\\.js|icons|.*\\.(?:png|jpe?g|gif|webp|avif|svg|ico|woff2?|ttf|otf)$).*)'],
}
