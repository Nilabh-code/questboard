-- Questboard issue #2: per-team Drive connections, guide and OAuth state.
--
-- Applied after 0003_production.sql. Every statement is idempotent: columns,
-- tables and policies are added or replaced, never dropped. Drive identifiers,
-- refresh tokens and folder names stay server-side; RLS denies all direct
-- browser access. Server-side authorization remains the primary control.

-- Team-level Drive metadata. The folder id is written by create_team() from a
-- validated raw id or Drive folder link; the full URL is never persisted.
alter table public.teams add column if not exists drive_folder_id text;
alter table public.teams add column if not exists drive_status text not null default 'not_connected';
create index if not exists idx_teams_drive_status on public.teams (drive_status);

-- One encrypted OAuth refresh token per team. ``encrypted_refresh_token`` is
-- Fernet ciphertext produced from the server JWT secret, never a plain token.
create table if not exists public.team_drive_connections (
  team_id uuid primary key references public.teams(id) on delete cascade,
  encrypted_refresh_token text not null,
  scope text not null,
  email text not null default '',
  connected_by uuid references public.users(id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists idx_team_drive_connections_connected_by
  on public.team_drive_connections (connected_by);
alter table public.team_drive_connections enable row level security;
drop policy if exists team_drive_connections_no_direct_access on public.team_drive_connections;
create policy team_drive_connections_no_direct_access on public.team_drive_connections
  for all to anon, authenticated
  using (false) with check (false);

-- Single-use OAuth state ledger. The nonce is HMAC-signed, TTL-bound to the
-- team and user, and marked used by the callback before any token is stored.
create table if not exists public.oauth_states (
  nonce text primary key,
  team_id uuid not null references public.teams(id) on delete cascade,
  user_id uuid not null references public.users(id) on delete cascade,
  expires_at timestamptz not null,
  used_at timestamptz,
  created_at timestamptz not null default now()
);
create index if not exists idx_oauth_states_team_id on public.oauth_states (team_id);
create index if not exists idx_oauth_states_expires_at on public.oauth_states (expires_at);
alter table public.oauth_states enable row level security;
drop policy if exists oauth_states_no_direct_access on public.oauth_states;
create policy oauth_states_no_direct_access on public.oauth_states
  for all to anon, authenticated
  using (false) with check (false);

-- Published team guide: only the opaque attachment token is stored here, so
-- readers get /api/attachments/<token> rather than any Drive URL or file id.
create table if not exists public.team_guides (
  team_id uuid primary key references public.teams(id) on delete cascade,
  attachment_token text not null,
  name text not null default 'guide',
  mime_type text not null default 'application/octet-stream',
  published_by uuid references public.users(id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists idx_team_guides_attachment_token on public.team_guides (attachment_token);
create index if not exists idx_team_guides_published_by on public.team_guides (published_by);
alter table public.team_guides enable row level security;
drop policy if exists team_guides_no_direct_access on public.team_guides;
create policy team_guides_no_direct_access on public.team_guides
  for all to anon, authenticated
  using (false) with check (false);
