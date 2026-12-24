'use client'

import { memo, useMemo, useState } from 'react'
import dynamic from 'next/dynamic'
import { IconInfoCircle, IconSun, IconCloudRain } from '@tabler/icons-react'
import type { Condicao, Bicicleta } from '@/lib/types'
import { selecionarVeredicto, veredictoComAlerta } from '@/lib/veredicto'
import { setupDica } from '@/lib/setupDicas'
import {
  recalcularSolo, barZone, zoneColor, verdictBadge, verdictBorderColor, aderenciaBadge,
  fmtH, fmtHAposChuva, fmtUltimaChuva, SEC, DIV,
} from './condicao/helpers'
import { useClimaAoVivo } from './condicao/useClimaAoVivo'
import AlertasSection, { calcularAlertas } from './condicao/AlertasSection'
import Previsao24h from './condicao/Previsao24h'
import ProximosDias from './condicao/ProximosDias'

// Partes que não aparecem no primeiro paint: o céu animado só entra depois do
// fetch do Open-Meteo, e o modal de dica só quando o rider toca no botão.
const SolarArc = dynamic(() => import('./condicao/SolarArc'), { ssr: false })
const SetupDicaModal = dynamic(() => import('@/components/SetupDicaModal'), { ssr: false })

type Props = {
  condicao: Condicao
  lat?: number
  lon?: number
  exposicao?: string
  bicicletaAtiva?: Bicicleta | null
}

