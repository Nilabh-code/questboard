# Questboard Production Supabase + Drive Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Replace the Pi SQLite demo with a production Questboard backed by Supabase Postgres and admin/teacher-only Google Drive storage, with Google sign-in, real uploads, and no fake login or demo credentials.

**Architecture:** FastAPI remains the API boundary and keeps its current service/router interfaces. A new Supabase client replaces the SQLite demo store; a new storage layer uploads media to a private Drive folder and exposes only opaque platform attachment tokens. Frontend drops demo mode and exposes category-aware attachment UI (gallery/camera/GitHub/link/video) while never showing Drive names, IDs, or share dialogs.

**Tech Stack:** FastAPI, supabase-py, Supabase Postgres, Google Drive API service account/OAuth, React/TypeScript/Vite, JWT, Pi deployment.

**Spec:** `docs/superpowers/specs/2026-11-29-universal-collaboration-platform-design.md`

## Global Constraints

- "Drive only gets added from the admin panels or from the teachers panels no student should ever be able to see any Google Drive or anything They should just see the platform itself OK"
- "for Art and grad there should be add for add from gallery and and open camera take a picture and stuff like that for coders there should be add from GitHub and or add a link a video photo screenshot anything so like it should be wide versatile so everyone should be able to use it perfectly no issues should be there"
- No demo mode in production build. No fake credentials. No SQLite fallback.
- Students see only Questboard UI and opaque attachment references; never Drive URLs, file IDs, folder IDs, or share dialogs.
- Google sign-in stays direct ID-token verification through Google tokeninfo; no Supabase auth-provider dependency.
- Server-side authorization remains mandatory; RLS is defense in depth, not the only gate.
- All secrets stay in server-side `.env`/credential files; none in chat, frontend bundle, or git.

## Review Focus

- Missing Supabase credentials must fail loudly at startup, not silently fall back to demo/SQLite.
- A student upload must be stored in Drive without revealing Drive metadata to the student.
- A non-admin/teacher must not be able to call any Drive-backed endpoint by guessing an ID.
- Gallery/camera capture on HTTPS Funnel and localhost must produce a real file upload, not just a link.
- Existing services/routers must keep working against the new client interface without shape drift.

## File Structure

- `backend/app/config.py` — production-only settings and credential validation.
- `backend/app/db.py` — Supabase client selection, removes demo fallback.
- `backend/app/supabase_client.py` — Supabase service-role client factory.
- `backend/app/storage.py` — Drive adapter and opaque attachment token resolution.
- `backend/app/routers/attachments.py` — upload/attachment endpoints.
- `backend/app/main.py` — mount attachments, remove demo auth endpoints.
- `backend/app/auth_google.py` — provision users into Supabase.
- `backend/supabase/migrations/0003_production.sql` — final schema, RLS, policies, indexes.
- `frontend/src/pages/Login.tsx` — Google-only sign-in.
- `frontend/src/components/AttachmentPicker.tsx` — category-aware gallery/camera/GitHub/link/video UI.
- `frontend/src/pages/GigDetail.tsx` — renders opaque attachments.
- `deploy/deploy-production.sh` — Pi production deploy.

## Tasks

### Task 1: Supabase production client and schema

**Files:**
- Create `backend/app/supabase_client.py`
- Modify `backend/app/config.py`, `backend/app/db.py`
- Create `backend/supabase/migrations/0003_production.sql`
- Test `backend/tests/test_production_client.py`

**Interfaces:**
- Consumes: current `client.table(...).insert(...).select(...).eq(...).execute()` interface used by services.
- Produces: `get_production_client()` returning a Supabase client; startup raises if credentials absent.

- [ ] Write tests that fail startup when `SUPABASE_URL`/`SUPABASE_SERVICE_ROLE_KEY` are absent and pass when present.
- [ ] Implement config validation and Supabase client factory.
- [ ] Apply final Postgres schema with parent-child FKs, indexes on team_id/gig_id/group_id/user_id, and RLS enabled on all app tables.
- [ ] Count columns for every table and verify migration matches the service interface.
- [ ] Commit.

### Task 2: Production auth, no demo login

**Files:**
- Modify `backend/app/auth_google.py`, `backend/app/security.py`, `backend/app/main.py`, `frontend/src/pages/Login.tsx`, `frontend/src/state/AuthContext.tsx`
- Test `backend/tests/test_production_auth.py`, `frontend/src/tests/production-auth.test.tsx`

**Interfaces:**
- Consumes: `get_production_client()`, Google tokeninfo verification.
- Produces: Google-only login and normal app JWT; no `/api/auth/login` demo endpoint.

- [ ] Write failing tests that demo login endpoint is absent and Google token exchange creates/returns a Supabase user.
- [ ] Remove fake login endpoint and UI copy.
- [ ] Keep direct Google ID-token verification and app JWT issuance.
- [ ] Frontend production build shows only Google sign-in.
- [ ] Commit.

### Task 3: Drive storage adapter and attachment endpoints

**Files:**
- Create `backend/app/storage.py`, `backend/app/routers/attachments.py`
- Modify `backend/app/routers/__init__.py`, `backend/app/main.py`
- Test `backend/tests/test_attachments.py`

**Interfaces:**
- Consumes: authenticated user from `security.py`, production client.
- Produces: `POST /api/attachments` and `GET /api/attachments/{token}` returning opaque references only.

- [ ] Write failing tests for student upload, non-member 404, admin-only Drive metadata, and opaque token response.
- [ ] Implement Drive adapter: private team folder by default, admin/teacher-only metadata route.
- [ ] Ensure responses never contain `drive.google.com`, file IDs, folder IDs, or share URLs for students.
- [ ] Commit.

### Task 4: Category-aware attachment UI

**Files:**
- Create `frontend/src/components/AttachmentPicker.tsx`
- Modify `frontend/src/pages/GigDetail.tsx`, `frontend/src/api/types.ts`
- Test `frontend/src/tests/attachments.test.tsx`

**Interfaces:**
- Consumes: `/api/attachments`, existing version/comment payloads.
- Produces: Art/Craft gallery + camera inputs; coder GitHub + link + image/video inputs; all categories accept links and files.

- [ ] Write failing tests for camera/gallery accept attributes, GitHub/link fields, and absence of Drive copy.
- [ ] Implement picker and attach opaque tokens to version submissions.
- [ ] Render uploaded images/videos in version and showcase views without exposing Drive URLs.
- [ ] Commit.

### Task 5: Production deployment and verification

**Files:**
- Create `deploy/deploy-production.sh`
- Modify `.env.example`, `README.md`
- Test: full backend + frontend suites, live Pi smoke.

- [ ] Remove demo env flags from deploy script and Pi env template.
- [ ] Add Supabase and Drive credential variables with exact names.
- [ ] Deploy to Pi, run migrations, restart, and verify: Google login, team create, join approval, gig create, file upload, showcase render, leaderboard.
- [ ] Commit, push, and report live URL.
