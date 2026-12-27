'use client'

import { useEffect, useMemo, useState } from 'react'
import { supabase } from '@/lib/supabase'
import { useAdmin, Carregando, AdminHero, Secao, Interruptor, Aviso, FUNDO } from '../_components/ui'

// Calendário de provas de Enduro e Downhill (tabela `provas`, 27/12/2026).
// Carga e atualização pelo CSV: python scripts/importar_provas.py <arquivo.csv>.
// Aqui: ver o calendário, os próximos Stories e ligar/desligar os posts de cada prova.
// Regra dos Stories (scripts/post_instagram_provas.py): contagem toda segunda, de 6 semanas antes
// até a semana da prova; tempo no local, um por dia, de 3 dias antes até o último dia.
// Foto de fundo: sem arquivo escolhido, a rota usa a foto oficial da cidade (Wikidata). Aqui dá para
// trocar por outro arquivo do Wikimedia Commons ou deixar o Story sem foto.

type Prova = {
  id: string; nome: string; modalidade: string; data_inicio: string | null; data_fim: string | null
  data_texto: string | null; cidade: string | null; uf: string | null; instagram: string[]
  status: string | null; lat: number | null; ativo: boolean
  foto_arquivo: string | null; foto_desligada: boolean
}

const MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']
const COR_MOD: Record<string, string> = { 'Downhill': '#c2410c', 'Enduro': '#0369a1', 'Downhill + Enduro': '#6d28d9', 'Mountain Bike': '#0f766e' }

function dataCurta(iso: string): string {
  const [, m, d] = iso.split('-').map(Number)
  return `${d} ${MESES[m - 1]}`
}
function hojeBRT(): string {
  return new Date(Date.now() - 3 * 3600 * 1000).toISOString().slice(0, 10)
}
function somar(iso: string, dias: number): string {
  const d = new Date(`${iso}T12:00:00Z`)
  d.setUTCDate(d.getUTCDate() + dias)
  return d.toISOString().slice(0, 10)
}
function diasEntre(a: string, b: string): number {
  return Math.round((Date.parse(`${b}T12:00:00Z`) - Date.parse(`${a}T12:00:00Z`)) / 86400000)
}

