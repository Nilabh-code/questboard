/** Contracts mirrored from the FastAPI routers; keep names in sync with the API. */
export type Health = { status: string }

export type TeamPreset = 'School event' | 'Club' | 'Class' | 'Competition'

/** POST /api/teams body. The creator supplies their own Drive OAuth client. */
export type TeamCreate = {
  name: string
  preset: TeamPreset
  colour: string
  logo_url?: string | null
  drive_client_id: string
  drive_client_secret: string
}

/** Backwards-compatible name for callers that still use the old type name. */
export type TeamIn = TeamCreate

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

/** Opaque attachment contract from POST /api/attachments — no storage ids. */
export type AttachmentOut = { token: string; name: string; mime_type: string; url: string }

/** What the picker hands back for a single version submission. */
export type AttachmentDraft = { links: string[]; attachments: AttachmentOut[] }

export type VersionIn = { note: string; links?: string[]; body?: string; attachments?: string[] }
export type CommentIn = { body: string }
export type ReviewIn = { comment: string }

/** Backend rows use `id` as the primary key — never a prefixed alias. */
export type VersionOut = {
  id: string
  gig_id: string
  group_id: string
  version: number
  note: string
  body?: string
  links?: string[]
  author_id?: string
  created_at?: string
  attachments?: AttachmentOut[]
}

export type GroupMemberOut = {
  user_id: string
  name?: string | null
}

export type GroupOut = {
  id: string
  gig_id: string
  team_id: string
  lead_id?: string
  /** Additive read-scoped projection of group_members; absent means fail closed. */
  member_ids?: string[]
  name: string
  status: string
  submitted_at?: string | null
  approved_at?: string | null
  created_at?: string
}

export type CommentOut = {
  id: string
  gig_id: string
  group_id: string
  user_id: string
  body: string
  created_at?: string
}

export type GigOut = {
  id: string
  team_id: string
  title: string
  brief: string
  category_id: string
  deadline: string
  points: number
  status: string
  max_groups: number
  open_gig: boolean
  creator_id?: string
  note?: string
  links?: string[]
  attachments?: AttachmentOut[]
  created_at?: string
  updated_at?: string
}

/** Public aggregates only: no private gig detail crosses the team boundary. */
export type LeaderboardRow = {
  rank: number
  user_id: string
  name: string
  points: number
}

export type ShowcaseEntry = {
  id?: string
  gig_id?: string
  title: string
  brief?: string
  category_id?: string
  category_name?: string | null
  contributors?: Array<string | GroupMemberOut>
  recipients?: Array<string | GroupMemberOut>
  links?: string[]
  attachments?: AttachmentOut[]
  /** The exact /api/showcase shape also includes the approved group's versions. */
  versions?: VersionOut[]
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

/** Frozen GET /api/me/permissions — capability flags only, never secrets. */
export type PermissionsOut = {
  team_id: string | null
  status: string
  powers: string[]
  category_ids: string[]
  is_admin: boolean
  is_owner: boolean
  can_manage_members: boolean
  can_manage_roles: boolean
  can_post_gig: boolean
  can_review: boolean
}

/** Frozen GET /api/guide/status. */
export type GuideStatusOut = { published: boolean; can_publish: boolean }

/** The team's own Drive OAuth hand-off; only authorize_url is ever consumed. */
export type DriveConnectOut = { authorize_url: string; redirect_uri?: string }

/** Exact redirect URI the server requires in the creator's OAuth client. */
export type DriveDefaultsOut = { redirect_uri: string }

/** Opaque status: no folder link, account, file or folder identifiers. */
export type DriveStatusOut = { connected: boolean; status: 'ok' | 'reconnect' }
