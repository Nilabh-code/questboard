/** The active demo team, shared by the layout and the create/admin flows. */
import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { api } from '../api/client'
import type { MemberOut, MyTeamOut, RoleOut } from '../api/types'
import { AUTH_CHANGED_EVENT, getDemoToken, isDemoMode } from '../lib/demo'
import { getDemoUserId } from '../lib/session'

const TEAM_KEY = 'questboard.demo.team'

function readTeam(): MyTeamOut | null {
  try {
    const raw = window.localStorage.getItem(TEAM_KEY)
    return raw ? (JSON.parse(raw) as MyTeamOut) : null
  } catch {
    return null
  }
}

type TeamValue = {
  team: MyTeamOut | null
  roles: RoleOut[]
  canManage: boolean
  myRole: { name: string; colour: string }
  setTeam: (team: MyTeamOut | null) => void
  refresh: () => Promise<void>
}

const fallback: TeamValue = {
  team: null,
  roles: [],
  canManage: false,
  myRole: { name: 'Member', colour: '#101415' },
  setTeam: () => {},
  refresh: async () => {},
}

const TeamContext = createContext<TeamValue>(fallback)

export function TeamProvider({ children }: { children: ReactNode }) {
  const [team, setTeamState] = useState<MyTeamOut | null>(readTeam)
  const [roles, setRoles] = useState<RoleOut[]>([])
  const [canManage, setCanManage] = useState(false)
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
    // Read the token at call time: login writes it after this provider mounts.
    if (isDemoMode() && !getDemoToken()) return
    try {
      const mine = await api<MyTeamOut[]>('/api/teams/mine')
      setTeam(mine[0] ?? null)
    } catch {
      // A fresh account has no team yet; the dashboard offers to create one.
      setTeam(null)
    }
  }, [setTeam])

  useEffect(() => {
    void refresh()
  }, [refresh])

  // Login is a client-side navigation: the provider stays mounted, so the
  // token write needs to trigger a team reload (and sign-out needs a clear).
  useEffect(() => {
    const onAuthChanged = () => {
      if (isDemoMode() && getDemoToken()) void refresh()
      else setTeam(null)
    }
    window.addEventListener(AUTH_CHANGED_EVENT, onAuthChanged)
    return () => window.removeEventListener(AUTH_CHANGED_EVENT, onAuthChanged)
  }, [refresh, setTeam])

  useEffect(() => {
    let active = true
    if (!team?.team_id) {
      setRoles([])
      setCanManage(false)
      setMyRole(fallback.myRole)
      return () => {
        active = false
      }
    }

    const teamId = team.team_id
    void (async () => {
      const roleList = await api<RoleOut[]>(`/api/teams/${teamId}/roles`).catch(() => [])
      let memberList: MemberOut[] = []
      let manager = false
      try {
        memberList = await api<MemberOut[]>(`/api/teams/${teamId}/members`)
        manager = true
      } catch {
        // Members are only readable by owners/admins; the chip stays generic.
      }
      if (!active) return
      setRoles(roleList)
      setCanManage(manager)
      const own = memberList.find((member) => member.user_id === getDemoUserId())
      const role = roleList.find((item) => item.role_id === own?.role_id)
        ?? (manager ? roleList.find((item) => item.is_owner) : undefined)
      setMyRole({
        name: role?.name ?? 'Member',
        colour: role?.colour ?? team.colour ?? '#101415',
      })
    })()

    return () => {
      active = false
    }
  }, [team?.team_id, team?.colour])

  return (
    <TeamContext.Provider value={{ team, roles, canManage, myRole, setTeam, refresh }}>
      {children}
    </TeamContext.Provider>
  )
}

export function useTeam(): TeamValue {
  return useContext(TeamContext)
}
