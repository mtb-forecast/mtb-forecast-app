export type PrevisaoBloco = {
  bloco: number
  label: string
  rain_mm: number
  wind_max: number
  rajada_max?: number | null
  pop_max: number
  temp_med: number
  gerado_em?: string | null
}

export type Mantenedor = {
  id: string
  nome: string
  nome_primario: string | null
  nome_secundario: string | null
  cor_primaria: string
  cor_secundaria: string | null
  logo_url: string | null
  site_url: string | null
  ativo: boolean
  criado_em: string
}

export type Trilha = {
  id: string
  name: string
  lat: number
  lon: number
  solo_type: string
  exposicao: string
  altitude_m: number
  trail_type: string
  desnivel_m?: number
  extensao_km?: number
  regiao: string
  bioma?: string
  aprovada?: boolean
  criada_por?: string
  polyline?: string | null
  localidades?: { cidade: string; estado: string; localidade: string | null } | null
  previsao_blocos?: PrevisaoBloco[] | null
  mantenedor?: Mantenedor | null
  status_ativo?: string[] | null
}

export type Condicao = {
  id: string
  trilha_id: string
  gerado_em: string

  // Aderência
  aderencia_status: string
  aderencia_score: number
  aderencia_desc?: string | null
  solo_descansado?: boolean | null
  limiar_descanso?: number | null
  grip_threshold_ef?: number | null

  // Veredictos
  veredicto: string
  veredicto_12h?: string | null
  // Preenchido só quando a trilha é composta (ver trilha_segmentos) e o
  // veredicto foi escalado pelo pior caso de um trecho componente.
  veredicto_origem_trecho?: string | null

  // Chuva
  rain_mm: number
  rain_12h?: number | null
  pico_3h: number
  chuva_solo_48h: number
  acumulo_ef: number
  pop_24h?: number | null
  pop_12h?: number | null
  horarios_chuva?: string | null
  ultima_chuva_h?: number | null

  // Vento
  wind_ms: number
  wind_12h?: number | null
  rajada_max_kmh?: number | null   // maior rajada prevista nas 24h (só informativo)
  rajada_12h?: number | null       // maior rajada prevista nas 12h: a dos alertas e do veredicto

  // Temperatura
  temp_max?: number | null
  temp_min?: number | null

  // Auditoria climática
  cloud_pct?: number | null
  humidity_pct?: number | null
  temp_media_c?: number | null
  meia_vida_base_h?: number | null

  // Solo
  meia_vida_h: number
  clay_pct?: number | null
  sand_pct?: number | null
  texture_class?: string | null
  inclinacao?: number | null

  // ENSO
  enso_fase?: string | null
  enso_oni?: number | null

  // Frase de secagem
  frase_secagem: string

  // Fonte
  fonte?: string | null

  // Alertas de vento
  alerta_vento_nivel?: number | null
  alerta_vento_kmh?: number | null
  alerta_rajada_kmh?: number | null

  // Aderência futura
  aderencia_futura_status?: string | null
  aderencia_futura_label?: string | null
  aderencia_futura_rain?: number | null

  // Veredicto dinâmico
  texto_dinamico?: string | null
  motivo_veredicto?: string | null

  // JSON do pipeline (bioma, trail_type, exposicao, chuva_penetracao). Vem como objeto
  // ou como string JSON (o Python grava json.dumps) — ler com chuvaPenetracao().
  dados_json?: unknown
  // Quando o histórico de clima foi gravado (pipeline ou scripts/clima_sem_favorito.py)
  historico_atualizado_em?: string | null

  // Previsão 24h em blocos de 6h — populado via merge de previsao_blocos na query, não vem do banco
  previsao_24h?: PrevisaoBloco[] | null

  // Fim de semana D+1/D+2/D+3
  fds_d1_veredicto?: string | null
  fds_d1_rain?: number | null
  fds_d1_wind?: number | null
  fds_d1_temp?: number | null
  fds_d1_temp_min?: number | null
  fds_d1_pop?: number | null
  fds_d2_veredicto?: string | null
  fds_d2_rain?: number | null
  fds_d2_wind?: number | null
  fds_d2_temp?: number | null
  fds_d2_temp_min?: number | null
  fds_d2_pop?: number | null
  fds_d3_veredicto?: string | null
  fds_d3_rain?: number | null
  fds_d3_wind?: number | null
  fds_d3_temp?: number | null
  fds_d3_temp_min?: number | null
  fds_d3_pop?: number | null
}

export type Profile = {
  id: string
  email: string
  nome?: string
  apelido?: string
  data_nascimento?: string | null
  cidade?: string
  telefone?: string
  telefone_whatsapp?: boolean
  instagram?: string
  facebook?: string
  strava_id?: string
  regiao?: string
  is_admin: boolean
  plano?: string
  stripe_customer_id?: string
  avatar_url?: string | null
  receber_email?: boolean
  notif_dias?: number[]
  notif_horarios?: string[]
}