// Próximo Story da prova, pela mesma regra do script
// "https://commons.wikimedia.org/wiki/File:Matriz_de_Concei%C3%A7%C3%A3o.jpg" → "Matriz de Conceição.jpg"
function nomeArquivoCommons(entrada: string): string | null {
  let v = entrada.trim()
  if (!v) return null
  const m = v.match(/\/wiki\/([^?#]+)/)
  if (m) v = m[1]
  try { v = decodeURIComponent(v) } catch { /* já decodificado */ }
  v = v.replace(/^(File|Arquivo|Ficheiro|Imagem|Image):/i, '').replace(/_/g, ' ').trim()
  return /\.(jpe?g|png|webp|tiff?)$/i.test(v) ? v : null
}

function proximoStory(p: Prova, hoje: string): string | null {
  if (!p.data_inicio) return 'Sem data: não posta'
  const fim = p.data_fim ?? p.data_inicio
  if (fim < hoje) return null
  const inicioClima = somar(p.data_inicio, -3)
  if (hoje >= inicioClima) return p.lat == null ? 'Sem coordenada: sem Story de clima' : 'Tempo no local hoje'
  // próxima segunda dentro da janela de 6 semanas
  const dow = new Date(`${hoje}T12:00:00Z`).getUTCDay()
  let seg = somar(hoje, (8 - dow) % 7)
  const primeiraSeg = somar(p.data_inicio, -42)
  while (seg < primeiraSeg) seg = somar(seg, 7)
  const contagem = diasEntre(seg, p.data_inicio) > 3 ? seg : null
  if (contagem && contagem < inicioClima) return `Contagem ${seg === hoje ? 'hoje' : dataCurta(seg)}`
  return `Tempo no local a partir de ${dataCurta(inicioClima)}`
}

export default function ProvasAdminPage() {
  const { pronto } = useAdmin()
  const [lista, setLista] = useState<Prova[] | null>(null)
  const [salvando, setSalvando] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const hoje = hojeBRT()

  useEffect(() => {
    if (!pronto) return
    ;(async () => {
      const { data, error } = await supabase.from('provas')
        .select('id, nome, modalidade, data_inicio, data_fim, data_texto, cidade, uf, instagram, status, lat, ativo, foto_arquivo, foto_desligada')
        .order('data_inicio', { ascending: true, nullsFirst: false })
      if (error) setMsg(`Erro ao carregar: ${error.message}`)
      setLista((data ?? []) as Prova[])
    })()
  }, [pronto])

  const { proximas, semData, passadas } = useMemo(() => {
    const l = lista ?? []
    return {
      proximas: l.filter(p => p.data_inicio && (p.data_fim ?? p.data_inicio) >= hoje),
      semData: l.filter(p => !p.data_inicio),
      passadas: l.filter(p => p.data_inicio && (p.data_fim ?? p.data_inicio) < hoje),
    }
  }, [lista, hoje])

  async function alternar(p: Prova, ativo: boolean) {
    setSalvando(p.id)
    setMsg(null)
    setLista(l => (l ?? []).map(x => x.id === p.id ? { ...x, ativo } : x))
    const { error } = await supabase.from('provas').update({ ativo, atualizado_em: new Date().toISOString() }).eq('id', p.id)
    if (error) {
      setLista(l => (l ?? []).map(x => x.id === p.id ? p : x))
      setMsg(`Erro ao salvar ${p.nome}: ${error.message}`)
    } else {
      setMsg(`✓ Stories de "${p.nome}" ${ativo ? 'ligados' : 'desligados'}.`)
      setTimeout(() => setMsg(null), 5000)
    }
    setSalvando(null)
  }

  async function salvarFoto(p: Prova, mudanca: { foto_arquivo?: string | null; foto_desligada?: boolean }) {
    setSalvando(p.id)
    setMsg(null)
    setLista(l => (l ?? []).map(x => x.id === p.id ? { ...x, ...mudanca } : x))
    const { error } = await supabase.from('provas').update({ ...mudanca, atualizado_em: new Date().toISOString() }).eq('id', p.id)
    if (error) {
      setLista(l => (l ?? []).map(x => x.id === p.id ? p : x))
      setMsg(`Erro ao salvar a foto de ${p.nome}: ${error.message}`)
    } else {
      setMsg(`✓ Foto de "${p.nome}" atualizada. Confira em "ver contagem".`)
      setTimeout(() => setMsg(null), 5000)
    }
    setSalvando(null)
  }

  if (!pronto || lista === null) return <Carregando />

  const linha = (p: Prova, i: number) => {
    const prox = proximoStory(p, hoje)
    const periodo = p.data_inicio
      ? (p.data_fim && p.data_fim !== p.data_inicio ? `${dataCurta(p.data_inicio)} – ${dataCurta(p.data_fim)}` : dataCurta(p.data_inicio))
      : (p.data_texto ?? 'Sem data')
    return (
      <div key={p.id} style={{ display: 'flex', alignItems: 'flex-start', gap: 14, padding: '14px 16px', borderTop: i ? '1px solid rgba(0,0,0,.06)' : 'none', opacity: p.ativo ? 1 : 0.55 }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 9.5, letterSpacing: '.8px', textTransform: 'uppercase', color: COR_MOD[p.modalidade] ?? '#57534e' }}>
              {p.modalidade}
            </span>
            <span style={{ fontSize: 12, color: '#6B7280' }}>{periodo}</span>
          </div>
          <div style={{ fontSize: 14, fontWeight: 600, color: '#1A1D18', marginTop: 2 }}>{p.nome}</div>
          <div style={{ fontSize: 12.5, color: '#6B7280', marginTop: 2 }}>
            {[p.cidade && p.uf ? `${p.cidade} · ${p.uf}` : p.cidade, p.status, p.instagram.map(u => `@${u}`).join(' ')].filter(Boolean).join(' · ')}
          </div>
          {prox && (
            <div style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, color: '#9AA093', marginTop: 6, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
              <span>{p.ativo ? prox : 'Stories desligados'}</span>
              {p.data_inicio && (
                <a href={`/api/og/instagram/prova?id=${p.id}&tipo=semana`} target="_blank" rel="noreferrer" style={{ color: '#6d745f' }}>ver contagem ↗</a>
              )}
              {p.data_inicio && p.lat != null && (
                <a href={`/api/og/instagram/prova?id=${p.id}&tipo=clima`} target="_blank" rel="noreferrer" style={{ color: '#6d745f' }}>ver tempo ↗</a>
              )}
            </div>
          )}
          {p.data_inicio && (p.data_fim ?? p.data_inicio) >= hoje && (
            <CampoFoto p={p} ocupado={salvando === p.id} onSalvar={m => salvarFoto(p, m)} />
          )}
        </div>
        {p.data_inicio && (p.data_fim ?? p.data_inicio) >= hoje && (
          <Interruptor ligado={p.ativo} desativado={salvando === p.id} rotulo={`Stories de ${p.nome}`} onChange={v => alternar(p, v)} />
        )}
      </div>
    )
  }

  const cartao = (itens: Prova[]) => (
    <div style={{ background: '#FFFFFF', border: '1px solid rgba(0,0,0,.07)', borderRadius: 18, boxShadow: '0 2px 10px rgba(0,0,0,.04)', overflow: 'hidden' }}>
      {itens.map(linha)}
    </div>
  )

  const em6 = proximas.filter(p => diasEntre(hoje, p.data_inicio as string) <= 42).length

  return (
    <div style={{ minHeight: '100vh', background: FUNDO, paddingBottom: 96 }}>
      <AdminHero rotulo="Admin · Instagram" titulo="Provas Enduro e DH" tiles={[
        { label: 'Próximas', valor: String(proximas.length) },
        { label: 'Em 6 semanas', valor: String(em6), sub: 'na contagem' },
        { label: 'Sem data', valor: String(semData.length) },
      ]} />

      <div style={{ maxWidth: 760, margin: '0 auto', padding: '20px 16px' }}>
        <p style={{ fontSize: 13, color: '#6B7280', lineHeight: 1.5, margin: '0 4px 18px' }}>
          Contagem regressiva toda segunda, de 6 semanas antes até a semana da prova, e o tempo no local
          todo dia, de 3 dias antes até o último dia. Cada Story marca o Instagram da organização.
          Para atualizar o calendário, reimporte o CSV com <code>scripts/importar_provas.py</code>.
        </p>
        {msg && <Aviso texto={msg} />}
        {lista.length === 0 && <Aviso texto="Nenhuma prova cadastrada. Importe o CSV com scripts/importar_provas.py." />}
        {proximas.length > 0 && <Secao titulo="Próximas">{cartao(proximas)}</Secao>}
        {semData.length > 0 && <Secao titulo="Sem data (não postam)">{cartao(semData)}</Secao>}
        {passadas.length > 0 && <Secao titulo="Já aconteceram">{cartao(passadas.slice(-10).reverse())}</Secao>}
      </div>
    </div>
  )
}

// Foto de fundo do Story: automática (da cidade), arquivo do Commons escolhido ou sem foto
function CampoFoto({ p, ocupado, onSalvar }: {
  p: Prova; ocupado: boolean; onSalvar: (m: { foto_arquivo?: string | null; foto_desligada?: boolean }) => void
}) {
  const [editando, setEditando] = useState(false)
  const [texto, setTexto] = useState(p.foto_arquivo ?? '')
  const [erro, setErro] = useState<string | null>(null)
  const estado = p.foto_desligada ? 'sem foto' : p.foto_arquivo ? p.foto_arquivo : 'automática (foto da cidade)'
  const busca = `https://commons.wikimedia.org/w/index.php?search=${encodeURIComponent([p.cidade, p.uf].filter(Boolean).join(' '))}&title=Special:MediaSearch&type=image`
  const link: React.CSSProperties = { color: '#6d745f', background: 'none', border: 'none', padding: 0, cursor: 'pointer', fontFamily: 'inherit', fontSize: 'inherit', textDecoration: 'underline' }

  function salvar() {
    if (!texto.trim()) { onSalvar({ foto_arquivo: null, foto_desligada: false }); setEditando(false); return }
    const nome = nomeArquivoCommons(texto)
    if (!nome) { setErro('Cole o link de uma imagem do Wikimedia Commons (ou o nome do arquivo, terminando em .jpg ou .png).'); return }
    setErro(null)
    onSalvar({ foto_arquivo: nome, foto_desligada: false })
    setEditando(false)
  }

  return (
    <div style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, color: '#9AA093', marginTop: 6 }}>
      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
        <span>Foto: {estado}</span>
        {!editando && <button type="button" style={link} disabled={ocupado} onClick={() => { setTexto(p.foto_arquivo ?? ''); setEditando(true) }}>trocar</button>}
        {!editando && (p.foto_desligada
          ? <button type="button" style={link} disabled={ocupado} onClick={() => onSalvar({ foto_desligada: false })}>usar foto</button>
          : <button type="button" style={link} disabled={ocupado} onClick={() => onSalvar({ foto_desligada: true })}>sem foto</button>)}
      </div>
      {editando && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 6 }}>
          <input
            value={texto} onChange={e => setTexto(e.target.value)} placeholder="Link da imagem no Wikimedia Commons (vazio = automática)"
            style={{ fontFamily: 'var(--font-dm-sans)', fontSize: 13, padding: '8px 10px', borderRadius: 10, border: '1px solid rgba(0,0,0,.15)', color: '#1A1D18' }}
          />
          {erro && <span style={{ color: '#b91c1c', fontFamily: 'var(--font-dm-sans)', fontSize: 12 }}>{erro}</span>}
          <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
            <button type="button" onClick={salvar} disabled={ocupado} style={{ fontFamily: 'var(--font-dm-sans)', fontSize: 12.5, fontWeight: 600, padding: '6px 14px', borderRadius: 999, border: 'none', background: '#1e2018', color: '#fff', cursor: 'pointer' }}>Salvar</button>
            <button type="button" style={link} onClick={() => { setEditando(false); setErro(null) }}>cancelar</button>
            <a href={busca} target="_blank" rel="noreferrer" style={{ color: '#6d745f' }}>buscar fotos de {p.cidade ?? 'a cidade'} no Commons ↗</a>
          </div>
        </div>
      )}
    </div>
  )
}
