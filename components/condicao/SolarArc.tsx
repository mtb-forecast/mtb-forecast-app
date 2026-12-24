'use client'

// Céu animado (sol/lua/nuvens/chuva) da seção "Luz do dia" do CondicaoCard.
// Carregado sob demanda (next/dynamic): só aparece depois do fetch do Open-Meteo.
import { useMemo } from 'react'
import { nowMinBRT } from './helpers'

function moonPhaseInfo(p: number) {
  if (p < 0.063 || p >= 0.938) return { emoji: '🌑', name: 'Lua Nova' }
  if (p < 0.188) return { emoji: '🌒', name: 'Crescente' }
  if (p < 0.313) return { emoji: '🌓', name: 'Quarto Crescente' }
  if (p < 0.438) return { emoji: '🌔', name: 'Gibosa Crescente' }
  if (p < 0.563) return { emoji: '🌕', name: 'Lua Cheia' }
  if (p < 0.688) return { emoji: '🌖', name: 'Gibosa Minguante' }
  if (p < 0.813) return { emoji: '🌗', name: 'Quarto Minguante' }
  return { emoji: '🌘', name: 'Minguante' }
}

type SkyState = 'clear' | 'partly' | 'cloudy' | 'rain' | 'night-clear' | 'night-cloudy' | 'night-rain'

function getSkyState(cloudCover: number, isRaining: boolean, srMin: number, ssMin: number): SkyState {
  const nowMin = nowMinBRT()
  const isNight = nowMin < srMin || nowMin > ssMin
  if (isNight) {
    if (isRaining)      return 'night-rain'
    if (cloudCover > 60) return 'night-cloudy'
    return 'night-clear'
  }
  if (isRaining)      return 'rain'
  if (cloudCover > 60) return 'cloudy'
  if (cloudCover > 25) return 'partly'
  return 'clear'
}

const skyBackgrounds: Record<SkyState, string> = {
  clear: [
    'radial-gradient(ellipse at 22% 22%, rgba(255,215,90,0.38) 0%, transparent 42%)',
    'radial-gradient(ellipse at 55% 0%, rgba(120,190,255,0.25) 0%, transparent 55%)',
    'linear-gradient(180deg,#0d4f8c 0%,#1a6bb5 18%,#2e8fd4 42%,#5aaee8 66%,#88c8f0 84%,#b8e0f8 100%)',
  ].join(','),
  partly: [
    'radial-gradient(ellipse at 28% 18%, rgba(255,215,90,0.22) 0%, transparent 38%)',
    'linear-gradient(180deg,#1060a8 0%,#2478c0 28%,#4a98d8 56%,#78bae8 80%,#a8d8f5 100%)',
  ].join(','),
  cloudy: [
    'radial-gradient(ellipse at 28% 5%, rgba(110,145,180,0.65) 0%, transparent 48%)',
    'radial-gradient(ellipse at 78% 28%, rgba(140,170,200,0.55) 0%, transparent 42%)',
    'radial-gradient(ellipse at 48% 65%, rgba(125,158,188,0.45) 0%, transparent 48%)',
    'linear-gradient(180deg,#3a5270 0%,#4a6585 25%,#607a98 52%,#7a95ae 76%,#96afc4 100%)',
  ].join(','),
  rain: [
    'radial-gradient(ellipse at 50% 0%, rgba(55,78,105,0.7) 0%, transparent 58%)',
    'linear-gradient(180deg,#1e2d3e 0%,#263848 26%,#2f4458 52%,#3a5268 76%,#425e76 100%)',
  ].join(','),
  'night-clear': [
    'radial-gradient(ellipse at 50% 90%, rgba(20,50,100,0.5) 0%, transparent 60%)',
    'linear-gradient(180deg,#020810 0%,#060f20 18%,#0a1830 38%,#0e2040 58%,#122848 78%,#163058 100%)',
  ].join(','),
  'night-cloudy': [
    'radial-gradient(ellipse at 50% 90%, rgba(20,50,100,0.5) 0%, transparent 60%)',
    'linear-gradient(180deg,#020810 0%,#060f20 18%,#0a1830 38%,#0e2040 58%,#122848 78%,#163058 100%)',
  ].join(','),
  'night-rain': 'linear-gradient(180deg,#050a10 0%,#080f18 30%,#0c1520 60%,#101c2a 100%)',
}

