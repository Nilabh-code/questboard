import type { ReactNode } from 'react'
import { Chrome } from 'lucide-react'
import { Button } from '../components/ui'
import ThemeToggle from '../components/ThemeToggle'
import { isGoogleEnabled } from '../lib/google'
import { useAuth } from '../state/AuthContext'

export default function Login() {
  const { signInWithGoogle } = useAuth()

  return (
    <LoginShell>
      <h2 className="font-display text-2xl tracking-[-0.03em]">Welcome</h2>
      <p className="mt-3 text-sm leading-relaxed opacity-60">
        Use your Google account to keep the board yours.
      </p>
      <Button
        className="mt-8 w-full"
        onClick={() => {
          signInWithGoogle()
        }}
      >
        <Chrome aria-hidden="true" className="h-4 w-4" />
        Continue with Google
      </Button>
      <p className="mt-4 text-xs opacity-50">
        {isGoogleEnabled() ? 'No new password to remember.' : 'Google sign-in is not configured.'}
      </p>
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
