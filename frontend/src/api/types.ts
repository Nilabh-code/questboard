/** Contracts mirrored from the FastAPI routers; keep names in sync with the API. */
export type Health = { status: string }

export type TeamPreset = 'School event' | 'Club' | 'Class' | 'Competition'

export type TeamIn = {
  name: string
  preset: TeamPreset
  colour: string
  logo_url?: string | null
}

export type TeamOut = {
  team_id: string
  name: string
  code: string
  owner_id: string
}

/** `/api/teams/mine` hides `code` from non-admins by returning null. */
export type MyTeamOut = {
  team_id: string
  name: string
  code: string | null
  preset?: string | null
  colour?: string | null
  logo_url?: string | null
}

export type JoinIn = { code: string }

export type LoginResult = {
  access_token: string
  user_id: string
  email: string
}

export type MemberOut = {
  user_id: string
  email: string
  name: string | null
  role_id: string | null
  created_at?: string
  status: string
}

export type PendingMemberOut = MemberOut

export type CategoryOut = {
  id: string
  name: string
  team_id?: string
  built_in?: boolean
}

export type RoleOut = {
  role_id: string
  team_id: string
  name: string
  colour: string
  icon: string
  powers: string[]
  category_ids: string[]
  is_owner: boolean
}

export type RoleIn = {
  name: string
  colour: string
  icon: string
  powers: string[]
  category_ids: string[]
}
