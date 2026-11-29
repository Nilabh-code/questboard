# Issue #2 — Task 3 (Docs) report

**Status:** Complete. Documentation written and committed on branch `issue2/docs`.

**Branch:** `issue2/docs`
**Commit SHA:** `6d7ec4086f53153f8f13306eecc7487914f69dd3` (short `6d7ec40`)
**Commit message:** `docs: volunteer guide, per-team Drive setup, and README nav`
**Commit scope:** exactly the three owned paths; no `git add -A`, no push.

## Files changed

- `docs/VOLUNTEER_GUIDE.md` (new) — short, friendly volunteer guide in
  Questboard vocabulary: join with code, wait for approval, claim a gig, add
  versions, comment, read the guide at `/guide`, see badges/certificates, and
  the five-section nav. Explicit "what volunteers cannot do" list: create
  teams, manage members/roles, post gigs, review/approve, publish the guide, or
  see Drive IDs/links.
- `docs/GOOGLE_DRIVE_SETUP.md` (new) — Google Cloud OAuth client, both authorized
  redirect URIs (Funnel `/questboard` subpath and LAN root), test users for the
  unverified consent screen, why the full `https://www.googleapis.com/auth/drive`
  scope is requested, per-team folder/connect flow, reconnect on stale
  credentials, and secret regeneration (client secret, client ID, JWT secret).
  Placeholders only — no real secrets, tokens or credentials.
- `README.md` (modified) — added volunteer nav (`/overview`, `/gigs`, `/guide`,
  `/leaderboard`, `/showcase`), the guide route and doc links, the per-team
  "Google Drive folder (link or ID)" / "Connect this Drive now" creation
  fields, per-team Drive env vars, and an accurate status note.

`ISSUE2_DOCS_REPORT.md` (this file) is intentionally left untracked; the task
required committing exactly the three paths above.

## Accuracy notes

- The README explicitly states the `0004_issue2_drive_guide.sql` migration has
  **not** been applied and these Issue #2 changes have **not** been deployed.
  No claim is made that either is live; the existing "Live" URLs are attributed
  to the earlier production build.
- No real secrets, tokens, IDs or credentials appear in any doc. Redirect URIs,
  hostnames and folder-field labels are the ones specified in the task brief and
  the frozen API/plan.

## Concerns

- This worktree is on the docs branch only; the Issue #2 backend/frontend
  branches are not merged here. The docs describe the frozen Issue #2 contract
  and planned UI labels/routes. After the backend → frontend → docs merges,
  verify that `/overview`, `/guide`, the five nav labels, the "Google Drive
  folder (link or ID)" field, and the "Connect this Drive now" checkbox match
  the shipped frontend exactly, and that the backend endpoints behave as
  documented (guard denials, 409 without a connection, opaque attachments).
- Google may reject the plain-HTTP LAN redirect URI outside a testing/unverified
  consent screen; the setup doc calls this out and points to the Funnel HTTPS
  URI as the fallback.
- Rotating `QB_JWT_SECRET` invalidates the Fernet-encrypted stored refresh
  tokens and the OAuth state HMAC; the setup doc warns that all teams must
  reconnect afterward. Confirm this matches the final backend implementation
  during integration.
- No tests or builds were run — this task is documentation only.

## Controller correction (post-review)

- Authorized redirect URIs corrected to the registered backend route
  `/api/drive/oauth/callback` (was `/api/drive/callback`, which would never
  match the mounted OAuth callback). The server now derives the redirect URI
  from the incoming request when `DRIVE_OAUTH_REDIRECT_URI` is unset, so the
  setup text no longer claims a hardcoded Funnel default.
- Fixed the "manages" typo in the volunteer guide.
- Backend re-review confirmed `QB_JWT_SECRET` derives both the OAuth state HMAC
  key and the Fernet refresh-token key, so the rotation warning is accurate.
