-- Reels de notícias removido (27/12/2026, pedido do usuário). O script, o workflow e a
-- conferência ficaram sem uso: tira os interruptores de /admin/funcionalidades.
-- A coluna noticias_externas.reels_postado_em e o bucket `reels` ficam (histórico).
DELETE FROM funcionalidades WHERE chave IN ('reels_clima_extremo', 'reels_instagram');
