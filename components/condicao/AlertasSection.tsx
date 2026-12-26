'use client'

import type { ReactNode } from 'react'
import { IconAlertTriangle, IconWind, IconDroplet, IconInfoCircle, IconUmbrella } from '@tabler/icons-react'
import type { Condicao, PrevisaoBloco } from '@/lib/types'
import { windColor, deveAlertarRajada, rajadaSeveridade } from '@/lib/display'
import { aderSev, SEC } from './helpers'

// Seção "Alertas" do CondicaoCard: aderência futura, rajada histórica e prevista,
// vento histórico, chuva prevista, relato de rider e fatores de atenção. Calor e fogo
// (alertas_trilha) entram na mesma lista: os graves (fogo perto, calor extremo) em
// `antes`, os outros em `depois`.

export function calcularAlertas(condicao: Condicao, exposicao: string | undefined, isAlertaVeredicto: boolean) {
  const hasAlerta = !!(condicao.aderencia_futura_status && condicao.aderencia_futura_label &&
    aderSev(condicao.aderencia_futura_status) > aderSev(condicao.aderencia_status))
  const nivelVento    = condicao.alerta_vento_nivel ?? 0
  const sevRajada     = rajadaSeveridade(condicao.rajada_max_kmh, exposicao)
  const temRajada     = sevRajada > 0
  // Rajada HISTÓRICA (já observada nas últimas 48h) — distinta de sevRajada/rCfg
  // acima, que é a rajada PREVISTA (forecast). Campo próprio: alerta_rajada_kmh.
  const alertaRajadaHist = deveAlertarRajada(condicao.alerta_rajada_kmh, exposicao)
  const blocoPicoRajada = (condicao.previsao_24h ?? []).reduce<PrevisaoBloco | null>(
    (pico, b) => ((b.rajada_max ?? 0) > (pico?.rajada_max ?? 0) ? b : pico), null
  )
  const chuvasPrev   = condicao.previsao_24h?.filter(b => b.rain_mm > 1) ?? []
  const temChuva24h  = chuvasPrev.length > 0

  const ventoTextos: Record<number, { titulo: string; msg: string; cor: string; border: string }> = {
    1: { titulo: 'Vento moderado a forte nas últimas 48h', cor: '#713f12', border: '#fde047',
         msg: 'Ventos entre 55–65 km/h podem quebrar galhos de árvores com saúde comprometida.' },
    2: { titulo: 'Ventos fortes nas últimas 48h', cor: '#7c2d12', border: '#fdba74',
         msg: 'Ventos entre 65–90 km/h podem derrubar árvores. Avalie as condições antes de pedalar.' },
    3: { titulo: 'Risco alto — vento de tempestade', cor: '#7f1d1d', border: '#fca5a5',
         msg: 'Ventos acima de 90 km/h com risco severo de obstrução. Avalie presencialmente.' },
  }
  const vCfg = nivelVento > 0 ? ventoTextos[Math.min(nivelVento, 3) as 1 | 2 | 3] : null

  // Rajada prevista (forecast) — distinto do vento histórico acima: aqui é o que
  // AINDA VAI acontecer, não o que já foi observado. Nível 2 = tempestade (≥40 km/h),
  // risco estrutural (queda de árvore), independente da aderência do solo.
  const rajadaTextos: Record<1 | 2, { titulo: string; cor: string; border: string; bg: string }> = {
    1: { titulo: 'Rajada prevista', cor: '#374151', border: '#E5E7EB', bg: '#F9FAFB' },
    2: { titulo: 'Tempestade prevista — risco de queda de árvore', cor: '#7f1d1d', border: '#fca5a5', bg: '#fef2f2' },
  }
  const rCfg = sevRajada > 0 ? rajadaTextos[sevRajada as 1 | 2] : null

  const hasAlertas = nivelVento > 0 || temRajada || temChuva24h || hasAlerta || isAlertaVeredicto || alertaRajadaHist

  return {
    hasAlerta, hasAlertas, sevRajada, temRajada, alertaRajadaHist,
    blocoPicoRajada, chuvasPrev, temChuva24h, vCfg, rCfg,
  }
}

