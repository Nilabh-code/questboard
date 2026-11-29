# Questboard

Universal team collaboration and work-offload platform. Ecolosium is the first team, but the product has no school-specific assumptions.

## Production

Google sign-in is the only login. The browser receives a backend-issued app token; Supabase, Google Drive and all file identifiers stay server-side. Attachments are served only through authenticated `/api/attachments/<token>` proxy URLs, and RLS denies direct browser access to attachment rows. There is no offline mode, no seeded credential and no SQLite fallback.

### Required server environment

Set these in the server environment only. Never place them in frontend `.env` files or commit their values:

- `GOOGLE_CLIENT_ID` (browser sign-in only; not a Drive credential)
- `DRIVE_OAUTH_REDIRECT_URI` (optional; defaults to the Funnel callback URI)
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`
- `QB_JWT_SECRET`

Google Drive has **no** global client ID/secret, service-account JSON or folder
ID in the server environment. The team creator supplies that team's own Google
OAuth client ID and secret at team creation, and the team's Drive folder is
chosen for that team after consent. None of these are predefined on the host.
Per-team client and token files live under the optional `QB_DRIVE_TOKEN_DIR`
(default `.tokens`) on the server; they are never committed or sent to the
browser.

The frontend needs only `VITE_GOOGLE_CLIENT_ID` and, when the API is on another origin, `VITE_API_URL`. See `frontend/.env.example`.

## Volunteers

Approved members (volunteers) always see five navigation sections:

- **Overview** — `/overview`
- **Gigs** — `/gigs`
- **Guide** — `/guide` (the team's published volunteer guide)
- **Leaderboard** — `/leaderboard`
- **Showcase** — `/showcase`

Create a team, Join with code and Team admin appear only for members with
management powers. See [the volunteer guide](docs/VOLUNTEER_GUIDE.md) for the
join-with-code, approval, gig, version, comment, guide, badge and certificate
flow, and for what volunteers cannot do.

## Per-team Google Drive

Each team brings its own Google OAuth client. The team creator supplies that
team's Google client ID and secret when creating the team; there is no global
Drive client, service account or predefined folder. The secret is written to a
private per-team file under `QB_DRIVE_TOKEN_DIR` (default `.tokens`), never
returned to the browser or stored in the database. After OAuth consent, a team
admin selects the team's private folder via
`POST /api/teams/{team_id}/drive/folder` (folder link or ID). Only the folder ID is
stored; no Drive link, ID or token is ever shown to volunteers. See
[Google Drive setup](docs/GOOGLE_DRIVE_SETUP.md) for the OAuth client, redirect
URIs, test users, scope, reconnect and secret-rotation details.

> **Issue #2 status:** these role-aware, guide and per-team Drive changes are
> merged into `main`. The `0004_issue2_drive_guide.sql` migration **has** been
> applied and schema-verified in the dedicated Supabase project, but the code
> has **not** been deployed to the Pi. The URLs below reflect the earlier
> deployed build.

## Live

- Tailscale Funnel: `https://pi.tailcb8887.ts.net:10000/questboard/`
- Tailnet only: `http://pi.tailcb8887.ts.net:8501`
- LAN: `http://192.168.1.81:8500`
- Planned public name: `dav49.is-a.dev` (registration PR in `is-a-dev/register`)

## Layout

- `backend/app/` — FastAPI app, auth guards, services and routers.
- `backend/supabase/migrations/` — source-of-truth Postgres schema and RLS policies.
- `frontend/src/` — React + TypeScript + Vite SPA with Tailwind tokens and a light/dark switch.
- `docs/superpowers/` — design spec and phase plans.

## Local checks

```bash
cd frontend
npm ci
npm run check
npm test -- --run
VITE_GOOGLE_CLIENT_ID=dummy.apps.googleusercontent.com npm run build
```

```bash
cd ..
backend/.venv/Scripts/python.exe -m pytest backend/tests -q
```

## Deploy

The deploy script lives outside this repo at:

`D:/projecthandoff-redesign/.superpowers/sdd/2026-11-29-questboard-phase1-onboarding-roles/deploy/deploy.sh`

It rebuilds the frontend, syncs backend code and the built SPA to the Pi, refreshes dependencies, restarts only Questboard, and verifies health. It does not modify any existing Tailscale Funnel or Funnel route. The deploy host must supply the server environment variables listed above.

## Notes

- The frontend supports both root hosting and a subpath (`/questboard`) so it can coexist with other Funnel routes on the same port.
- All API calls go through `src/api/client.ts`, which prefixes the active base path automatically and sends the app token.
- No Drive URL, file id or folder id is serialized to the browser; students only see opaque attachment tokens.