type CloudLayer = { w: number; h: number; top: number; left?: number | string; right?: number; bg: string; blur: number }

const cloudLayers: Partial<Record<SkyState, CloudLayer[]>> = {
  partly: [
    { w:130, h:55, top:8,  left:-15,   bg:'rgba(255,255,255,0.72)', blur:22 },
    { w:95,  h:42, top:22, right:0,    bg:'rgba(255,255,255,0.55)', blur:18 },
    { w:70,  h:32, top:5,  left:'38%', bg:'rgba(255,255,255,0.45)', blur:16 },
  ],
  cloudy: [
    { w:180, h:70, top:0,  left:-30,   bg:'rgba(190,208,225,0.8)',  blur:28 },
    { w:130, h:55, top:15, right:-20,  bg:'rgba(175,198,218,0.7)',  blur:24 },
    { w:100, h:45, top:30, left:'30%', bg:'rgba(185,205,222,0.65)', blur:20 },
    { w:80,  h:35, top:2,  left:'55%', bg:'rgba(195,212,228,0.6)',  blur:18 },
  ],
  rain: [
    { w:200, h:80, top:-5, left:-40,   bg:'rgba(70,90,108,0.72)',  blur:30 },
    { w:150, h:60, top:10, right:-30,  bg:'rgba(65,85,105,0.65)',  blur:26 },
    { w:110, h:48, top:28, left:'22%', bg:'rgba(75,95,112,0.6)',   blur:22 },
  ],
  'night-cloudy': [
    { w:180, h:70, top:0,  left:-30,  bg:'rgba(15,25,40,0.8)', blur:28 },
    { w:130, h:55, top:15, right:-20, bg:'rgba(12,20,35,0.7)', blur:24 },
  ],
  'night-rain': [
    { w:200, h:75, top:-5, left:-40,  bg:'rgba(15,22,35,0.8)', blur:28 },
    { w:155, h:58, top:18, right:-25, bg:'rgba(12,18,30,0.7)', blur:24 },
  ],
}

function getMoonStyle(phase: number): React.CSSProperties {
  const base: React.CSSProperties = {
    position: 'absolute', top: 14, right: 22, width: 28, height: 28,
    borderRadius: '50%', pointerEvents: 'none',
    filter: 'drop-shadow(0 0 5px rgba(210,220,190,0.5))',
  }
  if (phase < 0.03 || phase > 0.97)
    return { ...base, background: '#0a0a18', boxShadow: 'none', filter: 'none' }
  if (phase < 0.22)
    return { ...base, background: '#dde0c8', boxShadow: 'inset -11px -1px 0 rgba(4,8,24,0.92)' }
  if (phase < 0.28)
    return { ...base, background: 'linear-gradient(to left,#dde0c8 50%,rgba(4,8,24,0.95) 50%)', boxShadow: 'none' }
  if (phase < 0.47)
    return { ...base, background: '#dde0c8', boxShadow: 'inset -3px -1px 0 rgba(4,8,24,0.55)' }
  if (phase < 0.53)
    return { ...base, background: '#e8ecd6', boxShadow: '0 0 14px 6px rgba(220,228,200,0.5)', filter: 'drop-shadow(0 0 8px rgba(220,228,180,0.6))' }
  if (phase < 0.72)
    return { ...base, background: '#dde0c8', boxShadow: 'inset 3px -1px 0 rgba(4,8,24,0.55)' }
  if (phase < 0.78)
    return { ...base, background: 'linear-gradient(to right,#dde0c8 50%,rgba(4,8,24,0.95) 50%)', boxShadow: 'none' }
  return { ...base, background: '#dde0c8', boxShadow: 'inset 11px -1px 0 rgba(4,8,24,0.92)' }
}

const skyTextColors: Record<SkyState, { txt: string; sub: string }> = {
  clear:          { txt: '#fff',     sub: 'rgba(255,255,255,0.8)'  },
  partly:         { txt: '#fff',     sub: 'rgba(255,255,255,0.75)' },
  cloudy:         { txt: '#1F2937', sub: '#374151'                 },
  rain:           { txt: '#F3F4F6', sub: '#D1D5DB'                 },
  'night-clear':  { txt: '#E2E8F0', sub: '#94A3B8'                 },
  'night-cloudy': { txt: '#D1D5DB', sub: '#6B7280'                 },
  'night-rain':   { txt: '#CBD5E1', sub: '#6B7280'                 },
}


