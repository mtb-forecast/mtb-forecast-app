'use client'

import { useEffect, useMemo, useState } from 'react'
import { buscarChuvaRecente, type PontoChuva } from '@/lib/chuvaRecente'

// Chuva desde o último report para um conjunto de cards — uma consulta em lote ao Open-Meteo.
// Ver lib/chuvaRecente.ts.
export function useChuvaRecente(pontos: PontoChuva[]): Record<string, number> {
  const [chuva, setChuva] = useState<Record<string, number>>({})
  // Chave estável: só refaz a consulta quando muda o conjunto de trilhas/reports.
  const chave = useMemo(
    () => pontos.map(p => `${p.id}@${p.geradoEm}`).sort().join('|'),
    [pontos],
  )

  useEffect(() => {
    if (!pontos.length) { setChuva({}); return }
    const ctrl = new AbortController()
    buscarChuvaRecente(pontos, Date.now(), ctrl.signal).then(r => {
      if (!ctrl.signal.aborted) setChuva(r)
    })
    return () => ctrl.abort()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chave])

  return chuva
}
