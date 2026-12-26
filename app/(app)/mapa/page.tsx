'use client'

import { useEffect, useRef, useState } from 'react'
import { useRouter } from 'next/navigation'
import { supabase, getClientUser } from '@/lib/supabase'
import type { Condicao } from '@/lib/types'
import { decodePolyline } from '@/lib/polyline'
import { condicoesArray } from '@/lib/display'
import { fetchStatusAtivoPorTrilha } from '@/lib/statusTrilha'
import { buscarChuvaRecente, formatarChuvaRecente, CHUVA_RECENTE_MIN_MM, type PontoChuva } from '@/lib/chuvaRecente'
import { buscarAlertasRisco, ESTILO_ALERTA, type AlertaRisco } from '@/lib/alertasRisco'
import { ROTULO_SO_CLIMA } from '@/lib/climaSemFavorito'
import {
  resumirTrilha, CardTrilhaEstilos, COR, TEXTO_TOM, FUNDO_TOM, BRILHO, type Tom, type SoloChave,
} from '@/components/CardTrilhaAgora'
import 'leaflet/dist/leaflet.css'

// Popup do mapa no mesmo padrão do CardTrilhaAgora (24/12/2026): cor/status/solo vêm de
// resumirTrilha (mesma regra do app inteiro, inclusive "Trilha fechada" dos riders).
// Chuva desde o último report (lib/chuvaRecente.ts, 25/12/2026): mesmo aviso dos cards, buscado
// em lote depois que o mapa abre; o popup é reconstruído só nas trilhas com chuva >= 0,5 mm.

type TrilhaMapData = {
  id: string
  name: string
  lat: number
  lon: number
  polyline?: string | null
  exposicao?: string | null
  regiao?: string | null
  localidades?: { cidade: string; estado: string; localidade: string | null } | null
  condicoes?: Pick<Condicao,
    'veredicto' | 'veredicto_12h' | 'chuva_solo_48h' | 'ultima_chuva_h' |
    'rajada_max_kmh' | 'alerta_vento_nivel' | 'aderencia_status' | 'gerado_em'>[]
}

type PumpTrackMapData = {
  id: string
  nome: string
  latitude: number
  longitude: number
  cidade: string | null
  uf: string | null
  tipo_superficie: string | null
  comprimento_estimado: string | null
  condicoes_pumptrack?: { rain_mm: number | null; wind_kmh: number | null; gerado_em: string }[]
}

const ROXO = '#7C3AED'

// Nomes vêm do banco (cadastro de usuário) e entram em HTML do Leaflet: escapar sempre.
function esc(v: string | null | undefined): string {
  return (v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]!))
}

function ultimaChuvaTexto(h: number | null | undefined): string | null {
  if (h == null) return null
  if (h < 1) return 'Choveu agora há pouco'
  if (h < 24) return `Última chuva há ${Math.round(h)}h`
  const d = Math.floor(h / 24)
  return d > 7 ? 'Sem chuva há mais de 7 dias' : `Última chuva há ${d}d`
}

