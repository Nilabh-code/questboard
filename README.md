# Questboard

Universal team collaboration and work-offload platform. Ecolosium is the first team, but the product has no school-specific assumptions.

## Live

- Tailscale Funnel: `https://pi.tailcb8887.ts.net:10000/questboard/`
- Tailnet only: `http://pi.tailcb8887.ts.net:8501`
- LAN: `http://192.168.1.81:8500`
- Planned public name: `dav49.is-a.dev` (registration PR in `is-a-dev/register`)

The demo runs on the Pi in offline mode: SQLite rows, fake login, no Supabase network and no Google Drive.

## Layout

- `backend/app/` — FastAPI app, auth guards, services, routers and the SQLite demo store.
- `backend/supabase/migrations/` — source-of-truth Postgres schema and RLS policies.
- `frontend/src/` — React + TypeScript + Vite SPA with Tailwind tokens and a light/dark switch.
- `docs/superpowers/` — design spec and phase plans.

## Local checks

```bash
cd frontend
npm ci
npm run check
npm test -- --run
VITE_DEMO_MODE=true npm run build
```

```bash
cd ..
backend/.venv/Scripts/python.exe -m pytest backend/tests -q
```

## Deploy

The deploy script lives outside this repo at:

`D:/projecthandoff-redesign/.superpowers/sdd/2026-11-29-questboard-phase1-onboarding-roles/deploy/deploy.sh`

It rebuilds the frontend, syncs backend code and the built SPA to the Pi, refreshes dependencies, restarts only Questboard, and verifies health. It does not modify any existing Tailscale Funnel or Funnel route.

## Notes

- The frontend supports both root hosting and a subpath (`/questboard`) so it can coexist with other Funnel routes on the same port.
- All API calls go through `src/api/client.ts`, which prefixes the active base path automatically.
- Demo credentials are intentionally fake and seeded in `backend/app/demo_store.py`; do not treat the public URL as authenticated production access.
