'use client'

import { useEffect, useRef, useState } from 'react'
import { useRouter } from 'next/navigation'
import { supabase, getClientUser } from '@/lib/supabase'
import { getSoloTypes, getBiomas, getExposicoes, getTrailTypes } from '@/lib/domain'
import { geocodeLatLon, type GeoResult } from '@/lib/geocoding'
import { TipoCadastro, Hero } from './_components/ui'
import { extrairCoordenadas, isShortUrl } from './_components/mapsUrl'
import { lerGpx, type PontoPerfil } from './_components/gpx'
import TipoSelector from './_components/TipoSelector'
import LocalizacaoSection from './_components/LocalizacaoSection'
import TrilhaCampos from './_components/TrilhaCampos'
import PumptrackCampos from './_components/PumptrackCampos'
import SucessoCadastro from './_components/SucessoCadastro'

// Estado, geocoding e submits ficam aqui; as seções do formulário vivem em ./_components.
export default function CadastrarTrilhaPage() {
  const router = useRouter()
  const [tipo, setTipo] = useState<TipoCadastro>('trilha')
  const [submitted, setSubmitted] = useState(false)
  const [saving, setSaving] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const [lastCreatedId, setLastCreatedId] = useState<string | null>(null)

  // ── Campos comuns ──────────────────────────────────────────────
  const [nome, setNome] = useState('')
  const [mapsUrl, setMapsUrl] = useState('')
  const [lat, setLat] = useState('')
  const [lon, setLon] = useState('')
  const [observacoes, setObservacoes] = useState('')
  const [linkRef, setLinkRef] = useState('')

  // ── Campos trilha MTB ──────────────────────────────────────────
  const [regiao, setRegiao] = useState('')
  const [altitude, setAltitude] = useState('')
  const [soloType, setSoloType] = useState('')
  const [exposicao, setExposicao] = useState('')
  const [trailType, setTrailType] = useState('')
  const [bioma, setBioma] = useState('')
  const [desnivel, setDesnivel] = useState('')
  const [extensao, setExtensao] = useState('')
  const [sensibilidade, setSensibilidade] = useState('1')

  // ── Campos pump track ──────────────────────────────────────────
  const [ptCidade, setPtCidade] = useState('')
  const [ptUf, setPtUf] = useState('')
  const [ptEndereco, setPtEndereco] = useState('')
  const [ptSuperficie, setPtSuperficie] = useState('')
  const [ptComprimento, setPtComprimento] = useState('')
  const [ptIluminacao, setPtIluminacao] = useState('')
  const [ptEstacionamento, setPtEstacionamento] = useState('')
  const [ptInstagram, setPtInstagram] = useState('')
  const [ptFonte, setPtFonte] = useState('')

  // ── Geocoding ──────────────────────────────────────────────────
  const [geoResult, setGeoResult] = useState<GeoResult | null>(null)
  const [geoPreview, setGeoPreview] = useState<string | null>(null)
  const [geocoding, setGeocoding] = useState(false)
  const [extracting, setExtracting] = useState(false)
  const geocodeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  // ── GPX import ─────────────────────────────────────────────────
  const [gpxImporting, setGpxImporting] = useState(false)
  const [gpxErro, setGpxErro] = useState<string | null>(null)
  const gpxInputRef = useRef<HTMLInputElement | null>(null)
  const [polyline, setPolyline] = useState<string | null>(null)
  const [elevationProfile, setElevationProfile] = useState<PontoPerfil[] | null>(null)

  // ── Opções dinâmicas ───────────────────────────────────────────
  const [soloTypes, setSoloTypes] = useState<string[]>([])
  const [biomas, setBiomas] = useState<string[]>([])
  const [exposicoes, setExposicoes] = useState<{ valor: string; label: string }[]>([])
  const [trailTypes, setTrailTypes] = useState<{ valor: string; label: string }[]>([])
  const [mantenedores, setMantenedores] = useState<{ id: string; nome: string }[]>([])
  const [mantenedorId, setMantenedorId] = useState('')

  useEffect(() => {
    Promise.all([
      getSoloTypes(), getBiomas(), getExposicoes(), getTrailTypes(),
      supabase.from('mantenedores').select('id, nome').eq('ativo', true).order('nome'),
    ]).then(([s, b, e, t, { data: mants }]) => {
      setSoloTypes(s); setBiomas(b); setExposicoes(e); setTrailTypes(t)
      setMantenedores((mants as { id: string; nome: string }[]) ?? [])
    })
  }, [])

  // Geocoding automático com debounce de 800ms
  useEffect(() => {
    const latNum = parseFloat(lat)
    const lonNum = parseFloat(lon)
    if (!lat || !lon || isNaN(latNum) || isNaN(lonNum)) {
      setGeoPreview(null); setGeoResult(null); return
    }
    if (geocodeTimerRef.current) clearTimeout(geocodeTimerRef.current)
    geocodeTimerRef.current = setTimeout(async () => {
      setGeocoding(true)
      const geo = await geocodeLatLon(latNum, lonNum)
      setGeocoding(false)
      if (geo) {
        setGeoResult(geo)
        const parts = [geo.localidade, geo.cidade, geo.estado].filter(Boolean)
        setGeoPreview(`📍 ${parts.join(', ')}`)
        if (tipo === 'trilha' && !regiao) setRegiao(geo.estado)
        if (tipo === 'pumptrack') {
          if (!ptCidade) setPtCidade(geo.cidade)
          if (!ptUf) setPtUf(geo.estado)
        }
      } else {
        setGeoResult(null); setGeoPreview(null)
      }
    }, 800)
    return () => { if (geocodeTimerRef.current) clearTimeout(geocodeTimerRef.current) }
  }, [lat, lon]) // eslint-disable-line react-hooks/exhaustive-deps

  async function handleGpxImport(file: File) {
    setGpxErro(null)
    setGpxImporting(true)
    try {
      const gpx = lerGpx(await file.text())
      setPolyline(gpx.polyline)
      if (gpx.elevationProfile) setElevationProfile(gpx.elevationProfile)

      // Preenche os campos
      setLat(gpx.centLat.toFixed(6))
      setLon(gpx.centLon.toFixed(6))
      if (gpx.altMedia !== null) {
        setAltitude(Math.round(gpx.altMedia).toString())
        if (gpx.ganho > 1) setDesnivel(Math.round(gpx.ganho).toString())
      }
      if (gpx.distKm > 0.01) setExtensao(gpx.distKm.toFixed(2))

      // Nome da trilha do GPX, se campo estiver vazio
      if (gpx.nome && !nome) setNome(gpx.nome)

    } catch (e) {
      setGpxErro(e instanceof Error ? e.message : 'Erro ao processar o arquivo GPX.')
    } finally {
      setGpxImporting(false)
      // Limpa o input para permitir reimportar o mesmo arquivo
      if (gpxInputRef.current) gpxInputRef.current.value = ''
    }
  }

  async function handleExtract() {
    if (!mapsUrl.trim()) return
    setErro(null)

    let urlParaExtrair = mapsUrl.trim()

    // URL curta: resolve server-side (CORS impede fetch direto no browser)
    if (isShortUrl(urlParaExtrair)) {
      setExtracting(true)
      try {
        const res = await fetch('/api/resolve-maps-url', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ url: urlParaExtrair }),
        })
        const data = await res.json()
        if (data.resolvedUrl) urlParaExtrair = data.resolvedUrl
        else { setErro('Não foi possível resolver a URL curta. Tente colar a URL completa.'); setExtracting(false); return }
      } catch {
        setErro('Erro de conexão ao resolver a URL. Tente novamente.')
        setExtracting(false)
        return
      }
      setExtracting(false)
    }

    const coords = extrairCoordenadas(urlParaExtrair)
    if (coords) { setLat(coords.lat.toString()); setLon(coords.lon.toString()) }
    else setErro('Não foi possível extrair as coordenadas. Verifique a URL e tente novamente.')
  }

  async function getOrCreateLocalidade(geo: GeoResult): Promise<string | null> {
    let query = supabase.from('localidades').select('id')
      .eq('estado', geo.estado).eq('cidade', geo.cidade)
    if (geo.localidade) query = query.eq('localidade', geo.localidade)
    else query = query.is('localidade', null)
    const { data: existing } = await query.maybeSingle()
    if (existing) return (existing as { id: string }).id
    const { data: inserted } = await supabase
      .from('localidades')
      .insert({ pais: geo.pais, estado: geo.estado, cidade: geo.cidade, localidade: geo.localidade })
      .select('id').single()
    return inserted ? (inserted as { id: string }).id : null
  }

  async function handleSubmitTrilha() {
    if (!nome.trim()) { setErro('Nome da trilha é obrigatório.'); return false }
    if (!regiao) { setErro('Selecione a região.'); return false }
    if (!lat || !lon) { setErro('Informe as coordenadas.'); return false }
    if (!altitude || parseInt(altitude) <= 0) { setErro('Altitude é obrigatória e deve ser maior que zero.'); return false }
    if (!soloType) { setErro('Tipo de solo é obrigatório.'); return false }
    if (!exposicao) { setErro('Exposição é obrigatória.'); return false }
    if (!trailType) { setErro('Tipo de trilha é obrigatório.'); return false }
    const sensNum = parseFloat(sensibilidade)
    if (!sensibilidade || isNaN(sensNum) || sensNum <= 0) { setErro('Sensibilidade é obrigatória.'); return false }

    const user = await getClientUser()
    if (!user) { window.location.href = '/login'; return false }

    let localidadeId: string | null = null
    if (geoResult) localidadeId = await getOrCreateLocalidade(geoResult)

    const { data: inserted, error } = await supabase.from('trilhas').insert({
      name: nome.trim(), regiao,
      lat: parseFloat(lat), lon: parseFloat(lon),
      altitude_m: parseInt(altitude, 10),
      solo_type: soloType, exposicao, trail_type: trailType,
      bioma: bioma || null,
      desnivel_m: desnivel ? parseFloat(desnivel) : null,
      extensao_km: extensao ? parseFloat(extensao) : null,
      sensibilidade: sensNum,
      link_referencia: linkRef.trim() || null,
      observacoes: observacoes.trim() || null,
      polyline: polyline ?? null,
      elevation_profile: elevationProfile ? elevationProfile : null,
      mantenedor_id: mantenedorId || null,
      aprovada: true,
      created_by: user.id,
      localidade_id: localidadeId,
    }).select('id')
    if (error) { setErro('Erro ao publicar trilha. Tente novamente.'); return false }
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const rows = inserted as any[]
    if (rows?.[0]?.id) setLastCreatedId(rows[0].id)
    return true
  }

  async function handleSubmitPumptrack() {
    if (!nome.trim()) { setErro('Nome do pump track é obrigatório.'); return false }
    if (!lat || !lon) { setErro('Informe as coordenadas.'); return false }
    if (!ptCidade.trim()) { setErro('Cidade é obrigatória.'); return false }
    if (!ptUf) { setErro('Estado (UF) é obrigatório.'); return false }

    const user = await getClientUser()
    if (!user) { window.location.href = '/login'; return false }

    // Gera ID sequencial simples (BR-XXX) ou usa timestamp
    const ptId = `PT-${Date.now()}`

    const { error } = await supabase.from('trilhas_pumptrack').insert({
      id: ptId,
      nome: nome.trim(),
      cidade: ptCidade.trim(),
      uf: ptUf,
      endereco: ptEndereco.trim() || null,
      latitude: parseFloat(lat),
      longitude: parseFloat(lon),
      tipo_superficie: ptSuperficie || null,
      comprimento_estimado: ptComprimento.trim() || null,
      iluminacao: ptIluminacao || null,
      estacionamento: ptEstacionamento || null,
      instagram: ptInstagram.trim() || null,
      fonte: ptFonte.trim() || null,
      status_validacao: 'Ativo - Base de Dados',
      user_id: user.id,
    })
    if (error) { setErro('Erro ao enviar. Tente novamente.'); return false }
    return true
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setErro(null)
    setSaving(true)
    const ok = tipo === 'trilha' ? await handleSubmitTrilha() : await handleSubmitPumptrack()
    setSaving(false)
    if (ok) setSubmitted(true)
  }

  function resetForm() {
    setNome(''); setRegiao(''); setMapsUrl(''); setLat(''); setLon('')
    setAltitude(''); setSoloType(''); setExposicao(''); setTrailType('')
    setBioma(''); setDesnivel(''); setExtensao(''); setSensibilidade('1'); setLinkRef(''); setObservacoes('')
    setPolyline(null)
    setElevationProfile(null)
    setPtCidade(''); setPtUf(''); setPtEndereco(''); setPtSuperficie('')
    setPtComprimento(''); setPtIluminacao(''); setPtEstacionamento('')
    setPtInstagram(''); setPtFonte('')
    setErro(null); setSubmitted(false); setGeoPreview(null); setGeoResult(null)
  }

  // ── Tela de sucesso ────────────────────────────────────────────
  if (submitted) {
    return <SucessoCadastro isPt={tipo === 'pumptrack'} lastCreatedId={lastCreatedId} resetForm={resetForm} />
  }

  const hasCoords = !!(lat && lon)
  const accent = tipo === 'pumptrack' ? '#7C3AED' : '#6d745f'
  const accentText = '#fff'

  return (
    <div style={{ minHeight: '100vh', background: '#F5F6F2' }}>
      <style>{`@keyframes spin { to { transform: rotate(360deg) } }`}</style>

      <Hero subtitle="Trilha MTB ou pump track — publique direto no catálogo" />

      <div style={{ padding: '24px 28px 48px', maxWidth: 640, margin: '0 auto' }}>
        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>

          {/* ── Seletor de tipo ── */}
          <TipoSelector tipo={tipo} setTipo={setTipo} setErro={setErro} />

          {/* Erro */}
          {erro && (
            <div style={{ background: 'rgba(239,68,68,.08)', border: '1px solid rgba(239,68,68,.3)', color: '#EF4444', borderRadius: 8, padding: '10px 14px', fontSize: 13 }}>
              {erro}
            </div>
          )}

          <LocalizacaoSection gpxInputRef={gpxInputRef} gpxImporting={gpxImporting} gpxErro={gpxErro} handleGpxImport={handleGpxImport} mapsUrl={mapsUrl} setMapsUrl={setMapsUrl} handleExtract={handleExtract} extracting={extracting} lat={lat} setLat={setLat} lon={lon} setLon={setLon} geocoding={geocoding} geoResult={geoResult} hasCoords={hasCoords} />

          {/* ── Campos restantes — desbloqueados após coordenadas ── */}
          {!hasCoords && (
            <div style={{ border: '1.5px dashed rgba(0,0,0,.1)', borderRadius: 10, padding: '28px 20px', textAlign: 'center' }}>
              <p style={{ fontSize: 14, color: '#9AA093', margin: 0 }}>
                Preencha a <strong style={{ color: '#1A1D18' }}>localização</strong> acima para continuar
              </p>
            </div>
          )}

          {/* ════════════ TRILHA MTB ════════════ */}
          {hasCoords && tipo === 'trilha' && (
            <TrilhaCampos nome={nome} setNome={setNome} regiao={regiao} setRegiao={setRegiao} geoResult={geoResult} altitude={altitude} setAltitude={setAltitude} soloType={soloType} setSoloType={setSoloType} soloTypes={soloTypes} exposicao={exposicao} setExposicao={setExposicao} exposicoes={exposicoes} trailType={trailType} setTrailType={setTrailType} trailTypes={trailTypes} bioma={bioma} setBioma={setBioma} biomas={biomas} sensibilidade={sensibilidade} setSensibilidade={setSensibilidade} desnivel={desnivel} setDesnivel={setDesnivel} extensao={extensao} setExtensao={setExtensao} mantenedores={mantenedores} mantenedorId={mantenedorId} setMantenedorId={setMantenedorId} linkRef={linkRef} setLinkRef={setLinkRef} observacoes={observacoes} setObservacoes={setObservacoes} />
          )}

          {/* ════════════ PUMP TRACK ════════════ */}
          {hasCoords && tipo === 'pumptrack' && (
            <PumptrackCampos nome={nome} setNome={setNome} ptCidade={ptCidade} setPtCidade={setPtCidade} ptUf={ptUf} setPtUf={setPtUf} geoResult={geoResult} ptEndereco={ptEndereco} setPtEndereco={setPtEndereco} ptSuperficie={ptSuperficie} setPtSuperficie={setPtSuperficie} ptComprimento={ptComprimento} setPtComprimento={setPtComprimento} ptIluminacao={ptIluminacao} setPtIluminacao={setPtIluminacao} ptEstacionamento={ptEstacionamento} setPtEstacionamento={setPtEstacionamento} ptInstagram={ptInstagram} setPtInstagram={setPtInstagram} ptFonte={ptFonte} setPtFonte={setPtFonte} observacoes={observacoes} setObservacoes={setObservacoes} />
          )}

          {/* ── Submit — só aparece com coordenadas ── */}
          {hasCoords && (
            <>
              {geocoding && (
                <p style={{ fontSize: 12, color: '#6b7280', textAlign: 'center', margin: 0 }}>
                  Aguarde — identificando localização antes de publicar…
                </p>
              )}
              <button type="submit" disabled={saving || geocoding} style={{
                background: (saving || geocoding) ? '#e5e7eb' : accent,
                color: (saving || geocoding) ? '#9AA093' : accentText,
                border: 'none', borderRadius: 999,
                padding: '14px', fontSize: 14, fontWeight: 700, letterSpacing: '.5px',
                fontFamily: 'var(--font-barlow-condensed)', textTransform: 'uppercase',
                cursor: (saving || geocoding) ? 'not-allowed' : 'pointer',
                transition: 'background 0.15s',
                display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8,
              }}>
                {saving && <span style={{ display: 'inline-block', width: 14, height: 14, border: '2px solid rgba(255,255,255,0.3)', borderTopColor: '#fff', borderRadius: '50%', animation: 'spin 0.65s linear infinite' }} />}
                {saving ? 'Publicando…' : geocoding ? 'Aguardando geocoding…' : tipo === 'pumptrack' ? 'Publicar pump track' : 'Publicar no catálogo'}
              </button>
            </>
          )}

        </form>
      </div>
    </div>
  )
}
