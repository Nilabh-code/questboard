/**
 * The active team and the caller's server-granted capabilities.
 * Powers come only from GET /api/me/permissions — no admin-endpoint probing.
 */
import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { api } from '../api/client'
import type { MyTeamOut, PermissionsOut, RoleOut } from '../api/types'
import { AUTH_CHANGED_EVENT, getAccessToken } from '../lib/session'

const TEAM_KEY = 'questboard.team'

function readTeam(): MyTeamOut | null {
  try {
    const raw = window.localStorage.getItem(TEAM_KEY)
    return raw ? (JSON.parse(raw) as MyTeamOut) : null
  } catch {
    return null
  }
}

/** Compare only the grants the server reports, ignoring role ids and labels. */
function sameGrants(role: RoleOut, permissions: PermissionsOut): boolean {
  const powers = Array.isArray(role.powers) ? [...role.powers].sort() : []
  const wantedPowers = [...permissions.powers].sort()
  const categories = Array.isArray(role.category_ids) ? [...role.category_ids].sort() : []
  const wantedCategories = [...(permissions.category_ids ?? [])].sort()
  return (
    powers.length === wantedPowers.length &&
    powers.every((power, index) => power === wantedPowers[index]) &&
    categories.length === wantedCategories.length &&
    categories.every((id, index) => id === wantedCategories[index])
  )
}

type TeamValue = {
  team: MyTeamOut | null
  roles: RoleOut[]
  /** Legacy alias for canManageMembers, kept for shared components. */
  canManage: boolean
  canManageMembers: boolean
  canPostGig: boolean
  canReview: boolean
  canPublishGuide: boolean
  isAdmin: boolean
  isOwner: boolean
  myRole: { name: string; colour: string }
  setTeam: (team: MyTeamOut | null) => void
  refresh: () => Promise<void>
}

const fallback: TeamValue = {
  team: null,
  roles: [],
  canManage: false,
  canManageMembers: false,
  canPostGig: false,
  canReview: false,
  canPublishGuide: false,
  isAdmin: false,
  isOwner: false,
  myRole: { name: 'Member', colour: '#101415' },
  setTeam: () => {},
  refresh: async () => {},
}

const TeamContext = createContext<TeamValue>(fallback)

export function TeamProvider({ children }: { children: ReactNode }) {
  const [team, setTeamState] = useState<MyTeamOut | null>(readTeam)
  const [permissions, setPermissions] = useState<PermissionsOut | null>(null)
  const [roles, setRoles] = useState<RoleOut[]>([])
  const [myRole, setMyRole] = useState(fallback.myRole)

  const setTeam = useCallback((next: MyTeamOut | null) => {
    setTeamState(next)
    try {
      if (next) window.localStorage.setItem(TEAM_KEY, JSON.stringify(next))
      else window.localStorage.removeItem(TEAM_KEY)
    } catch {
      // Private browsing can refuse storage; in-memory state still works.
    }
  }, [])

  const refresh = useCallback(async () => {
    // Read the token at call time: Google login writes it after mount.
    if (!getAccessToken()) {
      setTeam(null)
      setPermissions(null)
      return
    }
    try {
      const mine = await api<MyTeamOut[]>('/api/teams/mine')
      setTeam(mine[0] ?? null)
    } catch {
      // A fresh account has no team yet; the dashboard offers to create one.
      setTeam(null)
    }
    try {
      const granted = await api<PermissionsOut>('/api/me/permissions')
      setPermissions(granted ?? null)
    } catch {
      // Capabilities fail closed: no team data means no management controls.
      setPermissions(null)
    }
  }, [setTeam])

  useEffect(() => {
    void refresh()
  }, [refresh])

  // Login is a client-side navigation: the provider stays mounted, so the
  // token write needs to trigger a team reload (and sign-out needs a clear).
  useEffect(() => {
    const onAuthChanged = () => { void refresh() }
    window.addEventListener(AUTH_CHANGED_EVENT, onAuthChanged)
    return () => window.removeEventListener(AUTH_CHANGED_EVENT, onAuthChanged)
  }, [refresh])

  const isAdmin = Boolean(permissions?.is_admin)
  const isOwner = Boolean(permissions?.is_owner)
  const canManageMembers = Boolean(permissions?.can_manage_members || isAdmin || isOwner)
  const canPostGig = Boolean(permissions?.can_post_gig)
  const canReview = Boolean(permissions?.can_review)
  const canPublishGuide = Boolean(
    isAdmin || permissions?.powers?.includes('manage_content') || canPostGig,
  )

  useEffect(() => {
    let active = true
    if (!team?.team_id) {
      setRoles([])
      setMyRole(fallback.myRole)
      return () => { active = false }
    }

    const teamId = team.team_id
    void api<RoleOut[]>(`/api/teams/${teamId}/roles`)
      .then((roleList) => {
        if (!active) return
        const list = Array.isArray(roleList) ? roleList : []
        setRoles(list)
        const own =
          (isOwner && list.find((role) => role.is_owner)) ||
          (isAdmin && list.find((role) => role.powers.includes('manage_members'))) ||
          (permissions && list.find((role) => sameGrants(role, permissions))) ||
          undefined
        setMyRole({
          name: own?.name ?? 'Member',
          colour: own?.colour ?? team.colour ?? '#101415',
        })
      })
      .catch(() => {
        if (!active) return
        setRoles([])
        setMyRole(fallback.myRole)
      })

    return () => { active = false }
  }, [team?.team_id, team?.colour, permissions, isAdmin, isOwner])

  return (
    <TeamContext.Provider value={{
      team,
      roles,
      canManage: canManageMembers,
      canManageMembers,
      canPostGig,
      canReview,
      canPublishGuide,
      isAdmin,
      isOwner,
      myRole,
      setTeam,
      refresh,
    }}>
      {children}
    </TeamContext.Provider>
  )
}

export function useTeam(): TeamValue {
  return useContext(TeamContext)
}
