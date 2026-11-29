# Production integration report

Branch `prod/integration` (base `4af1a5d`). All changes are confined to this worktree. No merge, push, deploy, credential read or token output was performed.

## What changed

### Backend
- `backend/supabase/migrations/0003_production.sql`: `attachments` is now the union schema actually written by the router — `token`, `team_id`, `uploaded_by`, `drive_file_id`, `name`, `mime_type`, `size`, nullable server-only `storage_path`, `created_at`. Added idempotent `alter table ... add column if not exists` statements, a legacy `uploader_id` backfill, a unique token index, and kept the anon/authenticated deny-all RLS policy. All other original idempotent additions were preserved.
- `backend/app/config.py` and `backend/app/db.py`: removed `demo_mode`/`demo_db_path`, the SQLite `DemoStore` branch and every offline fallback. Missing Supabase credentials are now always a hard startup error.
- Deleted `backend/app/auth_demo.py`, `backend/app/demo_store.py` and `backend/tests/test_demo.py`; removed the last demo-store assertion from `test_scoring.py`.
- `backend/app/main.py`: typed the settings override to accept a test double. `/api/auth/google` (direct Google ID-token exchange) remains; no `/api/auth/login` exists.
- `backend/requirements.txt`: added `python-multipart`, `google-auth`, `google-api-python-client`; removed `httpx2` (installed supabase 2.34.1 requires `httpx>=0.26,<0.29`, not `httpx2`). No versions were invented.
- Backend tests updated for the union schema, config fail-closed behaviour, absence of offline modules, and OpenAPI-based confirmation that every router (attachments, teams, roles, categories, gigs, leaderboard/showcase/certificates, auth google, health) is mounted.

### Frontend
- `src/lib/session.ts` is now the single production app-token session (`getAccessToken`/`setAccessToken`/`clearAccessToken`, `getUserId`/`setUserId`/`clearUserId`, `AUTH_CHANGED_EVENT`) using `questboard.access_token` / `questboard.user_id`.
- `api/client.ts` and `AttachmentPicker.tsx` attach that token only. `AuthContext` tracks the token, `TeamContext` uses the token/user id, and `GoogleCallback` stores the backend-issued token and user id. User-facing "demo" strings and the `https://example.org/demo` placeholders were replaced.
- Deleted `src/lib/demo.ts`, `src/lib/supabase.ts`, `src/pages/AuthCallback.tsx` and the `/auth/callback` route/constant. Removed the `@supabase/supabase-js` dependency and updated `package-lock.json`.
- `Showcase.tsx` renders approved work through `AttachmentGallery` using the exact backend `/api/showcase` fields (`links` and `versions`), so images/videos/links resolve only to opaque `/api/attachments/<token>` proxy URLs. `ShowcaseEntry.versions?: VersionOut[]` was added to the existing type; no fields were invented.
- Tests updated to the new token helpers, plus a new `src/tests/session.test.ts`. Phase-2 tests now assert the showcase renders an opaque attachment URL and no Drive identifiers.
- `README.md` lists required server env names only (`GOOGLE_CLIENT_ID`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON`, `GOOGLE_DRIVE_FOLDER_ID`, `QB_JWT_SECRET`); `frontend/.env.example` now contains only `VITE_GOOGLE_CLIENT_ID` and optional `VITE_API_URL`. Stale demo build command in a phase-plan doc was updated.

## Verification (fresh runs, exit codes all 0)

```
$ C:/Users/nilab/questboard/backend/.venv/Scripts/python.exe -m pytest backend/tests -q --disable-warnings
........................................................................ [ 68%]
.................................                                        [100%]
105 passed, 30 warnings in 5.02s

$ cd frontend && npm run check
> questboard-frontend@0.1.0 check
> tsc --noEmit -p tsconfig.json
(no errors)

$ npm test -- --run
Test Files  9 passed (9)
     Tests  31 passed (31)
  Duration  7.67s

$ VITE_GOOGLE_CLIENT_ID=dummy.apps.googleusercontent.com npm run build
vite v5.4.21 building for production...
✓ 1606 modules transformed.
dist/index.html                   1.51 kB │ gzip:  0.71 kB
dist/assets/index-BG6vheeW.css   18.70 kB │ gzip:  4.76 kB
dist/assets/index-D6VZ93sD.js   228.98 kB │ gzip: 70.47 kB
✓ built in 4.35s
```

The built `frontend/dist` was scanned for `demo1234`, demo-mode labels, fake-login strings, `questboard.demo`, `VITE_DEMO_MODE`, `drive.google`, `service_role` and `supabase`: no matches. Backend import graph has no `demo_mode`, `auth_demo`, `demo_store`, `DemoStore` or SQLite references.

## Files created / modified

Created: `PRODUCTION_INTEGRATION_REPORT.md`, `frontend/src/tests/session.test.ts`.
Deleted: `backend/app/auth_demo.py`, `backend/app/demo_store.py`, `backend/tests/test_demo.py`, `frontend/src/lib/demo.ts`, `frontend/src/lib/supabase.ts`, `frontend/src/pages/AuthCallback.tsx`.
Modified: `README.md`, `backend/app/config.py`, `backend/app/db.py`, `backend/app/main.py`, `backend/requirements.txt`, `backend/supabase/migrations/0003_production.sql`, `backend/tests/test_attachments.py`, `backend/tests/test_client_compat.py`, `backend/tests/test_production_auth.py`, `backend/tests/test_production_client.py`, `backend/tests/test_scoring.py`, `docs/superpowers/plans/2026-11-29-phase2-gigs-scoring-showcase.md`, `frontend/.env.example`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/src/App.tsx`, `frontend/src/api/client.ts`, `frontend/src/api/types.ts`, `frontend/src/components/AttachmentPicker.tsx`, `frontend/src/lib/session.ts`, `frontend/src/lib/tokens.ts`, `frontend/src/pages/GigDetail.tsx`, `frontend/src/pages/GoogleCallback.tsx`, `frontend/src/pages/Layout.tsx`, `frontend/src/pages/Showcase.tsx`, `frontend/src/state/AuthContext.tsx`, `frontend/src/state/TeamContext.tsx`, and tests `attachments`, `dashboard`, `phase2`, `production-auth`, `team-context`.

## Remaining risks

- Live PostgreSQL schema has been applied to the dedicated Supabase project (`0001_core`, `0002_phase2`, `0003_production`) and verified by querying `information_schema` for the `users`, `attachments`, and `gig_groups` columns. Live Google tokeninfo and Google Drive were not called; those adapters were exercised only through stubs.
- The production bundle in this verification embeds the dummy Google client id supplied to the build command. Deploy must rebuild with the real `VITE_GOOGLE_CLIENT_ID`; no credential value was read or written here.
- Google OAuth nonce is bound server-side: the browser sends the one-time nonce with the ID token, the backend compares it to the Google claims and records it as consumed (10-minute cache). This closes the replay gap noted in the earlier integration pass.
- Showcase videos uploaded in an earlier browser session are rendered through the opaque attachment link with the generic image fallback unless attachment MIME metadata is available in that session; the link itself remains opaque and safe.