// Ícones Tabler em SVG puro (o HTML do popup do Leaflet não renderiza React). Paths
// copiados de @tabler/icons-react — os mesmos ícones dos chips do CardTrilhaAgora.
const ICONES = {
  sol:      { fill: false, d: ['M8 12a4 4 0 1 0 8 0a4 4 0 1 0 -8 0', 'M3 12h1m8 -9v1m8 8h1m-9 8v1m-6.4 -15.4l.7 .7m12.1 -.7l-.7 .7m0 11.4l.7 .7m-12.1 -.7l-.7 .7'] },
  gota:     { fill: false, d: ['M7.502 19.423c2.602 2.105 6.395 2.105 8.996 0c2.602 -2.105 3.262 -5.708 1.566 -8.546l-4.89 -7.26c-.42 -.625 -1.287 -.803 -1.936 -.397a1.376 1.376 0 0 0 -.41 .397l-4.893 7.26c-1.695 2.838 -1.035 6.441 1.567 8.546'] },
  gotaCheia:{ fill: true,  d: ['M10.708 2.372a2.382 2.382 0 0 0 -.71 .686l-4.892 7.26c-1.981 3.314 -1.22 7.466 1.767 9.882c2.969 2.402 7.286 2.402 10.254 0c2.987 -2.416 3.748 -6.569 1.795 -9.836l-4.919 -7.306c-.722 -1.075 -2.192 -1.376 -3.295 -.686z'] },
  chuva:    { fill: false, d: ['M7 18a4.6 4.4 0 0 1 0 -9a5 4.5 0 0 1 11 2h1a3.5 3.5 0 0 1 0 7', 'M11 13v2m0 3v2m4 -5v2m0 3v2'] },
  alerta:   { fill: false, d: ['M12 9v4', 'M10.363 3.591l-8.106 13.534a1.914 1.914 0 0 0 1.636 2.871h16.214a1.914 1.914 0 0 0 1.636 -2.87l-8.106 -13.536a1.914 1.914 0 0 0 -3.274 0', 'M12 16h.01'] },
  relogio:  { fill: false, d: ['M3 12a9 9 0 1 0 18 0a9 9 0 0 0 -18 0', 'M12 7v5l3 3'] },
  pista:    { fill: false, d: ['M4 19l4 -14', 'M16 5l4 14', 'M12 8v-2', 'M12 13v-2', 'M12 18v-2'] },
  vento:    { fill: false, d: ['M5 8h8.5a2.5 2.5 0 1 0 -2.34 -3.24', 'M3 12h15.5a2.5 2.5 0 1 1 -2.34 3.24', 'M4 16h5.5a2.5 2.5 0 1 1 -2.34 3.24'] },
  seta:     { fill: false, d: ['M5 12l14 0', 'M13 18l6 -6', 'M13 6l6 6'] },
  fogo:     { fill: false, d: ['M12 12c2 -2.96 0 -7 -1 -8c0 3.038 -1.773 4.741 -3 6c-1.226 1.26 -2 3.24 -2 5a6 6 0 1 0 12 0c0 -1.532 -1.056 -3.94 -2 -5c-1.786 3 -2.791 3 -4 2z'] },
  calor:    { fill: false, d: ['M10 13.5a4 4 0 1 0 4 0v-8.5a2 2 0 0 0 -4 0v8.5', 'M10 9l4 0'] },
} as const
type NomeIcone = keyof typeof ICONES

function icone(nome: NomeIcone, size = 13): string {
  const { fill, d } = ICONES[nome]
  const attrs = fill
    ? 'fill="currentColor" stroke="none"'
    : 'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 24 24" ${attrs} style="flex-shrink:0" aria-hidden="true">${d.map(p => `<path d="${p}"/>`).join('')}</svg>`
}

const ICONE_SOLO: Record<SoloChave, NomeIcone> = { seco: 'sol', umido: 'gota', escorregadio: 'gotaCheia' }

function chip(estilo: string, nome: NomeIcone, texto: string): string {
  return `<span style="${estilo}">${icone(nome)}<span style="overflow:hidden;text-overflow:ellipsis">${esc(texto)}</span></span>`
}

const CHIP_CSS = 'display:inline-flex;align-items:center;gap:5px;max-width:100%;font-size:11px;font-weight:500;border-radius:8px;padding:4px 8px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'
const CHIP_NEUTRO = CHIP_CSS + 'background:#F2F3EE;color:#4A5045;'
const CHIP_CHUVA = CHIP_CSS + 'background:rgba(37,99,235,.08);color:#1D4ED8;'
const CHIP_ALERTA = CHIP_CSS + 'background:rgba(245,158,11,.12);color:#B45309;'
const CHIP_RECENTE = CHIP_CSS + 'background:rgba(245,158,11,.14);color:#B45309;'
// Calor e fogo (lib/alertasRisco.ts): mesmas cores e texto do chip do CardTrilhaAgora
function chipAlerta(a: AlertaRisco): string {
  const e = ESTILO_ALERTA[a.nivel]
  return chip(CHIP_CSS + `font-weight:600;background:${e.chipFundo};color:${e.chipTexto};`, a.tipo === 'incendio' ? 'fogo' : 'calor', a.chip)
}