export type TipoBicicleta = 'MTB' | 'EMTB' | 'RIGIDA'
export type Modalidade = 'DOWNHILL' | 'ENDURO' | 'TRAIL' | 'XC' | 'DIRT_JUMP' | 'MTB_ESTRADA' | 'CICLOTURISMO'
export type Aro = '26' | '27.5' | '29'

export type Bicicleta = {
  id: string
  user_id: string
  tipo: TipoBicicleta
  marca?: string | null
  modelo?: string | null
  ano_modelo?: number | null
  modalidade: Modalidade
  ativa: boolean
  created_at: string
  aro_dianteiro?: Aro | null
  aro_traseiro?: Aro | null
  peso_atleta_kg?: number | null
  curso_dianteiro_mm?: number | null
  curso_traseiro_mm?: number | null
  psi_dianteiro?: number | null
  psi_traseiro?: number | null
}

export const TIPOS_BICICLETA: { value: TipoBicicleta; label: string }[] = [
  { value: 'MTB', label: 'MTB' },
  { value: 'EMTB', label: 'E-MTB' },
  { value: 'RIGIDA', label: 'Rígida' },
]

export const AROS: { value: Aro; label: string }[] = [
  { value: '26', label: '26"' },
  { value: '27.5', label: '27,5"' },
  { value: '29', label: '29"' },
]

export const MODALIDADES: { value: Modalidade; label: string }[] = [
  { value: 'DOWNHILL', label: 'Downhill' },
  { value: 'ENDURO', label: 'Enduro' },
  { value: 'TRAIL', label: 'Trail / All-Mountain' },
  { value: 'XC', label: 'XC' },
  { value: 'DIRT_JUMP', label: 'Dirt Jump / Freeride / Pumptrack' },
  { value: 'MTB_ESTRADA', label: 'MTB Estrada' },
  { value: 'CICLOTURISMO', label: 'Cicloturismo' },
]

export type TrilhaComCondicao = Trilha & {
  condicao?: Condicao
}

export type CondicaoPumptrack = {
  gerado_em: string
  rain_mm: number | null
  pico_3h: number | null
  wind_kmh: number | null
  temp_max: number | null
  temp_min: number | null
  pop_48h: number | null
}

export type PumpTrack = {
  id: string
  nome: string
  cidade: string | null
  uf: string | null
  endereco: string | null
  latitude: number
  longitude: number
  tipo_superficie: string | null
  comprimento_estimado: string | null
  iluminacao: string | null
  estacionamento: string | null
  fonte: string | null
  google_maps_url: string | null
  instagram: string | null
  status_validacao: string | null
  condicao?: CondicaoPumptrack
}

export type Observacao = {
  id: string
  trilha_id?: string | null
  strava_segment_id?: number | null
  user_id: string
  estrelas: number
  texto: string
  condicao_encontrada?: string | null
  status_trilha?: string[] | null
  veredicto_sistema?: string
  created_at: string
  profiles?: {
    apelido?: string
    nome?: string
    email?: string
    avatar_url?: string | null
  }
}

export type FeedEvento = {
  id: number
  trilha_id?: string | null
  tipo: 'pipeline' | 'seguida' | 'alerta_tempestade' | 'selecao_membro' | 'alerta_calor' | 'alerta_incendio'
  texto?: string | null
  veredicto?: string | null
  follower_id?: string | null
  following_id?: string | null
  selecao_id?: string | null
  destinatario_id?: string | null
  created_at: string
}

export type FeedPerfilMini = {
  apelido: string | null
  nome: string | null
  avatar_url: string | null
}

export type NoticiaClima = {
  id: number
  frase_destaque: string
  bullets: { regiao: string; texto: string; liberado?: number; alerta?: number; evitar?: number }[]
  created_at: string
}

export type NoticiaExterna = {
  id: number
  frase_destaque: string
  bullets: { regiao: string; texto: string }[]
  fontes: { titulo: string; url: string }[]
  created_at: string
}

export type Dica = {
  id: number
  titulo: string
  subtitulo: string
  itens: { emoji: string; texto: string }[]
  rodape?: string | null
  created_at: string
}

export type FeedItem =
  | ({ kind: 'pipeline' } & FeedEvento & { trilha_nome?: string })
  | ({ kind: 'tempestade' } & FeedEvento & { trilha_nome?: string })
  // alerta_calor / alerta_incendio (scripts/alertas_risco.py); veredicto guarda o nível
  | ({ kind: 'alerta_risco' } & FeedEvento & { trilha_nome?: string })
  | ({ kind: 'avaliacao' } & Observacao & { trilha_nome?: string })
  | ({ kind: 'seguida' } & FeedEvento & {
      follower_perfil?: FeedPerfilMini
      following_perfil?: FeedPerfilMini
    })
  | ({ kind: 'noticia_clima' } & NoticiaClima)
  | ({ kind: 'noticia_externa' } & NoticiaExterna)
  | ({ kind: 'dica' } & Dica)
  | ({ kind: 'selecao_membro' } & FeedEvento & { selecao_nome?: string; selecao_data?: string })

