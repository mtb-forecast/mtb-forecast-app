-- Status "Incêndio florestal" na avaliação do rider (26/12/2026). Só amplia a lista
-- permitida; os 4 valores antigos continuam valendo.
ALTER TABLE observacoes_trilha DROP CONSTRAINT IF EXISTS observacoes_trilha_status_trilha_check;
ALTER TABLE observacoes_trilha ADD CONSTRAINT observacoes_trilha_status_trilha_check CHECK (
  status_trilha IS NULL
  OR (
    array_length(status_trilha, 1) <= 2
    AND status_trilha <@ ARRAY['fechada', 'manutencao', 'sem_manutencao', 'arvore_caida', 'incendio']::text[]
  )
);