// Card de condição da página /trilhas/[id]. As seções pesadas vivem em
// components/condicao/ — aqui fica só cabeçalho, veredicto, solo e a composição.
function CondicaoCard({ condicao, lat, lon, exposicao, bicicletaAtiva }: Props) {
  const [showDicaModal, setShowDicaModal] = useState(false)
  const { solar, liveWeather, rainSincePipeline } = useClimaAoVivo(lat, lon, condicao.gerado_em)

  // Mostra sempre o pior dos dois veredictos (mesma regra usada nos cards de lista,
  // ver lib/veredicto.ts) — evita divergência entre card resumido e detalhado.
  const veredictoRaw = selecionarVeredicto(condicao.veredicto, condicao.veredicto_12h) ?? condicao.veredicto
  const has12h = veredictoRaw === condicao.veredicto_12h?.trim()

  const solo = useMemo(() => recalcularSolo(condicao), [condicao])
  const { driftHoras, ultimaChuvaH, horasParaGrip, temChuvaFutura } = solo

  const aderenciaStr = condicao.aderencia_status?.trim() ?? ''

  const zone             = barZone(aderenciaStr)
  const progressoExibido = zone
  const indicatorColor   = zoneColor(zone)
  const horaReport = new Date(condicao.gerado_em).toLocaleTimeString('pt-BR', {
    hour: '2-digit', minute: '2-digit', timeZone: 'America/Sao_Paulo',
  })

  const labelGrip = zone >= 100 ? 'Solo Seco ✓'
    : zone >= 80  ? 'Grip Perfeito ✓'
    : zone >= 62  ? 'Solo úmido'
    : zone === 0  ? 'Sem aderência'
    : zone <= 15  ? (horasParaGrip > 0 ? fmtH(horasParaGrip) : 'Baixa aderência')
    : temChuvaFutura && horasParaGrip > 0 ? fmtHAposChuva(horasParaGrip)
    : horasParaGrip > 0 ? fmtH(horasParaGrip)
    : zone >= 45  ? 'Boa Aderência ✓'
    : 'Monitorar chuva'

  // veredictoComAlerta (lib/veredicto.ts): mesma fonte usada por DashboardTrailCard,
  // TrilhaCard e SuasTrilhasAgora — nunca mostra "DROP LIBERADO" limpo ao lado
  // de um alerta visível (rajada, vento histórico, chuva prevista, piora futura),
  // mesmo quando nenhum fator isolado bastou pra escalar o risco TOTAL no backend.
  const veredictoDisplay = veredictoComAlerta(veredictoRaw, condicao, exposicao) ?? veredictoRaw
  const badge       = verdictBadge(veredictoDisplay)
  const borderColor = verdictBorderColor(veredictoDisplay)
  const isAlertaVeredicto = veredictoDisplay.toUpperCase().includes('ALERTA')
  const alertas = calcularAlertas(condicao, exposicao, isAlertaVeredicto)

  return (
    <>
    <div style={{ background: '#FFFFFF', borderRadius: 16, border: '0.5px solid #E5E7EB', overflow: 'hidden' }}>
      <style>{`@keyframes cc-pulse { 0%,100%{opacity:1} 50%{opacity:.25} }`}</style>

      {/* Card header */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', padding: '14px 18px 0' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
          <div style={{ width: 7, height: 7, borderRadius: '50%', background: '#22C55E', flexShrink: 0, animation: 'cc-pulse 1.8s ease-in-out infinite' }} />
          <div>
            <div style={{ fontSize: 11, color: '#9CA3AF', textTransform: 'uppercase', letterSpacing: '0.05em' }}>Condição do Solo</div>
            <div style={{ fontSize: 10, color: '#22C55E', fontWeight: 500 }}>Solo calculado agora</div>
          </div>
        </div>
        <div style={{ textAlign: 'right' }}>
          <div style={{ fontSize: 11, color: '#9CA3AF' }}>Report: {horaReport}</div>
          <div style={{ fontSize: 10, color: '#9CA3AF' }} className="font-mono">{driftHoras}h atrás</div>
        </div>
      </div>

      {/* Alerta: choveu após o último report */}
      {rainSincePipeline !== null && rainSincePipeline >= 0.5 && (
        <div style={{
          margin: '8px 18px 0',
          background: '#FEF3C7',
          border: '1px solid #FCD34D',
          borderRadius: 8,
          padding: '8px 12px',
          display: 'flex',
          alignItems: 'center',
          gap: 8,
          fontSize: 12,
          color: '#92400E',
          fontWeight: 500,
        }}>
          <IconCloudRain size={14} style={{ color: '#D97706', flexShrink: 0 }} />
          <span>
            <strong>{rainSincePipeline.toFixed(1)}mm</strong> de chuva após o último report — solo pode estar mais úmido
          </span>
        </div>
      )}

      {/* Banner positivo: sol e sem chuva — trilha secando mais rápido */}
      {rainSincePipeline !== null && rainSincePipeline < 0.5 &&
       liveWeather !== null && liveWeather.cloudCover < 40 && liveWeather.precipitation < 0.1 &&
       aderenciaStr !== 'SECO' && (
        <div style={{
          margin: '8px 18px 0',
          background: '#F0FDF4',
          border: '1px solid #86EFAC',
          borderRadius: 8,
          padding: '8px 12px',
          display: 'flex',
          alignItems: 'center',
          gap: 8,
          fontSize: 12,
          color: '#166534',
          fontWeight: 500,
        }}>
          <IconSun size={14} style={{ color: '#16A34A', flexShrink: 0 }} />
          <span>
            Tempo aberto desde o último report — trilha secando mais rápido que o previsto
          </span>
        </div>
      )}

      <div style={{ padding: '14px 18px 18px', display: 'flex', flexDirection: 'column', gap: 16 }}>

        {/* ── 1. Veredicto ─────────────────────────────────────────── */}
        <div>
          <div style={{ ...SEC, marginBottom: 8 }}>Veredicto</div>

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 10 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <span style={{ background: badge.bg, color: badge.color, fontSize: 12, fontWeight: 600, borderRadius: 6, padding: '4px 12px' }}>
                {veredictoDisplay}
              </span>
              {has12h && <span style={{ fontSize: 10, color: '#9CA3AF', textTransform: 'uppercase', letterSpacing: '0.04em' }}>12h</span>}
            </div>
            {aderenciaStr && (() => {
              const ab = aderenciaBadge(aderenciaStr)
              return (
                <span style={{ background: ab.bg, color: ab.color, fontSize: 12, fontWeight: 600, borderRadius: 6, padding: '4px 12px' }}>
                  {condicao.aderencia_status}
                </span>
              )
            })()}
          </div>

        </div>

        <div style={DIV} />

        {/* ── 2. Solo ──────────────────────────────────────────────── */}
        <div>
          {/* métrica de última chuva */}
          <div style={{ display: 'flex', flexWrap: 'wrap', columnGap: 20, rowGap: 6, marginBottom: 14 }}>
            <div style={{ fontSize: 12, color: '#6B7280' }}>
              Última chuva{' '}
              <span style={{ fontWeight: 600, color: '#374151' }} className="font-mono">
                = {condicao.ultima_chuva_h != null ? fmtUltimaChuva(ultimaChuvaH) : '—'}
              </span>
            </div>
          </div>

          {condicao.texto_dinamico && (
            <div style={{ background: '#F9FAFB', borderLeft: `3px solid ${borderColor}`, borderRadius: 8, padding: '10px 14px', fontSize: 13, fontWeight: 500, color: '#111111', marginBottom: 14 }}>
              <div style={{ fontSize: 10, color: '#9CA3AF', fontWeight: 400, marginBottom: 4, textTransform: 'uppercase' as const, letterSpacing: '0.05em' }}>
                Análise do report · {horaReport}
              </div>
              {condicao.texto_dinamico}
            </div>
          )}

          {bicicletaAtiva && aderenciaStr && (() => {
            const dica = setupDica(bicicletaAtiva, condicao)
            return (
              <button
                type="button"
                onClick={() => setShowDicaModal(true)}
                style={{
                  display: 'flex', alignItems: 'center', gap: 8,
                  background: '#FEF9E7', border: '1px solid #FDE68A', borderRadius: 8,
                  padding: '8px 12px', marginBottom: 14, cursor: 'pointer', width: '100%', textAlign: 'left',
                }}
              >
                <IconInfoCircle size={15} style={{ color: '#D97706', flexShrink: 0 }} />
                <span style={{ fontSize: 12.5, fontWeight: 600, color: '#92400E', flex: 1 }}>{dica.titulo}</span>
                <span style={{ fontSize: 11, color: '#B45309', fontWeight: 500, flexShrink: 0 }}>ver dica</span>
              </button>
            )
          })()}

          {/* Barra Grip Perfeito */}
          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
              <span style={{ fontSize: 11, color: '#9CA3AF' }}>Estado do Solo</span>
              <span style={{ fontSize: 11, fontWeight: 500, color: indicatorColor }} className="font-mono">
                {labelGrip}
              </span>
            </div>
            <div style={{ height: 8, borderRadius: 999, position: 'relative', background: 'linear-gradient(to right, #EF4444 0%, #F97316 15%, #F59E0B 45%, #84CC16 62%, #22C55E 80%, #EAB308 100%)' }}>
              <div style={{ position: 'absolute', left: `${progressoExibido}%`, top: -3, transform: 'translateX(-50%)', width: 14, height: 14, borderRadius: '50%', background: '#FFFFFF', border: `2px solid ${indicatorColor}`, boxShadow: '0 1px 4px rgba(0,0,0,0.2)', transition: 'left 0.6s ease' }} />
            </div>
          </div>
        </div>
        {alertas.hasAlertas && (
          <>
            <div style={DIV} />
            <AlertasSection condicao={condicao} exposicao={exposicao} isAlertaVeredicto={isAlertaVeredicto} alertas={alertas} />
          </>
        )}

        <div style={DIV} />

        {/* ── 4. Previsão — próximas 24h ───────────────────────────── */}
        <Previsao24h condicao={condicao} />

        {/* ── 5. Nascer e Pôr do Sol ──────────────────────────────── */}
        {/* Placeholder reserva o espaço da seção enquanto o fetch não retorna (evita CLS) */}
        {lat && lon && !solar && <div style={{ height: 222 }} />}
        {solar && (
          <>
            <div style={DIV} />
            <div style={{ margin: '0 -18px' }}>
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
            </div>
          </>
        )}

        {/* ── 6. Próximos 3 dias (+ modal hora a hora) ─────────────── */}
        <ProximosDias condicao={condicao} lat={lat} lon={lon} />

      </div>
    </div>

    {/* ── Modal de dica de setup ────────────────────────────────────── */}
    {showDicaModal && bicicletaAtiva && aderenciaStr && (
      <SetupDicaModal
        dica={setupDica(bicicletaAtiva, condicao)}
        onClose={() => setShowDicaModal(false)}
      />
    )}
    </>
  )
}

export default memo(CondicaoCard)
