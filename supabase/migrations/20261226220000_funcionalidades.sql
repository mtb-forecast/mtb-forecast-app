-- Interruptores das funcionalidades isoladas (26/12/2026). Tela: /admin/funcionalidades.
-- Lidos pelos scripts via scripts/funcionalidades.py (chave de serviço). Linha ausente ou
-- falha de leitura = ligado. Só admin lê e altera pelo app.
CREATE TABLE IF NOT EXISTS funcionalidades (
  chave          text PRIMARY KEY,
  nome           text NOT NULL,
  descricao      text NOT NULL,
  grupo          text NOT NULL,
  onde_roda      text,
  ordem          int  NOT NULL DEFAULT 0,
  ligado         boolean NOT NULL DEFAULT true,
  atualizado_em  timestamptz NOT NULL DEFAULT now(),
  atualizado_por uuid REFERENCES profiles(id) ON DELETE SET NULL
);
ALTER TABLE funcionalidades ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS funcionalidades_admin_select ON funcionalidades;
CREATE POLICY funcionalidades_admin_select ON funcionalidades FOR SELECT
  USING (EXISTS (SELECT 1 FROM profiles WHERE profiles.id = auth.uid() AND profiles.is_admin = true));
DROP POLICY IF EXISTS funcionalidades_admin_update ON funcionalidades;
CREATE POLICY funcionalidades_admin_update ON funcionalidades FOR UPDATE
  USING (EXISTS (SELECT 1 FROM profiles WHERE profiles.id = auth.uid() AND profiles.is_admin = true))
  WITH CHECK (EXISTS (SELECT 1 FROM profiles WHERE profiles.id = auth.uid() AND profiles.is_admin = true));

INSERT INTO funcionalidades (chave, grupo, ordem, nome, descricao, onde_roda) VALUES
  ('alertas_risco', 'Alertas', 10, 'Alertas de calor e fogo',
   'Calcula calor extremo e focos de fogo perto das trilhas monitoradas e mostra no card, na página da trilha, no feed, no e-mail e no Story. Desligado, os alertas gravados somem sozinhos em até 9h.',
   'Pipeline completo e Hourly (a cada 4h)'),
  ('alertas_instagram', 'Alertas', 20, 'Stories de alerta no Instagram',
   'Posta um Story por trilha com fogo perto ou na região e um Story por dia com as trilhas em calor extremo. Depende dos alertas de calor e fogo.',
   'Hourly (a cada 4h)'),
  ('instagram_story_condicao', 'Instagram', 10, 'Story de condição da trilha',
   'Depois de cada rodada do pipeline, posta o Story com a condição de uma trilha.',
   'Depois do pipeline (6h e 12h sex–dom)'),
  ('instagram_dica', 'Instagram', 20, 'Dica do dia',
   'Post no feed do Instagram com a dica do dia.', 'Diário, 6h30'),
  ('noticia_clima_instagram', 'Instagram', 30, 'Story da notícia climática',
   'Posta no Instagram a notícia climática gerada pelo app. Desligado, a notícia continua no feed do app.',
   'Depois do pipeline'),
  ('noticia_externa_instagram', 'Instagram', 40, 'Story da notícia externa',
   'Posta no Instagram a notícia de clima extremo do Brasil. Desligado, ela continua no feed do app.',
   'Diário, 7h'),
  ('reels_instagram', 'Instagram', 50, 'Reels de clima extremo',
   'Publica no Instagram o Reels feito a partir da notícia externa. Desligado, o vídeo é gerado mas não publicado.',
   'Diário, 7h20'),
  ('noticia_clima', 'Conteúdo', 10, 'Notícia climática',
   'Gera a notícia climática do dia a partir das condições das trilhas e grava no feed do app.',
   'Depois do pipeline'),
  ('noticia_externa', 'Conteúdo', 20, 'Notícia externa (busca web)',
   'Busca notícias de clima extremo no Brasil, resume e grava no feed do app.', 'Diário, 7h'),
  ('reels_clima_extremo', 'Conteúdo', 30, 'Vídeo do Reels',
   'Gera o vídeo do Reels a partir da notícia externa do dia.', 'Diário, 7h20'),
  ('trilhas_compostas', 'Trilhas', 10, 'Trilhas compostas',
   'Junta a condição dos trechos de uma trilha composta (pior caso entre os trechos).',
   'Pipeline completo'),
  ('texto_composta', 'Trilhas', 20, 'Texto das trilhas compostas',
   'Gera por IA o texto da análise das trilhas compostas. Desligado, usa o texto local sem IA.',
   'Pipeline completo')
ON CONFLICT (chave) DO NOTHING;
