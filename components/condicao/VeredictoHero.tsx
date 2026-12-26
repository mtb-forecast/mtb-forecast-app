'use client'

import { useMemo } from 'react'
import type { Condicao } from '@/lib/types'
import { selecionarVeredicto, veredictoComAlerta } from '@/lib/veredicto'
import { classificarVeredicto, SOLO_CURTO, type Tom } from '@/components/CardTrilhaAgora'
import { recalcularSolo } from './helpers'

// Veredicto + indicadores no hero escuro de /trilhas/[id]: a resposta de "posso
// pedalar?" sem rolar. Client porque recalcularSolo usa o fuso do navegador — roda
// igual ao CondicaoCard, então "seca em ~Xh" bate com a régua do card.

// Tons claros (legíveis sobre o fundo #141612)
const COR_ESCURO: Record<Tom, string> = {
  verde: '#4ADE80', amarelo: '#FBBF24', vermelho: '#F87171', azul: '#A9CDF0', cinza: '#9AA093',
}
const HALO_ESCURO: Record<Tom, string> = {
  verde: 'rgba(74,222,128,.22)', amarelo: 'rgba(251,191,36,.22)', vermelho: 'rgba(248,113,113,.22)', azul: 'rgba(124,179,232,.22)', cinza: 'rgba(154,160,147,.2)',
}

function fmtHoras(h: number): string {
  if (h < 1) return 'agora há pouco'
  if (h < 24) return `há ${Math.round(h)}h`
  const d = Math.floor(h / 24); const r = Math.round(h % 24)
  return `há ${d}d${r ? ` ${r}h` : ''}`
}

function fmtPrazo(h: number): string {
  if (h < 24) return `~${Math.max(1, Math.round(h))}h`
  const d = Math.floor(h / 24); const r = Math.round(h % 24)
  return `~${d}d${r ? ` ${r}h` : ''}`
}

export default function VeredictoHero({ condicao, exposicao, fechada }: {
  condicao: Condicao; exposicao?: string
  // Status 'fechada' relatado pelos riders vence o modelo (igual ao CardTrilhaAgora)
  fechada?: boolean
}) {
  const base = selecionarVeredicto(condicao.veredicto, condicao.veredicto_12h) ?? condicao.veredicto
  // Mesma regra do CondicaoCard e dos cards de lista (lib/veredicto.ts)
  const modelo = classificarVeredicto(veredictoComAlerta(base, condicao, exposicao) ?? base)
  const { tom, label } = fechada ? { tom: 'vermelho' as Tom, label: 'Trilha fechada' } : modelo
  const solo = useMemo(() => recalcularSolo(condicao), [condicao])

  const soloInfo = condicao.aderencia_status ? SOLO_CURTO[condicao.aderencia_status.trim()] ?? null : null
  const seco = soloInfo?.chave === 'seco'
  const chuva24 = (condicao.previsao_24h ?? []).reduce((s, b) => s + (Number(b.rain_mm) || 0), 0)

  const tiles: { rotulo: string; valor: string; sub?: string; cor?: string }[] = [
    {
      rotulo: 'Solo',
      valor: soloInfo?.texto.replace('Solo ', '') ?? '—',
      sub: !seco && solo.horasParaGrip > 0 ? `bom em ${fmtPrazo(solo.horasParaGrip)}` : undefined,
    },
    {
      rotulo: 'Última chuva',
      valor: condicao.ultima_chuva_h != null ? fmtHoras(solo.ultimaChuvaH) : '—',
    },
    {
      rotulo: 'Chuva 24h',
      valor: condicao.previsao_24h?.length ? `${chuva24 < 0.5 ? 0 : chuva24.toFixed(chuva24 < 10 ? 1 : 0)}mm` : '—',
      sub: condicao.previsao_24h?.length ? 'prevista' : undefined,
      cor: chuva24 >= 1 ? '#93B4F5' : undefined,
    },
    {
      rotulo: 'Temperatura',
      valor: condicao.temp_max != null ? `${condicao.temp_max}°` : '—',
      sub: condicao.temp_min != null ? `mín ${condicao.temp_min}°` : undefined,
    },
  ]

  return (
    <div style={{ marginTop: 22 }}>
      <div style={{ display: 'flex', alignItems: 'flex-end', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <span style={{
            width: 12, height: 12, borderRadius: '50%', background: COR_ESCURO[tom], flexShrink: 0,
            boxShadow: `0 0 0 5px ${HALO_ESCURO[tom]}`,
          }} />
          <span style={{
            fontFamily: 'var(--font-barlow-condensed)', fontWeight: 700, fontSize: 'clamp(28px, 6vw, 38px)',
            textTransform: 'uppercase', letterSpacing: '.5px', lineHeight: 1, color: COR_ESCURO[tom],
          }}>
            {label}
          </span>
        </div>
      </div>

      <div className="vh-tiles" style={{ display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))', gap: 8, marginTop: 16 }}>
        <style>{'@media (max-width:520px){.vh-tiles{grid-template-columns:repeat(2,minmax(0,1fr))!important}}'}</style>
        {tiles.map(t => (
          <div key={t.rotulo} style={{
            background: 'rgba(255,255,255,.05)', border: '1px solid rgba(255,255,255,.08)',
            borderRadius: 12, padding: '10px 12px', minWidth: 0,
          }}>
            <div style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 9, letterSpacing: '1px', textTransform: 'uppercase', color: 'rgba(154,160,147,.8)' }}>
              {t.rotulo}
            </div>
            <div style={{
              fontFamily: 'var(--font-barlow-condensed)', fontWeight: 600, fontSize: 22, lineHeight: 1.1,
              color: t.cor ?? '#F4F3EF', marginTop: 4, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
            }}>
              {t.valor}
            </div>
            {t.sub && (
              <div style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, color: 'rgba(154,160,147,.75)', marginTop: 2, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                {t.sub}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
