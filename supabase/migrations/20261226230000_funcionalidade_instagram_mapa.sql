-- Interruptor do Story "Mapa das trilhas" (scripts/post_instagram_mapa.py), em /admin/funcionalidades.
-- Sem a linha o script roda (linha ausente = ligado); a linha só faz o interruptor aparecer na tela.
INSERT INTO funcionalidades (chave, grupo, ordem, nome, descricao, onde_roda) VALUES
  ('instagram_mapa', 'Instagram', 15, 'Story do mapa das trilhas',
   'Posta o mapa de uma região sorteada, com um ponto por trilha na cor do status (liberada, com alerta, melhor esperar).',
   'Depois do pipeline (6h e 12h sex–dom)')
ON CONFLICT (chave) DO NOTHING;
