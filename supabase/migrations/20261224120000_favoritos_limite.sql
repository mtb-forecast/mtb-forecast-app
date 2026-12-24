-- Limite de 10 trilhas monitoradas (favoritas) por usuário, em todos os planos (24/12/2026).
-- O app checa antes (lib/favoritos.ts + LIMITE_FAVORITAS em lib/limites.ts); esta trigger
-- garante a regra também pra quem chama a API direto. Mudar o número nos dois lugares.
--
-- Quem já tinha mais de 10 antes da regra mantém as suas (nada é apagado), mas qualquer
-- INSERT novo é recusado enquanto estiver em 10 ou mais.
-- O app reconhece o erro pelo texto 'LIMITE_FAVORITAS' na mensagem.

CREATE OR REPLACE FUNCTION public.favoritos_limite()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
  -- Serializa inserções do mesmo usuário (duas abas favoritando ao mesmo tempo).
  PERFORM pg_advisory_xact_lock(hashtext('favoritos_limite:' || NEW.user_id::text));

  -- Linha repetida: deixa o UNIQUE / ON CONFLICT DO NOTHING decidir, sem estourar
  -- o limite à toa (upsert dos trechos de trilha composta já favoritados).
  IF EXISTS (
    SELECT 1 FROM public.favoritos
    WHERE user_id = NEW.user_id AND trilha_id = NEW.trilha_id
  ) THEN
    RETURN NEW;
  END IF;

  IF (SELECT count(*) FROM public.favoritos WHERE user_id = NEW.user_id) >= 10 THEN
    RAISE EXCEPTION 'LIMITE_FAVORITAS: máximo de 10 trilhas monitoradas por usuário'
      USING ERRCODE = 'P0001';
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS favoritos_limite ON public.favoritos;
CREATE TRIGGER favoritos_limite
  BEFORE INSERT ON public.favoritos
  FOR EACH ROW EXECUTE FUNCTION public.favoritos_limite();
