'use client'

import { useEffect, useState } from 'react'
import PromptBox from '@/components/PromptBox'
import { promptAgente, type AgenteId } from '@/lib/promptsAgentes'

type Agente = {
  id: AgenteId
  nome: string
  de: string
  cor: string
  passos: string[]
  nota: string
}

// Passos conferidos nas páginas de ajuda e guias de cada agente em 28/12/2026. Os nomes dos menus
// mudam com frequência: manter os passos genéricos ("conectores", "agente") em vez de caminhos exatos.
const AGENTES: Agente[] = [
  {
    id: 'duet',
    nome: 'Claude Duet',
    de: 'Anthropic',
    cor: '#C2410C',
    passos: [
      'Abra o Claude Duet: app para iPhone, Android ou Mac, ou claude.ai/duet no navegador.',
      'Confira se o seu e-mail está conectado nos conectores do Claude (Configurações → Conectores). Os apps conectados no Claude já valem no Duet.',
      'Cole o prompt abaixo numa conversa nova.',
    ],
    nota: 'Precisa de um plano pago do Claude. Gmail funciona; Outlook/Hotmail ainda é incerto no Duet e iCloud não tem conector oficial. Fora do Gmail, use o encaminhamento abaixo.',
  },
  {
    id: 'muse',
    nome: 'Muse',
    de: 'Meta',
    cor: '#7C3AED',
    passos: [
      'Abra o Muse: app, muse.ai ou WhatsApp.',
      'Cole o prompt abaixo. Ele mesmo pede a autorização de acesso ao seu e-mail (Gmail ou Outlook) na hora de conectar.',
      'Pronto: o painel fica num espaço próprio, com o resumo em áudio a cada report novo.',
    ],
    nota: 'É o único dos quatro que manda o resumo como mensagem de voz. Lê Gmail e Outlook/Hotmail; iCloud não tem conector oficial.',
  },
  {
    id: 'dots',
    nome: 'Dots',
    de: 'ChatGPT · OpenAI',
    cor: '#0F766E',
    passos: [
      'No ChatGPT, abra Dots e crie um Dot novo.',
      'Conecte o seu e-mail no painel de conectores do Dot: Gmail, Outlook ou iCloud (no iCloud, com uma senha de app criada em account.apple.com).',
      'Cole o prompt abaixo. O Dot fica de olho no seu e-mail mesmo com o app fechado.',
    ],
    nota: 'Disponível nos planos pagos do ChatGPT, com liberação aos poucos: se ainda não aparecer para você, tente outro agente.',
  },
  {
    id: 'gemini',
    nome: 'Gemini Agent',
    de: 'Google',
    cor: '#2563EB',
    passos: [
      'No app ou no site do Gemini, abra o agente.',
      'Ative as tarefas e conecte o Google Workspace (Gmail) quando ele pedir.',
      'Cole o prompt abaixo. Ele cria uma tarefa agendada; os resultados aparecem na conversa do agente e na lista de tarefas agendadas.',
    ],
    nota: 'Lê só Gmail: com Outlook ou iCloud, use o encaminhamento abaixo. Não funciona com conta Google de trabalho ou escola. No plano gratuito, a tarefa agendada roda no máximo 1 vez por dia.',
  },
]

const CARD: React.CSSProperties = {
  background: '#FFFFFF', border: '1px solid rgba(0,0,0,.07)', borderRadius: 18,
  boxShadow: '0 2px 10px rgba(0,0,0,.05)',
}
const SEC: React.CSSProperties = {
  fontFamily: 'var(--font-dm-mono)', fontSize: 10, letterSpacing: '1.5px', color: '#9AA093',
  fontWeight: 500, textTransform: 'uppercase', margin: '0 0 12px',
}

export default function SeletorAgentes() {
  const [ativo, setAtivo] = useState<AgenteId>('duet')

  // /agentes#muse ou /agentes?agente=muse abre direto no agente (o redirect do antigo /muse usa o ?agente=)
  useEffect(() => {
    const pedido = window.location.hash.replace('#', '') || new URLSearchParams(window.location.search).get('agente') || ''
    if (AGENTES.some(a => a.id === pedido)) setAtivo(pedido as AgenteId)
  }, [])

  function escolher(id: AgenteId) {
    setAtivo(id)
    history.replaceState(null, '', `#${id}`)
  }

  const a = AGENTES.find(x => x.id === ativo)!

  return (
    <>
      <p style={SEC}>Escolha o seu agente</p>
      <div role="tablist" aria-label="Agente de IA" style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 18 }}>
        {AGENTES.map(ag => {
          const sel = ag.id === ativo
          return (
            <button
              key={ag.id}
              type="button"
              role="tab"
              aria-selected={sel}
              onClick={() => escolher(ag.id)}
              style={{
                display: 'inline-flex', flexDirection: 'column', alignItems: 'flex-start', gap: 1,
                padding: '9px 14px', borderRadius: 14, cursor: 'pointer', textAlign: 'left',
                background: sel ? '#1A1D18' : '#FFFFFF',
                border: sel ? '1px solid #1A1D18' : '1px solid rgba(0,0,0,.09)',
                boxShadow: sel ? '0 2px 10px rgba(0,0,0,.12)' : '0 1px 4px rgba(0,0,0,.04)',
              }}
            >
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 7, fontSize: 14, fontWeight: 700, color: sel ? '#F4F3EF' : '#161914' }}>
                <span aria-hidden style={{ width: 8, height: 8, borderRadius: 999, background: ag.cor }} />
                {ag.nome}
              </span>
              <span style={{ fontSize: 11, color: sel ? 'rgba(244,243,239,.6)' : '#9AA093', paddingLeft: 15 }}>{ag.de}</span>
            </button>
          )
        })}
      </div>

      <div role="tabpanel" style={{ ...CARD, padding: '18px 20px', marginBottom: 14 }}>
        <h2 style={{
          fontFamily: 'var(--font-barlow-condensed)', fontWeight: 700, fontSize: 22,
          textTransform: 'uppercase', color: '#161914', margin: '0 0 12px', lineHeight: 1.05,
        }}>
          Como configurar no {a.nome}
        </h2>
        <ol style={{ margin: 0, padding: 0, listStyle: 'none', display: 'flex', flexDirection: 'column', gap: 10 }}>
          {a.passos.map((p, i) => (
            <li key={i} style={{ display: 'flex', gap: 10, alignItems: 'flex-start' }}>
              <span style={{
                display: 'inline-flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
                width: 24, height: 24, borderRadius: 999, background: `${a.cor}1A`, color: a.cor,
                fontSize: 12, fontWeight: 800,
              }}>
                {i + 1}
              </span>
              <span style={{ fontSize: 13.5, color: '#4A5045', lineHeight: 1.6 }}>{p}</span>
            </li>
          ))}
        </ol>
        <p style={{ fontSize: 12, color: '#6B7066', lineHeight: 1.6, margin: '14px 0 0', paddingTop: 12, borderTop: '1px solid rgba(0,0,0,.06)' }}>
          {a.nota}
        </p>
      </div>

      <p style={SEC}>Prompt para o {a.nome}</p>
      <PromptBox prompt={promptAgente(a.id)} />
      <p style={{ fontSize: 12, color: '#9AA093', margin: '12px 2px 0', lineHeight: 1.6 }}>
        Cole exatamente assim. O prompt pede só leitura dos e-mails do MTB Forecaster: o agente não envia,
        apaga nem arquiva nada no seu e-mail.
      </p>
    </>
  )
}
