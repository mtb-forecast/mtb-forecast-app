import {
  IconLock, IconAlertTriangle, IconExternalLink, IconBrandInstagram, IconBrandFacebook,
  IconBrandStrava, IconMapPin, IconHeart, IconPlus, IconShieldCheck, IconCalendarEvent,
} from '@tabler/icons-react'
import { Profile, Trilha, ESTADOS_BRASIL } from '@/lib/types'
import { T, formatPhone, Spinner, Toggle, Divider, InfoRow, ProfileSection, inp, sel, TrilhaCadastrada } from './ui'

type SetStr = (v: string) => void

export default function ContaTab({
  profile, nome, setNome, apelido, setApelido, dataNascimento, setDataNascimento, cidade, setCidade, telefone, setTelefone, telefoneWhatsapp, setTelefoneWhatsapp, regiao, setRegiao, instagram, setInstagram, facebook, setFacebook, stravaId, setStravaId, formError, saving, saveOk, handleSave, trilhasFavoritas, minhasTrilhas, reportEmail,
}: {
  profile: Profile | null
  nome: string; setNome: SetStr
  apelido: string; setApelido: SetStr
  dataNascimento: string; setDataNascimento: SetStr
  cidade: string; setCidade: SetStr
  telefone: string; setTelefone: SetStr
  telefoneWhatsapp: boolean; setTelefoneWhatsapp: (v: boolean) => void
  regiao: string; setRegiao: SetStr
  instagram: string; setInstagram: SetStr
  facebook: string; setFacebook: SetStr
  stravaId: string; setStravaId: SetStr
  formError: string | null
  saving: boolean
  saveOk: boolean
  handleSave: () => void
  trilhasFavoritas: Trilha[]
  minhasTrilhas: TrilhaCadastrada[]
  /** Card do report por e-mail (fica logo depois dos dados pessoais). */
  reportEmail?: React.ReactNode
}) {
  const isIncomplete = !profile?.nome || !profile?.data_nascimento || !profile?.cidade || !profile?.regiao || !profile?.telefone || !profile?.apelido

  const lbl: React.CSSProperties = {
    display: 'block', fontFamily: 'var(--font-dm-mono)', fontSize: 11,
    letterSpacing: '1px', textTransform: 'uppercase', color: '#9AA093', marginBottom: 6,
  }
  const req = <span style={{ color: '#EF4444', marginLeft: 2 }}>*</span>
  const inpForm: React.CSSProperties = { ...inp, fontSize: 14 }
  const selForm: React.CSSProperties = { ...sel, fontSize: 14 }

  return (
    <div>

      {/* Banner perfil incompleto */}
      {isIncomplete && (
        <div style={{ background: 'rgba(245,158,11,.08)', border: '1px solid rgba(245,158,11,.25)', borderRadius: 14, padding: '12px 16px', marginBottom: 14, display: 'flex', gap: 10, alignItems: 'flex-start' }}>
          <IconAlertTriangle size={18} style={{ color: '#F59E0B', flexShrink: 0, marginTop: 1 }} />
          <p style={{ fontSize: 13, color: '#F59E0B', margin: 0, lineHeight: 1.5 }}>
            Complete seu perfil — alguns dados obrigatórios estão faltando.
          </p>
        </div>
      )}

      {/* ── Formulário de dados pessoais ── */}
      <div style={{ background: '#FFFFFF', border: '1px solid rgba(0,0,0,.07)', borderRadius: 18, boxShadow: '0 2px 10px rgba(0,0,0,.05)', padding: '20px', marginBottom: 12 }}>
        <p style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, letterSpacing: '1.5px', color: '#9AA093', fontWeight: 500, textTransform: 'uppercase', margin: '0 0 18px' }}>Dados pessoais</p>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>

          {/* Nome completo */}
          <div>
            <label style={lbl}>Nome completo{req}</label>
            <input style={inpForm} type="text" value={nome}
              onChange={e => setNome(e.target.value)}
              placeholder="Seu nome completo" />
          </div>

          {/* Apelido + Data nascimento */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
            <div>
              <label style={lbl}>Apelido{req}</label>
              <input style={inpForm} type="text" value={apelido}
                onChange={e => setApelido(e.target.value)}
                placeholder="Como te chamam" />
            </div>
            <div>
              <label style={lbl}>Data de nascimento{req}</label>
              <input style={inpForm} type="date" value={dataNascimento}
                onChange={e => setDataNascimento(e.target.value)} />
            </div>
          </div>

          {/* Estado + Cidade */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
            <div>
              <label style={lbl}>Estado{req}</label>
              <select style={selForm} value={regiao} onChange={e => setRegiao(e.target.value)}>
                <option value="">Selecione</option>
                {ESTADOS_BRASIL.map(e => <option key={e.value} value={e.value}>{e.label}</option>)}
              </select>
            </div>
            <div>
              <label style={lbl}>Cidade{req}</label>
              <input style={inpForm} type="text" value={cidade}
                onChange={e => setCidade(e.target.value)}
                placeholder="Sua cidade" />
            </div>
          </div>

          {/* E-mail (bloqueado) */}
          <div>
            <label style={lbl}>
              E-mail
              <IconLock size={11} style={{ marginLeft: 5, color: T.dim }} />
            </label>
            <input style={{ ...inpForm, color: T.dim, cursor: 'not-allowed' }}
              type="email" value={profile?.email || ''} disabled />
          </div>

          {/* Telefone + WhatsApp */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr auto', gap: 12, alignItems: 'end' }}>
            <div>
              <label style={lbl}>Telefone / WhatsApp{req}</label>
              <input style={inpForm} type="tel" value={telefone}
                onChange={e => setTelefone(formatPhone(e.target.value))}
                placeholder="+55 (11) 99999-9999" />
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, paddingBottom: 13 }}>
              <Toggle checked={telefoneWhatsapp} onChange={v => setTelefoneWhatsapp(v)} />
              <span style={{ fontSize: 13, color: T.muted, whiteSpace: 'nowrap' }}>WhatsApp</span>
            </div>
          </div>

        </div>
      </div>

      {reportEmail}

      {/* ── Redes sociais e integrações (opcional) ── */}
      <div style={{ background: '#FFFFFF', border: '1px solid rgba(0,0,0,.07)', borderRadius: 18, boxShadow: '0 2px 10px rgba(0,0,0,.05)', padding: '20px', marginBottom: 12 }}>
        <p style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, letterSpacing: '1.5px', color: '#9AA093', fontWeight: 500, textTransform: 'uppercase', margin: '0 0 18px' }}>
          Redes sociais <span style={{ fontWeight: 400, textTransform: 'none', letterSpacing: 0, fontSize: 11 }}>— todos opcionais</span>
        </p>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>

          {/* Instagram */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr auto', gap: 8, alignItems: 'end' }}>
            <div>
              <label style={lbl}>
                <IconBrandInstagram size={14} style={{ marginRight: 5, color: '#E1306C' }} />Instagram
              </label>
              <input style={inpForm} type="text" value={instagram}
                onChange={e => { const v = e.target.value; setInstagram(v && !v.startsWith('@') ? '@' + v : v) }}
                placeholder="@seu_perfil" />
            </div>
            {instagram && (
              <a href={`https://instagram.com/${instagram.replace('@', '')}`} target="_blank" rel="noopener noreferrer"
                style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', width: 44, height: 44, background: 'rgba(0,0,0,.04)', borderRadius: 12, color: '#E1306C', textDecoration: 'none', flexShrink: 0 }}>
                <IconExternalLink size={16} />
              </a>
            )}
          </div>

          {/* Facebook */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr auto', gap: 8, alignItems: 'end' }}>
            <div>
              <label style={lbl}>
                <IconBrandFacebook size={14} style={{ marginRight: 5, color: '#1877F2' }} />Facebook
              </label>
              <input style={inpForm} type="text" value={facebook}
                onChange={e => setFacebook(e.target.value)}
                placeholder="facebook.com/seuperfil ou @handle" />
            </div>
            {facebook && (
              <a href={facebook.startsWith('http') ? facebook : `https://facebook.com/${facebook}`} target="_blank" rel="noopener noreferrer"
                style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', width: 44, height: 44, background: 'rgba(0,0,0,.04)', borderRadius: 12, color: '#1877F2', textDecoration: 'none', flexShrink: 0 }}>
                <IconExternalLink size={16} />
              </a>
            )}
          </div>

          {/* Strava ID */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr auto', gap: 8, alignItems: 'end' }}>
            <div>
              <label style={lbl}>
                <IconBrandStrava size={14} style={{ marginRight: 5, color: '#FC4C02' }} />Strava ID
              </label>
              <input style={inpForm} type="text" value={stravaId}
                onChange={e => setStravaId(e.target.value.replace(/\D/g, ''))}
                placeholder="Ex: 12345678" />
              <p style={{ fontSize: 11, color: T.dim, margin: '4px 0 0', lineHeight: 1.4 }}>
                Encontre em strava.com/athletes/SEU_ID
              </p>
            </div>
            {stravaId && (
              <a href={`https://www.strava.com/athletes/${stravaId}`} target="_blank" rel="noopener noreferrer"
                style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', width: 44, height: 44, background: 'rgba(0,0,0,.04)', borderRadius: 12, color: '#FC4C02', textDecoration: 'none', flexShrink: 0, alignSelf: 'start', marginTop: 22 }}>
                <IconExternalLink size={16} />
              </a>
            )}
          </div>

        </div>

        {/* Erro de validação */}
        {formError && (
          <div style={{ background: 'rgba(239,68,68,.08)', border: '1px solid rgba(239,68,68,.25)', color: '#EF4444', borderRadius: 10, padding: '10px 14px', fontSize: 13, marginTop: 16 }}>
            {formError}
          </div>
        )}

        {/* Botão salvar */}
        <button
          type="button"
          onClick={handleSave}
          disabled={saving}
          style={{
            marginTop: 20, width: '100%',
            background: saveOk ? '#22C55E' : saving ? 'rgba(0,0,0,.06)' : '#6d745f',
            color: saving ? '#9AA093' : '#fff',
            border: 'none', borderRadius: 14, padding: '14px',
            fontSize: 15, fontWeight: 700, cursor: saving ? 'not-allowed' : 'pointer',
            transition: 'background 0.2s',
            display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8,
          }}
        >
          {saving && <Spinner size={14} />}
          {saveOk ? '✓ Salvo!' : saving ? 'Salvando…' : 'Salvar dados'}
        </button>
      </div>

      {/* ── Trilhas ── */}
      <ProfileSection title="Trilhas">
        <InfoRow
          icon={<IconHeart size={18} color="#6d745f" />} label="Favoritas"
          value={`${trilhasFavoritas.length} trilha${trilhasFavoritas.length !== 1 ? 's' : ''}`}
          onTap={() => { window.location.href = '/favoritas' }}
        />
        <Divider />
        <InfoRow
          icon={<IconCalendarEvent size={18} color="#6d745f" />} label="Seleções" value="Rolês marcados com a galera"
          onTap={() => { window.location.href = '/selecoes' }}
        />
        <Divider />
        <InfoRow
          icon={<IconMapPin size={18} color="#6d745f" />} label="Que cadastrei"
          value={`${minhasTrilhas.length} trilha${minhasTrilhas.length !== 1 ? 's' : ''}`}
          onTap={() => { window.location.href = '/perfil/minhas-trilhas' }}
        />
        <Divider />
        <InfoRow
          icon={<IconPlus size={18} color="#6d745f" />} label="Cadastrar nova trilha" value="Publicar no catálogo"
          onTap={() => { window.location.href = '/trilhas/cadastrar' }}
        />
        {profile?.is_admin && (
          <>
            <Divider />
            <InfoRow
              icon={<IconBrandStrava size={18} color="#FC4C02" />} label="Importar Strava" value="Segmentos e rotas"
              onTap={() => { window.location.href = '/admin/importar-strava' }}
            />
            <Divider />
            <InfoRow
              icon={<IconShieldCheck size={18} color="#6d745f" />} label="Administrar Trilhas" value="Catálogo e importações"
              onTap={() => { window.location.href = '/admin' }}
            />
          </>
        )}
      </ProfileSection>
    </div>
  )
}
