-- Questboard final production schema (task 1).
--
-- Applied after 0001_core.sql and 0002_phase2.sql. Every statement is
-- idempotent: existing tables are confirmed, never replaced or dropped.
-- Only structured rows live here. Drive is a private backend store and the
-- browser sees opaque attachment tokens, never file ids, folder ids or URLs.
-- Server-side authorization is mandatory; RLS is defence in depth.

create schema if not exists extensions;
create extension if not exists pgcrypto with schema extensions;

-- ---------------------------------------------------------------------------
-- Identity and teams
-- ---------------------------------------------------------------------------
create table if not exists public.users (
  id uuid primary key default extensions.gen_random_uuid(),
  email text not null unique,
  name text,
  created_at timestamptz not null default now()
);

create table if not exists public.teams (
  id uuid primary key default extensions.gen_random_uuid(),
  name text not null,
  preset text not null default 'club',
  colour text not null default '#E4572E',
  logo_url text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.roles (
  id uuid primary key default extensions.gen_random_uuid(),
  team_id uuid not null references public.teams(id) on delete cascade,
  name text not null,
  colour text not null default '#2A9D8F',
  icon text not null default 'shield',
  powers text[] not null default '{}',
  is_owner boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (team_id, name)
);

create table if not exists public.categories (
  id uuid primary key default extensions.gen_random_uuid(),
  team_id uuid not null references public.teams(id) on delete cascade,
  name text not null,
  built_in boolean not null default false,
  created_at timestamptz not null default now(),
  unique (team_id, name)
);

create table if not exists public.role_categories (
  id uuid primary key default extensions.gen_random_uuid(),
  role_id uuid not null references public.roles(id) on delete cascade,
  category_id uuid not null references public.categories(id) on delete cascade,
  created_at timestamptz not null default now(),
  unique (role_id, category_id)
);

create table if not exists public.memberships (
  id uuid primary key default extensions.gen_random_uuid(),
  team_id uuid not null references public.teams(id) on delete cascade,
  user_id uuid not null references public.users(id) on delete cascade,
  role_id uuid references public.roles(id) on delete set null,
  status text not null default 'pending' check (status in ('pending', 'active', 'removed')),
  approved_by uuid references public.users(id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (team_id, user_id)
);

create table if not exists public.join_codes (
  id uuid primary key default extensions.gen_random_uuid(),
  team_id uuid not null references public.teams(id) on delete cascade,
  code text not null unique,
  active boolean not null default true,
  expires_at timestamptz not null default (now() + interval '7 days'),
  created_at timestamptz not null default now()
);

create table if not exists public.activity (
  id uuid primary key default extensions.gen_random_uuid(),
  team_id uuid not null references public.teams(id) on delete cascade,
  actor_id uuid references public.users(id) on delete set null,
  action text not null,
  detail jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- Gigs, groups, submissions, reviews and scoring
-- ---------------------------------------------------------------------------
create table if not exists public.gigs (
  id uuid primary key default extensions.gen_random_uuid(),
  team_id uuid not null references public.teams(id) on delete cascade,
  category_id uuid not null references public.categories(id) on delete restrict,
  creator_id uuid references public.users(id) on delete set null,
  title text not null,
  brief text not null default '',
  note text not null default '',
  links text[] not null default '{}',
  deadline timestamptz not null,
  points integer not null default 100 check (points >= 0),
  max_groups integer not null default 1 check (max_groups >= 1),
  open_gig boolean not null default false,
  status text not null default 'open'
    check (status in ('open', 'claimed', 'in_progress', 'submitted', 'review',
                      'changes_requested', 'done')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- "groups" in the service design are gig_groups: one active claim per gig.
create table if not exists public.gig_groups (
  id uuid primary key default extensions.gen_random_uuid(),
  gig_id uuid not null references public.gigs(id) on delete cascade,
  team_id uuid not null references public.teams(id) on delete cascade,
  claimed_by uuid references public.users(id) on delete set null,
  lead_id text,
  name text not null default '',
  open_gig boolean not null default false,
  status text not null default 'claimed'
    check (status in ('claimed', 'in_progress', 'submitted', 'review',
                      'changes_requested', 'approved', 'done', 'rejected')),
  submitted_at timestamptz,
  approved_at timestamptz,
  revision_count integer not null default 0 check (revision_count >= 0),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.group_members (
  id uuid primary key default extensions.gen_random_uuid(),
  group_id uuid not null references public.gig_groups(id) on delete cascade,
  team_id uuid not null references public.teams(id) on delete cascade,
  user_id uuid not null references public.users(id) on delete cascade,
  role text not null default 'member',
  joined_at timestamptz not null default now(),
  unique (group_id, user_id)
);

create table if not exists public.versions (
  id uuid primary key default extensions.gen_random_uuid(),
  gig_id uuid not null references public.gigs(id) on delete cascade,
  group_id uuid not null references public.gig_groups(id) on delete cascade,
  team_id uuid not null references public.teams(id) on delete cascade,
  author_id uuid references public.users(id) on delete set null,
  version integer not null check (version >= 1),
  note text not null default '',
  body text not null default '',
  links text[] not null default '{}',
  created_at timestamptz not null default now(),
  unique (group_id, version)
);

create table if not exists public.comments (
  id uuid primary key default extensions.gen_random_uuid(),
  gig_id uuid not null references public.gigs(id) on delete cascade,
  group_id uuid references public.gig_groups(id) on delete cascade,
  team_id uuid not null references public.teams(id) on delete cascade,
  author_id uuid references public.users(id) on delete set null,
  user_id text,
  body text not null,
  created_at timestamptz not null default now()
);

create table if not exists public.reviews (
  id uuid primary key default extensions.gen_random_uuid(),
  gig_id uuid not null references public.gigs(id) on delete cascade,
  group_id uuid not null references public.gig_groups(id) on delete cascade,
  team_id uuid not null references public.teams(id) on delete cascade,
  reviewer_id uuid references public.users(id) on delete set null,
  decision text not null
    check (decision in ('approve', 'request_changes', 'reject')),
  comment text not null default '',
  created_at timestamptz not null default now()
);

create table if not exists public.points_ledger (
  id uuid primary key default extensions.gen_random_uuid(),
  gig_id uuid not null references public.gigs(id) on delete restrict,
  group_id uuid references public.gig_groups(id) on delete set null,
  team_id uuid not null references public.teams(id) on delete cascade,
  recipient_id uuid not null references public.users(id) on delete restrict,
  actor_id uuid references public.users(id) on delete set null,
  reason text not null,
  amount integer not null,
  created_at timestamptz not null default now(),
  unique (gig_id, recipient_id, reason)
);

create table if not exists public.certificates (
  id uuid primary key default extensions.gen_random_uuid(),
  team_id uuid not null references public.teams(id) on delete cascade,
  user_id uuid not null references public.users(id) on delete cascade,
  gig_id uuid references public.gigs(id) on delete set null,
  name text not null,
  points integer not null,
  rank integer not null check (rank >= 1),
  issued_at timestamptz not null default now(),
  created_at timestamptz not null default now(),
  unique (team_id, user_id)
);

-- ---------------------------------------------------------------------------
-- Opaque attachment references
--
-- The router writes an opaque token plus a private Drive file id; only the
-- token and a platform proxy path ever reach the browser. ``storage_path`` is
-- an optional server-side pointer for adapters that use one. Students never
-- read this table directly: RLS denies anon/authenticated access.
-- ---------------------------------------------------------------------------
create table if not exists public.attachments (
  id uuid primary key default extensions.gen_random_uuid(),
  token text not null unique,
  team_id uuid not null references public.teams(id) on delete cascade,
  uploaded_by uuid not null references public.users(id) on delete restrict,
  drive_file_id text not null,
  name text not null,
  mime_type text not null default 'application/octet-stream',
  size integer not null default 0,
  storage_path text,
  created_at timestamptz not null default now()
);

-- Confirm the columns the production services actually write. Phase-2 SQL
-- predates these fields; the additions are no-ops when 0001/0002 already
-- contain them, and keep a fresh database aligned with the service.
alter table public.gig_groups add column if not exists lead_id text;
alter table public.gig_groups add column if not exists name text not null default '';
alter table public.gig_groups add column if not exists approved_at timestamptz;
alter table public.group_members add column if not exists role text not null default 'member';
alter table public.comments add column if not exists user_id text;
alter table public.certificates add column if not exists created_at timestamptz not null default now();

alter table public.attachments add column if not exists token text not null unique;
alter table public.attachments add column if not exists team_id uuid not null references public.teams(id) on delete cascade;
alter table public.attachments add column if not exists uploaded_by uuid references public.users(id) on delete restrict;
alter table public.attachments add column if not exists drive_file_id text not null default '';
alter table public.attachments add column if not exists name text not null default 'attachment';
alter table public.attachments add column if not exists mime_type text not null default 'application/octet-stream';
alter table public.attachments add column if not exists size integer not null default 0;
alter table public.attachments add column if not exists storage_path text;
alter table public.attachments add column if not exists created_at timestamptz not null default now();

-- Legacy rows that carried the old uploader_id name keep their uploader.
do $$
begin
  if exists (
    select 1 from information_schema.columns
    where table_schema = 'public' and table_name = 'attachments'
      and column_name = 'uploader_id'
  ) then
    execute 'update public.attachments set uploaded_by = uploader_id where uploaded_by is null';
  end if;
end $$;

-- approve_group() writes status 'approved'; phase-2's check omitted it.
do $$
begin
  alter table public.gig_groups drop constraint if exists gig_groups_status_check;
  alter table public.gig_groups add constraint gig_groups_status_check
    check (status in ('claimed', 'in_progress', 'submitted', 'review',
                      'changes_requested', 'approved', 'done', 'rejected'));
end $$;

-- ---------------------------------------------------------------------------
-- Foreign-key and tenant-scope indexes (safe to re-run)
-- ---------------------------------------------------------------------------
create index if not exists idx_roles_team_id on public.roles (team_id);
create index if not exists idx_role_categories_role_id on public.role_categories (role_id);
create index if not exists idx_role_categories_category_id on public.role_categories (category_id);
create index if not exists idx_categories_team_id on public.categories (team_id);
create index if not exists idx_memberships_team_id on public.memberships (team_id);
create index if not exists idx_memberships_user_id on public.memberships (user_id);
create index if not exists idx_join_codes_team_id on public.join_codes (team_id);
create index if not exists idx_activity_team_id on public.activity (team_id);
create index if not exists idx_activity_user_id on public.activity (actor_id);
create index if not exists idx_gigs_team_id on public.gigs (team_id);
create index if not exists idx_gigs_id on public.gigs (id);
create index if not exists idx_gigs_user_id on public.gigs (creator_id);
create index if not exists idx_gig_groups_gig_id on public.gig_groups (gig_id);
create index if not exists idx_gig_groups_team_id on public.gig_groups (team_id);
create index if not exists idx_gig_groups_user_id on public.gig_groups (claimed_by);
create index if not exists idx_group_members_group_id on public.group_members (group_id);
create index if not exists idx_group_members_team_id on public.group_members (team_id);
create index if not exists idx_group_members_user_id on public.group_members (user_id);
create index if not exists idx_versions_gig_id on public.versions (gig_id);
create index if not exists idx_versions_group_id on public.versions (group_id);
create index if not exists idx_versions_team_id on public.versions (team_id);
create index if not exists idx_versions_user_id on public.versions (author_id);
create index if not exists idx_comments_gig_id on public.comments (gig_id);
create index if not exists idx_comments_group_id on public.comments (group_id);
create index if not exists idx_comments_team_id on public.comments (team_id);
create index if not exists idx_comments_user_id on public.comments (author_id);
create index if not exists idx_reviews_gig_id on public.reviews (gig_id);
create index if not exists idx_reviews_group_id on public.reviews (group_id);
create index if not exists idx_reviews_team_id on public.reviews (team_id);
create index if not exists idx_reviews_user_id on public.reviews (reviewer_id);
create index if not exists idx_points_ledger_gig_id on public.points_ledger (gig_id);
create index if not exists idx_points_ledger_group_id on public.points_ledger (group_id);
create index if not exists idx_points_ledger_team_id on public.points_ledger (team_id);
create index if not exists idx_points_ledger_user_id on public.points_ledger (recipient_id);
create index if not exists idx_certificates_team_id on public.certificates (team_id);
create index if not exists idx_certificates_user_id on public.certificates (user_id);
create index if not exists idx_certificates_gig_id on public.certificates (gig_id);
create index if not exists idx_attachments_token on public.attachments (token);
create unique index if not exists attachments_token_unique on public.attachments (token);
create index if not exists idx_attachments_team_id on public.attachments (team_id);
create index if not exists idx_attachments_user_id on public.attachments (uploaded_by);

-- ---------------------------------------------------------------------------
-- Row level security on every app table
-- ---------------------------------------------------------------------------
alter table public.users enable row level security;
alter table public.teams enable row level security;
alter table public.roles enable row level security;
alter table public.role_categories enable row level security;
alter table public.categories enable row level security;
alter table public.memberships enable row level security;
alter table public.join_codes enable row level security;
alter table public.activity enable row level security;
alter table public.gigs enable row level security;
alter table public.gig_groups enable row level security;
alter table public.group_members enable row level security;
alter table public.versions enable row level security;
alter table public.comments enable row level security;
alter table public.reviews enable row level security;
alter table public.points_ledger enable row level security;
alter table public.certificates enable row level security;
alter table public.attachments enable row level security;

-- Direct browser access to storage paths is denied. Reads and writes go
-- through the authenticated backend proxy using the service role; the proxy
-- returns only opaque tokens and never Drive metadata.
drop policy if exists attachments_no_direct_access on public.attachments;
create policy attachments_no_direct_access on public.attachments
  for all to anon, authenticated
  using (false) with check (false);
