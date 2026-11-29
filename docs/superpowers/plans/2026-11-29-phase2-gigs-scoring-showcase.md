# Questboard Phase 2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship gigs/groups/progress, server-side scoring, a live leaderboard, showcase/review, and printable certificates on top of the working Questboard demo.

**Architecture:** Add structured rows to the existing Supabase migration and SQLite demo store, put all rules in backend services, expose them through FastAPI routers, and build four React pages on the existing token-driven visual system. No Supabase network and no Drive are used in demo mode.

**Tech Stack:** FastAPI, Pydantic, SQLite demo store, React + TypeScript + Vite, Tailwind CSS, Vitest, pytest.

**Spec:** `D:/projecthandoff-redesign/ProjectHandoff/docs/superpowers/specs/2026-11-29-universal-collaboration-platform-design.md`

## Global Constraints

- Demo mode is the active runtime: no live Supabase, no Google Drive, no external network calls.
- Every structured table added to SQL must also be added to `DemoStore.TABLES`.
- Category visibility is enforced server-side on list, detail, and deep-link. Owners/admins (`is_admin`) see all categories; other roles see only `user.category_ids`.
- Pending/removed members cannot read team data.
- Scoring: base 100 split equally across the approved group; +10 if submitted on/before deadline with zero revisions; flat −60 per member if overdue; −10 per change request after the first. Amounts are integers; remainder from `100 % n` goes to the first recipients sorted by `user_id`.
- Points are awarded once, on approval. Ledger rows are unique on `(gig_id, recipient_id, reason)`. A reviewer cannot approve a gig their own group claimed.
- Public leaderboard exposes only `name`, `points`, `rank`, and `user_id`; no private gig detail leaves the team boundary.
- No Google Drive UI, Drive links, or file IDs in any student-facing page.
- Keep the light/dark theme switch and Tailscale subpath support (`getBasePath`, `withBase`) working on every new page.
- Every mutating endpoint is role-checked on the server; clients never decide permissions.

## Review Focus

- A Techie deep-links an Art & Craft gig → 403, not just a hidden list row.
- Two members claim the same non-open gig concurrently → exactly one group wins; loser gets 409.
- Approval called twice → second call 409 and no duplicate ledger rows.
- Reviewer belongs to the claiming group → approve returns 403.
- Leaderboard request with a foreign `team_id` → only that team's public aggregate rows, no private fields.

## File Structure

- `backend/supabase/migrations/0002_phase2.sql` — new structured tables, constraints, RLS policies.
- `backend/app/demo_store.py` — add new logical tables.
- `backend/app/services/scoring.py` — pure scoring math and ledger row builder.
- `backend/app/schemas/gig.py` — Pydantic request/response contracts.
- `backend/app/services/gigs.py` — gig/group/version/review/showcase services.
- `backend/app/routers/gigs.py` — `/api/gigs` endpoints.
- `backend/app/routers/leaderboard.py` — `/api/leaderboard`, `/api/showcase`, `/api/certificates`.
- `backend/app/routers/__init__.py` — mount new routers.
- `frontend/src/api/types.ts` — all new TypeScript contracts.
- `frontend/src/lib/tokens.ts` — new route constants.
- `frontend/src/pages/Gigs.tsx`, `GigDetail.tsx`, `Leaderboard.tsx`, `Showcase.tsx` — product UI.
- `frontend/src/App.tsx`, `frontend/src/pages/Layout.tsx` — routes and nav.
- `frontend/src/tests/phase2.test.tsx` — frontend smoke tests.

---

### Task 1: Schema, demo tables, and scoring math

**Files:**
- Create: `backend/supabase/migrations/0002_phase2.sql`
- Modify: `backend/app/demo_store.py:21-31`
- Create: `backend/app/services/scoring.py`
- Test: `backend/tests/test_scoring.py`

