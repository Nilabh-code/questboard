# Questboard Phase 1 — Onboarding, Roles and Tenant Isolation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Questboard foundation: Google login, two-option dashboard, team creation with join code, pending-member approval, custom roles with powers and category scope, an admin panel, and per-team RLS isolation — with no Google Drive visible to students.

**Architecture:** FastAPI service owns authorization and all mutations using a Supabase service-role client; the browser talks only to this API with a Supabase-issued JWT. Supabase Postgres stores rows with RLS policies keyed on `auth.uid()` and membership; Google Drive is untouched in phase 1 and will be attached only behind admin/teacher endpoints later.

**Tech Stack:** Python 3.13, FastAPI, pydantic-settings, supabase-py, pytest; React 18, TypeScript, Vite, Tailwind CSS, React Router, Vitest + React Testing Library; Supabase Auth (Google provider), Supabase Postgres.

**Spec:** `docs/superpowers/specs/2026-11-29-questboard-design.md` (copied from the approved Questboard spec).

## Global Constraints

- Product name is **Questboard**; GitHub repo is `Nilabh-code/questboard`. Ecolosium is a team, never a code-level special case.
- Login is Supabase Auth with Google provider and email verification to the Gmail account used to log in.
- Supabase Postgres holds structured rows; no image/video/blob column anywhere in the schema. Drive is deferred and admin/teacher-only when added.
- Join code format: three uppercase letters, hyphen, four uppercase alphanumerics (example `ECO-7K4Q`); expires in 7 days; rotation invalidates the old code.
- Pending members have no team-data read access; approval sets status `active` and a role.
- Owner role: `is_owner = true`, cannot be deleted or demoted; exactly one per team.
- Role shape: `name`, `colour` (hex), `icon` (lucide name), `powers` (string list), `category_ids` (grants). Owner/admin implicitly see all categories.
- Built-in categories seeded per team: Tech/Coding, Art & Craft, Graphic Design, Photography, Content, Logistics, Sponsors, Documentation.
- Student-visible UI must never render a Drive URL, file ID, share dialog or "Open in Drive" action.
- Frontend visual direction: ink `#101415`, paper `#F3EFE6`, vermilion `#E4572E`, mint `#2A9D8F`; one orchestrated load reveal; role colours as chips; self-hosted OFL fonts with licence files.
- Tests use a fake Supabase client (`FakeSupabase`) defined in Task 1; no external network in pytest. Vitest runs locally with jsdom.

## Review Focus

- Pending member with a valid JWT hitting a team-data endpoint → must get 403, not merely a hidden UI button (Task 3 `test_pending_member_cannot_list_team_data`).
- Cross-team access via a real JWT from another team → RLS plus API check must return no rows / 404 (Task 2 `test_require_team_rejects_pending_member` covers the dependency; Task 4 `test_non_admin_cannot_create_role` covers mutation).
- Owner role deletion or demotion through a crafted API call → 409 with no database change (Task 4 two tests).
- Expired or rotated join code → 404/400 and no membership row created (Task 3 two tests).
- Role category grants bypass via a direct list request → only granted categories returned (Task 2 `test_require_category_filters_visible_categories`, Task 4 `test_role_category_grants_limit_visibility`).

## File Structure

