import { ESTADOS_BRASIL } from '@/lib/types'
import type { GeoResult } from '@/lib/geocoding'
import { SectionCard, Field, inputStyle, selectStyle } from './ui'

type SetStr = (v: string) => void
type Opcao = { valor: string; label: string }

// Passos 2–6 do cadastro de trilha MTB.
export default function TrilhaCampos({
  nome, setNome, regiao, setRegiao, geoResult, altitude, setAltitude, soloType, setSoloType, soloTypes, exposicao, setExposicao, exposicoes, trailType, setTrailType, trailTypes, bioma, setBioma, biomas, sensibilidade, setSensibilidade, desnivel, setDesnivel, extensao, setExtensao, mantenedores, mantenedorId, setMantenedorId, linkRef, setLinkRef, observacoes, setObservacoes,
}: {
  nome: string; setNome: SetStr
  regiao: string; setRegiao: SetStr
  geoResult: GeoResult | null
  altitude: string; setAltitude: SetStr
  soloType: string; setSoloType: SetStr; soloTypes: string[]
  exposicao: string; setExposicao: SetStr; exposicoes: Opcao[]
  trailType: string; setTrailType: SetStr; trailTypes: Opcao[]
  bioma: string; setBioma: SetStr; biomas: string[]
  sensibilidade: string; setSensibilidade: SetStr
  desnivel: string; setDesnivel: SetStr
  extensao: string; setExtensao: SetStr
  mantenedores: { id: string; nome: string }[]
  mantenedorId: string; setMantenedorId: SetStr
  linkRef: string; setLinkRef: SetStr
  observacoes: string; setObservacoes: SetStr
}) {
  return (
    <>
      <SectionCard title="2. Identificação">
        <Field label="Nome da trilha" required>
          <input type="text" value={nome} onChange={e => setNome(e.target.value)}
            placeholder="Ex: Trilha das Pedras — Serra da Cantareira" style={inputStyle} />
        </Field>
        <Field label="Região (estado)" required>
          <select value={regiao} onChange={e => setRegiao(e.target.value)} style={selectStyle}>
            <option value="">Selecione o estado</option>
            {ESTADOS_BRASIL.map(est => <option key={est.value} value={est.value}>{est.label}</option>)}
          </select>
          {geoResult && regiao && (
            <p style={{ fontSize: 11, color: '#16a34a', marginTop: 4 }}>✓ Preenchido automaticamente pelo geocoding</p>
          )}
        </Field>
      </SectionCard>

      <SectionCard title="3. Altitude">
        <Field label="Altitude (m)" required>
          <input type="number" value={altitude} onChange={e => setAltitude(e.target.value)}
            placeholder="Ex: 900" style={inputStyle} />
        </Field>
      </SectionCard>

      <SectionCard title="4. Características do solo e trilha">
        <Field label="Tipo de solo" required>
          <select value={soloType} onChange={e => setSoloType(e.target.value)} style={selectStyle}>
            <option value="">Selecione</option>
            {soloTypes.map(s => <option key={s} value={s}>{s}</option>)}
          </select>
        </Field>
        <Field label="Exposição" required>
          <select value={exposicao} onChange={e => setExposicao(e.target.value)} style={selectStyle}>
            <option value="">Selecione</option>
            {exposicoes.map(e => <option key={e.valor} value={e.valor}>{e.label}</option>)}
          </select>
        </Field>
        <Field label="Tipo de trilha" required>
          <select value={trailType} onChange={e => setTrailType(e.target.value)} style={selectStyle}>
            <option value="">Selecione</option>
            {trailTypes.map(t => <option key={t.valor} value={t.valor}>{t.label}</option>)}
          </select>
        </Field>
        <Field label="Bioma">
          <select value={bioma} onChange={e => setBioma(e.target.value)} style={selectStyle}>
            <option value="">Selecione (opcional)</option>
            {biomas.map(b => <option key={b} value={b}>{b}</option>)}
          </select>
        </Field>
        <Field label="Sensibilidade do modelo" required>
          <input
            type="number" step="0.05" min="0.1" max="3.0"
            value={sensibilidade}
            onChange={e => setSensibilidade(e.target.value)}
            placeholder="1.0"
            style={inputStyle}
          />
        </Field>
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
            <thead>
              <tr style={{ background: '#F5F6F2' }}>
                <th style={{ padding: '6px 10px', textAlign: 'left', fontWeight: 700, color: '#6d745f', borderBottom: '1px solid rgba(0,0,0,.06)', whiteSpace: 'nowrap' }}>Valor</th>
                <th style={{ padding: '6px 10px', textAlign: 'left', fontWeight: 700, color: '#6d745f', borderBottom: '1px solid rgba(0,0,0,.06)' }}>Efeito</th>
                <th style={{ padding: '6px 10px', textAlign: 'left', fontWeight: 700, color: '#6d745f', borderBottom: '1px solid rgba(0,0,0,.06)' }}>Uso típico</th>
              </tr>
            </thead>
            <tbody>
              {[
                { val: '0.6 – 0.7', efeito: 'BAIXA com ≈60–70% da chuva normal', uso: 'Solo muito argiloso, sem drenagem', cor: '#fef2f2' },
                { val: '0.8 – 0.9', efeito: 'Modelo mais restritivo que o bioma',  uso: 'Solo sensível, sombra permanente', cor: '#fff7ed' },
                { val: '1.0',       efeito: 'Padrão do bioma — sem ajuste',        uso: 'Maioria das trilhas naturais',     cor: '#f0fdf4' },
                { val: '1.2 – 1.3', efeito: 'BAIXA precisa de 20–30% mais chuva', uso: 'Bikepark com boa drenagem',        cor: '#eff6ff' },
                { val: '1.5 – 1.8', efeito: 'BAIXA precisa de 50–80% mais chuva', uso: 'Bikepark c/ drenagem profissional', cor: '#eff6ff' },
                { val: '2.0 +',     efeito: 'BAIXA muito difícil de atingir',      uso: 'Bikepark com drenagem de alto nível', cor: '#eff6ff' },
              ].map(row => (
                <tr key={row.val} style={{ background: row.cor, borderBottom: '1px solid rgba(0,0,0,.06)' }}>
                  <td style={{ padding: '6px 10px', fontFamily: 'var(--font-dm-mono)', fontWeight: 700, whiteSpace: 'nowrap', color: '#1A1D18' }}>{row.val}</td>
                  <td style={{ padding: '6px 10px', color: '#374151' }}>{row.efeito}</td>
                  <td style={{ padding: '6px 10px', color: '#6b7280' }}>{row.uso}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SectionCard>

      <SectionCard title="5. Métricas (opcional)">
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
          <Field label="Desnível (m)">
            <input type="number" value={desnivel} onChange={e => setDesnivel(e.target.value)}
              placeholder="Ex: 450" style={inputStyle} />
          </Field>
          <Field label="Extensão (km)">
            <input type="number" step="0.1" value={extensao} onChange={e => setExtensao(e.target.value)}
              placeholder="Ex: 8.5" style={inputStyle} />
          </Field>
        </div>
      </SectionCard>

      <SectionCard title="6. Informações extras (opcional)">
        {mantenedores.length > 0 && (
          <Field label="Mantenedor / Bike Park">
            <select value={mantenedorId} onChange={e => setMantenedorId(e.target.value)} style={selectStyle}>
              <option value="">Nenhum</option>
              {mantenedores.map(m => <option key={m.id} value={m.id}>{m.nome}</option>)}
            </select>
          </Field>
        )}
        <Field label="Link de referência">
          <input type="url" value={linkRef} onChange={e => setLinkRef(e.target.value)}
            placeholder="Strava, Wikiloc, site do parque…" style={inputStyle} />
        </Field>
        <Field label="Observações">
          <textarea value={observacoes} onChange={e => setObservacoes(e.target.value)}
            placeholder="Acesso, taxa de entrada, cuidados especiais…"
            rows={3} style={{ ...inputStyle, resize: 'vertical' }} />
        </Field>
      </SectionCard>
    </>
  )
}
