-- Provas: foto da cidade desfocada no fundo do Story.
-- foto_arquivo: nome de um arquivo do Wikimedia Commons escolhido em /admin/provas (sem ele, a rota usa a
-- foto oficial do município no Wikidata). foto_desligada: Story sem foto, com o fundo de sempre.
ALTER TABLE public.provas ADD COLUMN IF NOT EXISTS foto_arquivo text;
ALTER TABLE public.provas ADD COLUMN IF NOT EXISTS foto_desligada boolean NOT NULL DEFAULT false;
GRANT UPDATE (foto_arquivo, foto_desligada) ON public.provas TO authenticated;
