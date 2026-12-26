// Notifica por e-mail quem acabou de ser adicionado como colaborador de uma
// seleção de trilhas. O evento de Feed é responsabilidade do trigger de banco
// (fn_feed_evento_selecao_membro) — aqui só o canal externo, que Postgres não
// consegue disparar sozinho. Server-only (usa env vars).
const APP_URL = 'https://www.mtbforecaster.com.br'

type PerfilNotif = {
  nome?: string | null
  apelido?: string | null
  email?: string | null
}

type SelecaoNotif = {
  id: string
  nome: string
  data: string // YYYY-MM-DD
}

function formatDataBR(data: string): string {
  const [y, m, d] = data.split('-').map(Number)
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('pt-BR', { timeZone: 'UTC', day: '2-digit', month: '2-digit', year: 'numeric' })
}

export async function notificarNovoMembroSelecao(perfil: PerfilNotif, selecao: SelecaoNotif): Promise<void> {
  const nome = perfil.apelido || perfil.nome || 'Rider'
  const dataFmt = formatDataBR(selecao.data)
  const link = `${APP_URL}/selecoes/${selecao.id}`

  await enviarEmail(perfil, nome, selecao, dataFmt, link)
}

async function enviarEmail(perfil: PerfilNotif, nome: string, selecao: SelecaoNotif, dataFmt: string, link: string) {
  const resendKey = process.env.RESEND_API_KEY
  if (!resendKey || !perfil.email) return
  try {
    const res = await fetch('https://api.resend.com/emails', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${resendKey}` },
      body: JSON.stringify({
        from: 'MTB Forecaster <noreply@mtbforecaster.com.br>',
        to: [perfil.email],
        subject: `Você foi adicionado à seleção "${selecao.nome}"`,
        html: `
          <div style="font-family: -apple-system, sans-serif; max-width: 480px; margin: 0 auto; color: #1A1D18;">
            <img src="https://www.mtbforecaster.com.br/brand/horizontal-fundo-claro-1600.png" width="156" height="45" alt="MTB Forecaster" style="display:block;border:0;width:156px;height:45px;margin:0 0 20px">
            <h2 style="margin: 0 0 12px;">🚵 ${nome}, bora pedalar?</h2>
            <p style="font-size: 14px; line-height: 1.6;">
              Você foi adicionado à seleção <strong>${selecao.nome}</strong>, marcada pra <strong>${dataFmt}</strong>.
              Você pode ver as trilhas escolhidas e adicionar as suas.
            </p>
            <p style="margin: 20px 0;">
              <a href="${link}" style="background:#6d745f; color:#fff; padding:10px 20px; border-radius:8px; text-decoration:none; display:inline-block; font-weight:600;">
                Ver seleção
              </a>
            </p>
          </div>
        `,
      }),
    })
    if (!res.ok) {
      console.error('[notificarSelecao] Resend respondeu', res.status, await res.text())
    }
  } catch (err) {
    console.error('[notificarSelecao] erro ao enviar e-mail:', err)
  }
}
