import { memo } from 'react'
import Link from 'next/link'
import { IconArrowUpRight, IconCloudRain, IconWind, IconRoad, IconRosetteDiscountCheck } from '@tabler/icons-react'
import { PumpTrack } from '@/lib/types'
import { CARD_BASE, CARD_ALTURA } from '@/components/CardTrilhaAgora'

// Card de pump track no mesmo padrão do CardTrilhaAgora (24/12/2026): status em mono
// com ponto, nome em Barlow, local, chips no rodapé e curvas de nível (.sta-topo) com
// brilho roxo. Precisa de <CardTrilhaEstilos /> na página. Waze/Instagram/endereço ficam
// na página de detalhe (/pump-track/[id]).

const ROXO = '#7C3AED'
// Abaixo disso a chuva prevista não aparece (mesma régua do card de trilha).
const CHUVA_MIN_MM = 1
// Vento de 24h que já atrapalha salto/manual em pump track.
const VENTO_ALERTA_KMH = 30

const CHIP: React.CSSProperties = {
  display: 'inline-flex', alignItems: 'center', gap: 5, maxWidth: '100%', overflow: 'hidden',
  fontSize: 11, fontWeight: 500, borderRadius: 8, padding: '4px 8px', whiteSpace: 'nowrap',
}

function PumpTrackCard({ pt }: { pt: PumpTrack }) {
  const c = pt.condicao
  const homologado = !!pt.status_validacao?.includes('Homologado')
  const local = [pt.cidade, pt.uf].filter(Boolean).join(', ')
  const chuva = c?.rain_mm != null && c.rain_mm >= CHUVA_MIN_MM ? Math.round(c.rain_mm * 10) / 10 : null
  const vento = c?.wind_kmh != null && c.wind_kmh >= VENTO_ALERTA_KMH ? Math.round(c.wind_kmh) : null
  const superficie = [pt.tipo_superficie, pt.comprimento_estimado].filter(Boolean).join(' · ')

  return (
    <Link
      href={`/pump-track/${pt.id}`}
      className="sta-card sta-topo"
      style={{
        ...CARD_BASE, textDecoration: 'none', flex: 1, minWidth: 0,
        display: 'flex', flexDirection: 'column', padding: '14px 14px 13px', minHeight: CARD_ALTURA,
        background: undefined, // o fundo vem da classe .sta-topo
        ['--brilho' as string]: 'rgba(124,58,237,.13)',
      } as React.CSSProperties}
    >
      <span style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6, minHeight: 15 }}>
        <span style={{
          display: 'flex', alignItems: 'center', gap: 7, minWidth: 0,
          fontFamily: 'var(--font-dm-mono)', fontSize: 10, fontWeight: 500, letterSpacing: '.9px',
          textTransform: 'uppercase', color: '#6D28D9', whiteSpace: 'nowrap',
        }}>
          <span style={{
            width: 7, height: 7, borderRadius: '50%', background: ROXO, flexShrink: 0,
            boxShadow: '0 0 0 3px rgba(124,58,237,.18)',
          }} />
          <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>Pump track</span>
          {homologado && (
            <span title="Homologado" style={{ display: 'inline-flex', color: ROXO, flexShrink: 0 }}>
              <IconRosetteDiscountCheck size={13} />
            </span>
          )}
        </span>
        <IconArrowUpRight className="sta-seta" size={15} style={{ color: '#B5BAAE', flexShrink: 0 }} />
      </span>

      <span style={{
        fontFamily: 'var(--font-barlow-condensed)', fontSize: 22, fontWeight: 600,
        color: '#161914', lineHeight: 1.05, letterSpacing: '.2px', marginTop: 14,
        display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden',
      }}>
        {pt.nome}
      </span>
      {local && (
        <span style={{
          fontFamily: 'var(--font-dm-mono)', fontSize: 10, color: '#9AA093', marginTop: 5,
          whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
        }}>
          {local}
        </span>
      )}

      <span style={{ flex: 1 }} />

      {(superficie || chuva !== null || vento !== null) && (
        <span style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: 5, marginTop: 12 }}>
          {superficie && (
            <span style={{ ...CHIP, background: '#F2F3EE', color: '#4A5045' }}>
              <IconRoad size={13} style={{ flexShrink: 0 }} />
              <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{superficie}</span>
            </span>
          )}
          {chuva !== null && (
            <span style={{ ...CHIP, background: 'rgba(37,99,235,.08)', color: '#1D4ED8' }}>
              <IconCloudRain size={13} style={{ flexShrink: 0 }} />
              {chuva}mm em 24h
            </span>
          )}
          {vento !== null && (
            <span style={{ ...CHIP, background: 'rgba(245,158,11,.12)', color: '#B45309' }}>
              <IconWind size={13} style={{ flexShrink: 0 }} />
              Vento {vento} km/h
            </span>
          )}
        </span>
      )}
    </Link>
  )
}

export default memo(PumpTrackCard)
