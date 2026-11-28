-- Questboard core schema (phase 1).
-- Structured rows only: no image, video, blob or Drive-file columns live here.
-- Tenant isolation is enforced by RLS on every table plus server-side checks.

create schema if not exists extensions;
create extension if not exists pgcrypto with schema extensions;

-- Every structured row is tenant-scoped; RLS plus server-side checks enforce it.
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

-- Exactly one owner role per team, enforced in the database as well as the API.
create unique index if not exists roles_one_owner_per_team
  on public.roles (team_id) where is_owner;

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

-- Append-only: no updates or deletes on the audit log.
create or replace function public.reject_activity_mutation()
returns trigger
language plpgsql
as $$
begin
  raise exception 'activity is append-only';
end;
$$;

create trigger activity_no_update before update on public.activity
  for each row execute function public.reject_activity_mutation();
create trigger activity_no_delete before delete on public.activity
  for each row execute function public.reject_activity_mutation();

-- Returns true only when the caller is an active member of the given team.
-- security definer avoids recursive RLS evaluation on memberships itself.
-- Defined after the tables it reads: SQL function bodies are parsed at creation time.
create or replace function public.is_active_team_member(p_team_id uuid)
returns boolean
language sql
stable
security definer
set search_path = public, extensions
as $$
  select exists (
    select 1
    from public.memberships m
    where m.team_id = p_team_id
      and m.user_id = auth.uid()
      and m.status = 'active'
  );
$$;

-- Row level security on every user-facing table.
alter table public.users enable row level security;
alter table public.teams enable row level security;
alter table public.roles enable row level security;
alter table public.categories enable row level security;
alter table public.role_categories enable row level security;
alter table public.memberships enable row level security;
alter table public.join_codes enable row level security;
alter table public.activity enable row level security;

create policy users_read on public.users for select to authenticated
  using (id = auth.uid() or exists (
    select 1 from public.memberships m
    where m.user_id = public.users.id and public.is_active_team_member(m.team_id)
  ));

create policy teams_read on public.teams for select to authenticated
  using (public.is_active_team_member(id));

create policy roles_read on public.roles for select to authenticated
  using (public.is_active_team_member(team_id));

create policy categories_read on public.categories for select to authenticated
  using (public.is_active_team_member(team_id));

create policy role_categories_read on public.role_categories for select to authenticated
  using (exists (
    select 1 from public.roles r
    where r.id = public.role_categories.role_id and public.is_active_team_member(r.team_id)
  ));

-- A member can read their own pending row; team data still requires active status.
create policy memberships_read on public.memberships for select to authenticated
  using (public.is_active_team_member(team_id) or user_id = auth.uid());

create policy join_codes_read on public.join_codes for select to authenticated
  using (public.is_active_team_member(team_id));

create policy activity_read on public.activity for select to authenticated
  using (public.is_active_team_member(team_id));
