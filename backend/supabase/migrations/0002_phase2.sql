-- Questboard phase 2 schema: gigs, groups, versions, reviews, scoring and certificates.
-- Structured rows only: no Drive links, file ids or media blobs are stored here.
-- Tenant isolation is enforced by RLS plus explicit server-side checks.

-- Gigs are scoped to a team and a category; points are fixed by the scoring rules.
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

-- One active group per non-open gig; open gigs rely on the service check.
create table if not exists public.gig_groups (
  id uuid primary key default extensions.gen_random_uuid(),
  gig_id uuid not null references public.gigs(id) on delete cascade,
  team_id uuid not null references public.teams(id) on delete cascade,
  claimed_by uuid references public.users(id) on delete set null,
  open_gig boolean not null default false,
  status text not null default 'claimed'
    check (status in ('claimed', 'in_progress', 'submitted', 'review',
                      'changes_requested', 'done', 'rejected')),
  submitted_at timestamptz,
  revision_count integer not null default 0 check (revision_count >= 0),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create unique index if not exists gig_groups_one_active_claim
  on public.gig_groups (gig_id)
  where not open_gig
    and status in ('claimed', 'in_progress', 'submitted', 'review', 'changes_requested');

create table if not exists public.group_members (
  id uuid primary key default extensions.gen_random_uuid(),
  group_id uuid not null references public.gig_groups(id) on delete cascade,
  team_id uuid not null references public.teams(id) on delete cascade,
  user_id uuid not null references public.users(id) on delete cascade,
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

-- Append-only ledger. Uniqueness makes a repeated approval a no-op.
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
  unique (team_id, user_id)
);

-- Team-scoped reads. Writes go through the service role, never the browser.
alter table public.gigs enable row level security;
alter table public.gig_groups enable row level security;
alter table public.group_members enable row level security;
alter table public.versions enable row level security;
alter table public.comments enable row level security;
alter table public.reviews enable row level security;
alter table public.points_ledger enable row level security;
alter table public.certificates enable row level security;

create policy gigs_read on public.gigs for select to authenticated
  using (public.is_active_team_member(team_id));
create policy gig_groups_read on public.gig_groups for select to authenticated
  using (public.is_active_team_member(team_id));
create policy group_members_read on public.group_members for select to authenticated
  using (public.is_active_team_member(team_id));
create policy versions_read on public.versions for select to authenticated
  using (public.is_active_team_member(team_id));
create policy comments_read on public.comments for select to authenticated
  using (public.is_active_team_member(team_id));
create policy reviews_read on public.reviews for select to authenticated
  using (public.is_active_team_member(team_id));
create policy points_ledger_read on public.points_ledger for select to authenticated
  using (public.is_active_team_member(team_id));
create policy certificates_read on public.certificates for select to authenticated
  using (public.is_active_team_member(team_id));

-- Public aggregate reads go through dedicated views only. The views run as
-- their owner, so RLS on the base tables still governs direct access, and no
-- private gig, comment, review or ledger row is exposed to anon.
create or replace view public.public_leaderboard as
  select l.team_id,
         u.id as user_id,
         u.name as name,
         sum(l.amount)::integer as points
  from public.points_ledger l
  join public.users u on u.id = l.recipient_id
  group by l.team_id, u.id, u.name;

create or replace view public.public_certificates as
  select c.team_id, c.user_id, c.name, c.points, c.rank, c.issued_at
  from public.certificates c;

grant select on public.public_leaderboard to anon, authenticated;
grant select on public.public_certificates to anon, authenticated;
