# Plan — per-team Google Drive connections

Goal: when a team owner creates a team, they enter a Google Drive folder link/ID and authorize that team's own Google account. The Supabase service-role key stays server-side only. Students see no Drive IDs, URLs, folder names or share dialogs.

## Global constraints

- No demo mode, no fake credentials, no SQLite fallback.
- Supabase is one shared project; `SUPABASE_SERVICE_ROLE_KEY` is read only from the server environment and never sent to the browser or stored in a team row.
- Drive credentials are per team: one OAuth refresh token per team, encrypted at rest, obtained through a Google consent flow. The browser never receives refresh tokens, client secrets, file IDs, folder IDs or Drive URLs.
- Attachment proxy response stays `{token,name,mime_type,url}` with `url` like `/api/attachments/<token>`.
- Server-side authorization is mandatory; Supabase RLS is defence in depth.
- Frozen API contract:
  - `TeamIn` gains optional `drive_folder_id: str | None = None`; accepts a raw folder ID or a Drive folder URL.
  - `GET /api/drive/oauth/defaults` -> `{redirect_uri: str}`.
  - `POST /api/teams/{team_id}/drive/connect` -> `{authorize_url: str, redirect_uri: str}`; owner/admin only, team-scoped.
  - `GET /api/drive/oauth/callback?code&state` -> redirect to `/create-team?drive=connected` or `/create-team?drive=error&reason=...`.
  - `GET /api/teams/{team_id}/drive/status` -> `{connected: bool, status: str}`; owner/admin only, no identifiers.
  - `POST /api/attachments` returns 409 when the team has no connected Drive.
- OAuth client ID/secret come from server env `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`. Redirect URI env `DRIVE_OAUTH_REDIRECT_URI` is an optional override; when unset the backend derives it from the incoming request to the registered `/api/drive/oauth/callback` route.
- OAuth state is HMAC-signed with the app JWT secret, bound to `team_id` and `user_id`, TTL 600 seconds, single-use.
- Tokens are encrypted with Fernet derived from the app JWT secret. Add `cryptography` to backend requirements and import it lazily.
- Drives use scope `https://www.googleapis.com/auth/drive` so a team can access its own pre-existing folder.
- The frontend uses the existing app JWT session; no Supabase SDK in the browser.

## Task 1 — Backend per-team Drive connection

Own files: `backend/**`, `PRODUCTION_INTEGRATION_REPORT.md`.

Implement:
- Migration `backend/supabase/migrations/0004_team_drive.sql`: add `teams.drive_folder_id text`, `teams.drive_status text not null default 'not_connected'`; create `team_drive_connections` with `team_id uuid primary key references teams`, encrypted token blob, `scope`, `email`, `connected_by`, timestamps; deny-all RLS; index.
- Add `drive_folder_id` to `TeamIn` and persist the extracted folder ID in `create_team`.
- Add signed OAuth state helper, Drive OAuth authorize URL builder, code exchange using `httpx`, encrypted token storage, per-team Drive service factory.
- Add the four frozen HTTP endpoints above. Mount the Drive callback router.
- Change `GoogleDriveStorage`/attachment upload to use the team's OAuth credentials and folder. No team connection => 409. Keep fake/injected Drive services for tests.
- Add backend tests: folder-link extraction, signed state rejection/expiry/replay, encryption round-trip, owner-only/status-no-identifiers, upload blocked without connection, callback stores token and marks team connected. Use a fake `httpx` transport and fake Drive service; no live Google call.
- Run full backend pytest. Commit once on branch `prod/team-drive-backend`. Write `TEAM_DRIVE_BACKEND_REPORT.md`.

## Task 2 — Frontend team creation Drive fields

Own files: `frontend/**`, `README.md`.

Implement:
- Add `drive_folder_id?: string | null` to frontend `TeamIn`.
- On `CreateTeam.tsx`, add a "Google Drive folder" field (link or ID) and a "Connect this Drive now" checkbox, default checked. Explain that only the creator/admin connects Drive and students never see it.
- After `POST /api/teams`, if connect checked call `POST /api/teams/{team_id}/drive/connect` and send the browser to `authorize_url`. If not checked, show the normal join-code card.
- Handle `?drive=connected` and `?drive=error` on the create-team page with a clear notice; no raw IDs or tokens in the UI.
- Add Vitest tests that mock the API and assert the new fields exist, the connect call is made, and no Drive secret/folder value is rendered after success.
- Run `npm run check`, `npm test -- --run`, and `npm run build` with a dummy `VITE_GOOGLE_CLIENT_ID`. Commit once on branch `prod/team-drive-frontend`. Write `TEAM_DRIVE_FRONTEND_REPORT.md`.

## Task 3 — Integrate, review and apply schema

After Tasks 1 and 2 merge to `main`:
- Run full backend + frontend checks and production build.
- Apply `0004_team_drive.sql` to Supabase project `ziommtzueaexxvsfyskl`; verify columns with `information_schema`.
- Dispatch a whole-branch reviewer on the integration diff. Fix only clean, load-bearing findings; re-review the fix diff.
- Do not deploy until the server credentials (`GOOGLE_CLIENT_SECRET`, Supabase service-role key) are present on Pi.