// Calcula posição do sol na curva Bezier que coincide com o path SVG
// P0=(30,130) P1=(170,18) P2=(310,130) — viewBox 340×158
function getSunPosition(sunriseStr: string, sunsetStr: string): { left: string; top: string } | null {
  const toMin = (t: string) => { const [h, m] = t.split(':').map(Number); return h * 60 + (m || 0) }
  const nowMin = nowMinBRT()
  const srMin = toMin(sunriseStr)
  const ssMin = toMin(sunsetStr)
  const total = ssMin - srMin
  if (total <= 0) return null
  const t = Math.max(0, Math.min(1, (nowMin - srMin) / total))
  const x = (1-t)*(1-t)*30  + 2*(1-t)*t*170 + t*t*310
  const y = (1-t)*(1-t)*130 + 2*(1-t)*t*18  + t*t*130
  return { left: `${(x / 340) * 100}%`, top: `${(y / 158) * 100}%` }
}

export default function SolarArc({ sunrise, sunset, cloudCover, isRaining, moonPhase, tempC }: {
  sunrise: string; sunset: string
  cloudCover: number; isRaining: boolean; moonPhase: number; tempC?: number
}) {
  const toMin = (t: string) => { const [h, m] = t.split(':').map(Number); return h * 60 + (m || 0) }
  const nowMin = nowMinBRT()
  const srMin  = toMin(sunrise), ssMin = toMin(sunset)
  const totalMin = ssMin - srMin
  const dh = Math.floor(totalMin / 60), dm = totalMin % 60

  const skyState       = getSkyState(cloudCover, isRaining, srMin, ssMin)
  const isNightState   = skyState.startsWith('night')
  const isRainingVisual = skyState === 'rain' || skyState === 'night-rain'

  const { txt, sub } = skyTextColors[skyState]

  const sunPos = !isNightState ? getSunPosition(sunrise, sunset) : null

  // Estrelas como divs CSS — posições e timings pseudo-aleatórios fixos
  const stars = useMemo(() =>
    Array.from({ length: 55 }, (_, i) => ({
      left:       `${(i * 61.8) % 96 + 2}%`,
      top:        `${(i * 43.2) % 70 + 2}%`,  // max ~72% do sky area (≈ 114px de 158px)
      size:       0.8 + (i * 0.17) % 2.2,
      opacityMax: 0.5  + (i * 0.019) % 0.5,
      opacityMin: 0.15 + (i * 0.011) % 0.25,
      duration:   2.5  + (i * 0.31)  % 3.5,   // 2.5s–6s por estrela
      delay:      (i * 0.17) % 4,              // até 4s de delay individual
    }))
  , [])

  const rainDrops = useMemo(() =>
    Array.from({ length: 28 }, (_, i) => ({
      left:     `${(i * 37.3) % 110 - 5}%`,
      top:      `${(i * 53.7) % 110 - 10}%`,
      height:   10 + (i * 7.3) % 18,
      delay:    `${(i * 0.07) % 0.7}s`,
      duration: `${0.55 + (i * 0.03) % 0.3}s`,
      opacity:  0.2 + (i * 0.023) % 0.35,
    }))
  , [])

  const moon = moonPhaseInfo(moonPhase)

  return (
    <div style={{ overflow: 'hidden', position: 'relative', background: skyBackgrounds[skyState] }}>
      <style>{`
        @keyframes rainFall {
          from { transform: rotate(12deg) translateY(-20px); }
          to   { transform: rotate(12deg) translateY(160px); }
        }
        @keyframes star-twinkle {
          0%, 100% { opacity: var(--star-opacity-min); }
          50%      { opacity: var(--star-opacity-max); }
        }
      `}</style>

      {/* ── Sky area — altura fixa que define o espaço do céu ──────────── */}
      <div style={{ position: 'relative', height: 158, overflow: 'hidden' }}>

        {/* Estrelas — CSS divs com twinkle individualizado, só à noite */}
        {isNightState && stars.map((s, i) => (
          <div key={i} style={{
            position: 'absolute', borderRadius: '50%', background: '#fff',
            width: s.size, height: s.size, left: s.left, top: s.top,
            pointerEvents: 'none',
            ['--star-opacity-min' as string]: skyState === 'night-cloudy' ? s.opacityMin * 0.25 : s.opacityMin,
            ['--star-opacity-max' as string]: skyState === 'night-cloudy' ? s.opacityMax * 0.25 : s.opacityMax,
            animation: `star-twinkle ${s.duration}s ${s.delay}s ease-in-out infinite`,
          } as React.CSSProperties} />
        ))}

        {/* Nuvens CSS com blur */}
        {(cloudLayers[skyState] ?? []).map((c, i) => (
          <div key={i} style={{
            position: 'absolute', borderRadius: '50%', pointerEvents: 'none',
            width: c.w, height: c.h, top: c.top,
            ...(c.left  !== undefined ? { left:  c.left  } : {}),
            ...(c.right !== undefined ? { right: c.right } : {}),
            background: c.bg, filter: `blur(${c.blur}px)`,
          }} />
        ))}

        {/* Gotas de chuva animadas */}
        {isRainingVisual && rainDrops.map((d, i) => (
          <div key={i} style={{
            position: 'absolute', width: 1.5, height: d.height,
            left: d.left, top: d.top, borderRadius: 1,
            background: 'linear-gradient(to bottom, transparent, rgba(180,210,240,0.55))',
            transform: 'rotate(12deg)',
            animation: `rainFall ${d.duration} ${d.delay} linear infinite`,
            opacity: d.opacity, pointerEvents: 'none',
          }} />
        ))}

        {/* Temperatura ao vivo — canto superior esquerdo */}
        {tempC != null && (
          <div style={{
            position: 'absolute', top: 12, left: 14, zIndex: 3,
            pointerEvents: 'none',
          }}>
            <span style={{
              fontFamily: "var(--font-barlow-condensed), sans-serif",
              fontWeight: 800, fontSize: 36, lineHeight: 1,
              color: txt, letterSpacing: '-0.02em',
              textShadow: isNightState ? '0 1px 6px rgba(0,0,0,0.5)' : '0 1px 4px rgba(0,0,0,0.15)',
            }}>
              {tempC}°
            </span>
          </div>
        )}

        {/* Lua — posição fixa canto superior direito */}
        {isNightState && moonPhase > 0.03 && (
          <div style={getMoonStyle(moonPhase)} />
        )}

        {/* Sol — posição calculada pela mesma curva Bezier do arco SVG */}
        {sunPos && (
          <div style={{
            position: 'absolute', left: sunPos.left, top: sunPos.top,
            transform: 'translate(-50%, -50%)',
            width: 32, height: 32, borderRadius: '50%', pointerEvents: 'none', zIndex: 2,
            background: 'radial-gradient(circle,#fff 18%,#ffe566 48%,transparent 70%)',
            boxShadow: '0 0 20px 10px rgba(255,210,80,0.45)',
          }} />
        )}

        {/* Arco SVG — só durante o dia; à noite removido do DOM */}
        {!isNightState && (
          <svg
            style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none', zIndex: 1 }}
            viewBox="0 0 340 158"
            preserveAspectRatio="none"
          >
            <path
              d="M30,130 Q170,18 310,130"
              stroke="rgba(255,255,255,0.22)"
              strokeWidth="1"
              fill="none"
              strokeDasharray="2 5"
              vectorEffect="non-scaling-stroke"
            />
          </svg>
        )}
      </div>

      {/* Info row: nascer · duração+lua · pôr */}
      <div style={{
        display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        padding: '8px 16px 12px',
      }}>
        <div>
          <div style={{ fontSize: 13, fontWeight: 700, color: txt }}>{sunrise}</div>
          <div style={{ fontSize: 9, color: sub }}>nascer do sol</div>
        </div>
        <div style={{ textAlign: 'center' }}>
          <div style={{ fontSize: 10, color: sub }}>
            {`${dh}h${dm > 0 ? String(dm).padStart(2, '0') + 'm' : ''} de luz`}
          </div>
          <div style={{ fontSize: 12, color: sub, marginTop: 3 }}>
            {moon.emoji} <span style={{ fontSize: 10 }}>{moon.name}</span>
          </div>
        </div>
        <div style={{ textAlign: 'right' }}>
          <div style={{ fontSize: 13, fontWeight: 700, color: txt }}>{sunset}</div>
          <div style={{ fontSize: 9, color: sub }}>pôr do sol</div>
        </div>
      </div>
    </div>
  )
}