```
backend/requirements.txt                         (Task 1)
backend/app/__init__.py                          (Task 1)
backend/app/config.py                            (Task 1)
backend/app/db.py                                (Task 1)
backend/app/main.py                              (Task 1)
backend/supabase/migrations/0001_core.sql        (Task 1)
backend/tests/conftest.py                        (Task 1)
backend/tests/test_schema.py                     (Task 1)
backend/app/security.py                          (Task 2)
backend/app/deps.py                              (Task 2)
backend/tests/test_auth_deps.py                  (Task 2)
backend/app/schemas/__init__.py                  (Task 3)
backend/app/schemas/team.py                      (Task 3)
backend/app/services/__init__.py                 (Task 3)
backend/app/services/codes.py                    (Task 3)
backend/app/services/categories.py               (Task 3)
backend/app/routers/__init__.py                  (Task 3)
backend/app/routers/teams.py                     (Task 3)
backend/tests/test_teams.py                     (Task 3)
backend/app/services/roles.py                    (Task 4)
backend/app/routers/roles.py                     (Task 4)
backend/tests/test_roles.py                     (Task 4)
frontend/package.json                            (Task 5)
frontend/index.html                              (Task 5)
frontend/vite.config.ts                          (Task 5)
frontend/tsconfig.json                           (Task 5)
frontend/tailwind.config.js                      (Task 5)
frontend/postcss.config.js                       (Task 5)
frontend/src/main.tsx                            (Task 5)
frontend/src/App.tsx                             (Task 5)
frontend/src/index.css                           (Task 5)
frontend/src/lib/supabase.ts                     (Task 5)
frontend/src/lib/tokens.ts                       (Task 5)
frontend/src/api/client.ts                       (Task 5)
frontend/src/api/types.ts                        (Task 5)
frontend/src/state/AuthContext.tsx               (Task 5)
frontend/src/pages/Login.tsx                     (Task 5)
frontend/src/pages/AuthCallback.tsx              (Task 5)
frontend/src/pages/Dashboard.tsx                 (Task 5)
frontend/src/tests/setup.ts                     (Task 5)
frontend/src/tests/dashboard.test.tsx            (Task 5)
frontend/src/components/ui.tsx                   (Task 6)
frontend/src/components/Layout.tsx               (Task 6)
frontend/src/pages/CreateTeam.tsx                (Task 6)
frontend/src/pages/JoinTeam.tsx                  (Task 6)
frontend/src/pages/Admin.tsx                     (Task 6)
frontend/src/tests/admin.test.tsx                (Task 6)
```

---

### Task 1: Repo, backend skeleton, schema and fake client

**Files:** all Task 1 files in the map above.

**Interfaces:**
- Consumes: nothing.
- Produces: `settings: Settings` with `supabase_url`, `supabase_service_key`, `jwt_secret`; `get_client() -> Client` returning a Supabase client (fake in tests); `app: FastAPI` factory `create_app()`; `FakeSupabase` fixture in `backend/tests/conftest.py` with `.table(name)` → `FakeTable` supporting `.select(cols)`, `.insert(row)`, `.update(patch)`, `.delete()`, `.eq(col, value)`, `.execute()` returning `{"data": [...], "error": None}`.

- [ ] **Step 1: Create the GitHub repo and seed the approved docs**

Run:
```bash
gh repo create Nilabh-code/questboard --public --confirm
git clone https://github.com/Nilabh-code/questboard.git C:/Users/nilab/questboard
cp D:/projecthandoff-redesign/ProjectHandoff/docs/superpowers/specs/2026-11-29-universal-collaboration-platform-design.md C:/Users/nilab/questboard/docs/superpowers/specs/2026-11-29-questboard-design.md
cp D:/projecthandoff-redesign/ProjectHandoff/docs/superpowers/plans/2026-11-29-questboard-phase1-onboarding-roles.md C:/Users/nilab/questboard/docs/superpowers/plans/
```
Expected: repo exists, both docs present on `main`.

- [ ] **Step 2: Write the failing schema tests**

```python
# backend/tests/test_schema.py
import re

def test_migration_creates_eight_core_tables():
    sql = open("backend/supabase/migrations/0001_core.sql").read().lower()
    for table in ("users", "teams", "memberships", "roles", "role_categories", "categories", "join_codes", "activity"):
        assert re.search(rf"create\s+table\s+(?:if\s+not\s+exists\s+)?(?:public\.)?{table}\b", sql), table

def test_migration_enables_rls_on_every_user_table():
    sql = open("backend/supabase/migrations/0001_core.sql").read().lower()
    assert sql.count("enable row level security") >= 8
    assert "auth.uid()" in sql
```

