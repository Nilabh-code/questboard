/** The team's published volunteer guide. Only opaque proxy paths reach the DOM. */
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api/client'
import type { AttachmentOut, GuideStatusOut } from '../api/types'
import { opaqueToken } from '../components/AttachmentPicker'
import { Button, Card, Field, Notice, Pill } from '../components/ui'
import { withBase } from '../lib/basePath'

const TOKEN_SHAPE = /^[A-Za-z0-9._~-]+$/

function linkFor(path: string): string {
  const baseUrl = String(import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')
  return baseUrl ? `${baseUrl}${path}` : withBase(path)
}

/** Accept only a token that can appear inside /api/attachments/<token>. */
function guidePath(document: AttachmentOut | null): string | null {
  if (!document) return null
  const fromUrl = opaqueToken(document.url)
  const token = fromUrl ?? document.token
  if (!token || !TOKEN_SHAPE.test(token)) return null
  // A non-opaque url is never trusted, even if it carries a token-looking part.
  if (document.url && !fromUrl) return null
  return `/api/attachments/${encodeURIComponent(token)}`
}

export default function Guide() {
  const [status, setStatus] = useState<GuideStatusOut | null>(null)
  const [document, setDocument] = useState<AttachmentOut | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  async function load() {
    const [nextStatus, nextDocument] = await Promise.all([
      api<GuideStatusOut>('/api/guide/status').catch(() => null),
      api<AttachmentOut>('/api/guide').catch(() => null),
    ])
    setStatus(nextStatus)
    setDocument(nextDocument)
  }

  useEffect(() => { void load() }, [])

  async function publish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!file) return
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const body = new FormData()
      body.append('file', file)
      const result = await api<AttachmentOut>('/api/guide/publish', { method: 'POST', body })
      setDocument(result)
      setNotice('The volunteer guide is now published.')
      await load()
    } catch {
      setError('The guide could not be published. Check the file and try again.')
    } finally {
      setBusy(false)
    }
  }

  // Server status is authoritative; no client-derived power opens the form,
  // and a pending status keeps it closed.
  const canPublish = Boolean(status?.can_publish)
  const published = Boolean(status?.published)
  const href = published ? guidePath(document) : null

  return (
    <section className="max-w-4xl">
      <p className="font-display text-sm opacity-60">Reference</p>
      <div className="mt-3 flex flex-wrap items-center gap-6">
        <h1 className="font-display text-5xl leading-[0.98] tracking-[-0.05em] md:text-6xl">
          Volunteer guide.
        </h1>
        <Pill tone={published ? 'mint' : 'ink'}>
          {status ? (published ? 'Published' : 'Not published') : 'Checking…'}
        </Pill>
      </div>
      <p className="mt-6 max-w-xl text-base leading-relaxed opacity-70">
        Everything a volunteer needs to join a team, claim work and get it reviewed.
      </p>

      {error && <div className="mt-8 max-w-2xl"><Notice tone="vermilion">{error}</Notice></div>}
      {notice && <div className="mt-8 max-w-2xl"><Notice tone="mint">{notice}</Notice></div>}

      <Card accent="mint" className="mt-12 p-7 md:p-9">
        {!status && <p className="text-sm opacity-70">Checking guide availability…</p>}
        {status && !published && (
          <p className="text-sm opacity-70">The volunteer guide has not been published yet.</p>
        )}
        {status && published && !href && (
          <p className="text-sm opacity-70">The guide is published but not available right now.</p>
        )}
        {href && (
          <>
            <span className="qb-label">{document?.name ?? 'Guide'}</span>
            <h2 className="mt-4 font-display text-3xl tracking-[-0.04em]">Read the guide</h2>
            <p className="mt-3 text-sm opacity-70">Open the published file through Questboard.</p>
            <a
              href={linkFor(href)}
              className="mt-7 inline-block font-display text-sm underline underline-offset-4 hover:text-vermilion"
            >
              Open the volunteer guide
            </a>
          </>
        )}
      </Card>

      {canPublish && (
        <Card accent="vermilion" className="mt-10 p-7 md:p-9">
          <h2 className="font-display text-2xl tracking-[-0.03em]">Publish a guide</h2>
          <p className="mt-2 text-sm opacity-70">Replace the guide with a new file for your team.</p>
          <form onSubmit={(event) => { void publish(event) }} className="mt-6 max-w-md space-y-5">
            <Field label="Guide file" htmlFor="guide-file">
              <input
                id="guide-file"
                type="file"
                onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                className="w-full border border-ink bg-paper px-4 py-3 font-body text-sm"
              />
            </Field>
            <Button type="submit" variant="vermilion" disabled={busy || !file}>
              {busy ? 'Publishing…' : 'Publish guide'}
            </Button>
          </form>
        </Card>
      )}
    </section>
  )
}
