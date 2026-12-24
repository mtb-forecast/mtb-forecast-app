'use client'

import { useEffect, useState } from 'react'
import {
  IconUser, IconLogout, IconDeviceFloppy, IconCreditCard, IconPlug, IconBike,
} from '@tabler/icons-react'
import { supabase, getClientUser } from '@/lib/supabase'
import { Profile, Trilha } from '@/lib/types'
import { PLANOS } from '@/lib/stripe-config'
import { REPORT_SCHEDULE } from '@/lib/schedule'
import EquipamentoTab from '@/components/EquipamentoTab'
import { Tab, TrilhaCadastrada, DIAS_SEMANA, T, Spinner } from './_components/ui'
import ContaTab from './_components/ContaTab'
import ReportEmailCard from './_components/ReportEmailCard'
import PlanoTab from './_components/PlanoTab'
import IntegracoesTab from './_components/IntegracoesTab'
import PerfilHero from './_components/PerfilHero'

// Estado e ações ficam aqui; cada aba é um componente em ./_components.

// ── Main component ────────────────────────────────────────────────────────────
export default function PerfilPage() {
  const [tab, setTab] = useState<Tab>('conta')
  const [profile, setProfile] = useState<Profile | null>(null)
  const [loading, setLoading] = useState(true)
  // Form state
  const [nome, setNome] = useState('')
  const [apelido, setApelido] = useState('')
  const [dataNascimento, setDataNascimento] = useState('')
  const [cidade, setCidade] = useState('')
  const [telefone, setTelefone] = useState('')
  const [telefoneWhatsapp, setTelefoneWhatsapp] = useState(true)
  const [regiao, setRegiao] = useState('')
  const [instagram, setInstagram] = useState('')
  const [facebook, setFacebook] = useState('')
  const [stravaId, setStravaId] = useState('')
  const [formError, setFormError] = useState<string | null>(null)

  // Counters
  const [minhasTrilhas, setMinhasTrilhas] = useState<TrilhaCadastrada[]>([])
  const [trilhasFavoritas, setTrilhasFavoritas] = useState<Trilha[]>([])
  const [totalFavoritos, setTotalFavoritos] = useState(0)
  const [seguidores, setSeguidores] = useState<number | null>(null)

  // Preferências de dia/horário (do report por e-mail)
  const [notifDias, setNotifDias] = useState<number[]>(DIAS_SEMANA.map(d => d.value))
  const [notifHorarios, setNotifHorarios] = useState<string[]>(REPORT_SCHEDULE.map(s => s.hora))
  const [alertsSaving, setAlertsSaving] = useState(false)
  const [alertsSaved, setAlertsSaved] = useState(false)
  // Report por e-mail: ligado por padrão para todos; o usuário pode desligar (opt-out).
  const [receberEmail, setReceberEmail] = useState(true)
  const [emailToggleSaving, setEmailToggleSaving] = useState(false)

  // Avatar
  const [avatarUrl, setAvatarUrl] = useState<string | null>(null)
  const [avatarUploading, setAvatarUploading] = useState(false)
  const [avatarError, setAvatarError] = useState<string | null>(null)

  // Save state
  const [saving, setSaving] = useState(false)
  const [saveOk, setSaveOk] = useState(false)

  // Portal
  const [portalLoading, setPortalLoading] = useState(false)

  // ?aba=<tab> abre direto na aba pedida. ?aba=report (rodapé do e-mail) e o antigo
  // ?aba=alertas abrem a Conta já rolada até o card do report.
  const [rolarReport, setRolarReport] = useState(false)
  useEffect(() => {
    const aba = new URLSearchParams(window.location.search).get('aba')
    const validas: Tab[] = ['conta', 'plano', 'integracoes', 'equipamento']
    if (aba === 'report' || aba === 'alertas') { setTab('conta'); setRolarReport(true) }
    else if (aba && (validas as string[]).includes(aba)) setTab(aba as Tab)
  }, [])
  useEffect(() => {
    if (!rolarReport || loading) return
    // Roda uma vez: depois que o perfil carrega (loading só vai de true pra false).
    const t = setTimeout(() => document.getElementById('report')?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 80)
    return () => clearTimeout(t)
  }, [rolarReport, loading])

  // ── Load profile ────────────────────────────────────────────────────────────
  useEffect(() => {
    async function load() {
      const user = await getClientUser()
      if (!user) { window.location.href = '/login'; return }
      const { data: p } = await supabase.from('profiles').select('*').eq('id', user.id).single()
      if (p) {
        setProfile(p)
        setNome(p.nome || '')
        setApelido(p.apelido || '')
        setDataNascimento(p.data_nascimento || '')
        setCidade(p.cidade || '')
        setTelefone(p.telefone || '')
        setTelefoneWhatsapp(p.telefone_whatsapp ?? true)
        setRegiao(p.regiao || '')
        setInstagram(p.instagram || '')
        setFacebook(p.facebook || '')
        setStravaId(p.strava_id || '')
        setReceberEmail(p.receber_email ?? true)
        setNotifDias(p.notif_dias ?? DIAS_SEMANA.map(d => d.value))
        setNotifHorarios(p.notif_horarios ?? REPORT_SCHEDULE.map(s => s.hora))
        setAvatarUrl(p.avatar_url || null)
      }
      const [{ data: minhas }, { data: favIds }, { count: nSeguidores }] = await Promise.all([
        supabase.from('trilhas').select('id,name,regiao,created_at').eq('created_by', user.id).order('created_at', { ascending: false }),
        supabase.from('favoritos').select('trilha_id').eq('user_id', user.id),
        supabase.from('seguidores').select('id', { count: 'exact', head: true }).eq('following_id', user.id),
      ])
      if (minhas) setMinhasTrilhas(minhas)
      setTotalFavoritos(favIds?.length ?? 0)
      setSeguidores(nSeguidores ?? null)
      if (favIds?.length) {
        const ids = favIds.map((f: { trilha_id: string }) => f.trilha_id)
        const { data: favs } = await supabase.from('trilhas').select('*').in('id', ids).eq('aprovada', true)
        if (favs) setTrilhasFavoritas(favs)
      }
      setLoading(false)
    }
    load()
  }, [])

  // ── Computed ────────────────────────────────────────────────────────────────
  const planoId = (profile?.plano || 'plano_a') as keyof typeof PLANOS
  const plano = PLANOS[planoId] ?? PLANOS.plano_a
  const isPago = plano.preco > 0
  const displayName = profile?.apelido || profile?.nome || '–'
  const initials = displayName[0]?.toUpperCase() ?? '?'
  const isDirty = !!(profile && (
    nome !== (profile.nome || '') ||
    apelido !== (profile.apelido || '') ||
    dataNascimento !== (profile.data_nascimento || '') ||
    cidade !== (profile.cidade || '') ||
    telefone !== (profile.telefone || '') ||
    telefoneWhatsapp !== (profile.telefone_whatsapp ?? true) ||
    regiao !== (profile.regiao || '') ||
    instagram !== (profile.instagram || '') ||
    facebook !== (profile.facebook || '') ||
    stravaId !== (profile.strava_id || '')
  ))
  const isAlertasDirty = !!(profile && (
    JSON.stringify([...notifDias].sort()) !== JSON.stringify([...(profile.notif_dias ?? DIAS_SEMANA.map(d => d.value))].sort()) ||
    JSON.stringify([...notifHorarios].sort()) !== JSON.stringify([...(profile.notif_horarios ?? REPORT_SCHEDULE.map(s => s.hora))].sort())
  ))

  // ── Actions ─────────────────────────────────────────────────────────────────
  async function handleSave() {
    if (!profile) return
    setFormError(null)
    const missing: string[] = []
    if (!nome.trim())         missing.push('Nome completo')
    if (!apelido.trim())      missing.push('Apelido')
    if (!dataNascimento)      missing.push('Data de nascimento')
    if (!regiao)              missing.push('Estado')
    if (!cidade.trim())       missing.push('Cidade')
    if (!telefone.trim())     missing.push('Telefone')
    if (missing.length) { setFormError(`Preencha os campos obrigatórios: ${missing.join(', ')}.`); return }

    setSaving(true)
    const { error } = await supabase.from('profiles').update({
      nome, apelido, data_nascimento: dataNascimento || null, cidade,
      telefone, telefone_whatsapp: telefoneWhatsapp,
      regiao,
      instagram: instagram || null, facebook: facebook || null, strava_id: stravaId || null,
    }).eq('id', profile.id)
    setSaving(false)
    if (!error) {
      setProfile(prev => prev ? {
        ...prev, nome, apelido, data_nascimento: dataNascimento || null, cidade,
        telefone, telefone_whatsapp: telefoneWhatsapp, regiao,
        instagram: instagram || undefined,
        facebook: facebook || undefined, strava_id: stravaId || undefined,
      } : prev)
      setSaveOk(true); setTimeout(() => setSaveOk(false), 3000)
    }
  }

  function handleToggleDia(dia: number) {
    setNotifDias(notifDias.includes(dia) ? notifDias.filter(d => d !== dia) : [...notifDias, dia].sort())
  }

  function handleToggleHorario(hora: string) {
    setNotifHorarios(notifHorarios.includes(hora) ? notifHorarios.filter(h => h !== hora) : [...notifHorarios, hora])
  }

  // Ligar/desligar o report salva na hora (não espera o botão de preferências).
  async function handleReceberEmail(v: boolean) {
    if (!profile || emailToggleSaving) return
    setEmailToggleSaving(true)
    const { error } = await supabase.from('profiles').update({
      receber_email: v,
      ...(v ? { email_trilhas_favoritas: true } : {}),
    }).eq('id', profile.id)
    setEmailToggleSaving(false)
    if (!error) {
      setReceberEmail(v)
      setProfile(prev => prev ? { ...prev, receber_email: v } : prev)
    }
  }

  async function handleSaveAlertas() {
    if (!profile) return
    // Com o report ligado, precisa sobrar pelo menos um dia e uma janela.
    if (notifDias.length === 0 || notifHorarios.length === 0) return
    setAlertsSaving(true)
    const { error } = await supabase.from('profiles').update({
      notif_dias: notifDias,
      notif_horarios: notifHorarios,
    }).eq('id', profile.id)
    setAlertsSaving(false)
    if (!error) {
      setProfile(prev => prev ? { ...prev, notif_dias: notifDias, notif_horarios: notifHorarios } : prev)
      setAlertsSaved(true)
      setTimeout(() => setAlertsSaved(false), 2200)
    }
  }

  async function handlePortal() {
    setPortalLoading(true)
    try {
      const res = await fetch('/api/stripe/portal', { method: 'POST' })
      const data = await res.json()
      if (data.url) window.location.href = data.url
    } finally { setPortalLoading(false) }
  }

  async function handleAvatarUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]; if (!file) return
    setAvatarError(null); setAvatarUploading(true)
    const form = new FormData(); form.append('file', file)
    try {
      const res = await fetch('/api/profile/avatar', { method: 'POST', body: form })
      const data = await res.json()
      if (!res.ok) setAvatarError(data.error || 'Erro ao enviar foto.')
      else setAvatarUrl(data.avatar_url)
    } catch { setAvatarError('Erro de conexão.') }
    finally { setAvatarUploading(false); e.target.value = '' }
  }

  async function handleLogout() {
    await supabase.auth.signOut(); window.location.href = '/login'
  }

  // ── Loading ─────────────────────────────────────────────────────────────────
  if (loading) return (
    <div style={{ minHeight: '100vh', background: T.bg, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
      <div style={{ textAlign: 'center' }}>
        <div style={{ width: 36, height: 36, border: '2px solid rgba(0,0,0,0.08)', borderTopColor: T.primary, borderRadius: '50%', animation: 'spin 0.8s linear infinite', margin: '0 auto 16px' }} />
        <p style={{ fontSize: 13, color: T.muted }}>Carregando…</p>
      </div>
      <style>{`@keyframes spin { to { transform: rotate(360deg) } }`}</style>
    </div>
  )

  const tabContent: Record<Tab, React.ReactNode> = {
    conta: (
      <ContaTab profile={profile} nome={nome} setNome={setNome} apelido={apelido} setApelido={setApelido} dataNascimento={dataNascimento} setDataNascimento={setDataNascimento} cidade={cidade} setCidade={setCidade} telefone={telefone} setTelefone={setTelefone} telefoneWhatsapp={telefoneWhatsapp} setTelefoneWhatsapp={setTelefoneWhatsapp} regiao={regiao} setRegiao={setRegiao} instagram={instagram} setInstagram={setInstagram} facebook={facebook} setFacebook={setFacebook} stravaId={stravaId} setStravaId={setStravaId} formError={formError} saving={saving} saveOk={saveOk} handleSave={handleSave} trilhasFavoritas={trilhasFavoritas} minhasTrilhas={minhasTrilhas}
        reportEmail={<ReportEmailCard email={profile?.email ?? ''} receberEmail={receberEmail} emailToggleSaving={emailToggleSaving} handleReceberEmail={handleReceberEmail} alertsSaving={alertsSaving} alertsSaved={alertsSaved} notifDias={notifDias} notifHorarios={notifHorarios} handleToggleDia={handleToggleDia} handleToggleHorario={handleToggleHorario} handleSaveAlertas={handleSaveAlertas} isAlertasDirty={isAlertasDirty} />} />
    ),
    plano: <PlanoTab isPago={isPago} plano={plano} handlePortal={handlePortal} portalLoading={portalLoading} />,
    integracoes: <IntegracoesTab />,
    equipamento: <EquipamentoTab />,
  }

  const TABS: { id: Tab; label: string; icon: React.ReactNode }[] = [
    { id: 'conta',        label: 'Conta',        icon: <IconUser size={14} /> },
    { id: 'equipamento',  label: 'Equipamento',  icon: <IconBike size={14} /> },
    { id: 'plano',        label: 'Plano',        icon: <IconCreditCard size={14} /> },
    { id: 'integracoes',  label: 'Integrações',  icon: <IconPlug size={14} /> },
  ]

  // ─────────────────────────────────────────────────────────────────────────────
  // RENDER
  // ─────────────────────────────────────────────────────────────────────────────
  return (
    <div style={{ minHeight: '100vh', background: T.bg, overflowX: 'hidden' }}>
      <style>{`
        @keyframes spin   { to { transform: rotate(360deg) } }
        @keyframes fadeIn { from { opacity: 0 } to { opacity: 1 } }
        @keyframes slideUp { from { transform: translateY(60px); opacity: 0 } to { transform: translateY(0); opacity: 1 } }

        .perfil-tab-bar::-webkit-scrollbar { display: none; }

        /* Nav select hover */
        .perfil-tab-btn:active { opacity: 0.75; }
      `}</style>

      <PerfilHero profile={profile} displayName={displayName} initials={initials} avatarUrl={avatarUrl} avatarUploading={avatarUploading} avatarError={avatarError} handleAvatarUpload={handleAvatarUpload} regiao={regiao} totalFavoritos={totalFavoritos} totalCadastradas={minhasTrilhas.length} seguidores={seguidores} />

      <div style={{ maxWidth: 640, margin: '0 auto' }}>


        {/* ── SEGMENTED CONTROL ── */}
        <div className="perfil-tab-bar" style={{
          position: 'sticky', top: 0, zIndex: 20,
          background: '#F5F6F2',
          display: 'flex', gap: 8,
          overflowX: 'auto', scrollbarWidth: 'none',
          padding: '12px 16px',
          borderBottom: '1px solid rgba(0,0,0,.07)',
          WebkitOverflowScrolling: 'touch' as React.CSSProperties['WebkitOverflowScrolling'],
        }}>
          {TABS.map(t => (
            <button
              key={t.id}
              className="perfil-tab-btn"
              onClick={() => setTab(t.id)}
              style={{
                flexShrink: 0, whiteSpace: 'nowrap',
                display: 'flex', alignItems: 'center', gap: 6, height: 34,
                padding: '0 14px', borderRadius: 999,
                background: tab === t.id ? '#1A1D18' : '#FFFFFF',
                color: tab === t.id ? '#F4F3EF' : '#4A5042',
                border: tab === t.id ? '1px solid #1A1D18' : '1px solid rgba(0,0,0,.1)',
                fontFamily: 'var(--font-dm-mono)', fontSize: 12, fontWeight: 500,
                cursor: 'pointer', transition: 'all 0.18s',
                outline: 'none',
              }}
            >
              {t.icon}
              {t.label}
            </button>
          ))}
        </div>

        {/* ── TAB CONTENT ── */}
        <div style={{ padding: '16px 16px 120px' }}>
          {tabContent[tab]}

          {/* ── LOGOUT ── */}
          <button
            type="button"
            onClick={handleLogout}
            style={{
              display: 'flex', alignItems: 'center', gap: 12,
              width: '100%', background: 'transparent', border: 'none',
              padding: '16px 20px', borderRadius: 16, cursor: 'pointer',
              color: '#ef4444', fontSize: 14, fontWeight: 600, marginTop: 8,
              transition: 'background 0.15s',
            }}
            onMouseEnter={e => { e.currentTarget.style.background = 'rgba(239,68,68,.06)' }}
            onMouseLeave={e => { e.currentTarget.style.background = 'transparent' }}
          >
            <IconLogout size={18} />
            Sair da conta
          </button>
        </div>

      </div>

      {/* ── STICKY SAVE BUTTON ── */}
      <div style={{
        position: 'fixed', bottom: 80, left: 0, right: 0,
        display: 'flex', justifyContent: 'center',
        padding: '0 16px', zIndex: 30, pointerEvents: isDirty ? 'auto' : 'none',
        opacity: isDirty ? 1 : 0,
        transform: isDirty ? 'translateY(0)' : 'translateY(20px)',
        transition: 'opacity 0.25s, transform 0.25s',
      }}>
        <button
          type="button"
          onClick={handleSave}
          disabled={saving}
          style={{
            maxWidth: 480, width: '100%',
            background: saving ? 'rgba(0,0,0,.06)' : '#6d745f',
            color: saving ? '#9AA093' : '#fff',
            border: 'none', borderRadius: 16, padding: '15px 24px',
            fontSize: 15, fontWeight: 800,
            cursor: saving ? 'not-allowed' : 'pointer',
            boxShadow: '0 8px 32px rgba(109,116,95,0.25)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 10,
            transition: 'background 0.15s',
          }}
        >
          {saving ? <Spinner size={16} /> : <IconDeviceFloppy size={18} />}
          {saving ? 'Salvando…' : saveOk ? '✓ Alterações salvas' : 'Salvar alterações'}
        </button>
      </div>

      {/* ── EDIT SHEETS ── */}
    </div>
  )
}
