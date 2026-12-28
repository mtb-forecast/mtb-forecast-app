/** @type {import('next').NextConfig} */
const nextConfig = {
  compress: true,
  poweredByHeader: false,
  async redirects() {
    return [
      // Telas removidas em dez/2026 — mantém links salvos funcionando
      { source: '/gravar', destination: '/trilhas/cadastrar', permanent: true },
      { source: '/dashboard/:path*', destination: '/feed', permanent: true },
      // 28/12/2026: a página do Muse virou "Agentes de IA · Painel de trilhas" (Duet, Muse, Dots, Gemini)
      { source: '/muse', destination: '/agentes?agente=muse', permanent: true },
    ]
  },
  images: {
    remotePatterns: [
      {
        protocol: 'https',
        hostname: 'eydlkvrjopffyqpdstzh.supabase.co',
        pathname: '/**',
      },
      {
        protocol: 'https',
        hostname: '*.supabase.co',
        pathname: '/**',
      },
      {
        protocol: 'https',
        hostname: 'images.unsplash.com',
        pathname: '/**',
      },
      {
        protocol: 'https',
        hostname: 'plus.unsplash.com',
        pathname: '/**',
      },
    ],
    formats: ['image/avif', 'image/webp'],
    deviceSizes: [640, 750, 828, 1080, 1200, 1920],
    minimumCacheTTL: 86400,
  },
}

export default nextConfig
