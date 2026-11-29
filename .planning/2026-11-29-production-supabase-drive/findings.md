# Findings — production Supabase + Drive

- Created a new Supabase project `questboard`, ref `ziommtzueaexxvsfyskl`, region `ap-south-1`, status `ACTIVE_HEALTHY`. Quoted cost: $0/month. Existing `botriot` project left untouched.
- Supabase MCP exposes publishable/anon keys but **not** the service-role key or pooled DB URI. Server-side data access therefore needs a credential added by the user.
- No local Google Drive credential files found (`google_token.json`, `google_client_secret.json`, ADC, `questboard-drive.json`). `gws` is not installed.
- Pi `.env` currently has only: `GOOGLE_CLIENT_ID`, `QB_DEMO_DB_PATH`, `QB_DEMO_MODE`, `QB_HOST`, `QB_JWT_SECRET`, `VITE_DEMO_MODE`. No Supabase or Drive credentials.
- Current repo has demo SQLite store and fake login; production build must remove both.
- Four production implementation tasks dispatched in isolated worktrees on BASE `d7e09c5737e7d65f9557634952d7d90abf80b199`.
