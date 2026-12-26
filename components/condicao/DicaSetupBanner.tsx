'use client'

import { useState } from 'react'
import dynamic from 'next/dynamic'
import Link from 'next/link'
import { IconInfoCircle, IconBike } from '@tabler/icons-react'
import type { Condicao, Bicicleta } from '@/lib/types'
import { setupDica } from '@/lib/setupDicas'

// Dica de setup da bike para o solo de agora, logo acima das avaliações dos riders na
// página da trilha. O modal só carrega quando o rider toca no botão. Sem bike cadastrada,
// vira um convite para cadastrar (aba Equipamento do perfil).
const SetupDicaModal = dynamic(() => import('@/components/SetupDicaModal'), { ssr: false })

export default function DicaSetupBanner({ condicao, bicicleta }: { condicao: Condicao; bicicleta: Bicicleta | null }) {
  const [aberto, setAberto] = useState(false)
  if (!condicao.aderencia_status?.trim()) return null
  if (!bicicleta) {
    return (
      <Link
        href="/perfil?aba=equipamento"
        style={{
          display: 'flex', alignItems: 'center', gap: 10, textDecoration: 'none',
          background: '#FFFFFF', border: '1px dashed #FCD34D', borderRadius: 12,
          padding: '10px 14px', marginBottom: 12,
        }}
      >
        <IconBike size={18} style={{ color: '#D97706', flexShrink: 0 }} />
        <span style={{ display: 'flex', flexDirection: 'column', gap: 2, flex: 1, minWidth: 0 }}>
          <span style={{ fontSize: 12.5, fontWeight: 600, color: '#92400E' }}>Dica de setup para o solo de hoje</span>
          <span style={{ fontSize: 11.5, color: '#78716C' }}>Cadastre sua bike e veja a calibragem de pneu e o ajuste de suspensão para esta trilha.</span>
        </span>
        <span style={{ fontSize: 11, color: '#B45309', fontWeight: 600, flexShrink: 0 }}>cadastrar</span>
      </Link>
    )
  }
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