- [ ] **Step 3: Run them to verify they fail**

Run: `cd C:/Users/nilab/questboard && backend/.venv/Scripts/python.exe -m pytest backend/tests/test_schema.py -q`
Expected: FAIL, migration file missing.

- [ ] **Step 4: Implement `backend/supabase/migrations/0001_core.sql`**

Create the eight tables with UUID primary keys, `timestamptz` defaults, `memberships.status` check (`pending|active|removed`), `roles.is_owner boolean`, `join_codes.code unique`, a role/category join table, and RLS `select` policies that require `auth.uid()` to be an active member of the row's team. No media/blob columns. Add an `activity` append-only log table with `team_id`, `actor_id`, `action`, `detail`, `created_at`.

- [ ] **Step 5: Implement config, db, main and the fake client**

`Settings` uses `env_prefix="QB_"`. `get_client()` reads `settings.supabase_url` and `settings.supabase_service_key`; in tests `conftest` injects `FakeSupabase`. `create_app()` mounts `GET /api/health` returning `{"status":"ok"}` and stores settings/client on `app.state`.

- [ ] **Step 6: Run tests to verify they pass**

Run: `backend/.venv/Scripts/python.exe -m pytest backend/tests/test_schema.py -q`
Expected: 2 passed.

- [ ] **Step 7: Commit**

```bash
git add backend docs && git commit -m "feat: repo scaffold, core schema and fake client"
```

---

### Task 2: Auth dependencies and role guards

**Files:** `backend/app/security.py`, `backend/app/deps.py`, `backend/tests/test_auth_deps.py`.

**Interfaces:**
- Consumes: `get_client()` (Task 1).
- Produces: `AuthUser` dataclass (`user_id: str`, `email: str`, `team_id: str`, `status: str`, `role_id: str`, `powers: list[str]`, `category_ids: list[str]`); `verify_bearer(token: str, client) -> AuthUser | None`; `require_team(user: AuthUser) -> str`; `require_power(user: AuthUser, power: str) -> AuthUser`; `require_category(user: AuthUser, category_id: str) -> None`; `visible_categories(user: AuthUser, categories: list[dict]) -> list[dict]`. Owner/admin bypass powers and category grants.

- [ ] **Step 1: Write the five failing tests**

```python
def test_verify_bearer_rejects_missing_token(): assert verify_bearer("", client) is None
def test_verify_bearer_accepts_signed_token(): assert verify_bearer(signed_jwt, client).email == "a@gmail.com"
def test_require_team_rejects_pending_member():
    with pytest.raises(HTTPException) as e: require_team(AuthUser(team_id="t", status="pending", ...))
    assert e.value.status_code == 403
def test_require_power_rejects_missing_power():
    with pytest.raises(HTTPException) as e: require_power(member_user, "post_gig")
    assert e.value.status_code == 403
def test_require_category_filters_visible_categories():
    assert [c["id"] for c in visible_categories(techie_user, categories)] == ["tech"]
```
Fixtures `client`, `signed_jwt`, `member_user`, `techie_user`, `categories` are defined in `backend/tests/test_auth_deps.py` using `FakeSupabase`; each includes `team_id` and `status` explicitly.

- [ ] **Step 2: Run them to verify they fail**

Run: `pytest backend/tests/test_auth_deps.py -q` — Expected: FAIL on missing imports.

- [ ] **Step 3: Implement `security.py` and `deps.py`**

Verify the Supabase JWT signature with the project JWT secret, load `users` then `memberships` then `roles`/`role_categories` from the client, and return `None`/401 for invalid tokens. All guards raise `HTTPException(403)` (missing team raises 409). Owner/admin bypass is computed from `role.is_owner` or power `admin`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest backend/tests/test_auth_deps.py -q` — Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/security.py backend/app/deps.py backend/tests/test_auth_deps.py && git commit -m "feat: JWT auth and role guards"
```

