-- Alertas de calor extremo e de fogo perto das trilhas monitoradas (26/12/2026).
-- Gravada só por scripts/alertas_risco.py (chave de serviço), depois do pipeline e do Hourly.
-- 1 linha ativa por trilha e tipo; some quando passa o valido_ate ou o risco acaba.
-- Não participa do modelo: não muda status, cor nem ordem das trilhas.
-- chip/titulo/texto são o texto pronto, o mesmo no card, no feed, no e-mail e no Story.

CREATE TABLE IF NOT EXISTS public.alertas_trilha (
  trilha_id     uuid NOT NULL REFERENCES public.trilhas(id) ON DELETE CASCADE,
  tipo          text NOT NULL CHECK (tipo IN ('calor', 'incendio')),
  nivel         text NOT NULL CHECK (nivel IN ('forte', 'extremo', 'regiao', 'perto')),
  titulo        text NOT NULL,
  chip          text NOT NULL,
  texto         text NOT NULL,
  dados         jsonb NOT NULL DEFAULT '{}'::jsonb,
  valido_ate    timestamptz NOT NULL,
  atualizado_em timestamptz NOT NULL DEFAULT now(),
  criado_em     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (trilha_id, tipo)
);

CREATE INDEX IF NOT EXISTS idx_alertas_trilha_valido_ate ON public.alertas_trilha (valido_ate);

ALTER TABLE public.alertas_trilha ENABLE ROW LEVEL SECURITY;

-- Leitura pública (cards da landing e /t/[id] são vistos sem login); escrita só pela chave de serviço.
DROP POLICY IF EXISTS alertas_trilha_select_public ON public.alertas_trilha;
CREATE POLICY alertas_trilha_select_public ON public.alertas_trilha
  FOR SELECT USING (true);

GRANT SELECT ON public.alertas_trilha TO anon, authenticated;
