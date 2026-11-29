/** One gig: claim, versions, comments, submission and reviewer actions. */
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { AttachmentDraft, CategoryOut, CommentOut, GigOut, GroupOut, VersionOut } from '../api/types'
import AttachmentPicker, { AttachmentGallery, emptyAttachmentDraft } from '../components/AttachmentPicker'
import { Button, Card, Field, Input, Notice, Pill } from '../components/ui'
import { ROUTES } from '../lib/tokens'
import { useTeam } from '../state/TeamContext'

function messageOf(cause: unknown, fallback: string): string {
  return cause instanceof Error ? cause.message : fallback
}

export default function GigDetail() {
  const { gigId = '' } = useParams()
  const { canReview, canManage } = useTeam()
  // Older capability mocks omit canReview; fall back to their manager flag.
  const showReviewControls = canReview ?? canManage ?? false
  const [gig, setGig] = useState<GigOut | null>(null)
  const [groups, setGroups] = useState<GroupOut[]>([])
  const [versions, setVersions] = useState<VersionOut[]>([])
  const [comments, setComments] = useState<CommentOut[]>([])
  const [note, setNote] = useState('')
  const [links, setLinks] = useState('')
  const [commentDraft, setCommentDraft] = useState('')
  const [reviewComment, setReviewComment] = useState('')
  const [draft, setDraft] = useState<AttachmentDraft>(emptyAttachmentDraft)
  const [pickerKey, setPickerKey] = useState(0)
  const [categories, setCategories] = useState<CategoryOut[]>([])
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  // GET /api/gigs/{id} returns only the raw gig row. Groups and versions are
  // separate read endpoints, so the group id is derived from the fetched list.
  const group: GroupOut | null = groups[0] ?? null
  const groupId = group?.id ?? ''
  const gigPath = `/api/gigs/${encodeURIComponent(gigId)}`
  const groupsPath = `${gigPath}/groups`
  const groupPath = groupId ? `${groupsPath}/${encodeURIComponent(groupId)}` : ''
  const versionsPath = groupId ? `${groupPath}/versions` : ''
  const commentsPath = groupId ? `${groupPath}/comments` : ''
  const categoryName = categories.find((item) => item.id === gig?.category_id)?.name ?? gig?.category_id ?? ''

  useEffect(() => {
    let active = true
    setGig(null)
    void api<GigOut>(gigPath)
      .then((result) => { if (active) setGig(result) })
      .catch((cause) => { if (active) setError(messageOf(cause, 'The gig could not be loaded.')) })
    return () => { active = false }
  }, [gigPath])

  useEffect(() => {
    let active = true
    if (!gig?.team_id) return () => { active = false }
    void api<CategoryOut[]>(`/api/teams/${encodeURIComponent(gig.team_id)}/categories`)
      .then((items) => { if (active) setCategories(Array.isArray(items) ? items : []) })
      .catch(() => { if (active) setCategories([]) })
    return () => { active = false }
  }, [gig?.team_id])

  useEffect(() => {
    let active = true
    void api<GroupOut[]>(groupsPath)
      .then((items) => { if (active) setGroups(Array.isArray(items) ? items : []) })
      .catch(() => { if (active) setGroups([]) })
    return () => { active = false }
  }, [groupsPath])

  async function refreshGroups() {
    try {
      const items = await api<GroupOut[]>(groupsPath)
      setGroups(Array.isArray(items) ? items : [])
    } catch {
      // The action already succeeded; keep the current group view.
    }
  }

  useEffect(() => {
    let active = true
    if (!versionsPath) {
      setVersions([])
      return () => { active = false }
    }
    void api<VersionOut[]>(versionsPath)
      .then((items) => { if (active) setVersions(Array.isArray(items) ? items : []) })
      .catch(() => { if (active) setVersions([]) })
    return () => { active = false }
  }, [versionsPath])

  async function refreshVersions() {
    if (!versionsPath) return
    try {
      const items = await api<VersionOut[]>(versionsPath)
      setVersions(Array.isArray(items) ? items : [])
    } catch {
      // Keep the last good version list.
    }
  }

  useEffect(() => {
    let active = true
    if (!commentsPath) {
      setComments([])
      return () => { active = false }
    }
    void api<CommentOut[]>(commentsPath)
      .then((items) => { if (active) setComments(Array.isArray(items) ? items : []) })
      .catch(() => { if (active) setComments([]) })
    return () => { active = false }
  }, [commentsPath])

  async function refreshComments() {
    if (!commentsPath) return
    try {
      const items = await api<CommentOut[]>(commentsPath)
      setComments(Array.isArray(items) ? items : [])
    } catch {
      // Keep the last good thread.
    }
  }

  async function send(path: string, body?: string, okMessage?: string) {
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      await api<unknown>(path, {
        method: 'POST',
        ...(body === undefined ? {} : { body }),
      })
      if (okMessage) setNotice(okMessage)
      return true
    } catch (cause) {
      setError(messageOf(cause, 'That action could not be completed.'))
      return false
    } finally {
      setBusy(false)
    }
  }

  async function claim() {
    const done = await send(`${gigPath}/claim`, undefined, 'Your group now owns this gig.')
    if (done) await refreshGroups()
  }

  async function addVersion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!groupPath || !note.trim()) {
      setError('Claim the gig and write a change note before adding a version.')
      return
    }
    // VersionIn persists links only, so the opaque platform path is stored
    // there as well as the token list for the attachment-aware renderer.
    const attachmentLinks = draft.attachments.map((attachment) => attachment.url)
    const linksList = [...links.split('\n'), ...draft.links, ...attachmentLinks]
      .map((link) => link.trim())
      .filter(Boolean)
    const tokens = draft.attachments.map((attachment) => attachment.token)
    const done = await send(
      `${groupPath}/versions`,
      JSON.stringify({ note: note.trim(), links: linksList, attachments: tokens }),
      'Version added.',
    )
    if (done) {
      setNote('')
      setLinks('')
      setDraft(emptyAttachmentDraft())
      setPickerKey((key) => key + 1)
      await refreshVersions()
    }
  }

  async function submit() {
    const done = await send(`${groupPath}/submit`, undefined, 'Work submitted for review.')
    if (done) await refreshGroups()
  }

  async function review(decision: 'approve' | 'request-changes') {
    if (!groupPath) return
    const done = await send(
      `${groupPath}/${decision}`,
      JSON.stringify({ comment: reviewComment.trim() }),
      decision === 'approve' ? 'Gig approved.' : 'Changes requested.',
    )
    if (done) {
      if (decision === 'approve') setReviewComment('')
      await refreshGroups()
    }
  }

  async function postComment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!commentsPath || !commentDraft.trim()) return
    const done = await send(commentsPath, JSON.stringify({ body: commentDraft.trim() }))
    if (done) {
      setCommentDraft('')
      await refreshComments()
    }
  }

  return (
    <section>
      <Link to={ROUTES.gigs} className="font-display text-sm underline underline-offset-4 opacity-70">
        ← Back to gigs
      </Link>

      {error && <div className="mt-8 max-w-2xl"><Notice tone="vermilion">{error}</Notice></div>}
      {notice && <div className="mt-8 max-w-2xl"><Notice tone="mint">{notice}</Notice></div>}

      {!gig && !error && <p className="mt-12 text-sm opacity-60">Loading gig…</p>}

      {gig && (
        <>
          <div className="mt-8 flex flex-wrap items-start justify-between gap-6">
            <div>
              <Pill tone={gig.status === 'done' ? 'mint' : 'ink'}>{gig.status.replace(/_/g, ' ')}</Pill>
              <h1 className="mt-4 font-display text-5xl leading-[0.98] tracking-[-0.05em] md:text-6xl">
                {gig.title}
              </h1>
              <p className="mt-5 max-w-2xl text-base leading-relaxed opacity-70">{gig.brief}</p>
            </div>
            <Card accent="vermilion" className="p-5 text-center">
              <span className="qb-label">Points</span>
              <p className="mt-1 font-display text-4xl">{gig.points ?? 100}</p>
              <span className="mt-2 block text-xs opacity-60">Due {gig.deadline.slice(0, 10)}</span>
            </Card>
          </div>

          <div className="mt-14 grid gap-12 lg:grid-cols-[1.4fr_1fr]">
            <div>
              <h2 className="font-display text-3xl tracking-[-0.04em]">Group space</h2>
              {!group && (
                <Card className="mt-6 p-6">
                  <p className="text-sm opacity-70">No group has claimed this gig yet.</p>
                  <Button className="mt-5" disabled={busy} onClick={() => { void claim() }}>
                    Claim this gig
                  </Button>
                </Card>
              )}
              {group && (
                <Card accent="mint" className="mt-6 p-6">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <span className="qb-label">{group.name || 'Your group'}</span>
                    <Pill tone="mint">{group.status || 'active'}</Pill>
                  </div>
                  <p className="mt-3 text-sm opacity-70">Group space for {group.name || group.id}</p>
                  <Button className="mt-6" disabled={busy} onClick={() => { void submit() }}>
                    Submit work
                  </Button>
                </Card>
              )}

              <h3 className="mt-12 font-display text-2xl tracking-[-0.03em]">Versions</h3>
              {versions.length === 0 && <p className="mt-4 text-sm opacity-60">No versions yet.</p>}
              <div className="mt-4">
                {versions.map((version, index) => (
                  <Card key={version.id} className="mt-4 p-5">
                    <span className="qb-label">
                      Version {version.version ?? index + 1}
                    </span>
                    <p className="mt-2 text-sm leading-relaxed">{version.note}</p>
                    <AttachmentGallery attachments={version.attachments} links={version.links} />
                  </Card>
                ))}
              </div>

              <Card className="mt-8 p-6">
                <h3 className="font-display text-xl tracking-[-0.03em]">Add a version</h3>
                <form onSubmit={(event) => { void addVersion(event) }} className="mt-5 space-y-5">
                  <Field label="Change note" htmlFor="version-note">
                    <textarea
                      id="version-note"
                      rows={3}
                      value={note}
                      onChange={(event) => setNote(event.target.value)}
                      className="w-full border border-ink bg-paper px-4 py-3 font-body text-sm focus:border-vermilion focus:outline-none"
                      placeholder="What changed in this version?"
                    />
                  </Field>
                  <Field label="Links" htmlFor="version-links" hint="One link per line.">
                    <textarea
                      id="version-links"
                      rows={2}
                      value={links}
                      onChange={(event) => setLinks(event.target.value)}
                      className="w-full border border-ink bg-paper px-4 py-3 font-body text-sm focus:border-vermilion focus:outline-none"
                      placeholder="https://example.org/example"
                    />
                  </Field>
                  <AttachmentPicker
                    key={pickerKey}
                    value={draft}
                    onChange={setDraft}
                    categoryId={gig.category_id}
                    categoryName={categoryName}
                    teamId={gig.team_id}
                    disabled={busy || !group}
                  />
                  <Button type="submit" variant="quiet" disabled={busy || !group}>
                    Add version
                  </Button>
                </form>
              </Card>

              <h3 className="mt-12 font-display text-2xl tracking-[-0.03em]">Comments</h3>
              {group && (
                <div className="mt-4">
                  {comments.length === 0 && <p className="text-sm opacity-60">No comments yet.</p>}
                  {comments.map((comment, index) => (
                    <div key={comment.id ?? `${comment.body}-${index}`} className="qb-row">
                      <p className="text-sm">{comment.body}</p>
                      <span className="text-xs opacity-50">{comment.user_id}</span>
                    </div>
                  ))}
                  <form onSubmit={(event) => { void postComment(event) }} className="mt-5 space-y-4">
                    <Field label="Add a comment" htmlFor="group-comment">
                      <Input
                        id="group-comment"
                        value={commentDraft}
                        onChange={(event) => setCommentDraft(event.target.value)}
                        placeholder="Ask a question or leave feedback."
                      />
                    </Field>
                    <Button type="submit" variant="quiet" disabled={busy}>Post comment</Button>
                  </form>
                </div>
              )}
            </div>

            {showReviewControls && (
              <Card accent="vermilion" className="h-fit p-6">
                <h2 className="font-display text-2xl tracking-[-0.03em]">Review</h2>
                <p className="mt-2 text-xs opacity-60">
                  The server checks reviewer role and group membership on every action.
                </p>
                <Field label="Review comment" htmlFor="review-comment">
                  <textarea
                    id="review-comment"
                    rows={3}
                    value={reviewComment}
                    onChange={(event) => setReviewComment(event.target.value)}
                    className="w-full border border-ink bg-paper px-4 py-3 font-body text-sm focus:border-vermilion focus:outline-none"
                    placeholder="Write the decision note."
                  />
                </Field>
                <div className="mt-5 flex flex-wrap gap-3">
                  <Button disabled={busy || !group} onClick={() => { void review('approve') }}>
                    Approve
                  </Button>
                  <Button
                    variant="quiet"
                    disabled={busy || !group}
                    onClick={() => { void review('request-changes') }}
                  >
                    Request changes
                  </Button>
                </div>
              </Card>
            )}
          </div>
        </>
      )}
    </section>
  )
}