**Interfaces:**
- Consumes: nothing new.
- Produces: `compute_approval_ledger(*, gig_id: str, group_id: str, team_id: str, recipients: list[str], deadline: str, submitted_at: str, revision_count: int, actor_id: str) -> list[dict]`; `score_totals(rows: list[dict]) -> dict[str, int]`.

- [ ] **Step 1: Write failing scoring tests** in `backend/tests/test_scoring.py`:
  - 5 recipients, on time, 0 revisions → `[20,20,20,20,20]`.
  - 3 recipients → `[34,33,33]` sorted by recipient id.
  - 4 recipients, overdue → `[-35,-35,-35,-35]` (25 base − 60).
  - 2 recipients, on time, 2 revisions → `[39,39]` (50 + 10 − 10 − 10).
  - Duplicate `reason` in source rows is ignored by `score_totals` (idempotency guard).
- [ ] **Step 2:** Run `backend/.venv/Scripts/python.exe -m pytest backend/tests/test_scoring.py -q`; expect FAIL.
- [ ] **Step 3:** Implement `compute_approval_ledger` and `score_totals` in `backend/app/services/scoring.py`. Parse ISO timestamps with `datetime.fromisoformat`, treat timezone-aware and naive consistently by comparing UTC-normalised values; never use local time.
- [ ] **Step 4:** Add SQL migration with tables `gigs`, `gig_groups`, `group_members`, `versions`, `comments`, `reviews`, `points_ledger`, `certificates`; unique `(gig_id, recipient_id, reason)` on ledger and RLS select policies keyed on `public.is_active_team_member(team_id)` except `points_ledger`/`certificates`, which additionally allow public aggregate reads through a dedicated view or server endpoint only.
- [ ] **Step 5:** Add the same table names to `DemoStore.TABLES`.
- [ ] **Step 6:** Run `backend/.venv/Scripts/python.exe -m pytest backend/tests -q`; expect all tests PASS.
- [ ] **Step 7:** Commit.

### Task 2: Gig and review services

**Files:**
- Create: `backend/app/schemas/gig.py`
- Create: `backend/app/services/gigs.py`
- Test: `backend/tests/test_gigs.py`

**Interfaces:**
- Consumes: `compute_approval_ledger`, `score_totals` from Task 1; `AuthUser`, `require_team`, `require_power`, `require_category`, `visible_categories` from `deps.py`; `seed_categories` from `services/categories.py`.
- Produces: `create_gig(client, user, payload) -> dict`; `list_gigs(client, user, team_id) -> list[dict]`; `get_gig(client, user, gig_id) -> dict`; `claim_gig(client, user, gig_id) -> dict`; `add_version(client, user, gig_id, group_id, payload) -> dict`; `submit_group(client, user, gig_id, group_id) -> dict`; `request_changes(client, user, gig_id, group_id, comment) -> dict`; `approve_group(client, user, gig_id, group_id, comment) -> dict`; `list_comments`, `add_comment`; `list_showcase(client, user, team_id) -> list[dict]`; `public_leaderboard(client, team_id, category_id=None) -> list[dict]`.

- [ ] **Step 1:** Write failing tests in `backend/tests/test_gigs.py` covering every Review Focus row and the happy path: create → list → claim → version → submit → approve → leaderboard. Use the existing `FakeSupabase` fixture from `backend/tests/conftest.py`; add new tables to it only if absent.
- [ ] **Step 2:** Run the focused test file; expect FAIL.
- [ ] **Step 3:** Implement Pydantic schemas with fields pinned by the spec: `title`, `brief`, `category_id`, `deadline`, `points=100`, `max_groups=1`, `open_gig=False`, `note`, `links: list[str]`, `body`.
- [ ] **Step 4:** Implement services. Enforce category grant on create/detail/list; atomic single active group via checking active groups before insert and raising 409; no self-approval; revision count from `reviews` where decision=`request_changes`; ledger idempotency by checking existing ledger rows before writing.
- [ ] **Step 5:** Run focused tests then full backend suite; expect PASS.
- [ ] **Step 6:** Commit.

