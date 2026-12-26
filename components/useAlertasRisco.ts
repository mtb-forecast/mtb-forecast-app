'use client'

import { useEffect, useMemo, useState } from 'react'
import { supabase } from '@/lib/supabase'
import { buscarAlertasRisco, type AlertaRisco } from '@/lib/alertasRisco'

// Alertas de calor e de fogo de um conjunto de trilhas, numa consulta só (lib/alertasRisco.ts).
export function useAlertasRisco(ids: string[]): Record<string, AlertaRisco[]> {
  const [alertas, setAlertas] = useState<Record<string, AlertaRisco[]>>({})
  const chave = useMemo(() => Array.from(new Set(ids)).sort().join(','), [ids])

  useEffect(() => {
    if (!chave) { setAlertas({}); return }
    let vivo = true
    buscarAlertasRisco(supabase, chave.split(',')).then(r => { if (vivo) setAlertas(r) })
    return () => { vivo = false }
  }, [chave])

  return alertas
}
