/**
 * Category-aware attachment picker. Files are uploaded through the opaque
 * platform endpoint; the browser only ever holds a token and a platform path.
 * No Drive URL, file id, folder id or share dialog is rendered or stored here.
 */
import { useMemo, useState } from 'react'
import type { ChangeEvent } from 'react'
import type { AttachmentDraft, AttachmentOut } from '../api/types'
import { withBase } from '../lib/basePath'
import { getDemoToken, isDemoMode } from '../lib/demo'
import { Button, Field, Input, Notice } from './ui'

export type { AttachmentDraft, AttachmentOut } from '../api/types'

const OPAQUE_PATH = /^\/api\/attachments\/([^/?#]+)$/
const META_STORAGE_KEY = 'questboard.attachment.meta'
const metaCache = new Map<string, AttachmentOut>()

try {
  const stored = window.sessionStorage.getItem(META_STORAGE_KEY)
  if (stored) {
    const parsed: unknown = JSON.parse(stored)
    if (parsed && typeof parsed === 'object') {
      for (const [token, value] of Object.entries(parsed)) {
        if (value && typeof value === 'object') metaCache.set(token, value as AttachmentOut)
      }
    }
  }
} catch {
  // Session metadata is an enhancement only; uploads still work without it.
}

function rememberAttachment(meta: AttachmentOut): void {
  metaCache.set(meta.token, meta)
  try {
    window.sessionStorage.setItem(META_STORAGE_KEY, JSON.stringify(Object.fromEntries(metaCache)))
  } catch {
    // Ignore quota/private-mode failures.
  }
}

function lookupMeta(token: string): AttachmentOut | null {
  return metaCache.get(token) ?? null
}

/** Build the only URL shape a student is ever allowed to see. */
function opaqueUrl(token: string): string {
  return `/api/attachments/${encodeURIComponent(token)}`
}

/** Extract a token from a platform path; never accept an external URL. */
export function opaqueToken(value: string | null | undefined): string | null {
  if (!value) return null
  const path = value.replace(/^\/questboard(?=\/api\/attachments\/)/, '')
  const match = OPAQUE_PATH.exec(path)
  if (!match) return null
  try {
    const token = decodeURIComponent(match[1])
    return token && !/[/?#]/.test(token) ? token : null
  } catch {
    return null
  }
}

export function isOpaqueAttachmentUrl(value: string | null | undefined): boolean {
  return opaqueToken(value) !== null
}

function mediaUrl(path: string): string {
  const baseUrl = String(import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')
  return baseUrl ? `${baseUrl}${path}` : withBase(path)
}

async function bearerToken(): Promise<string | undefined> {
  if (isDemoMode()) return getDemoToken() ?? undefined
  try {
    const { supabase } = await import('../lib/supabase')
    const { data } = await supabase.auth.getSession()
    return data.session?.access_token ?? undefined
  } catch {
    return undefined
  }
}

function messageOf(cause: unknown, fallback: string): string {
  return cause instanceof Error ? cause.message : fallback
}

export type AttachmentCategory = 'visual' | 'coder' | 'general'

/** Prefer the human category name; ids are only a fallback for older rows. */
export function attachmentCategory(id?: string | null, name?: string | null): AttachmentCategory {
  const text = (name?.trim() ? name : id ?? '').toLowerCase()
  if (/art|craft|graphic|design|photo|visual|image|poster|grad/.test(text)) return 'visual'
  if (/cod|tech|develop|program|software|hack|git|engineer/.test(text)) return 'coder'
  return 'general'
}

/** A single image or video rendered from an opaque platform path only. */
export function AttachmentMedia({
  attachment,
  className,
}: {
  attachment: AttachmentOut | string
  className?: string
}) {
  const [failed, setFailed] = useState(false)
  const path = typeof attachment === 'string' ? attachment : attachment.url
  const token = opaqueToken(path)
  if (!token) return null
  const meta = typeof attachment === 'string' ? lookupMeta(token) : attachment
  const src = mediaUrl(opaqueUrl(token))
  const label = meta?.name || 'Attachment'
  if (failed) {
    return (
      <a
        href={src}
        target="_blank"
        rel="noreferrer"
        className="font-display text-xs underline underline-offset-4 hover:text-vermilion"
      >
        {label}
      </a>
    )
  }
  if (meta?.mime_type?.startsWith('video/')) {
    return <video controls preload="metadata" src={src} aria-label={label} className={className} />
  }
  return <img src={src} alt={label} className={className} onError={() => setFailed(true)} />
}

/**
 * Shared renderer for version cards and the showcase gallery. Opaque links
 * become media; ordinary links stay ordinary links. Unknown external hosts,
 * including file-sharing hosts, are never rendered.
 */
export function AttachmentGallery({
  attachments = [],
  links = [],
  className,
  linkName = 'Open version link',
}: {
  attachments?: AttachmentOut[]
  links?: string[]
  className?: string
  linkName?: string
}) {
  const media: AttachmentOut[] = []
  const plainLinks: string[] = []
  const seen = new Set<string>()

  for (const attachment of attachments) {
    const token = opaqueToken(attachment.url)
    if (!token || seen.has(token)) continue
    seen.add(token)
    media.push({ ...attachment, token, url: opaqueUrl(token) })
  }
  for (const link of links) {
    const token = opaqueToken(link)
    if (token) {
      if (seen.has(token)) continue
      seen.add(token)
      const known = lookupMeta(token)
      media.push({
        token,
        name: known?.name ?? 'Attachment',
        mime_type: known?.mime_type ?? '',
        url: opaqueUrl(token),
      })
    } else if (/^https?:\/\//i.test(link)) {
      plainLinks.push(link)
    }
  }

  if (media.length === 0 && plainLinks.length === 0) return null
  return (
    <div className={className ?? 'mt-4 flex flex-wrap items-center gap-4'}>
      {media.map((attachment) => (
        <AttachmentMedia
          key={attachment.token}
          attachment={attachment}
          className="max-h-64 max-w-full border border-ink object-contain"
        />
      ))}
      {plainLinks.map((link) => (
        <a
          key={link}
          href={link}
          target="_blank"
          rel="noreferrer"
          className="font-display text-xs underline underline-offset-4 hover:text-vermilion"
        >
          {linkName}
        </a>
      ))}
    </div>
  )
}

type PickerProps = {
  value: AttachmentDraft
  onChange: (next: AttachmentDraft) => void
  categoryId?: string | null
  categoryName?: string | null
  teamId?: string
  disabled?: boolean
}

const fileControlClass =
  'w-full border border-ink bg-paper px-3 py-2 font-body text-xs file:mr-3 file:font-display file:text-xs focus:border-vermilion focus:outline-none'

/** Upload a file and keep only the opaque reference returned by the API. */
async function uploadOne(file: File, teamId?: string): Promise<AttachmentOut> {
  const form = new FormData()
  form.append('file', file, file.name)
  if (teamId) form.append('team_id', teamId)
  const headers = new Headers()
  const token = await bearerToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const baseUrl = String(import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')
  const endpoint = baseUrl ? `${baseUrl}/api/attachments` : withBase('/api/attachments')
  const response = await fetch(endpoint, { method: 'POST', body: form, headers })
  const text = await response.text()
  let payload: unknown = null
  try {
    payload = text ? JSON.parse(text) : null
  } catch {
    payload = null
  }
  if (!response.ok) throw new Error(`Upload failed (${response.status}).`)
  if (!payload || typeof payload !== 'object') throw new Error('The upload returned no attachment.')
  const record = payload as Record<string, unknown>
  const issued = typeof record.token === 'string' ? record.token.trim() : ''
  if (!issued || !/^[A-Za-z0-9._~-]+$/.test(issued)) {
    throw new Error('The upload returned an invalid attachment reference.')
  }
  // Deliberately ignore `url` from the response: only a platform path is
  // trusted for rendering, even if a server response leaks an external URL.
  return {
    token: issued,
    name: typeof record.name === 'string' ? record.name : file.name,
    mime_type: typeof record.mime_type === 'string' ? record.mime_type : file.type || 'application/octet-stream',
    url: opaqueUrl(issued),
  }
}

export default function AttachmentPicker({
  value,
  onChange,
  categoryId,
  categoryName,
  teamId,
  disabled = false,
}: PickerProps) {
  const [linkText, setLinkText] = useState('')
  const [githubText, setGithubText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const kind = useMemo(() => attachmentCategory(categoryId, categoryName), [categoryId, categoryName])
  const committed = value.links ?? []
  const picked = value.attachments ?? []

  function emitLinks(nextCommitted: string[], pending: string[]) {
    const links = [...nextCommitted, ...pending.map((item) => item.trim()).filter(Boolean)]
    onChange({
      links: links.filter((link, index) => links.indexOf(link) === index),
      attachments: picked,
    })
  }

  function changeLink(text: string) {
    setLinkText(text)
    emitLinks(committed, [text, githubText])
  }

  function changeGithub(text: string) {
    setGithubText(text)
    emitLinks(committed, [linkText, text])
  }

  function commitLink(field: 'link' | 'github') {
    const text = (field === 'link' ? linkText : githubText).trim()
    if (!text) return
    const nextCommitted = [...committed, text].filter((link, index, all) => all.indexOf(link) === index)
    emitLinks(nextCommitted, [
      field === 'link' ? '' : linkText,
      field === 'github' ? '' : githubText,
    ])
    if (field === 'link') setLinkText('')
    else setGithubText('')
  }

  async function handleFiles(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? [])
    // Reset so choosing the same file twice still fires a change event.
    event.target.value = ''
    if (files.length === 0 || disabled) return
    setBusy(true)
    setError(null)
    try {
      const uploaded: AttachmentOut[] = []
      for (const file of files) uploaded.push(await uploadOne(file, teamId))
      uploaded.forEach(rememberAttachment)
      onChange({ links: committed, attachments: [...picked, ...uploaded] })
    } catch (cause) {
      setError(messageOf(cause, 'That file could not be added.'))
    } finally {
      setBusy(false)
    }
  }

  function remove(token: string) {
    onChange({ links: committed, attachments: picked.filter((item) => item.token !== token) })
  }

  return (
    <div className="mt-6 border-t border-ink pt-6">
      <p className="qb-label">Attachments</p>
      <p className="mt-2 text-xs opacity-60">
        Add links, photos, screenshots or files. Uploads are stored privately and shared by platform link only.
      </p>

      <div className="mt-5 space-y-5">
        {kind === 'coder' && (
          <Field label="GitHub repository URL" htmlFor="attachment-github" hint="A repository, commit or pull request link.">
            <Input
              id="attachment-github"
              type="url"
              inputMode="url"
              value={githubText}
              disabled={disabled}
              onChange={(event) => changeGithub(event.target.value)}
              placeholder="https://github.com/team/repo"
            />
          </Field>
        )}

        <Field label="Add a link" htmlFor="attachment-link" hint="A demo, video, photo or screenshot link — one link per add.">
          <Input
            id="attachment-link"
            type="url"
            inputMode="url"
            value={linkText}
            disabled={disabled}
            onChange={(event) => changeLink(event.target.value)}
            placeholder="https://example.org/demo"
          />
        </Field>
        <Button
          type="button"
          variant="quiet"
          className="px-4 py-2"
          disabled={disabled || !linkText.trim()}
          onClick={() => commitLink('link')}
        >
          Add link
        </Button>

        {kind === 'visual' && (
          <div className="grid gap-5 sm:grid-cols-2">
            <Field label="Add from gallery" htmlFor="attachment-gallery" hint="Choose an image from your device.">
              <input
                id="attachment-gallery"
                type="file"
                accept="image/*"
                multiple
                disabled={disabled || busy}
                onChange={(event) => { void handleFiles(event) }}
                className={fileControlClass}
              />
            </Field>
            <Field label="Open camera" htmlFor="attachment-camera" hint="Take a picture right now.">
              <input
                id="attachment-camera"
                type="file"
                accept="image/*"
                capture="environment"
                disabled={disabled || busy}
                onChange={(event) => { void handleFiles(event) }}
                className={fileControlClass}
              />
            </Field>
          </div>
        )}

        <div className="grid gap-5 sm:grid-cols-3">
          <Field label="Add an image" htmlFor="attachment-image" hint="Photo, screenshot or drawing.">
            <input
              id="attachment-image"
              type="file"
              accept="image/*"
              multiple
              disabled={disabled || busy}
              onChange={(event) => { void handleFiles(event) }}
              className={fileControlClass}
            />
          </Field>
          <Field label="Add a video" htmlFor="attachment-video" hint="A recorded demo.">
            <input
              id="attachment-video"
              type="file"
              accept="video/*"
              multiple
              disabled={disabled || busy}
              onChange={(event) => { void handleFiles(event) }}
              className={fileControlClass}
            />
          </Field>
          <Field label="Add a file" htmlFor="attachment-file" hint="Any other document or asset.">
            <input
              id="attachment-file"
              type="file"
              multiple
              disabled={disabled || busy}
              onChange={(event) => { void handleFiles(event) }}
              className={fileControlClass}
            />
          </Field>
        </div>

        {busy && <p className="text-xs opacity-60">Uploading…</p>}
        {error && <Notice tone="vermilion">{error}</Notice>}

        {picked.length > 0 && (
          <div className="flex flex-wrap gap-3">
            {picked.map((attachment) => (
              <div key={attachment.token} className="flex flex-col gap-2 border border-ink p-2">
                <AttachmentMedia attachment={attachment} className="max-h-24 max-w-40 object-contain" />
                <span className="max-w-40 truncate text-xs">{attachment.name}</span>
                <button
                  type="button"
                  onClick={() => remove(attachment.token)}
                  aria-label={`Remove ${attachment.name}`}
                  className="font-display text-xs underline underline-offset-4 opacity-70 hover:text-vermilion"
                >
                  Remove
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

/** Stable empty value for parents that reset the picker after a submission. */
export function emptyAttachmentDraft(): AttachmentDraft {
  return { links: [], attachments: [] }
}
