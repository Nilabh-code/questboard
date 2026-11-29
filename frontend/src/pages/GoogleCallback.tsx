import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { setDemoToken } from '../lib/demo'
import { setDemoUserId } from '../lib/session'
import { consumeGoogleNonce } from '../lib/google'
import { withBase } from '../lib/basePath'
import { ROUTES } from '../lib/tokens'

function idTokenClaims(token: string): Record<string, unknown> | null {
  const part = token.split('.')[1]
  if (!part) return null
  try {
    const normalized = part.replace(/-/g, '+').replace(/_/g, '/')
    return JSON.parse(atob(normalized)) as Record<string, unknown>
  } catch {
    return null
  }
}

export default function GoogleCallback() {
  const navigate = useNavigate()
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true

    async function finish() {
      try {
        const fragment = new URLSearchParams(window.location.hash.slice(1))
        const idToken = fragment.get('id_token')
        if (!idToken) throw new Error('Google did not return an ID token')

        const expected = consumeGoogleNonce()
        const claims = idTokenClaims(idToken)
        if (!expected || claims?.nonce !== expected) {
          throw new Error('Sign-in check failed. Please try again.')
        }

        const response = await fetch(withBase('/api/auth/google'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ id_token: idToken }),
        })
        if (!response.ok) throw new Error(`Google sign-in failed (${response.status})`)

        const result = (await response.json()) as { access_token?: string; user_id?: string }
        if (!result.access_token) throw new Error('Google sign-in failed: no access token')

        setDemoToken(result.access_token)
        if (result.user_id) setDemoUserId(result.user_id)
        if (active) navigate(ROUTES.dashboard, { replace: true })
      } catch (cause) {
        if (active) setError(cause instanceof Error ? cause.message : 'Google sign-in failed')
      }
    }

    void finish()
    return () => {
      active = false
    }
  }, [navigate])

  return (
    <main className="qb-reveal flex min-h-screen items-center bg-paper px-6 text-ink">
      <div className="mx-auto w-full max-w-lg border-t border-ink pt-6">
        <h1 className="font-display text-4xl tracking-[-0.04em]">Questboard</h1>
        <p className="mt-4 text-base leading-relaxed opacity-70">
          {error ?? 'Finishing Google sign-in…'}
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
