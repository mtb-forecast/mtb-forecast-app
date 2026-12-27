'use client'

import { useEffect, useMemo, useState } from 'react'
import { supabase } from '@/lib/supabase'
import { useAdmin, Carregando, AdminHero, Secao, Interruptor, Aviso, FUNDO } from '../_components/ui'

// Interruptores das funcionalidades isoladas (tabela `funcionalidades`, 26/12/2026). Os scripts
// leem por scripts/funcionalidades.py antes de rodar: mudar aqui vale na próxima execução, sem
// commit nem deploy. Linha ausente ou falha de leitura no script = ligado.

type Funcionalidade = {
  chave: string; nome: string; descricao: string; grupo: string; onde_roda: string | null
  ordem: number; ligado: boolean; atualizado_em: string
}

// Desligar a primeira desliga a segunda junto (o script dela checa as duas)
const DEPENDE_DE: Record<string, string> = { alertas_instagram: 'alertas_risco', texto_composta: 'trilhas_compostas' }
const ORDEM_GRUPOS = ['Alertas', 'Instagram', 'Conteúdo', 'Trilhas', 'Operação']

function quando(iso: string): string {
  return new Date(iso).toLocaleString('pt-BR', {
    day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', timeZone: 'America/Sao_Paulo',
  })
}

export default function FuncionalidadesPage() {
  const { pronto, userId } = useAdmin()
  const [lista, setLista] = useState<Funcionalidade[] | null>(null)
  const [salvando, setSalvando] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)

  useEffect(() => {
    if (!pronto) return
    ;(async () => {
      const { data, error } = await supabase.from('funcionalidades')
        .select('chave, nome, descricao, grupo, onde_roda, ordem, ligado, atualizado_em')
        .order('ordem')
      if (error) setMsg(`Erro ao carregar: ${error.message}`)
      setLista((data ?? []) as Funcionalidade[])
    })()
  }, [pronto])

  const porChave = useMemo(() => new Map((lista ?? []).map(f => [f.chave, f])), [lista])
  const grupos = useMemo(() => {
    const g = new Map<string, Funcionalidade[]>()
    for (const f of lista ?? []) g.set(f.grupo, [...(g.get(f.grupo) ?? []), f])
    return [...g.entries()].sort((a, b) => {
      const ia = ORDEM_GRUPOS.indexOf(a[0]), ib = ORDEM_GRUPOS.indexOf(b[0])
      return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib)
    })
  }, [lista])

  async function alternar(f: Funcionalidade, ligado: boolean) {
    setSalvando(f.chave)
    setMsg(null)
    const agora = new Date().toISOString()
    setLista(l => (l ?? []).map(x => x.chave === f.chave ? { ...x, ligado, atualizado_em: agora } : x))
    const { error } = await supabase.from('funcionalidades')
      .update({ ligado, atualizado_em: agora, atualizado_por: userId })
      .eq('chave', f.chave)
    if (error) {
      setLista(l => (l ?? []).map(x => x.chave === f.chave ? f : x))
      setMsg(`Erro ao salvar ${f.nome}: ${error.message}`)
    } else {
      setMsg(`✓ ${f.nome} ${ligado ? 'ligado' : 'desligado'}. Vale na próxima execução.`)
      setTimeout(() => setMsg(null), 5000)
    }
    setSalvando(null)
  }

  if (!pronto || lista === null) return <Carregando />

  const desligadas = lista.filter(f => !f.ligado).length

  return (
    <div style={{ minHeight: '100vh', background: FUNDO, paddingBottom: 96 }}>
      <AdminHero rotulo="Admin" titulo="Funcionalidades" tiles={[
        { label: 'Ligadas', valor: String(lista.length - desligadas), sub: `de ${lista.length}` },
        { label: 'Desligadas', valor: String(desligadas), destaque: desligadas > 0 },
      ]} />

      <div style={{ maxWidth: 760, margin: '0 auto', padding: '20px 16px' }}>
        <p style={{ fontSize: 13, color: '#6B7280', lineHeight: 1.5, margin: '0 4px 18px' }}>
          Cada interruptor vale na próxima vez que a funcionalidade rodar, sem commit nem deploy.
          O que já foi gravado ou postado não muda.
        </p>
        {msg && <Aviso texto={msg} />}

        {grupos.map(([grupo, itens]) => (
          <Secao key={grupo} titulo={grupo}>
            <div style={{ background: '#FFFFFF', border: '1px solid rgba(0,0,0,.07)', borderRadius: 18, boxShadow: '0 2px 10px rgba(0,0,0,.04)', overflow: 'hidden' }}>
              {itens.map((f, i) => {
                const pai = DEPENDE_DE[f.chave] ? porChave.get(DEPENDE_DE[f.chave]) : undefined
                const bloqueado = pai && !pai.ligado
                return (
                  <div key={f.chave} style={{
                    display: 'flex', alignItems: 'flex-start', gap: 14, padding: '14px 16px',
                    borderTop: i ? '1px solid rgba(0,0,0,.06)' : 'none', opacity: bloqueado ? 0.55 : 1,
                  }}>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                        <span style={{ fontSize: 14, fontWeight: 600, color: '#1A1D18' }}>{f.nome}</span>
                        {!f.ligado && (
                          <span style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 9.5, letterSpacing: '.8px', textTransform: 'uppercase', color: '#B45309', background: '#FEF3C7', borderRadius: 6, padding: '2px 7px' }}>
                            desligado
                          </span>
                        )}
                      </div>
                      <p style={{ fontSize: 12.5, color: '#6B7280', lineHeight: 1.5, margin: '4px 0 0' }}>{f.descricao}</p>
                      {bloqueado && (
                        <p style={{ fontSize: 12, color: '#B45309', margin: '4px 0 0' }}>Não roda enquanto “{pai.nome}” estiver desligado.</p>
                      )}
                      <div style={{ fontFamily: 'var(--font-dm-mono)', fontSize: 10, color: '#9AA093', marginTop: 6 }}>
                        {[f.onde_roda, `alterado ${quando(f.atualizado_em)}`].filter(Boolean).join(' · ')}
                      </div>
                    </div>
                    <Interruptor ligado={f.ligado} desativado={salvando === f.chave} rotulo={f.nome}
                      onChange={v => alternar(f, v)} />
                  </div>
                )
              })}
            </div>
          </Secao>
        ))}
      </div>
    </div>
  )
}