---

### Task 3: Teams, join codes and pending approval

**Files:** `backend/app/schemas/__init__.py`, `backend/app/schemas/team.py`, `backend/app/services/__init__.py`, `backend/app/services/codes.py`, `backend/app/services/categories.py`, `backend/app/routers/__init__.py`, `backend/app/routers/teams.py`, `backend/tests/test_teams.py`.

**Interfaces:**
- Consumes: `AuthUser`, `require_team`, `require_power`, `get_client` (Tasks 1–2).
- Produces: `TeamIn(name, preset, colour, logo_url?)`, `TeamOut(team_id, name, code, owner_id)`, `JoinIn(code)`, `PendingMemberOut(user_id, email, name, role_id, created_at)`; services `generate_code() -> str`, `seed_categories(client, team_id) -> None` (eight built-in names), `create_team(client, user_id, payload) -> TeamOut`, `join_team(client, user_id, code) -> PendingMemberOut`, `approve_member(client, team_id, user_id, role_id, actor) -> PendingMemberOut`, `rotate_code(client, team_id, actor) -> str`; router prefix `/api/teams`.

- [ ] **Step 1: Write the seven failing tests**

```python
def test_create_team_sets_owner_membership(): assert membership["status"] == "active" and role["is_owner"] is True
def test_create_team_generates_unique_code(): assert re.fullmatch(r"[A-Z]{3}-[A-Z0-9]{4}", code)
def test_join_by_valid_code_creates_pending_membership(): assert join_team(client, "u2", code)["status"] == "pending"
def test_join_by_expired_code_is_rejected():
    with pytest.raises(HTTPException) as e: join_team(client, "u2", expired)
    assert e.value.status_code == 404
def test_pending_member_cannot_list_team_data():
    r = client_app.get("/api/teams/mine", headers=pending_headers)
    assert r.status_code == 403
def test_approve_member_activates_role(): assert approve_member(client, team_id, "u2", role_id, owner)["status"] == "active"
def test_rotate_code_invalidates_old_code():
    new = rotate_code(client, team_id, owner)
    assert new != old
    with pytest.raises(HTTPException) as e: join_team(client, "u3", old)
    assert e.value.status_code == 404
```
Fixtures `client`, `client_app`, `owner`, `pending_headers`, `expired`, `team_id`, `role_id`, `code`, `old`, `new` built on `FakeSupabase`; `pytest.raises` used for the rejection cases.

- [ ] **Step 2: Run them to verify they fail**

Run: `pytest backend/tests/test_teams.py -q` — Expected: FAIL on missing modules.

- [ ] **Step 3: Implement codes, schemas, services and router**

`generate_code()` uses `secrets.choice` over letters/digits with the pinned format. `join_team` rejects inactive/expired codes with HTTP 404 and writes `status="pending"` with no role. `approve_member` requires `require_power(actor, "manage_members")` and sets `approved_by`. `rotate_code` deactivates the old row. `create_team` calls `seed_categories(client, team_id)` from `services/categories.py` to insert the eight built-in categories. Task 4 adds `list_categories` to that same module and never modifies `teams.py`. Task 3 creates only the owner role inline.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest backend/tests/test_teams.py -q` — Expected: 7 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app backend/tests/test_teams.py && git commit -m "feat: team creation, join codes, approval"
```

---

### Task 4: Roles, category grants and admin controls

**Files:** `backend/app/services/roles.py`, `backend/app/services/categories.py`, `backend/app/routers/roles.py`, `backend/tests/test_roles.py`.

