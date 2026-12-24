import { ESTADOS_BRASIL } from '@/lib/types'
import type { GeoResult } from '@/lib/geocoding'
import { SectionCard, Field, inputStyle, selectStyle, SUPERFICIE_OPTIONS, ILUMINACAO_OPTIONS, ESTACIONAMENTO_OPTIONS } from './ui'

type SetStr = (v: string) => void

// Passos 2–4 do cadastro de pump track.
export default function PumptrackCampos({
  nome, setNome, ptCidade, setPtCidade, ptUf, setPtUf, geoResult, ptEndereco, setPtEndereco, ptSuperficie, setPtSuperficie, ptComprimento, setPtComprimento, ptIluminacao, setPtIluminacao, ptEstacionamento, setPtEstacionamento, ptInstagram, setPtInstagram, ptFonte, setPtFonte, observacoes, setObservacoes,
}: {
  nome: string; setNome: SetStr
  ptCidade: string; setPtCidade: SetStr
  ptUf: string; setPtUf: SetStr
  geoResult: GeoResult | null
  ptEndereco: string; setPtEndereco: SetStr
  ptSuperficie: string; setPtSuperficie: SetStr
  ptComprimento: string; setPtComprimento: SetStr
  ptIluminacao: string; setPtIluminacao: SetStr
  ptEstacionamento: string; setPtEstacionamento: SetStr
  ptInstagram: string; setPtInstagram: SetStr
  ptFonte: string; setPtFonte: SetStr
  observacoes: string; setObservacoes: SetStr
}) {
  return (
    <>
      <SectionCard title="2. Identificação">
        <Field label="Nome do pump track" required>
          <input type="text" value={nome} onChange={e => setNome(e.target.value)}
            placeholder="Ex: Pump Track Moema" style={inputStyle} />
        </Field>
        <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: 12 }}>
          <Field label="Cidade" required>
            <input type="text" value={ptCidade} onChange={e => setPtCidade(e.target.value)}
              placeholder="Ex: São Paulo" style={inputStyle} />
          </Field>
          <Field label="Estado (UF)" required>
            <select value={ptUf} onChange={e => setPtUf(e.target.value)} style={selectStyle}>
              <option value="">UF</option>
              {ESTADOS_BRASIL.map(est => <option key={est.value} value={est.value}>{est.label}</option>)}
            </select>
          </Field>
        </div>
        {geoResult && (ptCidade || ptUf) && (
          <p style={{ fontSize: 11, color: '#16a34a', marginTop: -6 }}>✓ Cidade e estado preenchidos automaticamente</p>
        )}
        <Field label="Endereço">
          <input type="text" value={ptEndereco} onChange={e => setPtEndereco(e.target.value)}
            placeholder="Ex: Parque das Bicicletas, Al. Iraé, 35" style={inputStyle} />
        </Field>
      </SectionCard>

      <SectionCard title="3. Características da pista">
        <Field label="Tipo de superfície">
          <select value={ptSuperficie} onChange={e => setPtSuperficie(e.target.value)} style={selectStyle}>
            <option value="">Selecione (opcional)</option>
            {SUPERFICIE_OPTIONS.map(s => <option key={s} value={s}>{s}</option>)}
          </select>
        </Field>
        <Field label="Comprimento estimado">
          <input type="text" value={ptComprimento} onChange={e => setPtComprimento(e.target.value)}
            placeholder="Ex: 200m" style={inputStyle} />
        </Field>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
          <Field label="Iluminação">
            <select value={ptIluminacao} onChange={e => setPtIluminacao(e.target.value)} style={selectStyle}>
              <option value="">Selecione</option>
              {ILUMINACAO_OPTIONS.map(o => <option key={o} value={o}>{o}</option>)}
            </select>
          </Field>
          <Field label="Estacionamento">
            <select value={ptEstacionamento} onChange={e => setPtEstacionamento(e.target.value)} style={selectStyle}>
              <option value="">Selecione</option>
              {ESTACIONAMENTO_OPTIONS.map(o => <option key={o} value={o}>{o}</option>)}
            </select>
          </Field>
        </div>
      </SectionCard>

      <SectionCard title="4. Informações extras (opcional)">
        <Field label="Instagram">
          <input type="text" value={ptInstagram} onChange={e => setPtInstagram(e.target.value)}
            placeholder="@nomeDoPumpTrack" style={inputStyle} />
        </Field>
        <Field label="Fonte / Referência">
          <input type="text" value={ptFonte} onChange={e => setPtFonte(e.target.value)}
            placeholder="Ex: Velosolutions, Prefeitura, site oficial…" style={inputStyle} />
        </Field>
        <Field label="Observações">
          <textarea value={observacoes} onChange={e => setObservacoes(e.target.value)}
            placeholder="Horário de funcionamento, taxa de entrada, acesso…"
            rows={3} style={{ ...inputStyle, resize: 'vertical' }} />
        </Field>
      </SectionCard>
    </>
  )
}
