# Issue #2 — Task 1 backend report

Status: **complete** (branch `issue2/backend`, single commit, no push).

Implemented and verified from measured code:

- `GET /api/me/permissions` returns exactly the ten frozen fields; all `can_*`
  booleans derive from the verified `AuthUser` (owner/admin bypass included).
- `GET /api/guide/status`, `POST /api/guide/publish`, `GET /api/guide` use
  `team_guides` + the private attachment proxy. Guide links are opaque
  `/api/attachments/<token>` paths; no Drive URL, file id, folder id or folder
  name is returned. The ruling was verified in code, not assumed.
- Volunteer/coordinator remain power-based states on existing roles; no new
  role records were introduced. Guide publishing requires `manage_content`
  (admin bypass); drive connect/status are owner/admin and team-scoped.
- Per-team Drive OAuth: signed single-use state (HMAC with app JWT secret,
  600 s TTL, team+user bound, DB-backed nonce ledger), Google consent URL with
  `https://www.googleapis.com/auth/drive`, code exchange via `httpx`, Fernet
  encryption derived from the JWT secret, encrypted per-team refresh tokens,
  and a team-bound Drive service factory. Callback redirects 302 to the app's
  create-team page with only `drive=connected` or
  `drive=error&reason=<allowlisted>`; no token, code, state, email or id in URL.
- `TeamIn.drive_folder_id` accepts a raw id or a Drive folder link and stores
  only the extracted id. `POST /api/attachments` returns 409 when the team has
  no connected Drive. The response remains exactly
  `{token, name, mime_type, url}`.
- Migration `0004_issue2_drive_guide.sql` is added but **not applied** to
  Supabase and **not deployed**. No live Google or Supabase call was made.

## Commit SHA

67e12e9326ce1e9739ffbcd79712fa504665ff98

## Exact test command and output

Command (run from `C:/Users/nilab/questboard-wt-issue2-backend`):

```
backend/.venv/Scripts/python.exe -m pytest backend/tests -q
```

Output:

```
........................................................................ [ 50%]
.......................................................................  [100%]
============================== warnings summary ===============================
backend/tests/test_attachments.py: 17 warnings
backend/tests/test_issue2_drive_oauth.py: 12 warnings
backend/tests/test_issue2_guide.py: 7 warnings
backend/tests/test_issue2_permissions.py: 4 warnings
backend/tests/test_teams.py: 1 warning
  C:\Users\nilab\questboard-wt-issue2-backend\backend\.venv\Lib\site-packages\jwt\api_jwt.py:149: InsecureKeyLengthWarning: The HMAC key is 25 bytes long, which is below the minimum recommended length of 32 bytes for SHA256. See RFC 7518 Section 3.2.
    return self._jws.encode(

backend/tests/test_attachments.py: 11 warnings
backend/tests/test_issue2_drive_oauth.py: 10 warnings
backend/tests/test_issue2_guide.py: 4 warnings
backend/tests/test_issue2_permissions.py: 3 warnings
backend/tests/test_teams.py: 1 warning
  C:\Users\nilab\questboard-wt-issue2-backend\backend\.venv\Lib\site-packages\jwt\api_jwt.py:370: InsecureKeyLengthWarning: The HMAC key is 25 bytes long, which is below the minimum recommended length of 32 bytes for SHA256. See RFC 7518 Section 3.2.
    decoded = self.decode_complete(

backend/tests/test_issue2_drive_oauth.py::test_callback_exchanges_code_stores_encrypted_token_and_redirects
backend/tests/test_issue2_drive_oauth.py::test_callback_rejects_state_replay_and_missing_code
backend/tests/test_issue2_drive_oauth.py::test_upload_uses_team_oauth_token_and_folder
  C:\Users\nilab\questboard-wt-issue2-backend\backend\.venv\Lib\site-packages\jwt\api_jwt.py:149: InsecureKeyLengthWarning: The HMAC key is 17 bytes long, which is below the minimum recommended length of 32 bytes for SHA256. See RFC 7518 Section 3.2.
    return self._jws.encode(

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
143 passed, 73 warnings in 5.07s
```

Baseline before changes was `107 passed`. New tests: 36 (permissions, guide,
Drive OAuth, folder extraction, state tamper/expiry/replay, encryption,
status-no-identifiers, upload gating, opaque guide proxy, migration contract).

## Files changed

Modified:

