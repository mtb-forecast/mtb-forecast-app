-- Calendário de provas de Enduro e Downhill e os Stories delas no Instagram (27/12/2026).
-- Carga e atualização: scripts/importar_provas.py <csv> (o CSV do painel do usuário).
-- Posts: scripts/post_instagram_provas.py (workflow provas-instagram.yml, diário 08h BRT):
--   - contagem regressiva toda segunda, de 6 semanas antes até a semana da prova;
--   - tempo no local, um Story por dia, de 3 dias antes até o último dia da prova.
-- Isolado do pipeline: não lê nem grava condicoes.

CREATE TABLE IF NOT EXISTS public.provas (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  chave          text NOT NULL UNIQUE,            -- nome normalizado: a reimportação atualiza a mesma linha
  nome           text NOT NULL,
  modalidade     text NOT NULL CHECK (modalidade IN ('Downhill', 'Enduro', 'Downhill + Enduro')),
  data_inicio    date,                             -- null = sem data: não posta
  data_fim       date,
  data_texto     text,
  cidade         text,
  uf             text,
  local          text,                             -- pista, quando divulgada
  organizador    text,
  instagram      text[] NOT NULL DEFAULT '{}',     -- usernames sem @, marcados nos Stories
  status         text,                             -- "Calendário oficial", "Em confirmação"...
  lat            double precision,
  lon            double precision,
  fonte          text,
  fonte_url      text,
  observacoes    text,
  ativo          boolean NOT NULL DEFAULT true,    -- false = não posta (admin)
  atualizado_em  timestamptz NOT NULL DEFAULT now(),
  criado_em      timestamptz NOT NULL DEFAULT now(),
  CHECK (data_fim IS NULL OR data_inicio IS NULL OR data_fim >= data_inicio)
);
CREATE INDEX IF NOT EXISTS idx_provas_data_inicio ON public.provas (data_inicio);

ALTER TABLE public.provas ENABLE ROW LEVEL SECURITY;
-- Leitura pública (a rota da imagem lê com a chave anon); só admin altera pelo app.
DROP POLICY IF EXISTS provas_select_public ON public.provas;
CREATE POLICY provas_select_public ON public.provas FOR SELECT USING (true);
DROP POLICY IF EXISTS provas_admin_update ON public.provas;
CREATE POLICY provas_admin_update ON public.provas FOR UPDATE
  USING (EXISTS (SELECT 1 FROM profiles WHERE profiles.id = auth.uid() AND profiles.is_admin = true))
  WITH CHECK (EXISTS (SELECT 1 FROM profiles WHERE profiles.id = auth.uid() AND profiles.is_admin = true));
GRANT SELECT ON public.provas TO anon, authenticated;
GRANT UPDATE (ativo, atualizado_em) ON public.provas TO authenticated;

-- Um Story por prova, tipo e dia de referência (segunda da semana na contagem, o dia no clima).
-- Post que falha não é gravado: tenta de novo na próxima execução.
CREATE TABLE IF NOT EXISTS public.provas_instagram (
  prova_id     uuid NOT NULL REFERENCES public.provas(id) ON DELETE CASCADE,
  tipo         text NOT NULL CHECK (tipo IN ('semana', 'clima')),
  data_ref     date NOT NULL,
  media_id     text NOT NULL,
  marcados     text[] NOT NULL DEFAULT '{}',       -- quem saiu marcado (vazio se a marcação falhou)
  postado_em   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (prova_id, tipo, data_ref)
);
-- Só a chave de serviço lê e grava (RLS sem política = ninguém mais).
ALTER TABLE public.provas_instagram ENABLE ROW LEVEL SECURITY;

INSERT INTO funcionalidades (chave, grupo, ordem, nome, descricao, onde_roda) VALUES
  ('instagram_provas', 'Instagram', 60, 'Stories das provas de Enduro e DH',
   'Contagem regressiva toda segunda (de 6 semanas antes até a semana da prova) e o tempo no local, um Story por dia, de 3 dias antes até o último dia. Marca o Instagram dos organizadores. Calendário em /admin/provas.',
   'Diário, 8h')
ON CONFLICT (chave) DO NOTHING;
