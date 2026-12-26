'use client'

import { useState } from 'react'
import dynamic from 'next/dynamic'
import { IconInfoCircle } from '@tabler/icons-react'
import type { Condicao, Bicicleta } from '@/lib/types'
import { setupDica } from '@/lib/setupDicas'

// Dica de setup da bike para o solo de agora, logo acima das avaliações dos riders na
// página da trilha. O modal só carrega quando o rider toca no botão.
const SetupDicaModal = dynamic(() => import('@/components/SetupDicaModal'), { ssr: false })

export default function DicaSetupBanner({ condicao, bicicleta }: { condicao: Condicao; bicicleta: Bicicleta }) {
  const [aberto, setAberto] = useState(false)
  if (!condicao.aderencia_status?.trim()) return null
  const dica = setupDica(bicicleta, condicao)
  return (
    <>
      <button
        type="button"
        onClick={() => setAberto(true)}
        style={{
          display: 'flex', alignItems: 'center', gap: 8,
          background: '#FEF9E7', border: '1px solid #FDE68A', borderRadius: 12,
          padding: '10px 14px', marginBottom: 12, cursor: 'pointer', width: '100%', textAlign: 'left',
        }}
      >
        <IconInfoCircle size={15} style={{ color: '#D97706', flexShrink: 0 }} />
        <span style={{ fontSize: 12.5, fontWeight: 600, color: '#92400E', flex: 1 }}>{dica.titulo}</span>
        <span style={{ fontSize: 11, color: '#B45309', fontWeight: 500, flexShrink: 0 }}>ver dica</span>
      </button>
      {aberto && <SetupDicaModal dica={dica} onClose={() => setAberto(false)} />}
    </>
  )
}
