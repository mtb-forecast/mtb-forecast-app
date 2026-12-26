'use client'

import { useMemo } from 'react'
import { IconStarFilled } from '@tabler/icons-react'
import { CardTrilhaAgora, CardTrilhaEstilos, resumirTrilha, ordenarCards } from '@/components/CardTrilhaAgora'
import type { TrilhaComCondicao } from '@/lib/types'
import { useChuvaRecente } from '@/components/useChuvaRecente'
import { useAlertasRisco } from '@/components/useAlertasRisco'
import { DICA_SEM_MONITORAMENTO } from '@/lib/climaSemFavorito'

// Grid de CardTrilhaAgora (o card do carrossel do Feed) com a estrela de favoritar no
// canto. Usado em /favoritas, /trilhas e /mantenedores/[id].

type Props = {
  trilhas: TrilhaComCondicao[]
  favoritos: Set<string>
  // Sem handler (ex.: visitante deslogado na página pública do mantenedor) a estrela some
  onToggleFavorito?: (trilhaId: string) => void
  desempate?: 'nome' | 'entrada'
}

export default function GridTrilhasAgora({ trilhas, favoritos, onToggleFavorito, desempate = 'nome' }: Props) {
  const cards = useMemo(
    () => ordenarCards(trilhas.map(t => resumirTrilha(t, t.condicao, t.status_ativo)), desempate),
    [trilhas, desempate],
  )
  // Chuva desde o último report, numa consulta só para o grid inteiro (lib/chuvaRecente.ts)
  const pontos = useMemo(() => trilhas.flatMap(t =>
    t.condicao?.gerado_em && t.lat != null && t.lon != null
      ? [{ id: t.id, lat: Number(t.lat), lon: Number(t.lon), geradoEm: t.condicao.gerado_em }]
      : []), [trilhas])
  const chuvaRecente = useChuvaRecente(pontos)
  // Calor e fogo (lib/alertasRisco.ts): só existem para trilhas monitoradas
  const ids = useMemo(() => trilhas.map(t => t.id), [trilhas])
  const alertas = useAlertasRisco(ids)

  return (
    <>
      <CardTrilhaEstilos />
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-3">
        {cards.map(c => {
          const fav = favoritos.has(c.id)
          return (
            <div key={c.id} className="sta-cel" style={{ position: 'relative', display: 'flex' }}>
              <CardTrilhaAgora
                card={c} semSeta={!!onToggleFavorito} style={{ flex: 1, minWidth: 0 }}
                chuvaRecente={chuvaRecente[c.id]}
                alertas={alertas[c.id]}
                // Sem favorito o pipeline não roda o modelo de solo da trilha
                dicaSemDados={onToggleFavorito && !fav ? DICA_SEM_MONITORAMENTO : undefined}
              />
              {onToggleFavorito && (
                <button
                  type="button"
                  onClick={() => onToggleFavorito(c.id)}
                  aria-label={fav ? `Remover ${c.nome} das favoritas` : `Favoritar ${c.nome}`}
                  aria-pressed={fav}
                  title={fav ? 'Remover das favoritas' : 'Favoritar'}
                  style={{
                    position: 'absolute', top: 8, right: 8, zIndex: 2,
                    width: 28, height: 28, borderRadius: '50%', cursor: 'pointer',
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    background: 'rgba(255,255,255,.85)', border: '1px solid rgba(0,0,0,.06)',
                    color: fav ? '#E5B800' : '#C4C8BE',
                  }}
                >
                  <IconStarFilled size={14} />
                </button>
              )}
            </div>
          )
        })}
      </div>
    </>
  )
}
