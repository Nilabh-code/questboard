/** Gig pool: what the caller's role can see, plus the post-a-gig form. */
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { CategoryOut, GigIn, GigOut } from '../api/types'
import { Button, Card, Field, Input, Notice, Pill } from '../components/ui'
import { gigHref } from '../lib/tokens'
import { useTeam } from '../state/TeamContext'

const emptyDraft = (): GigIn => ({
  title: '',
  brief: '',
  category_id: '',
  deadline: '',
  points: 100,
  max_groups: 1,
  open_gig: false,
})

function formatDate(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString()
}

export default function Gigs() {
  const { team } = useTeam()
  const teamId = team?.team_id ?? ''
  const [gigs, setGigs] = useState<GigOut[]>([])
  const [categories, setCategories] = useState<CategoryOut[]>([])
  const [draft, setDraft] = useState<GigIn>(emptyDraft)
  const [error, setError] = useState<string | null>(null)
  const [posted, setPosted] = useState(false)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let active = true
    void api<GigOut[]>(`/api/gigs?team_id=${encodeURIComponent(teamId)}`)
      .then((rows) => { if (active) setGigs(Array.isArray(rows) ? rows : []) })
      .catch(() => { if (active) setGigs([]) })
    return () => { active = false }
  }, [teamId])

  useEffect(() => {
    // No team means there is no category endpoint to call; avoid `/api/teams//categories`.
    if (!teamId) {
      setCategories([])
      return
    }
    let active = true
    void api<CategoryOut[]>(`/api/teams/${encodeURIComponent(teamId)}/categories`)
      .then((rows) => { if (active) setCategories(Array.isArray(rows) ? rows : []) })
      .catch(() => { if (active) setCategories([]) })
    return () => { active = false }
  }, [teamId])

  async function createGig(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setPosted(false)
    if (!draft.title.trim() || !draft.brief.trim() || !draft.category_id || !draft.deadline) {
      setError('Give the gig a title, brief, category and deadline.')
      return
    }
    setBusy(true)
    try {
      const result = await api<GigOut>('/api/gigs', {
        method: 'POST',
        body: JSON.stringify({
          ...draft,
          title: draft.title.trim(),
          brief: draft.brief.trim(),
          points: Number(draft.points) || 100,
          max_groups: Number(draft.max_groups) || 1,
        }),
      })
      // The created row's identifier is `id`; prepend with that exact value.
      setGigs((rows) => [{ ...result, id: result.id }, ...rows])
      setDraft(emptyDraft())
      setPosted(true)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The gig could not be posted.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section>
      <p className="font-display text-sm opacity-60">The work board</p>
      <h1 className="mt-3 font-display text-5xl leading-[0.98] tracking-[-0.05em] md:text-6xl">
        Gigs worth doing.
      </h1>
      <p className="mt-6 max-w-xl text-base leading-relaxed opacity-70">
        Post work, claim a gig with your group, and track every version until it is approved.
      </p>

      {error && <div className="mt-8 max-w-2xl"><Notice tone="vermilion">{error}</Notice></div>}
      {posted && !error && (
        <div className="mt-8 max-w-2xl"><Notice tone="mint">Gig posted to the board.</Notice></div>
      )}
      {!team && (
        <div className="mt-8 max-w-2xl">
          <Notice>Create or join a team to post and claim gigs.</Notice>
        </div>
      )}

      <div className="mt-14 grid gap-12 lg:grid-cols-[1.4fr_1fr]">
        <div>
          <div className="flex items-baseline justify-between gap-4 border-b border-ink pb-4">
            <h2 className="font-display text-3xl tracking-[-0.04em]">Open board</h2>
            <span className="font-display text-sm opacity-50">{gigs.length} gigs</span>
          </div>

          {gigs.length === 0 && (
            <p className="mt-8 border border-ink p-8 text-sm opacity-70">
              No gigs on the board yet. Post the first one.
            </p>
          )}
          <div className="mt-6 space-y-5">
            {gigs.map((gig) => (
              <Card key={gig.id} accent={gig.status === 'done' ? 'mint' : 'ink'} className="p-6">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <Pill tone={gig.status === 'done' ? 'mint' : 'ink'}>{gig.status.replace(/_/g, ' ')}</Pill>
                    <h3 className="mt-4 font-display text-2xl tracking-[-0.03em]">{gig.title}</h3>
                  </div>
                  <span className="font-display text-lg">{gig.points ?? 100} pts</span>
                </div>
                <p className="mt-3 text-sm leading-relaxed opacity-70">{gig.brief}</p>
                <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs opacity-60">
                  <span>{categories.find((category) => category.id === gig.category_id)?.name || gig.category_id || 'Uncategorised'}</span>
                  <span>Due {formatDate(gig.deadline)}</span>
                </div>
                <Link
                  to={gigHref(gig.id)}
                  className="mt-6 inline-block font-display text-sm underline underline-offset-4 hover:text-vermilion"
                >
                  Open gig
                </Link>
              </Card>
            ))}
          </div>
        </div>

        <Card accent="vermilion" className="h-fit p-6 md:p-8">
          <h2 className="font-display text-3xl tracking-[-0.04em]">Post a gig</h2>
          <p className="mt-2 text-sm opacity-60">Only roles with posting power can publish.</p>
          <form onSubmit={(event) => { void createGig(event) }} className="mt-7 space-y-6">
            <Field label="Title" htmlFor="gig-title">
              <Input
                id="gig-title"
                value={draft.title}
                onChange={(event) => setDraft((prev) => ({ ...prev, title: event.target.value }))}
                placeholder="What needs doing?"
              />
            </Field>
            <Field label="Brief" htmlFor="gig-brief">
              <textarea
                id="gig-brief"
                rows={4}
                value={draft.brief}
                onChange={(event) => setDraft((prev) => ({ ...prev, brief: event.target.value }))}
                className="w-full border border-ink bg-paper px-4 py-3 font-body text-sm placeholder:opacity-50 focus:border-vermilion focus:outline-none"
                placeholder="Describe the work and what good looks like."
              />
            </Field>
            <Field label="Category" htmlFor="gig-category">
              <select
                id="gig-category"
                value={draft.category_id}
                onChange={(event) => setDraft((prev) => ({ ...prev, category_id: event.target.value }))}
                className="w-full border border-ink bg-paper px-4 py-3 font-body text-sm focus:border-vermilion focus:outline-none"
              >
                <option value="">Choose a category</option>
                {categories.map((category) => (
                  <option key={category.id} value={category.id}>{category.name}</option>
                ))}
              </select>
            </Field>
            <Field label="Deadline" htmlFor="gig-deadline">
              <Input
                id="gig-deadline"
                type="date"
                value={draft.deadline}
                onChange={(event) => setDraft((prev) => ({ ...prev, deadline: event.target.value }))}
              />
            </Field>
            <div className="grid grid-cols-2 gap-4">
              <Field label="Points" htmlFor="gig-points">
                <Input
                  id="gig-points"
                  type="number"
                  min={1}
                  value={draft.points ?? 100}
                  onChange={(event) => setDraft((prev) => ({ ...prev, points: Number(event.target.value) }))}
                />
              </Field>
              <Field label="Max groups" htmlFor="gig-groups">
                <Input
                  id="gig-groups"
                  type="number"
                  min={1}
                  value={draft.max_groups ?? 1}
                  onChange={(event) => setDraft((prev) => ({ ...prev, max_groups: Number(event.target.value) }))}
                />
              </Field>
            </div>
            <label htmlFor="gig-open" className="flex items-center gap-3 text-sm">
              <input
                id="gig-open"
                type="checkbox"
                checked={draft.open_gig ?? false}
                onChange={(event) => setDraft((prev) => ({ ...prev, open_gig: event.target.checked }))}
                className="h-4 w-4 accent-[var(--vermilion)]"
              />
              Allow several groups on this gig
            </label>
            <Button type="submit" disabled={busy}>
              {busy ? 'Posting…' : 'Post a gig'}
            </Button>
          </form>
        </Card>
      </div>
    </section>
  )
}
