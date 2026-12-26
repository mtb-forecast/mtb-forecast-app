// Logo do MTB Forecaster (26/12/2026). Os SVGs em public/brand/ são os arquivos oficiais,
// sem alteração: não redesenhar nem recolorir. Fundo escuro (#0E0F0D, #141612 e afins) usa
// tone="escuro"; fundo claro (#F5F6F2, #FFFFFF) usa tone="claro".
// <img> nativo: SVG estático em public/, não passa pelo otimizador do next/image.

export type LogoVariant = 'horizontal' | 'vertical' | 'simbolo'
export type LogoTone = 'escuro' | 'claro' | 'mono-branco' | 'mono-preto'

// Proporção (largura / altura) do viewBox de cada variante
const PROPORCAO: Record<LogoVariant, number> = {
  horizontal: 316.69 / 91.6,
  vertical: 138.11 / 180.4,
  simbolo: 120.11 / 91.6,
}

const ARQUIVO_TOM: Record<LogoTone, string> = {
  escuro: 'fundo-escuro',
  claro: 'fundo-claro',
  'mono-branco': 'mono-branco',
  'mono-preto': 'mono-preto',
}

export function logoSrc(variant: LogoVariant, tone: LogoTone): string {
  return `/brand/${variant}-${ARQUIVO_TOM[tone]}.svg`
}

export default function Logo({ variant = 'horizontal', tone = 'escuro', height = 40, className, style }: {
  variant?: LogoVariant
  tone?: LogoTone
  height?: number
  className?: string
  style?: React.CSSProperties
}) {
  const width = Math.round(height * PROPORCAO[variant])
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={logoSrc(variant, tone)}
      alt="MTB Forecaster"
      width={width}
      height={height}
      className={className}
      style={{ display: 'block', width, height, ...style }}
    />
  )
}

// Header: logo horizontal; em telas estreitas (até `quebra` px), só o símbolo.
export function LogoHeader({ tone = 'escuro', height = 40, quebra = 480 }: {
  tone?: LogoTone; height?: number; quebra?: number
}) {
  return (
    <>
      <style>{`
        .logo-hdr-curto { display: none !important; }
        @media (max-width: ${quebra}px) {
          .logo-hdr-largo { display: none !important; }
          .logo-hdr-curto { display: block !important; }
        }
      `}</style>
      <Logo variant="horizontal" tone={tone} height={height} className="logo-hdr-largo" />
      <Logo variant="simbolo" tone={tone} height={height} className="logo-hdr-curto" />
    </>
  )
}
