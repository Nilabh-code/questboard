---
name: per-team-drive-client-credentials
date: 2026-11-29
spec: docs/superpowers/specs/2026-11-29-per-team-drive-client-credentials.md
---

# Per-team Drive client credentials — plan

Base commit: `08df8c84890e14615dd1e9561b95438a21c9a111`.

## Global constraints

- Verbatim user rule: "keep that secret as an input and the ID also as an input ... no predefined value for it".
- No real credentials, IDs, tokens or secrets in files, tests, logs or docs.
- No global/predefined Drive client ID or secret; per-team values only.
- `GOOGLE_CLIENT_ID` is sign-in only; never Drive.
- Browser never sees Drive identifiers, secrets, tokens or share dialogs.
- Attachment response shape stays `{token,name,mime_type,url}`.
- No demo mode, fake credentials or SQLite fallback.
- Commit messages must not contain secrets.
- Delegation model is globally pinned to `ocg/hy4-flash-free`; `delegate_task` exposes no model parameter here.

## Task 1 — Backend, migration and docs

Owns only:

- `backend/app/schemas/team.py`
- `backend/app/services/__init__.py`
- `backend/app/drive_oauth.py`
- `backend/app/routers/drive.py`
- `backend/app/config.py`
- `backend/app/storage.py`
- `backend/app/services/attachments.py`
- `backend/supabase/migrations/0005_per_team_drive_client.sql`
- `backend/tests/**`
- `docs/GOOGLE_DRIVE_SETUP.md`
- `README.md`

Interface to freeze for Task 2:

- `TeamIn` gains required strings `drive_client_id`, `drive_client_secret`, `drive_folder_id`.
- `POST /api/teams` returns unchanged `TeamOut`; validation failures are HTTP 422 and never echo the client secret.
- `POST /api/teams/{team_id}/drive/connect` takes no body and uses the team's stored client ID/secret.
- `GET /api/drive/oauth/defaults` remains `{redirect_uri}`.
- `connected_drive()` exposes decrypted `client_id` and `client_secret` to the server-side storage adapter only.

Done means:

- Backend suite passes with `backend/.venv/Scripts/python.exe -m pytest backend/tests -q` (or the documented equivalent).
- A migration test asserts `0005` is idempotent, encrypts the secret, and denies direct access.
- Docs contain no global Drive env instructions and no real values.

## Task 2 — Frontend creation form and tests

Owns only:

- `frontend/src/api/types.ts`
- `frontend/src/pages/CreateTeam.tsx`
- `frontend/src/tests/issue2.test.tsx`

Requirements:

- Add required, clearly labelled inputs for Drive client ID, Drive client secret and Drive folder link/ID.
- No default, placeholder real value, hidden prefilled value or env-derived Drive value.
- Remove the "connect later / skip Drive" path from team creation; all three values are required before submit.
- Clear the client secret value from React state after a successful submit; never render it after submission.
- Keep Drive notices opaque; no IDs, secrets or reason text.
- Add tests proving required fields, the exact POST body keys (`drive_client_id`, `drive_client_secret`, `drive_folder_id`), no secret echo, no skip path, and no Drive identifiers in rendered HTML.

Done means:

- `npm run check`, `npm test -- --run`, and `VITE_GOOGLE_CLIENT_ID=<dummy> npm run build` pass with dummy sign-in ID only.
- No test or source file contains a real credential.

## Integration

- Run both suites from the merged branch.
- Apply migration `0005` to the dedicated `questboard` Supabase project and verify columns.
- Deploy to Pi only after all gates pass.
