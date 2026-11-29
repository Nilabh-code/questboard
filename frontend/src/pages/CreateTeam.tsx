/** Create a team against the real API and reveal its join code once. */
import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import type { DriveConnectOut, TeamIn, TeamOut, TeamPreset } from '../api/types'
import { Button, Card, Field, Input, Notice, safeHex, Select } from '../components/ui'
import { navigateToExternal } from '../lib/navigation'
import { ROUTES } from '../lib/tokens'
import { useTeam } from '../state/TeamContext'

const presets: TeamPreset[] = ['School event', 'Club', 'Class', 'Competition']
const swatches = ['#E4572E', '#2A9D8F', '#101415', '#B0834B']

export default function CreateTeam() {
  const { setTeam } = useTeam()
  const [params] = useSearchParams()
  const [name, setName] = useState('')
  const [preset, setPreset] = useState<TeamPreset>('Club')
  const [colour, setColour] = useState('#E4572E')
  const [folder, setFolder] = useState('')
  const [connectNow, setConnectNow] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [driveError, setDriveError] = useState<string | null>(null)
  const [created, setCreated] = useState<TeamOut | null>(null)

  // The callback never carries identifiers, tokens or the OAuth reason text.
  const driveNotice = params.get('drive') === 'connected'
    ? 'Google Drive is connected. Team uploads will use your own Drive.'
    : params.has('drive')
      ? 'Google Drive could not be connected. You can reconnect from team settings later.'
      : null

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!name.trim()) {
      setError('Give your team a name first.')
      return
    }
    setBusy(true)
    setError(null)
    setDriveError(null)
    try {
      const draft: TeamIn = {
        name: name.trim(),
        preset,
        colour: safeHex(colour),
        ...(folder.trim() ? { drive_folder_id: folder.trim() } : {}),
      }
      const result = await api<TeamOut>('/api/teams', {
        method: 'POST',
        body: JSON.stringify(draft),
      })
      setTeam({
        team_id: result.team_id,
        name: result.name,
        code: result.code,
        preset,
        colour: safeHex(colour),
      })
      setCreated(result)

      if (connectNow) {
        try {
          const connection = await api<DriveConnectOut>(
            `/api/teams/${encodeURIComponent(result.team_id)}/drive/connect`,
            { method: 'POST' },
          )
          // Only the hand-off URL is consumed; it is never stored or rendered.
          if (connection.authorize_url) navigateToExternal(connection.authorize_url)
        } catch {
          setDriveError('Google Drive could not be connected. You can reconnect later.')
        }
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The team could not be created.')
    } finally {
      setBusy(false)
    }
  }

  if (created) {
    return (
      <section className="max-w-3xl">
        <p className="font-display text-sm opacity-60">Your team is ready</p>
        <h1 className="mt-3 font-display text-5xl leading-[0.98] tracking-[-0.05em] md:text-6xl">
          {created.name}.
        </h1>
        {driveNotice && (
          <div className="mt-6 max-w-xl">
            <Notice tone={params.get('drive') === 'connected' ? 'mint' : 'vermilion'}>
              {driveNotice}
            </Notice>
          </div>
        )}
        {driveError && <div className="mt-6 max-w-xl"><Notice tone="vermilion">{driveError}</Notice></div>}
        <p className="mt-6 max-w-xl text-base leading-relaxed opacity-70">
          You are the owner. Share this code with the people you want on the board — they will wait
          for your approval before they can see anything.
        </p>
        <Card accent="vermilion" className="mt-10 p-8">
          <span className="qb-label">Join code</span>
          <div className="qb-code mt-4 w-fit text-3xl">{created.code}</div>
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
        A team is just a name, a shape and a colour. You can invite people with a code the moment
        it exists.
      </p>

      {driveNotice && (
        <div className="mt-8 max-w-2xl">
          <Notice tone={params.get('drive') === 'connected' ? 'mint' : 'vermilion'}>
            {driveNotice}
          </Notice>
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

          <Field
            label="Google Drive folder (link or ID)"
            htmlFor="drive-folder"
            hint="Optional. Paste a folder link or its ID; the server stores it securely."
          >
            <Input
              id="drive-folder"
              value={folder}
              onChange={(event) => setFolder(event.target.value)}
              placeholder="Paste a folder link or ID"
            />
          </Field>

          <label htmlFor="drive-connect" className="flex items-center gap-3 text-sm">
            <input
              id="drive-connect"
              type="checkbox"
              checked={connectNow}
              onChange={(event) => setConnectNow(event.target.checked)}
              className="h-4 w-4 accent-[var(--vermilion)]"
            />
            Connect this Drive now
          </label>
        </div>

        <Card accent="mint" className="h-fit p-7 md:p-8">
          <span className="qb-label">What happens next</span>
          <ol className="mt-5 space-y-4 text-sm leading-relaxed">
            <li><span className="font-display">01</span> — your team and its categories are created.</li>
            <li><span className="font-display">02</span> — you receive a join code.</li>
            <li><span className="font-display">03</span> — if you chose to connect, Google asks you to approve access.</li>
            <li><span className="font-display">04</span> — you approve each new member.</li>
          </ol>
        </Card>

        <div className="space-y-5 md:col-span-2">
          {error && <Notice tone="vermilion">{error}</Notice>}
          {driveError && <Notice tone="vermilion">{driveError}</Notice>}
          <Button type="submit" variant="vermilion" disabled={busy}>
            {busy ? 'Creating…' : 'Create team'}
          </Button>
        </div>
      </form>
    </section>
  )
}
