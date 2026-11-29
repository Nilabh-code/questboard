/** Create a team with the creator's own Drive OAuth client, then link a folder. */
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import type {
  DriveConnectOut,
  DriveDefaultsOut,
  DriveStatusOut,
  TeamCreate,
  TeamOut,
  TeamPreset,
} from '../api/types'
import { Button, Card, Field, Input, Notice, safeHex, Select } from '../components/ui'
import { navigateToExternal } from '../lib/navigation'
import { ROUTES } from '../lib/tokens'
import { useTeam } from '../state/TeamContext'

const presets: TeamPreset[] = ['School event', 'Club', 'Class', 'Competition']
const swatches = ['#E4572E', '#2A9D8F', '#101415', '#B0834B']

const SETUP_HELP =
  'One-time setup: in Google Cloud, enable the Drive API, configure the OAuth consent screen, create a Web application OAuth client, add the callback URI below as an authorized redirect URI, then paste that client’s ID and secret here. Only the creator approves access.'

export default function CreateTeam() {
  const { team, setTeam } = useTeam()
  const [params] = useSearchParams()
  const [name, setName] = useState('')
  const [preset, setPreset] = useState<TeamPreset>('Club')
  const [colour, setColour] = useState('#E4572E')
  const [clientId, setClientId] = useState('')
  const [clientSecret, setClientSecret] = useState('')
  const [callbackUri, setCallbackUri] = useState('')
  const [copied, setCopied] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [driveError, setDriveError] = useState<string | null>(null)
  const [created, setCreated] = useState<TeamOut | null>(null)
  const [folderLink, setFolderLink] = useState('')
  const [linking, setLinking] = useState(false)
  const [folderMessage, setFolderMessage] = useState<string | null>(null)
  const [status, setStatus] = useState<DriveStatusOut | null>(null)

  const driveResult = params.get('drive')
  const driveConnected = driveResult === 'connected'
  // The callback is opaque: no reason text, team id or Drive identifier crosses it.
  const driveNotice = driveConnected
    ? 'Google Drive is connected. Link your team folder to finish.'
    : driveResult
      ? 'Google Drive could not be connected. Reconnect from team admin later.'
      : null

  const teamId = created?.team_id ?? team?.team_id ?? null
  const code = created?.code ?? team?.code ?? null

  useEffect(() => {
    void api<DriveDefaultsOut>('/api/drive/oauth/defaults')
      .then((defaults) => setCallbackUri(defaults.redirect_uri ?? ''))
      .catch(() => {})
  }, [])

  // The return from Google only says connected or error; reload the coarse status.
  useEffect(() => {
    if (!driveConnected) return
    void api<DriveStatusOut>('/api/drive/status')
      .then((current) => setStatus(current))
      .catch(() => {})
  }, [driveConnected])

  function copyCallbackUri() {
    if (!callbackUri) return
    try {
      void navigator.clipboard?.writeText(callbackUri)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      setCopied(false)
    }
  }

  async function startConnect(newTeamId: string): Promise<string | null> {
    try {
      const connection = await api<DriveConnectOut>('/api/drive/connect', {
        method: 'POST',
        body: JSON.stringify({ team_id: newTeamId }),
      })
      return connection.authorize_url ?? null
    } catch {
      setDriveError('Google Drive could not be connected. You can reconnect later.')
      return null
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!name.trim() || !clientId.trim() || !clientSecret.trim()) {
      setError('Add a team name, your OAuth client ID and your client secret.')
      return
    }
    setBusy(true)
    setError(null)
    setDriveError(null)
    try {
      const draft: TeamCreate = {
        name: name.trim(),
        preset,
        colour: safeHex(colour),
        drive_client_id: clientId.trim(),
        drive_client_secret: clientSecret,
      }
      const result = await api<TeamOut & { authorize_url?: string }>('/api/teams', {
        method: 'POST',
        body: JSON.stringify(draft),
      })
      // The secret is never kept in component state after the create call.
      setClientSecret('')
      setTeam({
        team_id: result.team_id,
        name: result.name,
        code: result.code,
        preset,
        colour: safeHex(colour),
      })
      setCreated(result)
      const authorizeUrl = result.authorize_url ?? await startConnect(result.team_id)
      if (authorizeUrl) navigateToExternal(authorizeUrl)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The team could not be created.')
    } finally {
      setBusy(false)
    }
  }

  async function linkFolder(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!teamId || !folderLink.trim()) return
    setLinking(true)
    setFolderMessage(null)
    try {
      await api(`/api/teams/${encodeURIComponent(teamId)}/drive/folder`, {
        method: 'POST',
        body: JSON.stringify({ drive_folder_url: folderLink.trim() }),
      })
      setFolderLink('')
      setFolderMessage('Drive folder linked. Team files now live there.')
      // Only coarse status is read back; no folder url or identifier is rendered.
      void api<DriveStatusOut>('/api/drive/status')
        .then((current) => setStatus(current))
        .catch(() => {})
    } catch (cause) {
      setDriveError(cause instanceof Error ? cause.message : 'The folder could not be linked.')
    } finally {
      setLinking(false)
    }
  }

  if (created || driveConnected) {
    return (
      <section className="max-w-3xl">
        <p className="font-display text-sm opacity-60">Your team is ready</p>
        <h1 className="mt-3 font-display text-5xl leading-[0.98] tracking-[-0.05em] md:text-6xl">
          {created?.name ?? team?.name ?? 'Team'}.
        </h1>
        {driveNotice && (
          <div className="mt-6 max-w-xl">
            <Notice tone={driveConnected ? 'mint' : 'vermilion'}>{driveNotice}</Notice>
          </div>
        )}
        {driveError && <div className="mt-6 max-w-xl"><Notice tone="vermilion">{driveError}</Notice></div>}

        {driveConnected && teamId && (
          <Card accent="mint" className="mt-8 p-7">
            <span className="qb-label">Last step</span>
            <form onSubmit={linkFolder} className="mt-5 space-y-4">
              <Field
                label="Team Drive folder link"
                htmlFor="drive-folder-link"
                hint="Paste a link to a folder in your own Drive."
              >
                <Input
                  id="drive-folder-link"
                  required
                  value={folderLink}
                  onChange={(event) => setFolderLink(event.target.value)}
                  placeholder="Paste a Drive folder link"
                />
              </Field>
              <Button type="submit" variant="vermilion" disabled={linking || busy}>
                {linking ? 'Linking…' : 'Link folder'}
              </Button>
              {status?.connected && <p className="text-sm text-mint">Drive connection confirmed.</p>}
              {folderMessage && <p className="text-sm text-mint">{folderMessage}</p>}
            </form>
          </Card>
        )}

        <p className="mt-6 max-w-xl text-base leading-relaxed opacity-70">
          You are the owner. Share this code with the people you want on the board — they will wait
          for your approval before they can see anything.
        </p>
        <Card accent="vermilion" className="mt-10 p-8">
          <span className="qb-label">Join code</span>
          <div className="qb-code mt-4 w-fit text-3xl">{code ?? '—'}</div>
          <p className="mt-4 text-sm opacity-60">Only owners and admins see this code.</p>
        </Card>
        <div className="mt-10 flex flex-wrap gap-4">
          <Link to={ROUTES.admin}>
            <Button variant="vermilion">Manage team</Button>
          </Link>
          <Link to={ROUTES.dashboard}>
            <Button variant="quiet">Back to overview</Button>
          </Link>
        </div>
      </section>
    )
  }

  return (
    <section className="max-w-5xl">
      <p className="font-display text-sm opacity-60">01 — a new board</p>
      <h1 className="mt-3 font-display text-5xl leading-[0.98] tracking-[-0.05em] md:text-7xl">
        Give the work a home.
      </h1>
      <p className="mt-6 max-w-xl text-base leading-relaxed opacity-70">
        A team needs a name and your own Google Drive OAuth client. You approve access once; members
        never need their own Drive credentials.
      </p>

      {driveNotice && (
        <div className="mt-8 max-w-2xl">
          <Notice tone="vermilion">{driveNotice}</Notice>
        </div>
      )}

      <form onSubmit={handleSubmit} className="mt-12 grid gap-10 md:grid-cols-[1.2fr_0.8fr]">
        <div className="space-y-7">
          <Field label="Team name" htmlFor="team-name" hint="The name everyone will see on the board.">
            <Input
              id="team-name"
              required
              maxLength={80}
              placeholder="Example: Riverbend Debate"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </Field>

          <Field label="What kind of team?" htmlFor="team-preset">
            <Select
              id="team-preset"
              value={preset}
              onChange={(event) => setPreset(event.target.value as TeamPreset)}
            >
              {presets.map((option) => (
                <option key={option} value={option}>{option}</option>
              ))}
            </Select>
          </Field>

          <fieldset>
            <legend className="qb-label">Team colour</legend>
            <div className="mt-3 flex flex-wrap items-center gap-3">
              {swatches.map((option) => (
                <button
                  key={option}
                  type="button"
                  aria-label={`Use colour ${option}`}
                  aria-pressed={colour.toLowerCase() === option.toLowerCase()}
                  onClick={() => setColour(option)}
                  className="h-10 w-10 border border-ink transition-transform hover:scale-105"
                  style={{ backgroundColor: option, outlineOffset: 3 }}
                />
              ))}
              <label className="ml-2 flex items-center gap-3 text-sm">
                <span className="opacity-60">Custom</span>
                <input
                  type="color"
                  aria-label="Custom team colour"
                  value={safeHex(colour)}
                  onChange={(event) => setColour(event.target.value)}
                  className="h-10 w-14 cursor-pointer border border-ink bg-paper p-1"
                />
              </label>
            </div>
          </fieldset>

          <Field label="Google OAuth client ID" htmlFor="drive-client-id">
            <Input
              id="drive-client-id"
              required
              value={clientId}
              onChange={(event) => setClientId(event.target.value)}
              placeholder="Your OAuth client ID"
            />
          </Field>

          <Field label="Google OAuth client secret" htmlFor="drive-client-secret">
            <Input
              id="drive-client-secret"
              required
              type="password"
              autoComplete="off"
              value={clientSecret}
              onChange={(event) => setClientSecret(event.target.value)}
              placeholder="Your OAuth client secret"
            />
          </Field>

          <div className="border border-ink p-5">
            <span className="qb-label">Callback URI</span>
            <p className="mt-3 text-sm opacity-70">
              Add this exact URI as an authorized redirect URI in your OAuth client.
            </p>
            <code className="mt-3 block break-all font-mono text-xs">
              {callbackUri || 'Loading callback URI…'}
            </code>
            <Button type="button" variant="quiet" onClick={copyCallbackUri} className="mt-4 px-5 py-2">
              {copied ? 'Copied' : 'Copy callback URI'}
            </Button>
            <p className="mt-4 text-xs opacity-60">{SETUP_HELP}</p>
          </div>
        </div>

        <Card accent="mint" className="h-fit p-7 md:p-8">
          <span className="qb-label">What happens next</span>
          <ol className="mt-5 space-y-4 text-sm leading-relaxed">
            <li><span className="font-display">01</span> — your team and its categories are created.</li>
            <li><span className="font-display">02</span> — Google asks you to approve Drive access.</li>
            <li><span className="font-display">03</span> — you paste a folder link to finish setup.</li>
            <li><span className="font-display">04</span> — you approve each new member.</li>
          </ol>
        </Card>

        <div className="space-y-5 md:col-span-2">
          {error && <Notice tone="vermilion">{error}</Notice>}
          {driveError && <Notice tone="vermilion">{driveError}</Notice>}
          <Button type="submit" variant="vermilion" disabled={busy}>
            {busy ? 'Creating…' : 'Create team & connect Drive'}
          </Button>
        </div>
      </form>
    </section>
  )
}
