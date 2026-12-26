// Regras puras da rota resolve-maps-url (sem rede), separadas para teste.

// Formatos de link curto aceitos, com o host fixo usado para montar o endereço.
const FORMATOS: { re: RegExp; montar: (codigo: string) => string }[] = [
  { re: /(?:^|\s|\/\/)maps\.app\.goo\.gl\/([A-Za-z0-9_-]{1,64})(?=$|[/?#\s])/, montar: c => `https://maps.app.goo.gl/${c}` },
  { re: /(?:^|\s|\/\/)goo\.gl\/maps\/([A-Za-z0-9_-]{1,64})(?=$|[/?#\s])/, montar: c => `https://goo.gl/maps/${c}` },
  { re: /(?:^|\s|\/\/)g\.co\/maps\/([A-Za-z0-9_-]{1,64})(?=$|[/?#\s])/, montar: c => `https://g.co/maps/${c}` },
]

/** Link curto do Maps → endereço montado com host fixo, ou null se não for um link curto. */
export function lerLinkCurto(texto: string): string | null {
  const t = texto.trim()
  if (t.length > 300) return null
  for (const f of FORMATOS) {
    const m = t.match(f.re)
    if (m) return f.montar(m[1])
  }
  return null
}

// Hosts para onde um redirecionamento pode ir. O host da URL seguinte sai desta lista,
// nunca do cabeçalho Location.
const HOSTS_PERMITIDOS = [
  'maps.app.goo.gl',
  'goo.gl',
  'g.co',
  'www.google.com',
  'google.com',
  'maps.google.com',
  'www.google.com.br',
  'google.com.br',
  'maps.google.com.br',
] as const

/** Location de um redirecionamento → próxima URL (host fixo, https), ou null se sair do Google. */
export function proximoSalto(location: string, base: string): string | null {
  let u: URL
  try {
    u = new URL(location, base)
  } catch {
    return null
  }
  if (u.protocol !== 'https:' && u.protocol !== 'http:') return null
  if (u.username || u.password || (u.port && u.port !== '443' && u.port !== '80')) return null
  const host = HOSTS_PERMITIDOS.find(h => h === u.hostname.toLowerCase())
  if (!host) return null
  return `https://${host}${u.pathname}${u.search}`
}
