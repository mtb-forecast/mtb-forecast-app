import { IconRoute, IconMap2, IconExternalLink, IconDownload } from '@tabler/icons-react'
import type { GeoResult } from '@/lib/geocoding'
import { SectionCard, Field, inputStyle } from './ui'
import { wikilocLink, wikilockGpxUrl } from './mapsUrl'

type SetStr = (v: string) => void

// Passo 1 do cadastro: GPX, link do Maps, lat/lon e resultado do geocoding.
export default function LocalizacaoSection({
  gpxInputRef, gpxImporting, gpxErro, handleGpxImport, mapsUrl, setMapsUrl, handleExtract, extracting, lat, setLat, lon, setLon, geocoding, geoResult, hasCoords,
}: {
  gpxInputRef: React.MutableRefObject<HTMLInputElement | null>
  gpxImporting: boolean
  gpxErro: string | null
  handleGpxImport: (file: File) => void
  mapsUrl: string; setMapsUrl: SetStr
  handleExtract: () => void
  extracting: boolean
  lat: string; setLat: SetStr
  lon: string; setLon: SetStr
  geocoding: boolean
  geoResult: GeoResult | null
  hasCoords: boolean
}) {
  return (
    <SectionCard title="1. Localização">

      {/* Importar GPX */}
      <div>
        <p style={{ fontSize: 12, color: '#9AA093', marginBottom: 8 }}>
          Importe um arquivo GPX para preencher automaticamente as coordenadas, altitude, desnível e extensão:
        </p>
        <input
          ref={gpxInputRef}
          type="file"
          accept=".gpx,application/gpx+xml"
          style={{ display: 'none' }}
          onChange={e => { const f = e.target.files?.[0]; if (f) handleGpxImport(f) }}
        />
        <button
          type="button"
          disabled={gpxImporting}
          onClick={() => gpxInputRef.current?.click()}
          style={{
            display: 'flex', alignItems: 'center', gap: 8,
            background: gpxImporting ? '#6d745f' : '#1A1D18',
            color: '#fff', border: 'none', borderRadius: 6,
            padding: '9px 16px', fontSize: 13, fontWeight: 600,
            cursor: gpxImporting ? 'not-allowed' : 'pointer',
            transition: 'background 0.15s',
          }}
        >
          {gpxImporting ? (
            <>
              <span style={{ display: 'inline-block', width: 12, height: 12, border: '2px solid rgba(255,255,255,0.3)', borderTopColor: '#fff', borderRadius: '50%', animation: 'spin 0.6s linear infinite' }} />
              Importando…
            </>
          ) : (
            <>
              <IconRoute size={15} />
              Importar arquivo GPX
            </>
          )}
        </button>
        {gpxErro && (
          <p style={{ fontSize: 12, color: '#EF4444', marginTop: 8, background: 'rgba(239,68,68,.06)', border: '1px solid rgba(239,68,68,.2)', borderRadius: 8, padding: '6px 10px' }}>
            {gpxErro}
          </p>
        )}
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: 12, color: '#9AA093', fontSize: 12 }}>
        <div style={{ flex: 1, height: 1, background: 'rgba(0,0,0,.08)' }} />
        ou informe o link do Maps
        <div style={{ flex: 1, height: 1, background: 'rgba(0,0,0,.08)' }} />
      </div>

      <Field label="URL do Google Maps">
        <div style={{ display: 'flex', gap: 8 }}>
          <input type="url" value={mapsUrl}
            onChange={e => setMapsUrl(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); handleExtract() } }}
            placeholder="URL completa ou curta (maps.app.goo.gl/…)"
            style={{ ...inputStyle, flex: 1 }} />
          <button type="button" onClick={handleExtract}
            disabled={extracting || !mapsUrl.trim()}
            style={{
              background: (extracting || !mapsUrl.trim()) ? '#e5e7eb' : '#1A1D18',
              color: (extracting || !mapsUrl.trim()) ? '#9AA093' : '#F4F3EF',
              border: 'none', borderRadius: 8, padding: '9px 14px', fontSize: 12, fontWeight: 600,
              cursor: extracting || !mapsUrl.trim() ? 'not-allowed' : 'pointer',
              whiteSpace: 'nowrap', minWidth: 72,
              display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6,
              transition: 'background 0.15s',
            }}>
            {extracting
              ? <><span style={{ display: 'inline-block', width: 11, height: 11, border: '2px solid #d0d4c6', borderTopColor: '#fff', borderRadius: '50%', animation: 'spin 0.6s linear infinite' }} /> Aguarde</>
              : 'Extrair'}
          </button>
        </div>
        <p style={{ fontSize: 11, color: '#9AA093', marginTop: 6 }}>
          Aceita URL completa ou curta (Maps). Pressione Enter ou clique em Extrair.
        </p>

        {/* Banner Wikiloc */}
        {wikilocLink(mapsUrl) && (
          <div style={{ background: '#fffbeb', border: '1px solid #fde68a', borderRadius: 10, padding: '14px 16px', marginTop: 8 }}>
            <p style={{ fontSize: 12, fontWeight: 700, color: '#92400e', margin: '0 0 6px', display: 'flex', alignItems: 'center', gap: 6 }}>
              <IconMap2 size={14} />
              URL do Wikiloc detectada
            </p>
            <p style={{ fontSize: 12, color: '#78350f', margin: '0 0 12px', lineHeight: 1.6 }}>
              O Wikiloc não tem API pública — mas você pode baixar o GPX da trilha e importar aqui para preencher todos os campos automaticamente.
            </p>
            <ol style={{ fontSize: 12, color: '#78350f', margin: '0 0 12px', paddingLeft: 18, lineHeight: 2 }}>
              <li>Abra a trilha no Wikiloc (precisa estar logado)</li>
              <li>Clique em <strong>Baixar</strong> → selecione <strong>GPX</strong></li>
              <li>Use o botão <strong>Importar GPX</strong> acima</li>
            </ol>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <a
                href={wikilocLink(mapsUrl)!}
                target="_blank"
                rel="noopener noreferrer"
                style={{
                  display: 'inline-flex', alignItems: 'center', gap: 6,
                  background: '#f59e0b', color: '#fff', textDecoration: 'none',
                  borderRadius: 6, padding: '7px 14px', fontSize: 12, fontWeight: 600,
                }}
              >
                <IconExternalLink size={13} />
                Abrir trilha no Wikiloc
              </a>
              {wikilockGpxUrl(mapsUrl) && (
                <a
                  href={wikilockGpxUrl(mapsUrl)!}
                  target="_blank"
                  rel="noopener noreferrer"
                  style={{
                    display: 'inline-flex', alignItems: 'center', gap: 6,
                    background: '#fff', color: '#92400e', textDecoration: 'none',
                    border: '1px solid #fde68a', borderRadius: 6, padding: '7px 14px', fontSize: 12, fontWeight: 600,
                  }}
                >
                  <IconDownload size={13} />
                  Baixar GPX direto
                </a>
              )}
            </div>
          </div>
        )}
      </Field>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
        <Field label="Latitude" required>
          <input type="number" step="any" value={lat} onChange={e => setLat(e.target.value)}
            placeholder="-23.5992" style={inputStyle} />
        </Field>
        <Field label="Longitude" required>
          <input type="number" step="any" value={lon} onChange={e => setLon(e.target.value)}
            placeholder="-46.6575" style={inputStyle} />
        </Field>
      </div>

      {/* Geocoding result */}
      {geocoding && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 12, color: '#9AA093' }}>
          <span style={{ display: 'inline-block', width: 12, height: 12, border: '2px solid #d0d4c6', borderTopColor: '#6d745f', borderRadius: '50%', animation: 'spin 0.7s linear infinite' }} />
          Identificando localização…
        </div>
      )}
      {geoResult && !geocoding && (
        <div style={{ background: '#F0FDF4', border: '1px solid rgba(34,197,94,.25)', borderRadius: 10, padding: '12px 16px' }}>
          <p style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, color: '#16a34a', letterSpacing: '1.5px', textTransform: 'uppercase', margin: '0 0 10px' }}>
            ✓ Localização identificada
          </p>
          <div style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '5px 16px', fontSize: 13 }}>
            <span style={{ color: '#9AA093', fontWeight: 500 }}>Estado</span>
            <span style={{ fontWeight: 600, color: '#1A1D18' }}>{geoResult.estado}</span>
            <span style={{ color: '#9AA093', fontWeight: 500 }}>Cidade</span>
            <span style={{ fontWeight: 600, color: '#1A1D18' }}>{geoResult.cidade}</span>
            {geoResult.localidade && <>
              <span style={{ color: '#9AA093', fontWeight: 500 }}>Localidade</span>
              <span style={{ fontWeight: 600, color: '#1A1D18' }}>{geoResult.localidade}</span>
            </>}
          </div>
        </div>
      )}
      {hasCoords && !geoResult && !geocoding && (
        <p style={{ fontSize: 12, color: '#F59E0B', background: 'rgba(245,158,11,.08)', border: '1px solid rgba(245,158,11,.2)', borderRadius: 8, padding: '6px 10px', margin: 0 }}>
          ⚠ Não foi possível identificar a localização. Preencha o estado/cidade manualmente abaixo.
        </p>
      )}
    </SectionCard>
  )
}