### Task 3: HTTP routers and mounting

**Files:**
- Create: `backend/app/routers/gigs.py`
- Create: `backend/app/routers/leaderboard.py`
- Modify: `backend/app/routers/__init__.py`
- Test: `backend/tests/test_gig_api.py`

**Interfaces:**
- Consumes: every service function from Task 2.
- Produces: `include_routers(app)` mounts `gigs_router`, `leaderboard_router`.

- [ ] **Step 1:** Write failing API tests using `TestClient` and the shared fake client fixture:
  - POST `/api/gigs` 201; GET `/api/gigs` hides ungranted categories.
  - GET `/api/gigs/{id}` on ungranted category 403.
  - Claim race returns 409 on second claim.
  - Approve twice → second 409, ledger unchanged.
  - GET `/api/leaderboard?team_id=...` 200 with only public fields.
  - GET `/api/showcase?team_id=...` 200 with only approved entries.
  - GET `/api/certificates?team_id=...&user_id=...` 200 with name, points, rank, issued_at.
- [ ] **Step 2:** Run focused tests; expect FAIL.
- [ ] **Step 3:** Implement routers. All gig/group routes require Bearer auth via the existing `current_user` pattern; leaderboard and showcase accept `team_id` query and return only public aggregate/approved data.
- [ ] **Step 4:** Add both routers to `include_routers`.
- [ ] **Step 5:** Run focused tests and full backend suite; expect PASS.
- [ ] **Step 6:** Commit.

### Task 4: Frontend product pages

**Files:**
- Modify: `frontend/src/api/types.ts`, `frontend/src/lib/tokens.ts`, `frontend/src/App.tsx`, `frontend/src/pages/Layout.tsx`
- Create: `frontend/src/pages/Gigs.tsx`, `frontend/src/pages/GigDetail.tsx`, `frontend/src/pages/Leaderboard.tsx`, `frontend/src/pages/Showcase.tsx`, `frontend/src/tests/phase2.test.tsx`

**Interfaces:**
- Consumes: Task 3 HTTP contracts exactly as named.
- Produces: routes `/gigs`, `/gigs/:gigId`, `/leaderboard`, `/showcase`.

- [ ] **Step 1:** Write failing Vitest tests: Gigs renders empty state and create form; Leaderboard renders crowned top 3; Showcase renders approved cards; GigDetail renders versions and submit button.
- [ ] **Step 2:** Run `npm test -- --run`; expect FAIL.
- [ ] **Step 3:** Add all new TypeScript types and route constants. Use `api()` from `src/api/client.ts` only — never hardcode `/api`, so Funnel subpaths keep working.
- [ ] **Step 4:** Build the four pages with the existing `Card`, `Button`, `Field`, `Pill`, `Notice` components and the light/dark CSS variables. Showcase includes a printable certificate view per recipient using the certificates endpoint. No Drive copy, no file IDs.
- [ ] **Step 5:** Add nav links in `Layout.tsx` and routes in `App.tsx` inside `withLayout`.
- [ ] **Step 6:** Run `npm run check && npm test -- --run && VITE_GOOGLE_CLIENT_ID=dummy.apps.googleusercontent.com npm run build`; expect PASS.
- [ ] **Step 7:** Commit.

### Task 5: Integration, seed data, deploy, and visual QA

**Files:** controller-owned, no independent subagent.

- [ ] **Step 1:** Merge the four worktrees in dependency order, running full backend + frontend suites after each merge.
- [ ] **Step 2:** Add demo seed gigs only if the demo DB has none, using built-in categories from `seed_categories`; keep it idempotent.
- [ ] **Step 3:** Run the deploy script and verify Tailnet/Funnel URLs from the PC.
- [ ] **Step 4:** Drive the real UI in a browser: login, open Gigs, claim, submit, approve as admin, check leaderboard and showcase, toggle dark theme. Fix any visual defects found.
- [ ] **Step 5:** Push `main`, ping Telegram with URL only if requested, and report what shipped.
