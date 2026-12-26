'use client'

import type { Condicao } from '@/lib/types'
import { lerClima, ROTULO_SO_CLIMA } from '@/lib/climaSemFavorito'
import { COR } from '@/components/CardTrilhaAgora'

// Hero de /trilhas/[id] para trilha SEM monitoramento (sem favorito): só clima, sem solo
// nem veredicto. Mesmo visual dos tiles do VeredictoHero. Client porque a última chuva
// anda com o relógio do navegador (ultima_chuva_h + horas desde gerado_em).

function fmtHoras(h: number): string {
  if (h < 1) return 'agora há pouco'
  if (h < 24) return `há ${Math.round(h)}h`
  const d = Math.floor(h / 24); const r = Math.round(h % 24)
  return `há ${d}d${r ? ` ${r}h` : ''}`
}

function fmtMm(mm: number): string {
  return `${mm < 0.5 ? 0 : mm.toFixed(mm < 10 ? 1 : 0)}mm`
}

export default function ClimaHero({ condicao }: { condicao: Condicao }) {
  const clima = lerClima(condicao)
  const geradoEm = new Date(condicao.gerado_em).getTime()
  const drift = Number.isNaN(geradoEm) ? 0 : Math.max(0, (Date.now() - geradoEm) / 3600000)
  const blocos = condicao.previsao_24h ?? []
  const chuva24 = blocos.reduce((s, b) => s + (Number(b.rain_mm) || 0), 0)
  // Sem chuva >= 0,2mm na janela do histórico (2 dias+): não é "nunca choveu"
  const ultima = condicao.ultima_chuva_h != null
    ? fmtHoras(condicao.ultima_chuva_h + drift)
    : condicao.historico_atualizado_em ? 'há +2 dias' : '—'

  const tiles: { rotulo: string; valor: string; sub?: string; cor?: string }[] = [
    { rotulo: 'Última chuva', valor: ultima },
    {
      rotulo: 'Ontem e hoje',
      valor: clima?.chuvaOntemHojeMm != null ? fmtMm(clima.chuvaOntemHojeMm) : '—',
      sub: clima?.chuvaOntemHojeMm != null ? 'de chuva' : undefined,
    },
    {
      rotulo: 'Chuva 24h',
      valor: blocos.length ? fmtMm(chuva24) : '—',
      sub: blocos.length ? 'prevista' : undefined,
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
      <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
        <span style={{
          width: 12, height: 12, borderRadius: '50%', background: COR.azul, flexShrink: 0,
          boxShadow: '0 0 0 5px rgba(124,179,232,.22)',
        }} />
        <span style={{
          fontFamily: 'var(--font-barlow-condensed)', fontWeight: 700, fontSize: 'clamp(28px, 6vw, 38px)',
          textTransform: 'uppercase', letterSpacing: '.5px', lineHeight: 1, color: '#A9CDF0',
        }}>
          {ROTULO_SO_CLIMA}
        </span>
      </div>
      <div style={{ fontFamily: 'var(--font-dm-sans)', fontSize: 13, color: 'rgba(209,213,219,.75)', marginTop: 8 }}>
        Tempo no local da trilha. Favorite para ver o solo, a previsão e o histórico detalhados.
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
