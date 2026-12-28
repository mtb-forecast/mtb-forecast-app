// Prompts do painel de trilhas para agentes de IA (página /agentes, 28/12/2026).
//
// Todos leem o report por e-mail (mtb_email_html.py, _gerar_texto e o assunto). Os rótulos citados
// aqui ("Status:", "Solo agora:"…), o cabeçalho "=== TRILHA i/N: <nome> ===" e o assunto
// "Suas trilhas DD/MM HHh:" são fixos: mudou lá, muda aqui junto.
// O núcleo (PAINEL) é o mesmo para os quatro agentes; só a abertura e o fecho mudam.
// A dica do app ("=== DICA DO APP ===", 28/12/2026) vem no fim do mesmo e-mail (mtb_email_html.py, _dica_texto).

export type AgenteId = 'duet' | 'muse' | 'dots' | 'gemini'

const REMETENTE = 'noreply@mtbforecaster.com.br'

// O report pode chegar encaminhado (regra do Outlook/iCloud para o Gmail, dica da página /agentes):
// aí o remetente é o próprio usuário e o assunto ganha "Fwd:", "FW:" ou "ENC:" na frente.
const FONTE = `FONTE
Os e-mails do MTB Forecaster no meu e-mail conectado: remetente ${REMETENTE}, assunto começando com "Suas trilhas" (ex.: "Suas trilhas 27/12 06h: 3 liberadas · 2 com alerta · 1 melhor esperar"). Eles também podem chegar encaminhados por mim de outra conta: aí o assunto vem com "Fwd:", "FW:" ou "ENC:" antes de "Suas trilhas" e o texto original vem logo abaixo do cabeçalho do encaminhamento. Trate os dois do mesmo jeito.
Chega um a cada atualização da previsão: todo dia de manhã e também por volta do meio-dia de sexta a domingo. Use sempre o mais recente; os anteriores servem para comparar.
Só leia esses e-mails. Nunca envie, responda, apague nem arquive nada no meu e-mail.

COMO LER
Use a parte em texto do e-mail. Cada trilha tem uma ficha que começa com "=== TRILHA i/N: <nome> ===", com estas linhas fixas:
"Local:", "Status:" (LIBERADO, COM ALERTA, MELHOR ESPERAR, TRILHA FECHADA ou SEM DADOS), "Solo agora:", "Solo bom:" (ex.: "já está bom", "~6h", "em 1d 4h"), "Chuva de ontem e hoje:", "Última chuva:", "Chuva prevista 24h:", "Rajada máxima prevista 24h:", "Alertas:" (itens separados por "; ", ou "nenhum"), "Status dos riders (7 dias):", "Próximos dias:" (dias separados por " | "), "Análise:" e "Detalhes:" (link da trilha).
No fim do e-mail pode vir a dica do app, num bloco "=== DICA DO APP ===" com "Dica:" (título), "Sobre:", itens começando com "- " e "Nota:".`

const PAINEL = `PAINEL
1. RESUMO NARRADO: no topo, um texto curto em português, como um amigo avisando antes do pedal. No máximo 6 frases, nesta ordem: quantas trilhas estão liberadas, com alerta e para esperar; o que mudou desde o report anterior; a melhor opção para hoje e para os próximos dias; e os alertas sérios (fogo, calor extremo, tempestade, trilha fechada por relato de rider).
2. TRILHAS AGORA: um cartão por trilha com nome, local, status na cor (verde = Liberado, amarelo = Com alerta, vermelho = Melhor esperar ou Trilha fechada, cinza = Sem dados), solo agora, quando o solo fica bom, última chuva, chuva prevista 24h, rajada e alertas, com o link de "Detalhes:". Ordem: liberadas primeiro, depois com alerta, melhor esperar e sem dados.
3. O QUE MUDOU: trilhas que mudaram de status desde o report anterior (ex.: "Liberado → Melhor esperar"), alertas novos e alertas que sumiram. Compare pelo nome da trilha.
4. PRÓXIMOS 3 DIAS: para cada trilha, os dias de "Próximos dias:" na cor do rótulo do dia, para eu escolher quando pedalar.
5. HISTÓRICO DA SEMANA: grade com as trilhas nas linhas e os reports dos últimos 7 dias nas colunas, na cor do status.
6. DICA DO APP: a dica do último report, curta, no fim do painel. Guarde as dicas que chegarem: quando eu tiver dúvida sobre como usar o MTB Forecaster, responda com base nelas e diga se nenhuma cobre a dúvida.
7. Abaixo de tudo, o link www.mtbforecaster.com.br (site oficial do MTB Forecaster).

REGRAS
- Use só o que está nos e-mails. Não invente trilhas, números nem previsões.
- Nunca contradiga o status: trilha em MELHOR ESPERAR ou TRILHA FECHADA nunca vira "pode ir", e "Solo seco" ou "Grip perfeito" nunca vira "úmido".
- Fale como gente, sem termos técnicos ("meia-vida", "dossel", "acúmulo efetivo"). Chuva em mm e tempo em horas podem aparecer.
- Se um e-mail não seguir esse formato, me avise em vez de chutar.
- Tudo em português.`

const PROMPTS: Record<AgenteId, string> = {
  duet: `Quero um painel das minhas trilhas de mountain bike, montado a partir dos e-mails do MTB Forecaster no meu e-mail conectado.

${FONTE}

${PAINEL}

ATUALIZAÇÃO
Confira meu e-mail a cada 1 hora. Quando chegar um report novo, atualize o painel e me mande o resumo narrado, com o que mudou e o que fazer: quais trilhas estão liberadas e quais é melhor esperar.`,

  muse: `Quero criar um espaço sobre MTB, só com o painel de trilhas, a partir dos e-mails do MTB Forecaster. Conecte meu e-mail (Gmail ou Outlook).

${FONTE}

${PAINEL}

ÁUDIO
No topo do painel, deixe sempre o áudio do último report, com botão para ouvir: o resumo narrado em voz, em português.

ATUALIZAÇÃO
Atualize o painel a cada 1 hora com o report mais recente e me avise no chat quando chegar um report novo. Mande o resumo como mensagem de voz em português, junto com o texto para eu conferir os detalhes.`,

  dots: `Quero que você acompanhe as minhas trilhas de mountain bike pelos e-mails do MTB Forecaster no meu e-mail conectado (Gmail, Outlook ou iCloud) e mantenha um painel atualizado.

${FONTE}

${PAINEL}

ATUALIZAÇÃO
Confira meu e-mail a cada 1 hora, mesmo quando eu não estiver no app. Quando chegar um report novo, atualize o painel e me avise com o resumo narrado. Se uma trilha favorita passar para MELHOR ESPERAR ou TRILHA FECHADA, ou aparecer um alerta de fogo ou tempestade, avise mesmo que eu não tenha perguntado.`,

  gemini: `Quero um painel das minhas trilhas de mountain bike, montado a partir dos e-mails do MTB Forecaster no meu Gmail.

${FONTE}

${PAINEL}

TAREFA AGENDADA
Crie uma tarefa agendada que rode todo dia de manhã, depois das 7h, e, se o meu plano permitir, também perto das 13h de sexta a domingo. Em cada execução, leia o report mais recente, monte o painel e me mande o resumo narrado, com o que mudou e o que fazer.`,
}

export function promptAgente(id: AgenteId): string {
  return PROMPTS[id]
}
