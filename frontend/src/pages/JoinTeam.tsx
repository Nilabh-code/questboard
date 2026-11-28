/** Redeem a join code and wait for the owner's approval. */
import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { MemberOut } from '../api/types'
import { Button, Card, Field, Input, Notice } from '../components/ui'
import { ROUTES } from '../lib/tokens'

const CODE_PATTERN = /^[A-Z]{3}-[A-Z0-9]{4}$/

export default function JoinTeam() {
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [sent, setSent] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const normalized = code.trim().toUpperCase()
    if (!CODE_PATTERN.test(normalized)) {
      setError('Codes look like ABC-1234: three letters, a dash, four letters or digits.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      await api<MemberOut>('/api/teams/join', {
        method: 'POST',
        body: JSON.stringify({ code: normalized }),
      })
      setSent(true)
    } catch (cause) {
      setError(
        cause instanceof Error && cause.message.includes('404')
          ? 'That code is expired or does not exist. Ask for a fresh one.'
          : cause instanceof Error
            ? cause.message
            : 'The request could not be sent.',
      )
    } finally {
      setBusy(false)
    }
  }

  if (sent) {
    return (
      <section className="max-w-2xl">
        <p className="font-display text-sm opacity-60">Request submitted</p>
        <h1 className="mt-3 font-display text-5xl leading-[0.98] tracking-[-0.05em] md:text-6xl">
          Request sent — wait for approval.
        </h1>
        <p className="mt-6 text-base leading-relaxed opacity-70">
          The team owner has your request. Once they assign you a role, the board opens for you.
        </p>
        <Link to={ROUTES.dashboard} className="mt-10 inline-block">
          <Button variant="quiet">Back to overview</Button>
        </Link>
      </section>
    )
  }

  return (
    <section className="max-w-5xl">
      <p className="font-display text-sm opacity-60">02 — an invitation</p>
      <h1 className="mt-3 font-display text-5xl leading-[0.98] tracking-[-0.05em] md:text-7xl">
        Join the board.
      </h1>
      <p className="mt-6 max-w-xl text-base leading-relaxed opacity-70">
        Enter the code a teammate gave you. Nothing else is needed until someone approves you.
      </p>

      <div className="mt-12 grid gap-10 md:grid-cols-[1.15fr_0.85fr]">
        <form onSubmit={handleSubmit} className="space-y-6">
          <Field label="Join code" htmlFor="join-code" hint="Three letters, a dash, four characters.">
            <Input
              id="join-code"
              required
              autoComplete="off"
              spellCheck={false}
              maxLength={8}
              placeholder="ABC-1234"
              value={code}
              onChange={(event) => setCode(event.target.value.toUpperCase())}
              className="font-display text-2xl tracking-[0.18em]"
            />
          </Field>
          {error && <Notice tone="vermilion">{error}</Notice>}
          <Button type="submit" variant="vermilion" disabled={busy}>
            {busy ? 'Sending…' : 'Request to join'}
          </Button>
        </form>

        <Card accent="mint" className="h-fit p-7 md:p-8">
          <span className="qb-label">Before you see the board</span>
          <p className="mt-5 text-sm leading-relaxed opacity-80">
            An owner or admin reviews every request. You will appear in their pending queue until
            they give you a role.
          </p>
        </Card>
      </div>
    </section>
  )
}
