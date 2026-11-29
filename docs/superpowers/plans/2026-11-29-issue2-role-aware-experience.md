# Plan — Issue #2: role-aware volunteer experience, guide and per-team Drive

Issue: https://github.com/Nilabh-code/questboard/issues/2

Goal: make Questboard legible for a volunteer who has no management or review power, while keeping all authorization server-side. Fold in the parked per-team Drive connection work so an owner connects their own Google Drive when creating a team. No demo mode, no fake credentials, no SQLite fallback.

## Global constraints

- Production only: Supabase Postgres + server-side Google/Drive credentials. No demo strings, fake login, SQLite fallback, or fake credentials in code or built assets.
- Students/volunteers see only Questboard UI and opaque attachment references. Never Drive URLs, file IDs, folder IDs, folder names, refresh tokens, client secrets, share dialogs, or Supabase service-role keys.
- Server-side authorization is mandatory; Supabase RLS is defence in depth.
- Attachment proxy response stays `{token,name,mime_type,url}` with `url` like `/api/attachments/<token>`.
- Hide a control in the UI is not sufficient: every hidden control must also be denied by an API guard.
- No direct Google or Supabase live calls in tests. Use fakes only. Do not log or commit secrets.
- Google auth remains direct ID-token verification; app issues its own HS256 JWT.
- Frozen API contract:
  - `GET /api/me/permissions` → `{team_id,status,powers,category_ids,is_admin,is_owner,can_manage_members,can_manage_roles,can_post_gig,can_review}`. Requires app JWT; works with no team. Never returns secrets.
  - `GET /api/guide/status` → `{published:boolean,can_publish:boolean}` for active members.
  - `POST /api/guide/publish` (multipart `file`) → `{token,name,mime_type,url}`; requires `can_publish` (`admin` or `manage_content` or `post_gig`), team-scoped.
  - `GET /api/guide` → `{token,name,mime_type,url}` or 404; active members only.
  - `GET /api/drive/oauth/defaults` → `{redirect_uri:string}`.
  - `POST /api/teams/{team_id}/drive/connect` → `{authorize_url:string,redirect_uri:string}`; owner/admin only.
  - `GET /api/drive/oauth/callback?code&state` → 302 to the app's create-team page with `?drive=connected` or `?drive=error&reason=...`; no token or ID in the URL.
  - `GET /api/teams/{team_id}/drive/status` → `{connected:boolean,status:string}`; owner/admin only, no identifiers.
  - `POST /api/attachments` → 409 when the team has no connected Drive.
- Per-team Drive env: one app-wide OAuth client id/secret from `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`; redirect from `DRIVE_OAUTH_REDIRECT_URI` (default derived by the backend). Supabase service-role key stays only in server env.
- OAuth state is HMAC-signed with the app JWT secret, bound to `team_id` and `user_id`, TTL 600 seconds, single-use. Tokens are Fernet-encrypted with a key derived from the JWT secret. Add `cryptography` lazily.
- Drive scope is `https://www.googleapis.com/auth/drive` so a team can use its own pre-existing folder.

## Task 1 — Backend permissions, guide and per-team Drive

Own files: `backend/**`, `PRODUCTION_INTEGRATION_REPORT.md`. Do not touch `frontend/**` or `docs/**` outside the report.

Implement:
- Add `/api/me/permissions` from the verified `AuthUser`; boolean powers derived from `admin`, `manage_members`, `manage_roles`, `post_gig`, `review_submissions`/`review_gigs`, `manage_content`.
- Add migration `backend/supabase/migrations/0004_issue2_drive_guide.sql`: `teams.drive_folder_id text`, `teams.drive_status text not null default 'not_connected'`, `team_drive_connections` (team_id pk, encrypted token, scope, email, connected_by, timestamps, deny-all RLS), `team_guides` (team_id pk, attachment_token, name, mime_type, published_by, updated_at, deny-all RLS), indexes. Idempotent.
- Add `drive_folder_id: str | None` to `TeamIn`; accept raw folder ID or Drive folder URL and store only the extracted ID.
- Add signed state helper, Google OAuth authorize URL builder, code exchange via `httpx`, encrypted refresh-token storage, per-team Drive service factory, and the four frozen Drive endpoints. Mount the callback router through `routers/__init__.py`.
- Change `GoogleDriveStorage`/attachment upload to use the team's OAuth credentials and folder. No team connection → 409. Keep injectable/fake Drive service for tests. Preserve the opaque attachment response.
- Add guide endpoints backed by `team_guides`; publishing reuses the private attachment proxy.
- Add backend tests: permission shape, volunteer denial of admin/guide-publish/drive-connect endpoints, folder-link extraction, state rejection/expiry/replay, encryption round-trip, status without identifiers, upload blocked without connection, guide publish/read through opaque token. Use fakes only.
- Run full backend pytest. Commit once on branch `issue2/backend`. Write `ISSUE2_BACKEND_REPORT.md` in repo root with status, commit, test command/output, concerns.