function cardPopup(o: {
  href: string; tom?: Tom; cor: string; textoCor: string; halo: string; brilho: string
  status: string; nome: string; local: string; chips: string[]; dica?: string; cta: string; ctaCor?: string
  extra?: string
}): string {
  return `
    <div class="sta-topo mapa-pop-card" style="--brilho:${o.brilho}">
      <div style="display:flex;align-items:center;gap:7px;font-family:var(--font-dm-mono),monospace;font-size:10px;font-weight:500;letter-spacing:.9px;text-transform:uppercase;color:${o.textoCor};padding-right:22px">
        <span style="width:7px;height:7px;border-radius:50%;background:${o.cor};box-shadow:0 0 0 3px ${o.halo};flex-shrink:0"></span>
        <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(o.status)}</span>
      </div>
      <div style="font-family:var(--font-barlow-condensed),sans-serif;font-size:22px;font-weight:600;color:#161914;line-height:1.05;margin-top:12px">${esc(o.nome)}</div>
      ${o.local ? `<div style="font-family:var(--font-dm-mono),monospace;font-size:10px;color:#9AA093;margin-top:5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(o.local)}</div>` : ''}
      ${o.chips.length ? `<div style="display:flex;flex-direction:column;align-items:flex-start;gap:5px;margin-top:12px">${o.chips.join('')}</div>` : ''}
      ${o.dica ? `<div style="font-family:var(--font-dm-mono),monospace;font-size:10px;line-height:1.5;color:#9AA093;margin-top:12px">${esc(o.dica)}</div>` : ''}
      <div style="display:flex;gap:6px;margin-top:14px">
        ${o.extra ?? ''}
        <a href="${o.href}" class="mapa-pop-cta" style="background:${o.ctaCor ?? '#1A1D18'}">${esc(o.cta)} ${icone('seta', 15)}</a>
      </div>
    </div>`
}

export default function MapaPage() {
  const router = useRouter()
  const mapRef = useRef<HTMLDivElement>(null)
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const leafletRef = useRef<any>(null)
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const activePolylineRef = useRef<any>(null)
  const [loading, setLoading] = useState(true)
  const [erro, setErro] = useState<string | null>(null)

  useEffect(() => {
    async function init() {
      try {
        const user = await getClientUser()
        if (!user) { window.location.href = '/login'; return }

        const [{ data: trilhasData, error }, { data: favData }, { data: ptData }, L] = await Promise.all([
          supabase
            .from('trilhas')
            .select(`
              id, name, lat, lon, polyline, exposicao, regiao,
              localidades(cidade, estado, localidade),
              condicoes(veredicto, veredicto_12h, chuva_solo_48h, ultima_chuva_h, rajada_max_kmh, alerta_vento_nivel, aderencia_status, gerado_em)
            `)
            .eq('aprovada', true)
            .not('lat', 'is', null)
            .not('lon', 'is', null)
            .order('name', { ascending: true })
            .order('gerado_em', { foreignTable: 'condicoes', ascending: false }),
          supabase.from('favoritos').select('trilha_id'),
          supabase
            .from('trilhas_pumptrack')
            .select(`
              id, nome, latitude, longitude, cidade, uf,
              tipo_superficie, comprimento_estimado,
              condicoes_pumptrack(rain_mm, wind_kmh, gerado_em)
            `)
            .order('nome'),
          import('leaflet'),
        ])

        if (error) { setErro('Erro ao carregar trilhas.'); setLoading(false); return }

        const trilhasComFavorito = new Set((favData || []).map((f: { trilha_id: string }) => f.trilha_id))
        const trilhas = (trilhasData || []) as unknown as TrilhaMapData[]
        const pumptracks: PumpTrackMapData[] = ptData || []
        // Status dos riders (ex.: fechada) — mesma regra dos cards; falha não derruba o mapa.
        const [statusMap, alertasMap] = await Promise.all([
          fetchStatusAtivoPorTrilha(supabase, trilhas.map(t => t.id)).catch(() => ({} as Record<string, string[]>)),
          // Calor e fogo: só trilhas monitoradas têm; falha = sem chip
          buscarAlertasRisco(supabase, trilhas.filter(t => trilhasComFavorito.has(t.id)).map(t => t.id)),
        ])

        setLoading(false)
        buildMap(trilhas, pumptracks, L, trilhasComFavorito, statusMap, alertasMap)
      } catch {
        setErro('Erro ao carregar o mapa. Tente recarregar a página.')
        setLoading(false)
      }
    }

    init()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  function buildMap(trilhas: TrilhaMapData[], pumptracks: PumpTrackMapData[], L: any, trilhasComFavorito: Set<string>, statusMap: Record<string, string[]>, alertasMap: Record<string, AlertaRisco[]>) {
    if (!mapRef.current || leafletRef.current) return

    const defaultCenter: [number, number] = [-23.5505, -46.6333]
    const defaultZoom = 9

    const map = L.map(mapRef.current, {
      center: defaultCenter,
      zoom: defaultZoom,
      zoomControl: true,
    })
    leafletRef.current = map

    const osmLayer = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '© <a href="https://openstreetmap.org/copyright">OpenStreetMap</a>',
      maxZoom: 19,
    })
    const satelliteLayer = L.tileLayer(
      'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
      { attribution: 'Tiles © Esri', maxZoom: 19 }
    )
    osmLayer.addTo(map)

    L.control.layers({ 'Mapa': osmLayer, 'Satélite': satelliteLayer }, {}, { position: 'topright' }).addTo(map)

    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          if (!leafletRef.current) return
          const { latitude, longitude } = pos.coords
          map.setView([latitude, longitude], 10)

          const userIcon = L.divIcon({
            html: `<div style="
              width:14px;height:14px;background:#3b82f6;
              border-radius:50%;border:3px solid #fff;
              box-shadow:0 0 0 4px rgba(59,130,246,0.25);
            "></div>`,
            className: '',
            iconSize: [14, 14],
            iconAnchor: [7, 7],
          })
          L.marker([latitude, longitude], { icon: userIcon })
            .addTo(map)
            .bindPopup('<strong>Você está aqui</strong>')
        },
        () => {}
      )
    }

    // Trilhas que podem ganhar o aviso de chuva recente: popup + pedaços pra remontar o conteúdo
    const remontar: Record<string, (mm: number) => void> = {}
    const pontosChuva: PontoChuva[] = []

    trilhas.forEach((trilha) => {
      const condicao = condicoesArray(trilha.condicoes)[0]
      const hasFavorito = trilhasComFavorito.has(trilha.id)
      const inactive = !hasFavorito || !condicao
      const card0 = resumirTrilha(trilha, inactive ? null : condicao, statusMap[trilha.id])
      // Sem favorito: só previsão do tempo (azul), como nos cards. Trilha fechada continua vermelha.
      const card = !hasFavorito && card0.tom === 'cinza' ? { ...card0, tom: 'azul' as Tom, status: ROTULO_SO_CLIMA } : card0
      const tom: Tom = card.tom
      const cor = COR[tom]

      const pinIcon = L.divIcon({
        html: `<div style="
          width:28px;height:28px;
          background:${cor};
          border-radius:50% 50% 50% 0;
          transform:rotate(-45deg);
          border:2.5px solid #fff;
          box-shadow:0 2px 6px rgba(0,0,0,0.3);
          opacity:${tom === 'cinza' ? '0.6' : '1'};
        "></div>`,
        className: '',
        iconSize: [28, 28],
        iconAnchor: [14, 28],
        popupAnchor: [0, -30],
      })

      const montar = (chuvaRecente: number | null) => {
        const chips: string[] = []
        if (card.aviso) chips.push(chip(CHIP_ALERTA, 'alerta', card.aviso))
        else if (card.solo) chips.push(chip(CHIP_NEUTRO, ICONE_SOLO[card.solo.chave], card.solo.texto))
        for (const a of alertasMap[trilha.id] ?? []) chips.push(chipAlerta(a))
        if (chuvaRecente != null) chips.push(chip(CHIP_RECENTE, 'gota', `+${formatarChuvaRecente(chuvaRecente)}mm desde o report`))
        if (!inactive && tom !== 'cinza') {
          const ultima = ultimaChuvaTexto(condicao!.ultima_chuva_h)
          if (ultima) chips.push(chip(CHIP_NEUTRO, 'relogio', ultima))
          const c48 = condicao!.chuva_solo_48h
          if (c48 != null && c48 >= 1) chips.push(chip(CHIP_CHUVA, 'chuva', `${Math.round(c48)}mm de chuva ontem e hoje`))
        }
        return cardPopup({
          href: `/trilhas/${trilha.id}`,
          cor, textoCor: TEXTO_TOM[tom], halo: FUNDO_TOM[tom], brilho: BRILHO[tom],
          status: card.status,
          nome: card.nome, local: card.local, chips,
          cta: 'Ver trilha',
        })
      }

      const popup = L.popup({ maxWidth: 260, minWidth: 240, className: 'mapa-pop' }).setContent(montar(null))

      // Mesmo critério do CardTrilhaAgora: sem aviso em trilha sem monitoramento ou fechada
      if (!inactive && tom !== 'cinza' && card.status !== 'Trilha fechada' && condicao!.gerado_em) {
        pontosChuva.push({ id: trilha.id, lat: trilha.lat, lon: trilha.lon, geradoEm: condicao!.gerado_em })
        remontar[trilha.id] = (mm: number) => popup.setContent(montar(mm))
      }

      const marker = L.marker([trilha.lat, trilha.lon], { icon: pinIcon })
        .addTo(map)
        .bindPopup(popup)

      if (trilha.polyline) {
        marker.on('popupopen', () => {
          if (activePolylineRef.current) map.removeLayer(activePolylineRef.current)
          const coords = decodePolyline(trilha.polyline!)
          activePolylineRef.current = L.polyline(coords, {
            color: cor,
            weight: 4,
            opacity: 0.85,
            smoothFactor: 1,
          }).addTo(map)
        })
      }
    })

    // Chuva desde o report: uma consulta em lote; falha = sem aviso (nunca erro)
    if (pontosChuva.length) {
      buscarChuvaRecente(pontosChuva).then(chuva => {
        if (!leafletRef.current) return
        for (const [id, mm] of Object.entries(chuva)) {
          if (mm >= CHUVA_RECENTE_MIN_MM) remontar[id]?.(mm)
        }
      })
    }

    // Remove polyline quando popup fecha sem abrir outro
    map.on('popupclose', () => {
      setTimeout(() => {
        if (!map.isPopupOpen() && activePolylineRef.current) {
          map.removeLayer(activePolylineRef.current)
          activePolylineRef.current = null
        }
      }, 0)
    })

    // ── Pump Tracks ────────────────────────────────────────────────────
    pumptracks.forEach((pt) => {
      const cond = pt.condicoes_pumptrack?.[0]
      const wazeUrl = `https://waze.com/ul?ll=${pt.latitude},${pt.longitude}&navigate=yes`

      const ptIcon = L.divIcon({
        html: `<div style="
          width:26px;height:26px;
          background:#7C3AED;
          border-radius:50%;
          border:2.5px solid #fff;
          box-shadow:0 2px 6px rgba(0,0,0,0.35);
          display:flex;align-items:center;justify-content:center;
          font-size:9px;font-weight:800;color:#fff;font-family:Inter,sans-serif;
          letter-spacing:0;
        ">P</div>`,
        className: '',
        iconSize: [26, 26],
        iconAnchor: [13, 13],
        popupAnchor: [0, -16],
      })

      const ptRainMm = cond?.rain_mm ?? null
      const ptWindKmh = cond?.wind_kmh ?? null
      const chips: string[] = []
      const superficie = [pt.tipo_superficie, pt.comprimento_estimado].filter(Boolean).join(' · ')
      if (superficie) chips.push(chip(CHIP_NEUTRO, 'pista', superficie))
      if (ptRainMm != null && ptRainMm >= 1) chips.push(chip(CHIP_CHUVA, 'chuva', `${Math.round(ptRainMm * 10) / 10}mm em 24h`))
      if (ptWindKmh != null && ptWindKmh >= 30) chips.push(chip(CHIP_ALERTA, 'vento', `Vento ${Math.round(ptWindKmh)} km/h`))

      const popupContent = cardPopup({
        href: `/pump-track/${pt.id}`,
        cor: ROXO, textoCor: '#6D28D9', halo: 'rgba(124,58,237,.18)', brilho: 'rgba(124,58,237,.13)',
        status: 'Pump track', nome: pt.nome, local: [pt.cidade, pt.uf].filter(Boolean).join(', '), chips,
        cta: 'Ver detalhes', ctaCor: ROXO,
        extra: `<a href="${wazeUrl}" target="_blank" rel="noopener noreferrer" class="mapa-pop-cta mapa-pop-cta-sec">Como chegar</a>`,
      })

      L.marker([pt.latitude, pt.longitude], { icon: ptIcon })
        .addTo(map)
        .bindPopup(L.popup({ maxWidth: 260, minWidth: 240, className: 'mapa-pop' }).setContent(popupContent))
    })
  }

  useEffect(() => {
    return () => {
      if (leafletRef.current) {
        leafletRef.current.remove()
        leafletRef.current = null
      }
    }
  }, [])

  return (
    <div style={{ position: 'relative', height: 'calc(100vh - 56px - 64px)', overflow: 'hidden' }}>
      <CardTrilhaEstilos />
      <style>{`
        .mapa-pop .leaflet-popup-content-wrapper { padding: 0; border-radius: 18px; overflow: hidden; box-shadow: 0 12px 32px rgba(20,22,18,.22), 0 2px 6px rgba(20,22,18,.08); }
        .mapa-pop .leaflet-popup-content { margin: 0; width: 248px !important; }
        .mapa-pop .leaflet-popup-tip { box-shadow: none; }
        .mapa-pop a.leaflet-popup-close-button { top: 10px; right: 10px; width: 24px; height: 24px; border-radius: 50%; background: rgba(255,255,255,.85); border: 1px solid rgba(0,0,0,.06); color: #6B7066; font: 16px/22px sans-serif; text-align: center; padding: 0; }
        .mapa-pop a.leaflet-popup-close-button:hover { color: #1A1D18; background: #fff; }
        .mapa-pop-card { padding: 14px 14px 14px; font-family: var(--font-dm-sans), sans-serif; }
        .mapa-pop-cta { flex: 1; display: inline-flex; align-items: center; justify-content: center; gap: 6px; height: 36px; border-radius: 11px; color: #F4F3EF !important; font-size: 13px; font-weight: 700; text-decoration: none; }
        .mapa-pop-cta:hover { filter: brightness(1.15); }
        .mapa-pop-cta-sec { background: #F2F3EE; color: #1A1D18 !important; }
        .mapa-pop-cta-sec:hover { filter: none; background: #E8EAE2; }
      `}</style>

      {loading && (
        <div style={{
          position: 'absolute', inset: 0, zIndex: 10,
          background: '#f4f5f0',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          flexDirection: 'column', gap: 12,
        }}>
          <div style={{
            width: 36, height: 36,
            border: '3px solid #d0d4c6',
            borderTop: '3px solid #6d745f',
            borderRadius: '50%',
            animation: 'spin 0.8s linear infinite',
          }} />
          <p style={{ color: '#888', fontSize: 13 }}>Carregando trilhas...</p>
          <style>{`@keyframes spin { to { transform: rotate(360deg) } }`}</style>
        </div>
      )}

      {erro && (
        <div style={{
          position: 'absolute', inset: 0, zIndex: 10,
          background: '#f4f5f0',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
        }}>
          <p style={{ color: '#ef4444', fontSize: 14 }}>{erro}</p>
        </div>
      )}

      <div
        ref={mapRef}
        style={{ width: '100%', height: '100%', zIndex: 0 }}
      />

      {/* Legenda — mesmos nomes e cores do resto do app */}
      <div style={{
        position: 'absolute', bottom: 16, left: 16, zIndex: 400,
        background: 'rgba(255,255,255,0.96)', border: '1px solid rgba(0,0,0,.07)',
        borderRadius: 14, padding: '10px 12px',
        boxShadow: '0 4px 16px rgba(0,0,0,0.12)',
      }}>
        {([
          { tom: 'verde',    label: 'Liberado' },
          { tom: 'amarelo',  label: 'Com alerta' },
          { tom: 'vermelho', label: 'Melhor esperar' },
          { tom: 'azul',     label: ROTULO_SO_CLIMA },
        ] as { tom: Tom; label: string }[]).map(({ tom, label }) => (
          <div key={label} style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
            <span style={{ width: 8, height: 8, borderRadius: '50%', background: COR[tom], boxShadow: `0 0 0 3px ${FUNDO_TOM[tom]}`, flexShrink: 0 }} />
            <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, letterSpacing: '.6px', textTransform: 'uppercase', color: TEXTO_TOM[tom] }}>{label}</span>
          </div>
        ))}
        <div style={{ borderTop: '1px solid rgba(0,0,0,.07)', margin: '4px 0 6px' }} />
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ width: 8, height: 8, borderRadius: '50%', background: ROXO, boxShadow: '0 0 0 3px rgba(124,58,237,.18)', flexShrink: 0 }} />
          <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, letterSpacing: '.6px', textTransform: 'uppercase', color: '#6D28D9' }}>Pump track</span>
        </div>
      </div>
    </div>
  )
}
