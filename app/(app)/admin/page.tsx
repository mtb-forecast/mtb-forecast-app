'use client'

import { useEffect, useState } from 'react'
import { IconToggleRight, IconRoute, IconBuildingCommunity, IconBrandStrava, IconTrophy } from '@tabler/icons-react'
import { supabase } from '@/lib/supabase'
import {
  useAdmin, Carregando, AdminHero, Secao, GRADE, BotaoAdmin, EstilosAdmin, FUNDO, type Tile,
} from './_components/ui'

// Painel do admin no padrão novo (26/12/2026): hero escuro com os números e botões no molde
// das abas do /perfil. Cada área vive na sua página (/admin/<área>).
export default function AdminPage() {
  const { pronto } = useAdmin()
  const [tiles, setTiles] = useState<Tile[]>([])

  useEffect(() => {
    if (!pronto) return
    ;(async () => {
      const [{ data: funcs }, { count: trilhas }, { count: mantenedores }] = await Promise.all([
        supabase.from('funcionalidades').select('ligado'),
        supabase.from('trilhas').select('id', { count: 'exact', head: true }),
        supabase.from('mantenedores').select('id', { count: 'exact', head: true }),
      ])
      const lista = (funcs ?? []) as { ligado: boolean }[]
      const desligadas = lista.filter(f => !f.ligado).length
      setTiles([
        { label: 'Funcionalidades', valor: String(lista.length - desligadas), sub: `de ${lista.length} ligadas`,
          href: '/admin/funcionalidades', destaque: desligadas > 0 },
        { label: 'Trilhas', valor: String(trilhas ?? '–'), href: '/admin/trilhas' },
        { label: 'Mantenedores', valor: String(mantenedores ?? '–'), href: '/admin/mantenedores' },
      ])
    })()
  }, [pronto])

  if (!pronto) return <Carregando />

  return (
    <div style={{ minHeight: '100vh', background: FUNDO, paddingBottom: 96 }}>
      <EstilosAdmin />
      <AdminHero rotulo="Painel" titulo="Admin" tiles={tiles} />

      <div style={{ maxWidth: 760, margin: '0 auto', padding: '20px 16px' }}>
        <Secao titulo="Controle">
          <div style={GRADE}>
            <BotaoAdmin Icone={IconToggleRight} rotulo="Funcionalidades" titulo="Ligar e desligar"
              descricao="Alertas, posts no Instagram, notícias e trilhas compostas" href="/admin/funcionalidades" />
          </div>
        </Secao>

        <Secao titulo="Catálogo">
          <div style={GRADE}>
            <BotaoAdmin Icone={IconRoute} rotulo="Trilhas" titulo="Gerenciar trilhas"
              descricao="Editar trilhas do catálogo" href="/admin/trilhas" />
            <BotaoAdmin Icone={IconBuildingCommunity} rotulo="Mantenedores" titulo="Gerenciar mantenedores"
              descricao="Parques e clubes que cuidam das trilhas" href="/admin/mantenedores" />
            <BotaoAdmin Icone={IconBrandStrava} rotulo="Importar Strava" titulo="Importar segmentos"
              descricao="Segmentos favoritos viram trilhas" href="/admin/importar-strava" cor="#FC4C02" />
          </div>
        </Secao>

        <Secao titulo="Instagram">
          <div style={GRADE}>
            <BotaoAdmin Icone={IconTrophy} rotulo="Provas" titulo="Provas Enduro e DH"
              descricao="Calendário e Stories das provas" href="/admin/provas" cor="#c2410c" />
          </div>
        </Secao>

      </div>
    </div>
  )
}
