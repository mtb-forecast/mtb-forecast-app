// Constantes de limite sem dependências — importável em server e client components
// (lib/favoritos.ts puxa o client do Supabase do navegador).

// Máximo de trilhas monitoradas (favoritas) por usuário, em todos os planos
// (24/12/2026). O banco garante o mesmo número com a trigger `favoritos_limite`
// (migration 20261224120000_favoritos_limite.sql) — mudar os dois juntos.
// Quem já tinha mais de 10 antes da regra mantém as suas, mas não adiciona novas.
export const LIMITE_FAVORITAS = 10
