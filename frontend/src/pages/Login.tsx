import { useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { Chrome } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { Button, Field } from '../components/ui'
import { isDemoMode, setDemoToken } from '../lib/demo'
import { setDemoUserId } from '../lib/session'
import { ROUTES } from '../lib/tokens'
import { withBase } from '../lib/basePath'
import { isGoogleEnabled, signInWithGoogleNow } from '../lib/google'
import ThemeToggle from '../components/ThemeToggle'
import { useAuth } from '../state/AuthContext'

function DemoSignIn() {
  const navigate = useNavigate()
  const [userId, setUserId] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError(null)

    try {
      const response = await fetch(withBase('/api/auth/login'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: userId, password }),
      })
      if (!response.ok) throw new Error(`Sign in failed (${response.status})`)

      const result = (await response.json()) as { access_token?: string; user_id?: string }
      if (!result.access_token) throw new Error('Sign in failed: no access token')

      setDemoToken(result.access_token)
      if (result.user_id) setDemoUserId(result.user_id)
      navigate(ROUTES.dashboard)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Sign in failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <h2 className="font-display text-2xl tracking-[-0.03em]">Welcome</h2>
      <p className="mt-3 text-sm leading-relaxed opacity-60">
        {isGoogleEnabled() ? 'Sign in with Google, or use the demo credentials below.' : 'Sign in with your demo credentials.'}
      </p>
      {isGoogleEnabled() && (
        <>
          <Button
            className="mt-6 w-full"
            onClick={() => {
              signInWithGoogleNow()
            }}
          >
            <Chrome aria-hidden="true" className="h-4 w-4" />
            Continue with Google
          </Button>
          <div className="my-6 flex items-center gap-3 text-xs uppercase tracking-[0.18em] opacity-50">
            <span className="h-px flex-1 bg-ink/20" />
            or demo login
            <span className="h-px flex-1 bg-ink/20" />
          </div>
        </>
      )}
      <form onSubmit={handleSubmit} className="mt-8 space-y-5">
        <Field label="User ID" htmlFor="demo-user-id">
          <input
            id="demo-user-id"
            required
            autoComplete="username"
            value={userId}
            onChange={(event) => setUserId(event.target.value)}
            className="w-full border border-ink bg-paper px-4 py-3 font-body text-sm"
          />
        </Field>
        <Field label="Password" htmlFor="demo-password">
          <input
            id="demo-password"
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            className="w-full border border-ink bg-paper px-4 py-3 font-body text-sm"
          />
        </Field>
        {error && (
          <p role="alert" className="text-sm text-vermilion">
            {error}
          </p>
        )}
        <Button type="submit" disabled={busy} className="w-full">
          {busy ? 'Signing in…' : 'Sign in'}
        </Button>
      </form>
    </>
  )
}

export default function Login() {
  const { signInWithGoogle } = useAuth()

  if (isDemoMode()) {
    return (
      <LoginShell>
        <DemoSignIn />
      </LoginShell>
    )
  }

  return (
    <LoginShell>
      <h2 className="font-display text-2xl tracking-[-0.03em]">Welcome</h2>
      <p className="mt-3 text-sm leading-relaxed opacity-60">
        Use your Google account to keep the board yours.
      </p>
      <Button
        className="mt-8 w-full"
        onClick={() => {
          void signInWithGoogle()
        }}
      >
        <Chrome aria-hidden="true" className="h-4 w-4" />
        Continue with Google
      </Button>
      <p className="mt-4 text-xs opacity-50">No new password to remember.</p>
    </LoginShell>
  )
}

function LoginShell({ children }: { children: ReactNode }) {
  return (
    <main className="qb-reveal min-h-screen bg-paper text-ink">
      <div className="mx-auto flex min-h-screen max-w-6xl flex-col px-6 py-8 md:px-12 md:py-12">
        <header className="flex items-center justify-between gap-4 border-b border-ink pb-5">
          <span className="font-display text-xl font-semibold tracking-[-0.04em]">Questboard</span>
          <div className="flex items-center gap-4">
            <span className="text-sm opacity-70">Teams, made legible.</span>
            <ThemeToggle />
          </div>
        </header>

        <section className="grid flex-1 items-center gap-10 py-10 md:grid-cols-[1.35fr_1fr] md:py-12">
          <div>
            <h1 className="max-w-3xl font-display text-[clamp(2.6rem,6.5vw,4.5rem)] leading-[0.98] tracking-[-0.055em]">
              A place for the work your team actually does.
            </h1>
            <p className="mt-8 max-w-lg text-base leading-relaxed opacity-70">
              Form a team, give every kind of work its own category, and let everyone see what they
              own. One sign-in, one board.
            </p>
          </div>

          <div className="border-t border-ink pt-6 md:border-l md:border-t-0 md:pl-10 md:pt-2">
            {children}
          </div>
        </section>

        <footer className="flex justify-between border-t border-ink pt-5 text-xs opacity-60">
          <span>Questboard</span>
          <span>Phase one</span>
        </footer>
      </div>
    </main>
  )
}