export default function AlertasSection({ condicao, exposicao, isAlertaVeredicto, alertas, antes, depois }: {
  condicao: Condicao
  exposicao?: string
  isAlertaVeredicto: boolean
  alertas: ReturnType<typeof calcularAlertas>
  antes?: ReactNode
  depois?: ReactNode
}) {
  const {
    hasAlerta, sevRajada, temRajada, alertaRajadaHist,
    blocoPicoRajada, chuvasPrev, temChuva24h, vCfg, rCfg,
  } = alertas

  return (
    <div>
      <div style={{ ...SEC, marginBottom: 10 }}>Alertas</div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        {antes}

        {/* Aderência futura */}
        {hasAlerta && (
          <div style={{ background: '#FFFBEB', borderLeft: '3px solid #F59E0B', borderRadius: 8, padding: '8px 12px', display: 'flex', flexDirection: 'column', gap: 3 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, color: '#92400E', fontWeight: 600 }}>
              <IconAlertTriangle size={13} style={{ color: '#F59E0B' }} />
              Previsão {condicao.aderencia_futura_label}: {condicao.aderencia_futura_status}
              {condicao.aderencia_futura_rain != null && condicao.aderencia_futura_rain > 0
                ? <span className="font-mono"> ({condicao.aderencia_futura_rain.toFixed(1)}mm previstos)</span> : null}
            </div>
            <span style={{ fontSize: 11, color: '#B45309', paddingLeft: 19 }}>Evite a trilha neste período.</span>
          </div>
        )}

        {/* Rajada histórica (já observada nas últimas 48h) */}
        {alertaRajadaHist && condicao.alerta_rajada_kmh != null && (
          <div style={{ background: '#FFFBEB', borderLeft: '3px solid #F59E0B', borderRadius: 8, padding: '8px 12px' }}>
            <div style={{ fontSize: 12, color: '#713f12', fontWeight: 600 }}>
              🟡 Rajadas registradas nas últimas 48h
              <span className="font-mono"> · {condicao.alerta_rajada_kmh.toFixed(0)} km/h</span>
            </div>
            <p style={{ fontSize: 11, color: '#a16207', margin: '3px 0 0', paddingLeft: 19 }}>
              {exposicao?.toLowerCase() === 'aberta'
                ? <>Trilha exposta — risco em descidas rápidas e cristas.</>
                : <>Mesmo em trilha fechada, rajadas acima de <span className="font-mono">50 km/h</span> podem atingir clareiras.</>}
            </p>
          </div>
        )}

        {/* Vento histórico */}
        {vCfg && (
          <div style={{ background: '#FEFCE8', borderLeft: `3px solid ${vCfg.border}`, borderRadius: 8, padding: '8px 12px' }}>
            <div style={{ fontSize: 12, color: vCfg.cor, fontWeight: 600, marginBottom: 3 }}>
              <IconWind size={12} style={{ marginRight: 5 }} />
              {vCfg.titulo}
              {condicao.alerta_vento_kmh != null && <span className="font-mono"> · {condicao.alerta_vento_kmh.toFixed(0)} km/h</span>}
            </div>
            <p style={{ fontSize: 11, color: vCfg.cor, margin: 0, opacity: 0.8, paddingLeft: 19 }}>{vCfg.msg}</p>
          </div>
        )}

        {/* Rajada prevista (forecast) */}
        {rCfg && condicao.rajada_max_kmh != null && (
          <div style={{ background: rCfg.bg, borderLeft: `3px solid ${rCfg.border}`, borderRadius: 8, padding: '8px 12px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 12, color: rCfg.cor, fontWeight: sevRajada === 2 ? 600 : 400 }}>
              <IconWind size={14} style={{ color: windColor(condicao.rajada_max_kmh) }} />
              <span>
                <b>{rCfg.titulo}</b>: até <b className="font-mono">{condicao.rajada_max_kmh.toFixed(0)} km/h</b>{' '}
                {blocoPicoRajada && (blocoPicoRajada.rajada_max ?? 0) > 0
                  ? <>entre <b className="font-mono">{blocoPicoRajada.label}</b></>
                  : 'nas próximas 24h'}
              </span>
            </div>
            {sevRajada === 2 && (
              <p style={{ fontSize: 11, color: rCfg.cor, margin: '3px 0 0', opacity: 0.8, paddingLeft: 22 }}>
                Rajadas acima de 40 km/h podem derrubar árvores ou galhos — avalie as condições antes de pedalar.
              </p>
            )}
          </div>
        )}

        {/* Chuva prevista */}
        {temChuva24h && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, background: '#F9FAFB', borderRadius: 8, padding: '8px 12px', fontSize: 12, color: '#374151' }}>
            <IconDroplet size={14} style={{ color: '#3B82F6' }} />
            <span className="font-mono">
              Chuva prevista: {chuvasPrev.map(b => `${b.rain_mm.toFixed(1)}mm (${b.label})`).join(', ')}
            </span>
          </div>
        )}

        {/* Relato de rider — destaque especial */}
        {isAlertaVeredicto && condicao.motivo_veredicto?.startsWith('Relato') && (
          <div style={{ background: '#FEF3C7', borderLeft: '3px solid #D97706', borderRadius: 8, padding: '10px 12px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, color: '#92400E', fontWeight: 700, marginBottom: 3 }}>
              <IconUmbrella size={13} style={{ color: '#D97706' }} />
              Avaliação de rider
            </div>
            <span style={{ fontSize: 12, color: '#78350F', paddingLeft: 19, display: 'block' }}>
              {condicao.motivo_veredicto} — verifique as condições antes de pedalar
            </span>
          </div>
        )}

        {/* Fallback: motivo do veredicto quando nenhum alerta específico foi disparado */}
        {isAlertaVeredicto && !hasAlerta && !vCfg && !temRajada && !temChuva24h && condicao.motivo_veredicto && !condicao.motivo_veredicto.startsWith('Relato') && (
          <div style={{ background: '#FFFBEB', borderLeft: '3px solid #F59E0B', borderRadius: 8, padding: '8px 12px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, color: '#92400E', fontWeight: 600, marginBottom: 4 }}>
              <IconInfoCircle size={13} style={{ color: '#F59E0B' }} />
              Fatores de atenção
            </div>
            <span style={{ fontSize: 11, color: '#B45309', paddingLeft: 19, display: 'block' }}>
              {condicao.motivo_veredicto}
            </span>
          </div>
        )}

        {depois}
      </div>
    </div>
  )
}
