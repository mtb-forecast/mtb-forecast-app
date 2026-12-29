'use client'

import { useEffect, useRef } from 'react'
import { useRouter } from 'next/navigation'

// Recarrega os dados do servidor (router.refresh) quando a página fica velha:
// - o app volta para a tela depois de `minutosFora` minutos em segundo plano (PWA congelado);
// - a página volta do cache do navegador (botão voltar, evento pageshow persisted);
// - a cada `minutosAberta` minutos com a tela visível.
// Sem isso o Feed mostrava os cards do momento em que a página abriu (29/12/2026).
export default function AtualizarAoVoltar({ minutosFora = 10, minutosAberta = 30 }: {
  minutosFora?: number
  minutosAberta?: number
}) {
  const router = useRouter()
  const escondidaEm = useRef<number | null>(null)

  useEffect(() => {
    const atualizar = () => router.refresh()

    function onVisibilidade() {
      if (document.visibilityState === 'hidden') {
        escondidaEm.current = Date.now()
        return
      }
      const desde = escondidaEm.current
      escondidaEm.current = null
      if (desde !== null && Date.now() - desde >= minutosFora * 60_000) atualizar()
    }

    function onPageShow(e: PageTransitionEvent) {
      if (e.persisted) atualizar()
    }

    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') atualizar()
    }, minutosAberta * 60_000)

    document.addEventListener('visibilitychange', onVisibilidade)
    window.addEventListener('pageshow', onPageShow)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisibilidade)
      window.removeEventListener('pageshow', onPageShow)
    }
  }, [router, minutosFora, minutosAberta])

  return null
}
