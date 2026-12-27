-- condicoes_log: o que falta para analisar o veredicto que o rider viu (27/12/2026).
-- O app mostra o pior entre 12h e 48h, e o motivo diz qual gatilho causou cada cor.
ALTER TABLE condicoes_log
  ADD COLUMN IF NOT EXISTS veredicto_12h    TEXT,
  ADD COLUMN IF NOT EXISTS aderencia_status TEXT,
  ADD COLUMN IF NOT EXISTS motivo_veredicto TEXT,
  ADD COLUMN IF NOT EXISTS rajada_12h       NUMERIC(5,1);