- `backend/app/config.py` — OAuth client secret, redirect URI, inert legacy config note.
- `backend/app/routers/__init__.py` — mount permission, guide and both Drive routers.
- `backend/app/routers/attachments.py` — team-bound Drive, 409 gate, opaque response preserved.
- `backend/app/schemas/team.py` — optional `drive_folder_id`.
- `backend/app/services/__init__.py` — validated folder extraction on team creation.
- `backend/app/storage.py` — team OAuth Drive service, no service-account path.
- `backend/requirements.txt` — `cryptography>=42.0`.
- `backend/tests/conftest.py` — fake `is_` filter for PostgREST NULL checks.
- `backend/tests/test_attachments.py` — connected-team fixture; OAuth-token builder tests.
- `backend/tests/test_production_client.py` — table-name test includes migration 0004.

Added:

- `backend/app/drive_oauth.py` — state, encryption, exchange, folder extraction.
- `backend/app/routers/drive.py` — four frozen Drive endpoints.
- `backend/app/routers/guide.py` — three frozen guide endpoints.
- `backend/app/routers/me.py` — permissions endpoint.
- `backend/app/services/attachments.py` — shared private attachment storage.
- `backend/supabase/migrations/0004_issue2_drive_guide.sql` — idempotent schema + deny-all RLS.
- `backend/tests/test_issue2_permissions.py`, `test_issue2_guide.py`, `test_issue2_drive_oauth.py`.
- `ISSUE2_BACKEND_REPORT.md` — this report.

No `frontend/**` or `docs/**` file was touched.

## Concerns

- Two pre-existing tests were intentionally updated because the contract changed:
  the Drive builder test now asserts team OAuth credentials and the full
  `drive` scope instead of service-account `drive.file`, and the migration
  table-name test now reads 0003 + 0004. No assertion was weakened to hide a
  failure; all original security assertions remain.
- Migration 0004 must be applied to the real Supabase project before the new
  endpoints can run there. It was not applied, and nothing was deployed.
- `GOOGLE_CLIENT_SECRET` must be present on the server. Missing Google secrets
  fail `/drive/connect` with 503 and the callback redirects with an allowlisted
  error reason; startup/tests still work (no secret is read at import).
- Single-use OAuth state relies on a conditional Supabase update
  (`is_("used_at", "null")`). It is covered by fakes, not live Postgres.
- Attachment downloads now require the owning team's connected Drive. Any
  pre-OAuth attachments would need a data migration/backfill before this
  deploy; no live data was touched here.
- Legacy service-account env fields remain in `Settings` (inert) only to keep
  the existing config test intact; recommend removing them in a later cleanup.
- The SHA line above is embedded before the final commit is created; use
  `git log -1 --format=%H` on this branch for the final HEAD identifier.

## Fix — Task 1 re-review round 1

Status: **complete** (branch `issue2/backend`, one new commit, no push, no amend).

Commit SHA: see `git log -1 --format=%H` on `issue2/backend`. This Fix section is
written before the fix commit is created; the exact SHA is returned to the
controller in the task response and is the branch HEAD after that commit.

Fixes made from measured code:

- `routers/drive.py` and `routers/guide.py` no longer write the literal SQL
  `now()` into `timestamptz` columns. `drive_oauth.timestamp_iso()` supplies a
  real ISO-8601 UTC string for `team_drive_connections.updated_at` and
  `team_guides.updated_at`.
- `drive_oauth._hmac_key()` derives a 32-byte HMAC key with SHA-256 from the
  app JWT secret. Both state signing and verification use it, and the Fernet
  path reuses the same derivation (behaviour unchanged). Short secrets no
  longer impose a key-length dependency; a state signed with the raw secret is
  rejected.
- `config.Settings.drive_oauth_redirect_uri` no longer defaults to the
  host-specific `pi.tailcb8887.ts.net:10000` URL. When unset,
  `drive._redirect_uri()` derives the callback from the incoming request via
  `url_for("oauth_callback")`, preserving the live host and any ASGI root path.
  `DRIVE_OAUTH_REDIRECT_URI` / `QB_DRIVE_OAUTH_REDIRECT_URI` still wins.
  `app_redirect_path()` now strips both the legacy `/api/drive/callback` shape
  and the registered `/api/drive/oauth/callback` route when deriving the app
  redirect path.
- `GET /api/gigs/{gig_id}/groups` adds an additive `member_ids: list[str]` to
  each row, read from `public.group_members` for that group after the same
  `get_gig()` authorization. Sorted user ids only — no names or emails — and
  every pre-existing group field is preserved verbatim.
- `tests/conftest.py` no longer overwrites `updated_at` on fake updates, so a
  real timestamp written by application code is observable to tests.

## Exact test command and output (after fix)

Command (run from `C:/Users/nilab/questboard-wt-issue2-backend`):

```
backend/.venv/Scripts/python.exe -m pytest backend/tests -q
```

Output:

```
........................................................................ [ 47%]
........................................................................ [ 94%]
........                                                                 [100%]
============================== warnings summary ===============================
backend/tests/test_attachments.py: 17 warnings
backend/tests/test_issue2_drive_oauth.py: 15 warnings
backend/tests/test_issue2_groups.py: 3 warnings
backend/tests/test_issue2_guide.py: 8 warnings
backend/tests/test_issue2_permissions.py: 4 warnings
backend/tests/test_teams.py: 1 warning
  C:\Users\nilab\questboard-wt-issue2-backend\backend\.venv\Lib\site-packages\jwt\api_jwt.py:149: InsecureKeyLengthWarning: The HMAC key is 25 bytes long, which is below the minimum recommended length of 32 bytes for SHA256. See RFC 7518 Section 3.2.
    return self._jws.encode(

backend/tests/test_attachments.py: 11 warnings
backend/tests/test_issue2_drive_oauth.py: 13 warnings
backend/tests/test_issue2_groups.py: 2 warnings
backend/tests/test_issue2_guide.py: 5 warnings
backend/tests/test_issue2_permissions.py: 3 warnings
backend/tests/test_teams.py: 1 warning
  C:\Users\nilab\questboard-wt-issue2-backend\backend\.venv\Lib\site-packages\jwt\api_jwt.py:370: InsecureKeyLengthWarning: The HMAC key is 25 bytes long, which is below the minimum recommended length of 32 bytes for SHA256. See RFC 7518 Section 3.2.
    decoded = self.decode_complete(

backend/tests/test_issue2_drive_oauth.py::test_callback_stores_a_real_timestamp_not_sql_now
backend/tests/test_issue2_drive_oauth.py::test_redirect_uri_is_derived_from_request_when_unset
backend/tests/test_issue2_drive_oauth.py::test_derived_redirect_uses_request_host_and_root_path
backend/tests/test_issue2_drive_oauth.py::test_callback_exchanges_code_stores_encrypted_token_and_redirects
backend/tests/test_issue2_drive_oauth.py::test_callback_rejects_state_replay_and_missing_code
backend/tests/test_issue2_drive_oauth.py::test_upload_uses_team_oauth_token_and_folder
  C:\Users\nilab\questboard-wt-issue2-backend\backend\.venv\Lib\site-packages\jwt\api_jwt.py:149: InsecureKeyLengthWarning: The HMAC key is 17 bytes long, which is below the minimum recommended length of 32 bytes for SHA256. See RFC 7518 Section 3.2.
    return self._jws.encode(

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
152 passed, 89 warnings in 5.60s
```

Baseline before the fix was `143 passed`; nine new tests cover the four fixes
(real timestamps, derived HMAC with a short secret, request-derived redirect
URI, and member ids including non-lead members).

## Files changed (fix)

Modified:

- `backend/app/config.py` — removed host-specific redirect default; unset is None.
- `backend/app/drive_oauth.py` — 32-byte SHA-256 HMAC key, shared key derivation,
  real ISO timestamp helper, callback-path derivation support.
- `backend/app/routers/drive.py` — request-derived redirect URI; ISO timestamp.
- `backend/app/routers/gigs.py` — additive `member_ids` on group rows.
- `backend/app/routers/guide.py` — ISO timestamp.
- `backend/tests/conftest.py` — fake preserves written `updated_at`.
- `backend/tests/test_issue2_drive_oauth.py` — HMAC/derivation, timestamp and
  request-derived redirect tests.
- `backend/tests/test_issue2_guide.py` — real publish timestamp test.
- `backend/tests/test_production_client.py` — no host default / env override.
- `ISSUE2_BACKEND_REPORT.md` — this Fix section.

Added:

- `backend/tests/test_issue2_groups.py` — member ids plus authorization/no-leak
  regression tests.

No `frontend/**` or `docs/**` file was touched.

## Remaining concerns (after fix)

- A request-derived callback uses the request scheme and host. Behind an HTTPS
  terminator, either forward proxy headers or set `DRIVE_OAUTH_REDIRECT_URI` to
  the canonical HTTPS URL (the env override wins), or Google may reject the
  exchange because the registered redirect URI does not match.
- A configured override still using the legacy `/api/drive/callback` shape is
  accepted for app-path derivation but does not match the registered route
  `/api/drive/oauth/callback`; new deployments should configure the registered
  route.
- Migration 0004 is still not applied to Supabase and nothing was deployed. No
  live PostgREST/Google call was made, so actual acceptance of the ISO
  timestamp by the deployed database was not exercised.
- `member_ids` performs one `group_members` query per group. That is fine for
  current group counts, but a batched query is preferable if group lists grow.
- The remaining jwt `InsecureKeyLengthWarning` entries come from short test
  JWT keys, not from the OAuth HMAC key, which is now always 32 bytes.
