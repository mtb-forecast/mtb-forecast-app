-- Segunda aplicação da mesma migration, registrada no banco em 28/12/2026 (ON CONFLICT DO NOTHING:
-- sem efeito). Arquivo existe só para o histórico local bater com o do banco.
-- Interruptor da dica do app no report por e-mail (mtb_email_html.py, 28/12/2026).
-- Linha ausente = ligado (scripts/funcionalidades.py).
INSERT INTO funcionalidades (chave, grupo, ordem, nome, descricao, onde_roda) VALUES
  ('dica_no_report', 'Conteúdo', 40, 'Dica do app no report por e-mail',
   'Põe a dica do dia (a mesma do feed e do Instagram) no fim do report por e-mail, num bloco "=== DICA DO APP ===" que os agentes de IA (Claude Duet, Muse, Dots, Gemini) leem para ajudar o usuário a usar o app. Desligado, o report sai sem a dica.',
   'Report por e-mail, depois do pipeline')
ON CONFLICT (chave) DO NOTHING;
