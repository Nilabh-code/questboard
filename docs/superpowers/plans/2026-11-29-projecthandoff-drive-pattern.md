# ProjectHandoff-style per-team Drive — implementation plan

Base: `main` (`08df8c84890e14615dd1e9561b95438a21c9a111`)
Spec: `docs/superpowers/specs/2026-11-29-projecthandoff-drive-pattern.md`

## Global constraints

- No real credentials, IDs, tokens, secrets, or folder URLs in code, tests, logs, docs, or commit messages.
- No predefined/global Drive client. `GOOGLE_CLIENT_ID` is sign-in only. `GOOGLE_CLIENT_SECRET` is removed from Drive usage.
- Browser never sees stored client secrets, refresh tokens, Drive file/folder IDs, folder URLs, or share dialogs.
- Attachment response stays `{token,name,mime_type,url}` with `url` like `/api/attachments/<token>`.
- No demo mode, fake login, fake credentials, or SQLite fallback.
- Callback path and sign-in redirect URIs stay unchanged.

## Task 1 — backend + docs (worktree `C:/Users/nilab/questboard-wt-teamdrive-backend`, branch `drive-like-ph/backend`)

Owns only:
- `backend/app/config.py`
- `backend/app/drive_oauth.py`
- `backend/app/routers/drive.py`
- `backend/app/routers/teams.py`
- `backend/app/routers/attachments.py`
- `backend/app/routers/guide.py`
- `backend/app/schemas/team.py`
- `backend/app/services/teams.py`
- `backend/app/services/attachments.py`
- `backend/app/storage.py`
- `backend/tests/*`
- `docs/GOOGLE_DRIVE_SETUP.md`
- `.gitignore`

Required behavior:
1. `TeamIn` requires `drive_client_id` and `drive_client_secret`; `drive_folder_id` removed from creation. Reject empty strings with HTTP 422.
2. On team create, call `set_team_client(...)` writing `.tokens/teams/<team_id>/oauth_client.json` (atomic, `0600`). Do not persist the client secret in Supabase.
3. `drive_oauth.py` exposes: `set_team_client`, `team_client`, `team_token_exists`, `save_team_token`, `read_team_token`, `team_authorize_url`, `exchange_team_code`, `connected_drive`, plus existing `issue_state`/`verify_state`/`consume_state`. Remove `client_id_and_secret`, `encrypt_token`, `decrypt_token`, `drive_secret`, and all env-client constants.
4. `drive/connect` uses the stored team client only; if missing, 409/503 "complete team creation with Drive credentials".
5. `drive/callback` exchanges with the stored team client and writes `token.json`. Never echo tokens.
6. Add `POST /api/teams/{team_id}/drive/folder` with `drive_folder_id`/link validation, admin check, update `teams.drive_folder_id`, return only coarse status.
7. `GET /api/drive/status` returns only `{connected: bool, status: "ok"|"reconnect"}` — no folder URL, no email, no IDs.
8. `connected_drive` reads the team folder from Supabase and token/client from files; returns refresh token, folder id, client id, client secret, email for backend adapter only.
9. `storage.py` `build_drive_service(refresh_token, client_id, client_secret)` and `GoogleDriveStorage.for_team(refresh_token, folder_id, client_id, client_secret)` take explicit per-team credentials; remove env fallbacks.
10. `attachments.py` signatures take `settings` instead of JWT secret for connection lookup; `drive_for_attachment` binds with all per-team values.
11. Tests: mandatory fields, per-team client/token isolation, no global fallback, callback with team client, folder endpoint, opaque proxy, reconnect 409, no real values. Update all existing tests to new signatures.

## Task 2 — frontend + tests (worktree `C:/Users/nilab/questboard-wt-teamdrive-frontend`, branch `drive-like-ph/frontend`)

Owns only `frontend/src/**`.

Required behavior:
1. `TeamCreate` request type requires `drive_client_id` and `drive_client_secret`; removes `drive_folder_id` from create payload.
2. Create form fields: Team name, Google OAuth client ID, Google OAuth client secret (`type=password`), plus the exact callback URI fetched from `/api/drive/oauth/defaults` with copy button and short setup help.
3. On submit, POST create with the exact keys above; if `authorize_url` is returned use it, otherwise POST `/api/teams/{id}/drive/connect` with no body and redirect. Never expose secret after input.
4. `?drive=connected` success view: show success and a folder-link input that POSTs to `/api/teams/{id}/drive/folder`; then reload `/api/drive/status` coarse status. `?drive=error` shows reconnect instructions.
5. Admin Drive panel shows only connected/reconnect status and a "Reconnect Drive" action posting to `/api/teams/{id}/drive/connect` with no body; no Drive URL, folder name, file ID, or share dialog.
6. Update tests to assert exact POST body keys, password input, no secret in rendered DOM after submit, and opaque status shape.

## Verification

- Backend: `backend/.venv/Scripts/python.exe -m pytest backend/tests -q` (or project venv) from each worktree.
- Frontend: `npm run check`, `npm test -- --run`, `VITE_GOOGLE_CLIENT_ID=<existing env value> npm run build`.
- Search all changed files for literal `GOOGLE_CLIENT_SECRET`, real-looking client IDs/secrets, folder URLs, or demo strings.
