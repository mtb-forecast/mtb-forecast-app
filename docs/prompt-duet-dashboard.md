# Prompt do Duet: dashboard de saúde do MTB Forecaster (28/12/2026)

Prompt para o Claude Duet (agente de IA no Gmail) montar o dashboard de saúde. O dashboard junta três
e-mails: a auditoria diária, o check de APIs e o report das trilhas. Copie o bloco abaixo inteiro para o Duet.

O prompt depende do formato destes e-mails. Se um deles mudar, atualize este arquivo e cole o prompt de
novo no Duet:

| E-mail | Onde o formato é montado |
|---|---|
| Auditoria diária | `montar_relatorio()` e `texto_achados()` em `scripts/auditoria_diaria.py`; títulos dos achados nas funções `checar_*` |
| Check de APIs | `resumo_status()` em `scripts/check_apis.py`; assunto "o check não rodou" em `.github/workflows/check-apis.yml` |
| Report das trilhas | `_gerar_texto()` e o assunto em `mtb_email_html.py` |

O prefixo "[MTB Forecaster]" do assunto vem de `montar_email()` em `scripts/alerta_admin.py`. O report
das trilhas não passa por ele e chega sem o prefixo.

```
Quero um dashboard de saúde do MTB Forecaster, montado a partir de três tipos de e-mail que chegam no meu Gmail: a auditoria diária, o check de APIs e o report das trilhas.

═══ FONTE 1: AUDITORIA DIÁRIA (09h de Brasília) ═══
Assunto: contém "[MTB Forecaster]" e "Auditoria diária". Exemplos:
  "[MTB Forecaster] 🟢 Auditoria diária: tudo coerente"
  "[MTB Forecaster] 🔴 Auditoria diária: 2 problema(s) e 3 aviso(s)"

Corpo (rótulos fixos):
- 1ª linha: "AUDITORIA DIÁRIA MTB FORECASTER · DD/MM/AAAA" → data
- "Status: <ícone> <texto>" → 🟢 "tudo coerente", 🟡 "N aviso(s)" ou 🔴 "N problema(s) e M aviso(s)"
- "Trilhas monitoradas conferidas: N"
- "Resumo feito por: Claude" ou "lista automática (Claude indisponível: <motivo>)"
- "O que fazer:" → lista numerada de ações, até a linha em branco
- "Achados:" → uma linha por achado:
  "<🔴 ou 🟡> [<área>] <título>: <detalhe>"
  seguida de exemplos com "   - " (às vezes "   - e mais N"). "Nenhum." quando não há achados.

═══ FONTE 2: CHECK DE APIs (06h de Brasília) ═══
Assunto: contém "[MTB Forecaster]" e "Verificar APIs". Exemplos:
  "[MTB Forecaster] 🟢 Verificar APIs: tudo ok"
  "[MTB Forecaster] 🟡 Verificar APIs: 2 avisos"
  "[MTB Forecaster] 🔴 Verificar APIs: 1 falha"
  "[MTB Forecaster] 🔴 Verificar APIs: o check não rodou" (o script quebrou antes de checar; conta como falha do dia, sem lista de APIs)

Corpo (blocos separados por linha em branco; um bloco só aparece se tiver itens):
- "Rodada de DD/MM/AAAA HH:MM BRT." → data e hora
- "🔴 Falhas:" e uma linha por API: "- <nome da API>: <detalhe>"
- "🟡 Avisos:" no mesmo formato. Algumas linhas não têm o "nome:" (ex.: "- Token do Instagram expira em 12 dia(s) (08/01/2027)").
- "🟢 Funcionando (N): <API 1>, <API 2>, ..."
- No fim, às vezes "Detalhes: <link do GitHub Actions>"

═══ FONTE 3: REPORT DAS TRILHAS (a cada rodada do pipeline: 06h todo dia e 12h de sexta a domingo) ═══
Assunto: começa com "Suas trilhas DD/MM HHh:" e depois o resumo, SEM o prefixo "[MTB Forecaster]". Exemplo:
  "Suas trilhas 27/12 06h: 3 liberadas · 2 com alerta · 1 melhor esperar"
  (pode terminar com "· N sem dados")

Corpo em texto (rótulos fixos):
- "MTB FORECASTER — REPORT DAS SUAS TRILHAS"
- "Gerado em: <data e hora> (horário de Brasília)"
- "Resumo: ..." e "Total de trilhas: N"
- Uma ficha por trilha, que começa com "=== TRILHA i/N: <nome> ===" e tem estas linhas:
  "Local:", "Status:" (LIBERADO, COM ALERTA, MELHOR ESPERAR, TRILHA FECHADA ou SEM DADOS),
  "Solo agora:", "Solo bom:" (ex.: "já está bom", "~6h", "em 1d 4h"), "Chuva de ontem e hoje:",
  "Última chuva:", "Chuva prevista 24h:" (com os blocos de 6h entre parênteses),
  "Rajada máxima prevista 24h:", "Alertas:" (itens separados por "; ", ou "nenhum"),
  "Status dos riders (7 dias):", "Próximos dias:" (dias separados por " | "),
  "Análise:" (texto do app) e "Detalhes:" (link da trilha).
- No fim pode vir a dica do app ("=== DICA DO APP ===" com "Dica:", "Sobre:", itens "- " e "Nota:"). Não é trilha: ignore no painel e não conte como "não consegui ler".
Use a versão em texto do e-mail. Se só houver HTML, leia os mesmos rótulos nele.

═══ O QUE EXTRAIR (últimos 30 dias) ═══
Auditoria, por dia: data, status, nº de 🔴, nº de 🟡, trilhas conferidas, quem fez o resumo e o motivo, se houver.
Auditoria, por achado: data, nível, área (texto entre colchetes), título, detalhe e nº de exemplos (contando o "e mais N").
APIs, por dia: data/hora, status, e cada API com seu estado (🔴/🟡/🟢) e detalhe.
Se houver mais de um e-mail de APIs no mesmo dia (rodada manual), use o último do dia para o status e mostre os outros no histórico.
Trilhas, por report: data/hora e, para cada trilha, todos os campos da ficha.

═══ DASHBOARD: SAÚDE DO SISTEMA ═══
1. TOPO, HOJE: três cartões lado a lado, "Auditoria", "APIs" e "Trilhas", cada um com o status do dia. O de trilhas mostra o resumo do último report. Abaixo, a lista "O que fazer" da auditoria e as falhas e avisos de APIs de hoje.
2. CALENDÁRIO DE 30 DIAS: três faixas (Auditoria, APIs e Report das trilhas) com um quadradinho por dia. Auditoria e APIs na cor do status; report das trilhas verde se chegou e cinza se não chegou. Dia sem e-mail fica cinza e com o rótulo "não rodou", que também é um problema.
3. GRADE DE APIs: linhas = APIs (nomes como vêm nos e-mails), colunas = últimos 14 dias, células na cor do estado. Ordenar pelas APIs com mais dias em 🔴/🟡.
4. AUDITORIA, ACHADOS RECORRENTES: tabela com título + área, em quantos dias apareceu, primeira e última vez e se apareceu hoje.
5. NOVOS HOJE e RESOLVIDOS: o que apareceu hoje e não estava nos 7 dias anteriores; o que estava e sumiu. Vale para os achados e para as APIs.
6. GRÁFICO: barras empilhadas por dia com 🔴 e 🟡 da auditoria e das APIs, em séries separadas.
7. CRUZAMENTOS: se uma API falhou num dia e a auditoria do mesmo dia tem um achado na área "APIs" ou "GitHub Actions" ou que cita essa API, mostre os dois juntos como "provável mesma causa". Só quando o nome aparecer nos dois e-mails. Não deduza.
8. PRAZOS: avisos com data de vencimento (token do Instagram, cotas perto do limite) numa lista com a data e quantos dias faltam.
9. SAÚDE DO PRÓPRIO SISTEMA DE AUDITORIA: dias em que o resumo foi "lista automática" (com o motivo) e dias com "o check não rodou".

═══ DASHBOARD: PAINEL DE TRILHAS ═══
10. NARRAÇÃO EM PORTUGUÊS: no topo do painel de trilhas, um texto curto para ler em voz alta, como um amigo avisando antes do pedal. No máximo 6 frases, sem jargão técnico (nada de "meia-vida", "dossel", "acúmulo efetivo"). Números de chuva em mm e horas podem aparecer. Ordem:
    (a) quantas trilhas estão liberadas, com alerta e para esperar;
    (b) as que mudaram desde o último report;
    (c) a melhor opção para hoje e a melhor para os próximos dias;
    (d) os alertas sérios (fogo, calor extremo, tempestade, trilha fechada por relato de rider).
    A narração não pode contradizer o status: trilha em MELHOR ESPERAR nunca vira "pode ir", e solo "Solo seco" ou "Grip perfeito" nunca vira "úmido". Para descrever cada trilha, aproveite a linha "Análise:", mas não copie o texto inteiro.
11. TRILHAS AGORA (último report): um cartão por trilha com nome, local, status na cor (verde = Liberado, amarelo = Com alerta, vermelho = Melhor esperar ou Trilha fechada, cinza = Sem dados), solo agora, quando o solo fica bom, última chuva, chuva prevista 24h, rajada e alertas. Ordem: vermelho, amarelo, verde, cinza. Cada cartão leva o link de "Detalhes:".
12. MUDANÇAS DESDE O REPORT ANTERIOR: trilhas que mudaram de status (ex.: "Liberado → Melhor esperar"), alertas novos e alertas que sumiram. Compare pelo nome da trilha.
13. HISTÓRICO DE 14 DIAS: grade com as trilhas nas linhas e os reports nas colunas, células na cor do status.
14. PRÓXIMOS 3 DIAS: para cada trilha, os dias de "Próximos dias:" na cor do rótulo do dia, para escolher quando pedalar.
15. CRUZAMENTO COM A AUDITORIA: se a auditoria do mesmo dia tiver um achado que cita uma trilha pelo nome, ponha um aviso no cartão dela ("auditoria apontou: <título>"). Também vale para quando a auditoria disser que o pipeline não rodou ou que o report está velho: nesse caso, marque o painel de trilhas inteiro como "dados possivelmente desatualizados".

═══ REGRAS ═══
- Use só o que está nos e-mails. Não invente números, APIs, áreas, trilhas nem causas.
- Para comparar entre dias: achado = título + área; API = nome da API; trilha = nome da trilha. Detalhes e números mudam de um dia para outro.
- E-mail fora do formato vai para a lista "não consegui ler", nunca no chute.
- Ignore os outros e-mails "[MTB Forecaster]" (token do Instagram, falha de workflow etc.). Os de "Suas trilhas" são a fonte 3 e não têm esse prefixo.
- Textos em português.
- Ao atualizar, releia os e-mails que chegaram desde a última atualização.
```
