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

/** Phase 2: gigs, groups, versions, reviews, public scores and certificates. */
export type GigIn = {
  title: string
  brief: string
  category_id: string
  deadline: string
  points?: number
  max_groups?: number
  open_gig?: boolean
}

export type VersionIn = { note: string; links?: string[] }
export type CommentIn = { body: string }
export type ReviewIn = { comment: string }

export type VersionOut = {
  version_id?: string
  number?: number
  version?: number
  note: string
  links?: string[]
  created_at?: string
  author_id?: string
}

export type GroupMemberOut = {
  user_id: string
  name?: string | null
}

export type GroupOut = {
  group_id: string
  gig_id?: string
  status?: string
  members?: Array<string | GroupMemberOut>
  versions?: VersionOut[]
  created_at?: string
}

export type CommentOut = {
  comment_id?: string
  body: string
  user_id?: string
  author_id?: string
  author_name?: string | null
  created_at?: string
}

export type GigOut = {
  gig_id: string
  team_id?: string
  title: string
  brief: string
  category_id?: string
  category_name?: string | null
  deadline: string
  points?: number
  status: string
  max_groups?: number
  open_gig?: boolean
  groups?: GroupOut[]
  versions?: VersionOut[]
  created_at?: string
}

/** Public aggregates only: no private gig detail crosses the team boundary. */
export type LeaderboardRow = {
  rank: number
  user_id: string
  name: string
  points: number
}

export type ShowcaseEntry = {
  gig_id?: string
  title: string
  brief?: string
  category_id?: string
  category_name?: string | null
  contributors?: Array<string | GroupMemberOut>
  recipients?: Array<string | GroupMemberOut>
  links?: string[]
  approved_at?: string
  submitted_at?: string
}

export type CertificateOut = {
  user_id?: string
  name: string
  points: number
  rank: number
  issued_at: string
  team_name?: string
  signed_by?: string | null
}
