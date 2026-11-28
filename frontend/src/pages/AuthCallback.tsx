import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { supabase } from '../lib/supabase'
import { ROUTES } from '../lib/tokens'

export default function AuthCallback() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [error, setError] = useState<string | null>(null)
  const code = params.get('code')

  useEffect(() => {
    let active = true

    if (!code) {
      setError('That sign-in link has no code. Try signing in again.')
      return
    }

    supabase.auth
      .exchangeCodeForSession(code)
      .then(() => {
        if (active) navigate(ROUTES.dashboard, { replace: true })
      })
      .catch(() => {
        if (active) setError('Sign-in could not be completed. Try again.')
      })

    return () => {
      active = false
    }
  }, [code, navigate])

  return (
    <main className="qb-reveal flex min-h-screen items-center bg-paper px-6 text-ink">
      <div className="mx-auto w-full max-w-lg border-t border-ink pt-6">
        <h1 className="font-display text-4xl tracking-[-0.04em]">Questboard</h1>
        <p className="mt-4 text-base leading-relaxed opacity-70">
          {error ?? 'Finishing sign-in…'}
        </p>
        {error && (
          <Link to={ROUTES.login} className="mt-8 inline-block font-display text-sm underline underline-offset-4">
            Back to sign in
          </Link>
        )}
      </div>
    </main>
  )
}
