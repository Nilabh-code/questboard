/** Team administration: members, roles, categories and the join code. */
import { useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { Navigate } from 'react-router-dom'
import { api } from '../api/client'
import type { CategoryOut, DriveConnectOut, DriveStatusOut, MemberOut, RoleIn, RoleOut } from '../api/types'
import { Button, Card, Field, Input, Notice, RoleChip, safeHex } from '../components/ui'
import { navigateToExternal } from '../lib/navigation'
import { ROUTES } from '../lib/tokens'
import { useTeam } from '../state/TeamContext'

type Tab = 'Members' | 'Roles' | 'Categories'
const tabs: Tab[] = ['Members', 'Roles', 'Categories']
const powers = ['manage_members', 'manage_roles', 'post_gig', 'post_quest', 'review_submissions']
const emptyDraft: RoleIn = { name: '', colour: '#2A9D8F', icon: 'shield', powers: [], category_ids: [] }

export default function Admin() {
  const { team, canManage, canManageMembers, setTeam } = useTeam()
  const allowed = canManageMembers ?? canManage ?? false
  const teamId = team?.team_id ?? ''
  const [tab, setTab] = useState<Tab>('Members')
  const [members, setMembers] = useState<MemberOut[]>([])
  const [roles, setRoles] = useState<RoleOut[]>([])
  const [categories, setCategories] = useState<CategoryOut[]>([])
  const [chosenRoles, setChosenRoles] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [creatingRole, setCreatingRole] = useState(false)
  const [editingRole, setEditingRole] = useState<string | null>(null)
  const [rotated, setRotated] = useState<string | null>(null)
  const [driveStatus, setDriveStatus] = useState<DriveStatusOut | null>(null)

  useEffect(() => {
    let active = true
    if (!allowed || !teamId) return () => { active = false }
    void api<MemberOut[]>(`/api/teams/${teamId}/members`)
      .then((rows) => { if (active) setMembers(rows) })
      .catch(() => { if (active) setMembers([]) })
    void api<RoleOut[]>(`/api/teams/${teamId}/roles`)
      .then((rows) => { if (active) setRoles(rows) })
      .catch(() => { if (active) setRoles([]) })
    void api<CategoryOut[]>(`/api/teams/${teamId}/categories`)
      .then((rows) => { if (active) setCategories(rows) })
      .catch(() => { if (active) setCategories([]) })
    // Only the coarse connection state crosses to the browser.
    void api<DriveStatusOut>('/api/drive/status')
      .then((current) => { if (active) setDriveStatus(current) })
      .catch(() => { if (active) setDriveStatus(null) })
    return () => { active = false }
  }, [teamId, allowed])

  async function reconnectDrive() {
    setBusy(true)
    setError(null)
    try {
      const result = await api<DriveConnectOut>('/api/drive/connect', {
        method: 'POST',
        body: JSON.stringify({ team_id: teamId }),
      })
      if (result.authorize_url) navigateToExternal(result.authorize_url)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The Drive reconnect could not start.')
    } finally {
      setBusy(false)
    }
  }

  const roleNames = useMemo(
    () => Object.fromEntries(roles.map((role) => [role.role_id, role])),
    [roles],
  )
  const roleName = (id: string | null) => (id ? roleNames[id]?.name ?? 'Unassigned' : 'Unassigned')

  async function approve(member: MemberOut) {
    const roleId = chosenRoles[member.user_id] ?? roles[0]?.role_id
    if (!roleId) return
    setBusy(true)
    setError(null)
    try {
      await api(`/api/teams/${teamId}/members/${member.user_id}/approve`, {
        method: 'POST',
        body: JSON.stringify({ role_id: roleId }),
      })
      setMembers((rows) => rows.map((row) =>
        row.user_id === member.user_id ? { ...row, status: 'active', role_id: roleId } : row))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Approval failed.')
    } finally {
      setBusy(false)
    }
  }

  async function saveRole(draft: RoleIn, roleId?: string) {
    setBusy(true)
    setError(null)
    try {
      if (roleId) {
        const updated = await api<RoleOut>(`/api/teams/${teamId}/roles/${roleId}`, {
          method: 'PATCH',
          body: JSON.stringify(draft),
        })
        setRoles((rows) => rows.map((row) => (row.role_id === roleId ? updated : row)))
        setEditingRole(null)
      } else {
        const created = await api<RoleOut>(`/api/teams/${teamId}/roles`, {
          method: 'POST',
          body: JSON.stringify(draft),
        })
        setRoles((rows) => [...rows, created])
        setCreatingRole(false)
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The role could not be saved.')
    } finally {
      setBusy(false)
    }
  }

  async function rotateCode() {
    if (!team) return
    setBusy(true)
    setError(null)
    try {
      const result = await api<{ code: string }>(`/api/teams/${team.team_id}/codes/rotate`, {
        method: 'POST',
      })
      setTeam({ ...team, code: result.code })
      setRotated(result.code)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The code could not be rotated.')
    } finally {
      setBusy(false)
    }
  }

  const pending = members.filter((member) => member.status !== 'active')
  const active = members.filter((member) => member.status === 'active')

  // Non-managers are redirected before any member projection is rendered.
  if (!allowed) return <Navigate to={ROUTES.dashboard} replace />

  return (
    <section>
      <p className="font-display text-sm opacity-60">Team administration</p>
      <h1 className="mt-3 font-display text-5xl leading-[0.98] tracking-[-0.05em] md:text-6xl">
        Keep the board honest.
      </h1>
      <p className="mt-6 max-w-xl text-base leading-relaxed opacity-70">
        Approve people, define what each role can do, and see the categories already on the board.
      </p>

      {error && <div className="mt-8 max-w-xl"><Notice tone="vermilion">{error}</Notice></div>}

      {allowed && team && (
        <div className="mt-10 flex flex-wrap items-end gap-6 border border-ink p-6">
          <div>
            <span className="qb-label">Join code</span>
            <div className="qb-code mt-2">{team.code ?? '—'}</div>
          </div>
          <Button variant="quiet" onClick={() => { void rotateCode() }} disabled={busy}>
            Rotate code
          </Button>
          {rotated && <span className="text-sm text-mint">New code issued.</span>}
        </div>
      )}

      {allowed && team && (
        <Card accent="mint" className="mt-6 p-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <span className="qb-label">Google Drive</span>
              <p className="mt-2 text-sm opacity-70">
                {driveStatus === null
                  ? 'Checking Drive status…'
                  : driveStatus.connected
                    ? 'Connected — team files use your Drive.'
                    : 'Not connected — reconnect to restore Drive storage.'}
              </p>
            </div>
            {driveStatus && !driveStatus.connected && (
              <Button variant="quiet" onClick={() => { void reconnectDrive() }} disabled={busy}>
                Reconnect Drive
              </Button>
            )}
          </div>
        </Card>
      )}

      <div role="tablist" aria-label="Admin sections" className="mt-12 flex gap-8 border-b border-ink">
        {tabs.map((item) => (
          <button
            key={item}
            type="button"
            role="tab"
            aria-selected={tab === item}
            onClick={() => setTab(item)}
            className="qb-tab"
          >
            {item}
            <span className="ml-2 text-xs opacity-50">
              {item === 'Members' ? members.length : item === 'Roles' ? roles.length : categories.length}
            </span>
          </button>
        ))}
      </div>

      {tab === 'Members' && (
        <div className="mt-10 grid gap-12 lg:grid-cols-2">
          <div>
            <div className="flex items-baseline justify-between gap-4">
              <h2 className="font-display text-3xl tracking-[-0.04em]">Pending</h2>
              <span className="font-display text-sm opacity-50">{pending.length} waiting</span>
            </div>
            <div className="mt-5">
              {pending.length === 0 && <p className="text-sm opacity-60">No one is waiting for approval.</p>}
              {pending.map((member) => (
                <div key={member.user_id} className="qb-row md:grid-cols-[1fr_auto_auto]">
                  <div>
                    <p className="font-display text-base">{member.name || member.email || member.user_id}</p>
                    <p className="text-xs opacity-60">{member.email || member.user_id} · awaiting a role</p>
                  </div>
                  <select
                    aria-label={`Role for ${member.name || member.email || member.user_id}`}
                    value={chosenRoles[member.user_id] ?? roles[0]?.role_id ?? ''}
                    onChange={(event) => setChosenRoles((prev) => ({ ...prev, [member.user_id]: event.target.value }))}
                    className="border border-ink bg-paper px-3 py-2 font-body text-sm"
                  >
                    {roles.length === 0 && <option value="">No roles yet</option>}
                    {roles.map((role) => (
                      <option key={role.role_id} value={role.role_id}>{role.name}</option>
                    ))}
                  </select>
                  <Button
                    onClick={() => { void approve(member) }}
                    disabled={busy || roles.length === 0}
                    title={roles.length === 0 ? 'Create a role before approving members' : undefined}
                    className="px-5 py-2"
                  >
                    Approve
                  </Button>
                </div>
              ))}
            </div>
          </div>

          <div>
            <div className="flex items-baseline justify-between gap-4">
              <h2 className="font-display text-3xl tracking-[-0.04em]">Active</h2>
              <span className="font-display text-sm opacity-50">{active.length} on the board</span>
            </div>
            <div className="mt-5">
              {active.length === 0 && <p className="text-sm opacity-60">No approved members yet.</p>}
              {active.map((member) => (
                <div key={member.user_id} className="qb-row md:grid-cols-[1fr_auto]">
                  <div>
                    <p className="font-display text-base">{member.name || member.email || member.user_id}</p>
                    <p className="text-xs opacity-60">{member.email || member.user_id}</p>
                  </div>
                  <RoleChip
                    name={roleName(member.role_id)}
                    colour={member.role_id ? roleNames[member.role_id]?.colour : undefined}
                  />
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === 'Roles' && (
        <div className="mt-10 max-w-4xl">
          <div className="flex items-center justify-between gap-4">
            <p className="text-sm opacity-70">Colour, powers and category access for each role.</p>
            <Button variant="quiet" onClick={() => setCreatingRole((open) => !open)} className="px-5 py-2">
              {creatingRole ? 'Close form' : 'Add a role'}
            </Button>
          </div>

          {creatingRole && (
            <Card accent="mint" className="mt-6 p-6">
              <RoleForm
                categories={categories}
                busy={busy}
                onSubmit={(draft) => saveRole(draft)}
              />
            </Card>
          )}

          <div className="mt-8">
            {roles.length === 0 && <p className="text-sm opacity-60">No roles have been defined yet.</p>}
            {roles.map((role) => (
              <div key={role.role_id} className="border-t border-ink py-7">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div className="flex items-center gap-4">
                    <RoleChip name={role.name} colour={role.colour} />
                    <span className="text-xs opacity-50">
                      {role.icon} · {role.powers.length || 'no'} powers
                    </span>
                  </div>
                  {!role.is_owner && (
                    <button
                      type="button"
                      onClick={() => setEditingRole(editingRole === role.role_id ? null : role.role_id)}
                      className="font-display text-sm underline underline-offset-4"
                    >
                      {editingRole === role.role_id ? 'Close editor' : 'Edit role'}
                    </button>
                  )}
                </div>
                <p className="mt-3 text-sm opacity-70">
                  {role.powers.length ? role.powers.join(' · ') : 'No extra powers'}
                </p>
                <p className="mt-2 text-xs opacity-50">
                  Categories: {role.category_ids.length
                    ? role.category_ids.map((id) => categories.find((c) => c.id === id)?.name ?? id).join(', ')
                    : 'all visible categories'}
                </p>
                {editingRole === role.role_id && (
                  <Card accent="ink" className="mt-5 p-6">
                    <RoleForm
                      initial={role}
                      categories={categories}
                      busy={busy}
                      onSubmit={(draft) => saveRole(draft, role.role_id)}
                    />
                  </Card>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === 'Categories' && (
        <div className="mt-10 max-w-3xl">
          <p className="text-sm opacity-70">The kinds of work this team recognises.</p>
          <div className="mt-6">
            {categories.length === 0 && <p className="text-sm opacity-60">No categories are visible yet.</p>}
            {categories.map((category, index) => (
              <div key={category.id} className="qb-row md:grid-cols-[3rem_1fr_auto]">
                <span className="font-display text-sm opacity-40">
                  {String(index + 1).padStart(2, '0')}
                </span>
                <span className="font-display text-xl tracking-[-0.02em]">{category.name}</span>
                {category.built_in && <span className="text-xs opacity-50">built in</span>}
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  )
}

function RoleForm({
  initial,
  categories,
  busy,
  onSubmit,
}: {
  initial?: RoleIn
  categories: CategoryOut[]
  busy: boolean
  onSubmit: (draft: RoleIn) => Promise<void>
}) {
  const [draft, setDraft] = useState<RoleIn>(initial ?? emptyDraft)

  function togglePower(power: string) {
    setDraft((prev) => ({
      ...prev,
      powers: prev.powers.includes(power)
        ? prev.powers.filter((item) => item !== power)
        : [...prev.powers, power],
    }))
  }

  function toggleCategory(id: string) {
    setDraft((prev) => ({
      ...prev,
      category_ids: prev.category_ids.includes(id)
        ? prev.category_ids.filter((item) => item !== id)
        : [...prev.category_ids, id],
    }))
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!draft.name.trim()) return
    await onSubmit({ ...draft, name: draft.name.trim(), colour: safeHex(draft.colour) })
  }

  return (
    <form onSubmit={handleSubmit} className="grid gap-6 md:grid-cols-2">
      <Field label="Name" htmlFor="role-name">
        <Input
          id="role-name"
          required
          value={draft.name}
          onChange={(event) => setDraft({ ...draft, name: event.target.value })}
        />
      </Field>
      <Field label="Colour" htmlFor="role-colour">
        <div className="flex gap-3">
          <Input
            id="role-colour"
            type="color"
            value={safeHex(draft.colour)}
            onChange={(event) => setDraft({ ...draft, colour: event.target.value })}
            className="w-20 p-1"
          />
          <Input
            aria-label="Role colour hex"
            value={draft.colour}
            onChange={(event) => setDraft({ ...draft, colour: event.target.value })}
            className="font-display"
          />
        </div>
      </Field>
      <Field label="Icon" htmlFor="role-icon" hint="An icon name such as shield or crown.">
        <Input
          id="role-icon"
          value={draft.icon}
          onChange={(event) => setDraft({ ...draft, icon: event.target.value })}
        />
      </Field>
      <fieldset>
        <legend className="qb-label">Powers</legend>
        <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2">
          {powers.map((power) => (
            <label key={power} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={draft.powers.includes(power)}
                onChange={() => togglePower(power)}
              />
              {power}
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset className="md:col-span-2">
        <legend className="qb-label">Category access</legend>
        <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2">
          {categories.length === 0 && <span className="text-sm opacity-60">Categories appear once the team exists.</span>}
          {categories.map((category) => (
            <label key={category.id} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={draft.category_ids.includes(category.id)}
                onChange={() => toggleCategory(category.id)}
              />
              {category.name}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="md:col-span-2">
        <Button type="submit" variant="vermilion" disabled={busy || !draft.name.trim()} className="px-5 py-2">
          Save role
        </Button>
      </div>
    </form>
  )
}