## Task 2 — Frontend role-aware UI, guide and team Drive fields

Own files: `frontend/**`. Do not touch `backend/**` or `docs/**`.

Implement:
- Add TypeScript types for the frozen responses above.
- Replace `TeamContext`'s admin-endpoint probing with `GET /api/me/permissions`; expose `canManageMembers`, `canPostGig`, `canReview`, `canPublishGuide`, `myRole`.
- `Layout`: filter nav. Always show Overview, Gigs, Guide, Leaderboard, Showcase. Show Create a team / Join with code / Team admin only when `canManageMembers`. Theme switch stays in the header.
- `Dashboard`: role-aware. Volunteers see “Your tasks”, “Needs your reply” (when reviewer), “Due this week”, and an “Open the volunteer guide” card. Managers keep creation/join/admin cards.
- `Gigs`: hide the post form unless `canPostGig`; add “My work” as the default view for non-managers and a “Needs your reply” filter for reviewers.
- `GigDetail`: hide approve/request-changes controls unless `canReview`; keep version/comment/attachment controls for active members.
- `Admin`: redirect non-managers to dashboard and never render the member list for them.
- Add `Guide.tsx` at `/guide`: active members can see published status and open the guide through `/api/attachments/<token>`; managers can publish a file. Never render Drive IDs/URLs/tokens other than the opaque proxy path.
- `CreateTeam.tsx`: add optional “Google Drive folder (link or ID)” field and “Connect this Drive now” checkbox (default checked). After team creation, call connect and navigate to `authorize_url` when checked; handle `?drive=connected` and `?drive=error` notices without showing IDs or secrets.
- Add Vitest tests for nav filtering, dashboard labels, hidden post/review controls, guide gating, create-team fields/connect call, and no Drive secret/folder value in DOM.
- Run `npm run check`, `npm test -- --run`, and `npm run build` with a dummy `VITE_GOOGLE_CLIENT_ID`. Commit once on branch `issue2/frontend`. Write `ISSUE2_FRONTEND_REPORT.md` in repo root.

## Task 3 — Docs

Own files: `docs/VOLUNTEER_GUIDE.md`, `docs/GOOGLE_DRIVE_SETUP.md`, `README.md`. Do not touch code or other docs.

Implement:
- Write a short volunteer guide in Questboard vocabulary: join with code, wait for approval, claim a gig, add versions, comment, read the guide, see badges/certificates; what volunteers cannot do.
- Write Google Drive setup: Google Cloud OAuth client, both authorized redirect URIs (`https://pi.tailcb8887.ts.net:10000/questboard/api/drive/oauth/callback`, `http://192.168.1.81:8500/api/drive/oauth/callback`), test users for unverified consent screen, full Drive scope reason, per-team folder/connect flow, reconnect on stale credentials, and secret regeneration. Never include real secrets.
- Update README with the new volunteer nav, guide route, and per-team Drive creation field.
- Commit once on branch `issue2/docs`. Write `ISSUE2_DOCS_REPORT.md` in repo root.

## Integration

After all three branches are reviewed:
- Merge in dependency order backend → frontend → docs into `main`, running integrated checks after each merge.
- Run full backend pytest, frontend `npm run check`, `npm test -- --run`, production build, and a dist scan for demo/fake/secret strings.
- Push `origin main`. Do not deploy to Pi or apply the Supabase migration unless explicitly asked.