**Interfaces:**
- Consumes: `AuthUser`, `require_power`, `get_client`, `visible_categories` (Tasks 1–3).
- Produces: `RoleIn(name, colour, icon, powers, category_ids)`, `RoleOut(role_id, team_id, name, colour, icon, powers, category_ids, is_owner)`, `create_role(client, team_id, payload, actor) -> RoleOut`, `update_role(client, role_id, patch: dict, actor) -> RoleOut`, `delete_role(client, role_id, actor) -> None`, `list_categories(client, team_id, user) -> list[CategoryOut]`; router prefix `/api/teams/{team_id}/roles` and `/api/teams/{team_id}/categories`.

- [ ] **Step 1: Write the six failing tests**

```python
def test_builtin_categories_seeded_on_create_team(): assert len(list_categories(client, team_id, owner)) == 8
def test_create_role_with_colour_and_powers(): assert created["colour"] == "#E4572E" and "post_gig" in created["powers"]
def test_role_category_grants_limit_visibility(): assert [c["name"] for c in list_categories(client, team_id, techie)] == ["Tech/Coding"]
def test_owner_role_cannot_be_deleted():
    with pytest.raises(HTTPException) as e: delete_role(client, owner_role_id, owner)
    assert e.value.status_code == 409
def test_owner_role_cannot_be_demoted():
    with pytest.raises(HTTPException) as e: update_role(client, owner_role_id, {"is_owner": False}, owner)
    assert e.value.status_code == 409
def test_non_admin_cannot_create_role():
    with pytest.raises(HTTPException) as e: create_role(client, team_id, payload, member_user)
    assert e.value.status_code == 403
```
`RoleIn` has no `is_owner` field in the real API; the demotion test calls `update_role(..., {"is_owner": False}, owner)` with a raw dict to prove the server rejects it, not the schema.

- [ ] **Step 2: Run them to verify they fail**

Run: `pytest backend/tests/test_roles.py -q` — Expected: FAIL on missing modules.

- [ ] **Step 3: Implement services and router**

Add `list_categories(client, team_id, user)` to the Task 3 module `services/categories.py` using `visible_categories`; do not modify `teams.py` (seeding already happens there). Enforce `require_power(actor, "manage_roles")` for every mutation. Reject any mutation touching `is_owner` on the owner role with 409. Category visibility for non-owner/admin roles is `role_categories` grants only.

- [ ] **Step 4: Run the whole pytest suite**

Run: `pytest backend/tests -q` — Expected: 20 passed (2 + 5 + 7 + 6).

- [ ] **Step 5: Commit**

```bash
git add backend && git commit -m "feat: roles, category grants and admin guards"
```

---

### Task 5: Frontend foundation, Google login, two-option dashboard

**Files:** all Task 5 files in the map above.

**Interfaces:**
- Consumes: `/api/health`, `/api/teams/mine`, `/api/teams` (Tasks 1–3).
- Produces: `api<T>(path, options) -> Promise<T>` injecting the Supabase JWT; `AuthProvider` with `session`, `signInWithGoogle()`, `signOut()`; `Button`, `Field`, `Card`, `Pill` components; `/dashboard` route with exactly two cards: **Create a team**, **Join with code**.

- [ ] **Step 1: Write the two failing Vitest tests**

```tsx
const { signInWithOAuthMock } = vi.hoisted(() => ({ signInWithOAuthMock: vi.fn() }))
vi.mock('../lib/supabase', () => ({
  supabase: { auth: { signInWithOAuth: signInWithOAuthMock, onAuthStateChange: vi.fn(), getSession: vi.fn().mockResolvedValue({ data: { session: null } }) } }
}))

test('dashboard offers exactly create and join', () => {
  render(<Dashboard />)
  expect(screen.getByText('Create a team')).toBeTruthy()
  expect(screen.getByText('Join with code')).toBeTruthy()
  expect(screen.queryByText(/drive/i)).toBeNull()
})
test('google login button calls signInWithOAuth with google', () => {
  render(<Login />)
  fireEvent.click(screen.getByRole('button', { name: /continue with google/i }))
  expect(signInWithOAuthMock).toHaveBeenCalledWith(expect.objectContaining({ provider: 'google' }))
})
```

