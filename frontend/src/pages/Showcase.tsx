/** Approved work gallery and recipient certificates. No storage UI or file ids. */
import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { AttachmentOut, CertificateOut, ShowcaseEntry } from '../api/types'
import { AttachmentGallery } from '../components/AttachmentPicker'
import { Button, Card, Notice, Pill } from '../components/ui'
import { useTeam } from '../state/TeamContext'

function firstRecipient(entry: ShowcaseEntry): string | null {
  const people = [...(entry.recipients ?? []), ...(entry.contributors ?? [])]
  for (const person of people) {
    if (typeof person === 'string' && person) return person
    if (typeof person === 'object' && person.user_id) return person.user_id
  }
  return null
}

function oneCertificate(value: CertificateOut | CertificateOut[]): CertificateOut | null {
  return Array.isArray(value) ? value[0] ?? null : value ?? null
}

/** Showcase entries carry opaque attachment refs, never Drive identifiers. */
function showcaseAttachments(entry: ShowcaseEntry): AttachmentOut[] {
  const found: AttachmentOut[] = []
  for (const version of entry.versions ?? []) {
    for (const attachment of version.attachments ?? []) {
      if (attachment?.token && attachment.url) found.push(attachment)
    }
  }
  return [...(entry.attachments ?? []), ...found]
}

function showcaseLinks(entry: ShowcaseEntry): string[] {
  return [
    ...(entry.links ?? []),
    ...(entry.versions ?? []).flatMap((version) => version.links ?? []),
  ]
}

export default function Showcase() {
  const { team } = useTeam()
  const teamId = team?.team_id ?? ''
  const [entries, setEntries] = useState<ShowcaseEntry[]>([])
  const [certificate, setCertificate] = useState<CertificateOut | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let active = true
    void api<ShowcaseEntry[]>(`/api/showcase?team_id=${encodeURIComponent(teamId)}`)
      .then((items) => {
        if (!active) return
        setEntries(Array.isArray(items) ? items : [])
        setError(null)
      })
      .catch((cause) => {
        if (!active) return
        setEntries([])
        setError(cause instanceof Error ? cause.message : 'The showcase could not be loaded.')
      })
    return () => { active = false }
  }, [teamId])

  async function openCertificate(entry: ShowcaseEntry) {
    const userId = firstRecipient(entry)
    if (!userId) {
      setError('This entry has no named recipient to certify.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const path = `/api/certificates?team_id=${encodeURIComponent(teamId)}&user_id=${encodeURIComponent(userId)}`
      const result = await api<CertificateOut | CertificateOut[]>(path)
      setCertificate(oneCertificate(result))
    } catch (cause) {
      setCertificate(null)
      setError(cause instanceof Error ? cause.message : 'The certificate could not be loaded.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section>
      <p className="font-display text-sm opacity-60">Approved work</p>
      <h1 className="mt-3 font-display text-5xl leading-[0.98] tracking-[-0.05em] md:text-6xl">
        The showcase.
      </h1>
      <p className="mt-6 max-w-xl text-base leading-relaxed opacity-70">
        Finished, reviewed and published by the team. Every entry belongs to a real gig and its contributors.
      </p>

      {error && <div className="mt-8 max-w-2xl"><Notice tone="vermilion">{error}</Notice></div>}

      {certificate && (
        <Card accent="vermilion" className="mt-12 max-w-3xl p-8 md:p-12 print:border-0">
          <div className="flex flex-wrap items-center justify-between gap-4 print:hidden">
            <Pill tone="vermilion">Certificate preview</Pill>
            <Button variant="quiet" className="px-5 py-2" onClick={() => window.print()}>
              Print certificate
            </Button>
          </div>
          <div className="mt-10 border-y border-ink py-10 text-center">
            <p className="font-display text-sm tracking-[0.2em] opacity-60">QUESTBOARD</p>
            <h2 className="mt-4 font-display text-4xl tracking-[-0.04em]">
              Certificate of Achievement
            </h2>
            <p className="mt-8 text-sm opacity-60">Awarded to</p>
            <p className="mt-2 font-display text-3xl tracking-[-0.03em]">{certificate.name}</p>
            <p className="mt-8 text-sm leading-relaxed opacity-70">
              {certificate.points} points · Rank {certificate.rank}
            </p>
            <p className="mt-2 text-xs opacity-60">
              Issued {certificate.issued_at}{certificate.team_name ? ` · ${certificate.team_name}` : ''}
            </p>
          </div>
          <div className="mt-12 flex flex-wrap items-end justify-between gap-8 text-xs opacity-60">
            <span className="min-w-40 border-t border-ink pt-2">Signature</span>
            <span>{certificate.signed_by ?? 'Approved by the team'}</span>
          </div>
          <button
            type="button"
            onClick={() => setCertificate(null)}
            className="mt-8 font-display text-sm underline underline-offset-4 opacity-70 print:hidden"
          >
            Close certificate
          </button>
        </Card>
      )}

      <div className="mt-14 grid gap-6 md:grid-cols-2">
        {entries.length === 0 && !error && (
          <Notice>Nothing is published yet. Approved gigs will appear here.</Notice>
        )}
        {entries.map((entry, index) => (
          <Card key={entry.id ?? entry.gig_id ?? `${entry.title}-${index}`} accent="mint" className="p-6 md:p-8">
            <div className="flex items-start justify-between gap-4">
              <Pill tone="mint">{entry.category_name ?? entry.category_id ?? 'Team work'}</Pill>
              {entry.approved_at && <span className="text-xs opacity-50">{entry.approved_at.slice(0, 10)}</span>}
            </div>
            <h2 className="mt-8 font-display text-3xl tracking-[-0.04em]">{entry.title}</h2>
            {entry.brief && <p className="mt-4 text-sm leading-relaxed opacity-70">{entry.brief}</p>}
            <p className="mt-6 text-xs opacity-60">
              {entry.contributors?.length
                ? `Contributors: ${entry.contributors.length}`
                : 'Contributors: recorded on the gig'}
            </p>
            <AttachmentGallery
              attachments={showcaseAttachments(entry)}
              links={showcaseLinks(entry)}
              linkName="View work"
              className="mt-5 flex flex-wrap items-center gap-4"
            />
            {firstRecipient(entry) && (
              <div className="mt-7">
                <Button
                  variant="quiet"
                  className="px-5 py-2"
                  disabled={busy}
                  onClick={() => { void openCertificate(entry) }}
                >
                  View certificate
                </Button>
              </div>
            )}
          </Card>
        ))}
      </div>
    </section>
  )
}
