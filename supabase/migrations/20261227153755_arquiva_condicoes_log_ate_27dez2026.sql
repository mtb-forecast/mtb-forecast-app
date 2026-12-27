-- Histórico até 27/12/2026 12h contaminado pelos bugs de chuva (lag falso do OWM, última chuva
-- pela hora do dia, janela do histórico sem as horas de hoje): arquivado, fora da análise.
CREATE TABLE condicoes_log_ate_27dez2026 AS
  SELECT * FROM condicoes_log WHERE gerado_em < '2026-12-27 14:55:00+00';
ALTER TABLE condicoes_log_ate_27dez2026 ENABLE ROW LEVEL SECURITY;
COMMENT ON TABLE condicoes_log_ate_27dez2026 IS
  'Arquivo do condicoes_log até 27/12/2026 12h. Dados contaminados pelos bugs de chuva corrigidos em 24-27/12/2026; não usar para calibrar. Só chave de serviço.';
DO $$
BEGIN
  IF (SELECT count(*) FROM condicoes_log_ate_27dez2026) <> (SELECT count(*) FROM condicoes_log WHERE gerado_em < '2026-12-27 14:55:00+00') THEN
    RAISE EXCEPTION 'cópia incompleta, nada apagado';
  END IF;
END $$;
DELETE FROM condicoes_log WHERE gerado_em < '2026-12-27 14:55:00+00';
