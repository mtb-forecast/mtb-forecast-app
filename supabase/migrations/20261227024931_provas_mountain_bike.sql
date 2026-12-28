-- Provas: modalidade "Mountain Bike" (maratonas como o Desafio Brou), além de Enduro e Downhill.
ALTER TABLE public.provas DROP CONSTRAINT IF EXISTS provas_modalidade_check;
ALTER TABLE public.provas ADD CONSTRAINT provas_modalidade_check
  CHECK (modalidade IN ('Downhill', 'Enduro', 'Downhill + Enduro', 'Mountain Bike'));
