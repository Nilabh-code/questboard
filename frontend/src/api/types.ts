/** Contracts mirrored from the FastAPI routers; keep names in sync with the API. */
export type Health = { status: string }

export type TeamIn = {
  name: string
  preset: 'School event' | 'Club' | 'Class' | 'Competition'
  colour: string
  logo_url?: string
}

export type TeamOut = {
  team_id: string
  name: string
  code: string
  owner_id: string
}

export type JoinIn = { code: string }

export type PendingMemberOut = {
  user_id: string
  email: string
  name: string
  role_id: string | null
  created_at: string
}

export type CategoryOut = { id: string; name: string }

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