- [ ] **Step 2: Run them to verify they fail**

Run: `cd frontend && npm test -- --run` — Expected: FAIL on missing modules.

- [ ] **Step 3: Implement the frontend foundation**

Vite + React + TS + Tailwind. `lib/supabase.ts` creates the client from `VITE_SUPABASE_URL`/`VITE_SUPABASE_ANON_KEY`. `api/client.ts` sends `Authorization: Bearer <jwt>` and maps non-2xx to `ApiError`. `AuthContext` wraps `supabase.auth` events. `index.css` declares the four global-constraint colours as CSS variables. `Login.tsx` has one Google button; `AuthCallback.tsx` exchanges the OAuth callback and routes to `/dashboard`. No Drive copy anywhere in student-facing components.

- [ ] **Step 4: Run typecheck, tests and build**

Run: `npm run check && npm test -- --run && npm run build` — Expected: typecheck 0, 2 tests passed, production build succeeds.

- [ ] **Step 5: Commit**

```bash
git add frontend && git commit -m "feat: Questboard frontend shell and Google login"
```

---

### Task 6: Admin panel and aesthetic pass

**Files:** all Task 6 files in the map above.

**Interfaces:**
- Consumes: `/api/teams/{id}/members`, `/api/teams/{id}/roles`, `/api/teams/{id}/categories`, `/api/teams/{id}/codes/rotate` (Tasks 3–4); `api`, `AuthProvider`, UI kit (Task 5).
- Produces: `Admin` page with Members, Roles, Categories tabs; `CreateTeam` and `JoinTeam` pages; `Layout` shell with role-colour chip and team code shown only to owner/admin.

- [ ] **Step 1: Write the failing Vitest test**

```tsx
vi.mock('../api/client', () => ({
  api: vi.fn().mockImplementation((path: string) =>
    path.endsWith('/members')
      ? Promise.resolve([{ user_id: 'u2', email: 'b@gmail.com', name: 'B', status: 'pending', role_id: null }])
      : Promise.resolve([]))
}))
test('admin members queue shows pending and approve button', async () => {
  render(<Admin />)
  expect(await screen.findByText('Pending')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Approve' })).toBeTruthy()
  expect(screen.queryByText(/google drive/i)).toBeNull()
})
```

- [ ] **Step 2: Run it to verify it fails**

Run: `cd frontend && npm test -- --run` — Expected: FAIL (`Admin` missing).

- [ ] **Step 3: Implement the pages and visual system**

`CreateTeam`: name, preset (School event / Club / Class / Competition), colour picker; on success shows the code. `JoinTeam`: code input + validation, then "Request sent — wait for approval". `Admin`: Members queue (pending/active, role select, approve/remove), Roles editor (name, hex colour, icon, powers, category toggles), Categories list. `Layout`: sidebar with team name, role chip in its configured colour, and code for owner/admin only. Self-host OFL fonts (`Space Grotesk` display, `IBM Plex Sans` body) under `frontend/public/fonts/` with licence files; one page-load reveal only; no gradient cards or all-caps eyebrows.

- [ ] **Step 4: Run full verification**

Run: `npm run check && npm test -- --run && npm run build` — Expected: typecheck 0, **3 frontend tests passed** (2 + 1), build succeeds; `grep -R "drive" frontend/src` returns no student-facing copy.

Run: `cd .. && backend/.venv/Scripts/python.exe -m pytest backend/tests -q` — Expected: **20 backend tests passed**.

- [ ] **Step 5: Commit and push**

```bash
git add frontend && git commit -m "feat: admin panel, create/join flows and Questboard visual system"
git push origin main
```

---

## Execution Handoff

User-supplied execution method: subagent-driven — a fresh coding agent per task, a fresh reviewer after each task, a fixer pass for review findings, and a final whole-branch test/review. The plan is ready for that method once reviewed.
