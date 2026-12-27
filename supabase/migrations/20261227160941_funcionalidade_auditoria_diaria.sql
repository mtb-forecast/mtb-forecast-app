-- Interruptor da auditoria diária (scripts/auditoria_diaria.py, 27/12/2026).
-- Linha ausente = ligado (scripts/funcionalidades.py).
INSERT INTO funcionalidades (chave, grupo, ordem, nome, descricao, onde_roda) VALUES
  ('auditoria_diaria', 'Operação', 10, 'Auditoria diária',
   'Procura incoerências no que o app mostra (texto contra veredicto, Hourly em trilha sem favorito, report velho, chuva do OWM sem confirmação, falhas de API e de workflow, posts e provas) e manda aos admins, por e-mail, o que precisa ser feito, escrito pelo Claude. Só lê, não grava nada.',
   'Diário, 09h')
ON CONFLICT (chave) DO NOTHING;
