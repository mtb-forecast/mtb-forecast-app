-- Controle dos Stories de alerta de calor e fogo (scripts/post_instagram_alertas.py, 26/12/2026).
-- Uma linha por evento de feed já tratado: postado (media_id) ou pulado (motivo). Evita repetir post.
CREATE TABLE IF NOT EXISTS alertas_instagram (
  feed_evento_id integer PRIMARY KEY REFERENCES feed_eventos(id) ON DELETE CASCADE,
  tipo           text NOT NULL CHECK (tipo IN ('calor', 'incendio')),
  trilha_id      uuid,
  media_id       text,
  motivo         text,
  postado_em     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS alertas_instagram_postado_em ON alertas_instagram (postado_em);
-- Só a chave de serviço lê e grava (RLS sem política = ninguém mais).
ALTER TABLE alertas_instagram ENABLE ROW LEVEL SECURITY;
