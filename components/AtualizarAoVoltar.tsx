'use client'

import { useEffect, useRef } from 'react'
import { useRouter } from 'next/navigation'

// Recarrega os dados do servidor (router.refresh) só quando os dados da página estão velhos,
// isto é, quando a última busca foi há `minutosVelho` minutos ou mais:
// - o app volta para a tela (PWA congelado em segundo plano);
// - a página volta do cache do navegador (botão voltar, evento pageshow persisted);
// - a cada `minutosAberta` minutos com a tela visível.
// Sem isso o Feed mostrava os cards do momento em que a página abriu (29/12/2026). Com a
// recarga em todo "voltar", a navegação ficou lenta; por isso a regra é a idade dos dados.
export default function AtualizarAoVoltar({ minutosVelho = 10, minutosAberta = 30 }: {
  minutosVelho?: number
  minutosAberta?: number
}) {
  const router = useRouter()
  // A página acabou de ser montada com dados do servidor: essa é a última busca.
  const ultimaBusca = useRef(Date.now())

  useEffect(() => {
    function atualizarSeVelho() {
      if (Date.now() - ultimaBusca.current < minutosVelho * 60_000) return
      ultimaBusca.current = Date.now()
      router.refresh()
    }

    function onVisibilidade() {
      if (document.visibilityState === 'visible') atualizarSeVelho()
    }

    function onPageShow(e: PageTransitionEvent) {
      if (e.persisted) atualizarSeVelho()
    }

    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') atualizarSeVelho()
    }, minutosAberta * 60_000)

    document.addEventListener('visibilitychange', onVisibilidade)
    window.addEventListener('pageshow', onPageShow)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisibilidade)
      window.removeEventListener('pageshow', onPageShow)
    }
  }, [router, minutosVelho, minutosAberta])

  return null
}
