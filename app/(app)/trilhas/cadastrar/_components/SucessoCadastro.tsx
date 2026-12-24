import Link from 'next/link'
import { IconCheck } from '@tabler/icons-react'
import { Hero } from './ui'

export default function SucessoCadastro({ isPt, lastCreatedId, resetForm }: {
  isPt: boolean
  lastCreatedId: string | null
  resetForm: () => void
}) {
  return (
    <div style={{ minHeight: '100vh', background: '#F5F6F2' }}>
      <Hero subtitle={isPt ? 'Pump track publicado no catálogo' : 'Trilha publicada no catálogo'} />
      <div style={{ padding: '32px 28px 48px', maxWidth: 600, margin: '0 auto' }}>
        <div style={{
          background: '#FFFFFF', border: '1px solid rgba(0,0,0,.07)', borderRadius: 16,
          padding: 48, textAlign: 'center', boxShadow: '0 2px 10px rgba(0,0,0,.05)',
        }}>
          {isPt ? (
            <div style={{
              width: 56, height: 56, background: 'rgba(124,58,237,.1)',
              border: '1px solid rgba(124,58,237,.3)', borderRadius: '50%',
              display: 'grid', placeItems: 'center', margin: '0 auto 16px',
            }}>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#7C3AED" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="12" cy="12" r="8" />
              </svg>
            </div>
          ) : (
            <div style={{
              width: 56, height: 56, background: 'rgba(34,197,94,.1)',
              border: '1px solid rgba(34,197,94,.3)', borderRadius: '50%',
              display: 'grid', placeItems: 'center', margin: '0 auto 16px',
            }}>
              <IconCheck size={24} stroke={2.5} color="#22C55E" />
            </div>
          )}
          <h2 style={{
            fontFamily: 'var(--font-barlow-condensed)', fontWeight: 800, fontSize: 28,
            textTransform: 'uppercase', color: '#1A1D18', margin: 0,
          }}>
            {isPt ? 'Pump track publicado!' : 'Trilha publicada!'}
          </h2>
          <p style={{ fontSize: 14, color: '#6B7280', lineHeight: 1.6, maxWidth: 420, margin: '8px auto 28px' }}>
            {isPt
              ? 'Seu pump track já está publicado no catálogo e disponível para todos os riders!'
              : 'Sua trilha já está disponível no catálogo. O modelo vai processar as condições no próximo ciclo.'}
          </p>
          <div style={{ display: 'flex', gap: 12, justifyContent: 'center', flexWrap: 'wrap' }}>
            {!isPt && lastCreatedId && (
              <Link href={`/trilhas/${lastCreatedId}`} style={{
                background: '#1A1D18', color: '#F4F3EF',
                borderRadius: 999, padding: '10px 24px',
                fontFamily: 'var(--font-barlow-condensed)', fontWeight: 700,
                textTransform: 'uppercase', letterSpacing: '.5px',
                fontSize: 13, textDecoration: 'none',
              }}>
                Ver minha trilha
              </Link>
            )}
            <Link href="/perfil/minhas-trilhas" style={{
              background: isPt ? '#7C3AED' : '#F5F6F2',
              color: isPt ? '#fff' : '#1A1D18',
              border: isPt ? 'none' : '1px solid rgba(0,0,0,.1)',
              borderRadius: 999, padding: '10px 24px',
              fontSize: 13, fontWeight: isPt ? 700 : 600,
              fontFamily: isPt ? 'var(--font-barlow-condensed)' : 'inherit',
              textTransform: isPt ? 'uppercase' : 'none',
              letterSpacing: isPt ? '.5px' : 'normal',
              textDecoration: 'none',
            }}>
              Minhas trilhas
            </Link>
            <button onClick={resetForm} style={{
              background: '#F5F6F2', color: '#1A1D18',
              border: '1px solid rgba(0,0,0,.1)', borderRadius: 999,
              padding: '10px 24px', fontSize: 13, fontWeight: 600, cursor: 'pointer',
            }}>
              Cadastrar {isPt ? 'outro pump track' : 'outra trilha'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