export const REGIOES = ['SP', 'MG', 'RJ', 'PR', 'SC', 'RS', 'outros'] as const
export type Regiao = typeof REGIOES[number]

export const ESTADOS_BRASIL = [
  { value: 'AC', label: 'AC — Acre' },
  { value: 'AL', label: 'AL — Alagoas' },
  { value: 'AP', label: 'AP — Amapá' },
  { value: 'AM', label: 'AM — Amazonas' },
  { value: 'BA', label: 'BA — Bahia' },
  { value: 'CE', label: 'CE — Ceará' },
  { value: 'DF', label: 'DF — Distrito Federal' },
  { value: 'ES', label: 'ES — Espírito Santo' },
  { value: 'GO', label: 'GO — Goiás' },
  { value: 'MA', label: 'MA — Maranhão' },
  { value: 'MT', label: 'MT — Mato Grosso' },
  { value: 'MS', label: 'MS — Mato Grosso do Sul' },
  { value: 'MG', label: 'MG — Minas Gerais' },
  { value: 'PA', label: 'PA — Pará' },
  { value: 'PB', label: 'PB — Paraíba' },
  { value: 'PR', label: 'PR — Paraná' },
  { value: 'PE', label: 'PE — Pernambuco' },
  { value: 'PI', label: 'PI — Piauí' },
  { value: 'RJ', label: 'RJ — Rio de Janeiro' },
  { value: 'RN', label: 'RN — Rio Grande do Norte' },
  { value: 'RS', label: 'RS — Rio Grande do Sul' },
  { value: 'RO', label: 'RO — Rondônia' },
  { value: 'RR', label: 'RR — Roraima' },
  { value: 'SC', label: 'SC — Santa Catarina' },
  { value: 'SP', label: 'SP — São Paulo' },
  { value: 'SE', label: 'SE — Sergipe' },
  { value: 'TO', label: 'TO — Tocantins' },
]

// ── Veredicto ────────────────────────────────────────────────────────────────
// Cores fiéis ao email HTML do agente Python
export const VEREDICTO_CONFIG: Record<string, {
  cor: string        // hex, para inline style (email-fiel)
  bg: string         // hex background
  emoji: string
  texto: string
  // Tailwind para UI escura (TrilhaCard)
  twColor: string
  twBg: string
  twBorder: string
  twLeftBorder: string
}> = {
  'DROP LIBERADO': {
    cor: '#16a34a', bg: '#f0fdf4', emoji: '✅', texto: 'DROP LIBERADO',
    twColor: 'text-green-400', twBg: 'bg-green-500/10',
    twBorder: 'border-green-500', twLeftBorder: 'border-l-green-500',
  },
  'DROP LIBERADO - Veja os alertas': {
    cor: '#d97706', bg: '#fffbeb', emoji: '⚠️', texto: 'DROP LIBERADO - Veja os alertas',
    twColor: 'text-yellow-400', twBg: 'bg-yellow-500/10',
    twBorder: 'border-yellow-500', twLeftBorder: 'border-l-yellow-500',
  },
  'MELHOR ESPERAR': {
    cor: '#ef4444', bg: '#fef2f2', emoji: '🛑', texto: 'MELHOR ESPERAR',
    twColor: 'text-red-400', twBg: 'bg-red-500/10',
    twBorder: 'border-red-500', twLeftBorder: 'border-l-red-500',
  },
}

// ── Aderência ─────────────────────────────────────────────────────────────────
// Cores e emojis fiéis ao agente Python
export const ADERENCIA_CONFIG: Record<string, { cor: string; emoji: string }> = {
  'SECO':            { cor: '#eab308', emoji: '🟡' },
  'GRIP PERFEITO':   { cor: '#22c55e', emoji: '🟢' },
  'BOA ADERÊNCIA':   { cor: '#f97316', emoji: '🟠' },
  'BAIXA ADERÊNCIA': { cor: '#ef4444', emoji: '🔴' },
}

// ── Seleções de trilhas personalizadas ──────────────────────────────────────
export type SelecaoTrilhas = {
  id: string
  nome: string
  owner_id: string
  data: string // YYYY-MM-DD
  created_at: string
  trilhas?: Trilha[]
  membros?: SelecaoMembro[]
  is_owner?: boolean
}

export type SelecaoMembro = {
  id: string
  selecao_id: string
  profile_id: string
  created_at: string
  profile?: { id: string; nome?: string; apelido?: string; email?: string } | null
}

export type SelecaoConvite = {
  id: string
  selecao_id: string
  token: string
  criado_por: string
  usado_por: string | null
  expira_em: string
  created_at: string
}

// Cores da caixa de frase de secagem, derivadas do status de aderência
export const ADERENCIA_FRASE: Record<string, { bg: string; border: string }> = {
  'SECO':            { bg: '#f0fdf4', border: '#16a34a' },
  'GRIP PERFEITO':   { bg: '#f0fdf4', border: '#16a34a' },
  'BOA ADERÊNCIA':   { bg: '#fffbeb', border: '#d97706' },
  'BAIXA ADERÊNCIA': { bg: '#fef2f2', border: '#ef4444' },
}
