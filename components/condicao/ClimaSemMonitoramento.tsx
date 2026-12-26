'use client'

import dynamic from 'next/dynamic'
import { IconStar } from '@tabler/icons-react'
import type { Condicao } from '@/lib/types'
import { lerClima } from '@/lib/climaSemFavorito'
import { useClimaAoVivo } from './useClimaAoVivo'
import Previsao24h from './Previsao24h'
import ProximosDias from './ProximosDias'
import { SEC, CARD } from './helpers'

const SolarArc = dynamic(() => import('./SolarArc'), { ssr: false })

// Corpo de /trilhas/[id] para trilha SEM monitoramento: no lugar do CondicaoCard (régua de
// solo, análise, alertas do modelo), só o clima — de onde ele vem, convite para favoritar,
// luz do dia, próximas 24h e próximos 3 dias sem veredicto. Ver lib/climaSemFavorito.ts.
export default function ClimaSemMonitoramento({ condicao, lat, lon }: {
  condicao: Condicao; lat?: number; lon?: number
}) {
  const { solar, liveWeather } = useClimaAoVivo(lat, lon, condicao.gerado_em)
  const clima = lerClima(condicao)
  const hora = (iso: string) => new Date(iso).toLocaleTimeString('pt-BR', {
    hour: '2-digit', minute: '2-digit', timeZone: 'America/Sao_Paulo',
  })

  const origem = !clima
    ? 'O clima desta trilha ainda não foi calculado. Ele chega na próxima atualização (a cada 4h).'
    : clima.origem === 'regiao' && clima.referencia
      ? `Números da trilha ${clima.referencia.trilha}, monitorada na mesma região (report das ${hora(clima.referencia.reportEm)}), com a chuva que caiu depois dele.`
      : `Números do ${clima.fonte || 'modelo do tempo'} para o local da trilha, atualizados a cada 4h.`

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      <section style={{ ...CARD, padding: '16px 18px 18px' }}>
        <div style={{ ...SEC, marginBottom: 8 }}>Clima na trilha</div>
        <p style={{ fontSize: 14, lineHeight: 1.55, color: '#1A1D18', margin: 0 }}>{origem}</p>
        <div style={{
          marginTop: 14, background: '#F8F9F5', borderRadius: 10, padding: '10px 12px',
          display: 'flex', alignItems: 'flex-start', gap: 8, fontSize: 13, lineHeight: 1.5, color: '#4A5045',
        }}>
          <span style={{ display: 'inline-flex', color: '#B45309', marginTop: 2 }}><IconStar size={14} /></span>
          <span>
            Para ver os detalhes do solo, a previsão e o histórico detalhado, esta trilha precisa ser
            favoritada (estrela no topo). Ela entra no report na próxima rodada, com o veredicto e o aviso por e-mail.
          </span>
        </div>
      </section>

      {lat && lon && !solar && <div style={{ height: 250 }} />}
      {solar && (
        <section style={{ ...CARD, overflow: 'hidden', paddingTop: 16 }}>
          <div style={{ padding: '0 18px 8px' }}>
            <div style={{ ...SEC }}>Luz do dia — Hoje</div>
          </div>
          <SolarArc
            sunrise={solar.sunrise}
            sunset={solar.sunset}
            cloudCover={liveWeather?.cloudCover ?? condicao.cloud_pct ?? 30}
            isRaining={liveWeather ? liveWeather.precipitation > 0.5 : false}
            moonPhase={solar.moonPhase}
            tempC={liveWeather?.tempC}
          />
        </section>
      )}

      <section style={{ ...CARD, padding: '16px 18px 18px' }}>
        <style>{'@keyframes cc-pulse { 0%,100%{opacity:1} 50%{opacity:.25} }'}</style>
        <Previsao24h condicao={condicao} />
      </section>

      <ProximosDias condicao={condicao} lat={lat} lon={lon} soClima />
    </div>
  )
}
