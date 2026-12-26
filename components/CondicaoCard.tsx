'use client'

import { memo, useMemo, useState } from 'react'
import dynamic from 'next/dynamic'
import { IconInfoCircle, IconSun, IconCloudRain } from '@tabler/icons-react'
import type { Condicao, Bicicleta } from '@/lib/types'
import { selecionarVeredicto, veredictoComAlerta } from '@/lib/veredicto'
import { setupDica } from '@/lib/setupDicas'
import {
  recalcularSolo, barZone, zoneColor, verdictBorderColor,
  fmtH, fmtHAposChuva, SEC, DIV, CARD,
} from './condicao/helpers'
import { useClimaAoVivo } from './condicao/useClimaAoVivo'
import AlertasSection, { calcularAlertas } from './condicao/AlertasSection'
import AlertasRisco from './condicao/AlertasRisco'
import { useAlertasRisco } from './useAlertasRisco'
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

// Condição da página /trilhas/[id], em cartões separados: Condição agora (análise,
// régua de solo, alertas) → Próximas 24h → Próximos 3 dias → Luz do dia. As seções
// pesadas vivem em components/condicao/ — aqui fica só a composição.
function CondicaoCard({ condicao, lat, lon, exposicao, bicicletaAtiva }: Props) {
  const [showDicaModal, setShowDicaModal] = useState(false)
  const { solar, liveWeather, rainSincePipeline } = useClimaAoVivo(lat, lon, condicao.gerado_em)
  // Calor e fogo (alertas_trilha): o mesmo texto do chip do card
  const idsRisco = useMemo(() => [condicao.trilha_id], [condicao.trilha_id])
  const alertasRisco = useAlertasRisco(idsRisco)[condicao.trilha_id] ?? []

  // Mostra sempre o pior dos dois veredictos (mesma regra usada nos cards de lista,
  // ver lib/veredicto.ts) — evita divergência entre card resumido e detalhado.
  const veredictoRaw = selecionarVeredicto(condicao.veredicto, condicao.veredicto_12h) ?? condicao.veredicto
  const has12h = veredictoRaw === condicao.veredicto_12h?.trim()

  const solo = useMemo(() => recalcularSolo(condicao), [condicao])
  const { driftHoras, horasParaGrip, temChuvaFutura } = solo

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

  // veredictoComAlerta (lib/veredicto.ts): mesma fonte usada por CardTrilhaAgora,
  // TrilhaCard e SuasTrilhasAgora — nunca mostra "DROP LIBERADO" limpo ao lado
  // de um alerta visível (rajada, vento histórico, chuva prevista, piora futura),
  // mesmo quando nenhum fator isolado bastou pra escalar o risco TOTAL no backend.
  const veredictoDisplay = veredictoComAlerta(veredictoRaw, condicao, exposicao) ?? veredictoRaw
  const borderColor = verdictBorderColor(veredictoDisplay)
  const isAlertaVeredicto = veredictoDisplay.toUpperCase().includes('ALERTA')
  const alertas = calcularAlertas(condicao, exposicao, isAlertaVeredicto)

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
    <section style={{ ...CARD, overflow: 'hidden' }}>
      <style>{`@keyframes cc-pulse { 0%,100%{opacity:1} 50%{opacity:.25} }`}</style>

      {/* Cabeçalho: veredicto, solo e última chuva ficam no hero (VeredictoHero) */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, padding: '16px 18px 0' }}>
        <div style={{ ...SEC, display: 'flex', alignItems: 'center', gap: 7 }}>
          <span style={{ width: 6, height: 6, borderRadius: '50%', background: '#22C55E', flexShrink: 0, animation: 'cc-pulse 1.8s ease-in-out infinite' }} />
          Condição agora
        </div>
        <div style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, color: '#9AA093' }}>
          report {horaReport} · há {Math.round(driftHoras)}h{has12h ? ' · 12h' : ''}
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

        {/* ── Solo: análise, dica de setup e régua ─────────────────── */}
        <div>
          {condicao.texto_dinamico && (
            <div style={{ background: '#F8F9F5', borderLeft: `3px solid ${borderColor}`, borderRadius: 10, padding: '12px 14px', fontSize: 14, lineHeight: 1.55, color: '#1A1D18', marginBottom: 14 }}>
              <div style={{ ...SEC, marginBottom: 6 }}>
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
              <span style={SEC}>Estado do solo</span>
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
        {alertasRisco.length > 0 && (
          <>
            <div style={DIV} />
            <AlertasRisco alertas={alertasRisco} />
          </>
        )}
      </div>
    </section>

    {/* ── Próximas 24h ───────────────────────────────────────────── */}
    <section style={{ ...CARD, padding: '16px 18px 18px' }}>
      <Previsao24h condicao={condicao} />
    </section>

    {/* ── Próximos 3 dias (+ modal hora a hora) ──────────────────── */}
    <ProximosDias condicao={condicao} lat={lat} lon={lon} />

    {/* ── Luz do dia ─────────────────────────────────────────────── */}
    {/* Placeholder reserva o espaço do cartão enquanto o fetch não retorna (evita CLS) */}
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

    {/* ── Modal de dica de setup ────────────────────────────────────── */}
    {showDicaModal && bicicletaAtiva && aderenciaStr && (
      <SetupDicaModal
        dica={setupDica(bicicletaAtiva, condicao)}
        onClose={() => setShowDicaModal(false)}
      />
    )}
    </div>
  )
}

export default memo(CondicaoCard)
