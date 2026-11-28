import { Chrome } from 'lucide-react'
import { Button } from '../components/ui'
import { useAuth } from '../state/AuthContext'

export default function Login() {
  const { signInWithGoogle } = useAuth()

  return (
    <main className="qb-reveal min-h-screen bg-paper text-ink">
      <div className="mx-auto flex min-h-screen max-w-6xl flex-col px-6 py-8 md:px-12 md:py-12">
        <header className="flex items-center justify-between gap-4 border-b border-ink pb-5">
          <span className="font-display text-xl font-semibold tracking-[-0.04em]">Questboard</span>
          <span className="text-sm opacity-60">Teams, made legible.</span>
        </header>

        <section className="grid flex-1 items-center gap-14 py-16 md:grid-cols-[1.35fr_1fr]">
          <div>
            <h1 className="max-w-3xl font-display text-5xl leading-[0.96] tracking-[-0.055em] md:text-7xl">
              A place for the work your team actually does.
            </h1>
            <p className="mt-8 max-w-lg text-base leading-relaxed opacity-70">
              Form a team, give every kind of work its own category, and let everyone see what they
              own. One sign-in, one board.
            </p>
          </div>

          <div className="border-t border-ink pt-6 md:border-l md:border-t-0 md:pl-10 md:pt-2">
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
