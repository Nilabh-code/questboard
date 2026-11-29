# Google Drive setup (per team)

Questboard stores each team's attachments in that team's **own** Google Drive
folder. A team owner/admin connects the folder once, during team creation;
volunteers never see Drive folders, links, file IDs or share dialogs. All tokens
and secrets stay on the server — nothing in this guide should ever be pasted
into a frontend `.env` file or committed to the repo.

Placeholders like `<YOUR_CLIENT_ID>` and `<YOUR_CLIENT_SECRET>` below are
illustrative. Never use real credentials in documentation, tests or sample
files.

## 1. Create a Google Cloud OAuth client

1. In Google Cloud Console, create or select a project and enable the **Google
   Drive API**.
2. Configure the **OAuth consent screen**. Keep it in testing/unverified state
   for internal use — there is no need to publish it.
3. Create credentials → **OAuth client ID** with application type **Web
   application**.
4. Add the **authorized redirect URIs** for every deployment you use:

   - `https://pi.tailcb8887.ts.net:10000/questboard/api/drive/oauth/callback` —
     Tailscale Funnel, served under the `/questboard` subpath.
   - `http://192.168.1.81:8500/api/drive/oauth/callback` — LAN deployment,
     served at the root path.

   Add the URIs exactly as written (scheme, host, port and path all matter).
   The server derives the callback URI from the incoming request when
   `DRIVE_OAUTH_REDIRECT_URI` is unset; set that variable explicitly if a
   reverse proxy or HTTPS terminator hides the public scheme/host. The HTTP/LAN
   redirect is meant for the unverified, testing-stage setup; if Google rejects
   a non-HTTPS redirect, use the Funnel HTTPS URI.

   Questboard uses **two different callbacks** and they must not be confused:

   - **Google sign-in (host/organizer identity):**
     `https://pi.tailcb8887.ts.net:10000/questboard/auth/google` and
     `http://192.168.1.81:8500/auth/google`. This only signs a user in.
   - **Per-team Drive connection:**
     `https://pi.tailcb8887.ts.net:10000/questboard/api/drive/oauth/callback`
     and `http://192.168.1.81:8500/api/drive/oauth/callback`. This only grants
     the team's Drive folder access to the server.

5. Note the client ID and client secret. They are supplied to the server only
   as `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.

### Test users for an unverified consent screen

While the consent screen is unpublished, only accounts listed as **Test users**
can complete Google's consent flow. Add every Google account that will connect
a team's Drive (the owner/admin accounts) under the consent screen's **Test
users** section. Otherwise the flow stops with an "unverified app" error and no
refresh token is issued. Adding a test user does not grant anyone access to a
team — Questboard still checks membership and role on every request.

## 2. Server environment

Set these in the **server** environment only:

- `GOOGLE_CLIENT_ID` — the OAuth client ID from step 1.
- `GOOGLE_CLIENT_SECRET` — the OAuth client secret; never expose it to the
  browser.
- `DRIVE_OAUTH_REDIRECT_URI` — optional; overrides the default Funnel callback
  URI (for example, to the LAN URI above).
- `QB_JWT_SECRET` — the app token secret. It also derives the HMAC key for the
  single-use OAuth `state` parameter and the encryption key for stored refresh
  tokens.
- `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON`,
  `GOOGLE_DRIVE_FOLDER_ID` — existing production variables; the service-role
  key and tokens remain server-side.

The frontend needs only `VITE_GOOGLE_CLIENT_ID` (and `VITE_API_URL` when the API
is on another origin). It must never receive the client secret, a refresh
token, a file/folder ID or a Drive URL.

## 3. Why the full Drive scope is requested

The connect flow asks for `https://www.googleapis.com/auth/drive` (full Drive
access). A team connects a folder it already owns, and Questboard must list,
upload, replace and read files and subfolders created by any group in the team.
Google Drive has no OAuth scope limited to a single folder, so the broad scope
is required to operate inside the team's chosen folder. The grant belongs to
that team and is stored encrypted, one refresh token per team; it is never sent
to a volunteer's browser.

## 4. Per-team folder and connect flow

1. The owner/admin creates a team. On the create-team form they fill the
   optional **"Google Drive folder (link or ID)"** field with a folder link or
   raw ID. Questboard stores only the extracted folder ID — never the link.
2. The **"Connect this Drive now"** checkbox is on by default. With it checked,
   creating the team calls the connect endpoint, which returns an authorize
   URL; the browser is sent to Google's consent screen.
3. Google redirects back to the configured callback URI. Questboard exchanges
   the code for tokens, verifies the signed `state` (bound to the team and
   user, short-lived and single-use), stores the refresh token encrypted, and
   marks the team connected. The callback URL carries only a `connected` or
   `error` notice — no token or ID.
4. Attachments now work: uploads go into the connected team's folder and are
   served only through opaque `/api/attachments/<token>` links. If a team has no
   connection, uploads return **409** and the owner/admin must connect first.
5. Status is available through the team-scoped status endpoint as
   `{connected, status}` — no identifiers are returned.

Only the owner/admin can start or inspect a connection. Volunteers have no
Drive controls at all.

## 5. Reconnect when credentials go stale

If access is revoked in Google, the refresh token expires, or the folder is no
longer accessible, uploads fail even though the team was once connected. The
owner/admin re-runs the connect flow for that team (from team settings),
completes Google's consent again, and Questboard replaces the stored encrypted
refresh token and sets the status back to connected. No team member needs to
see a Drive URL or ID to fix it. Uploads show a plain "reconnect it in team
settings" message when no usable token or folder exists, instead of a generic
server error. Drive files are never shared directly to member Google accounts,
so removing a member revokes their Questboard access immediately without a
separate Drive share change.

## 6. Regenerating secrets

- **Google OAuth client secret:** in Google Cloud Console → Credentials → your
  OAuth client, regenerate the secret, then update `GOOGLE_CLIENT_SECRET` in the
  server environment and restart the app. No code change is needed. The old
  secret stops working immediately; already-stored refresh tokens are unaffected
  because they are tied to the Google grant, not to the client secret string.
- **OAuth client ID:** if the client is recreated, update both
  `GOOGLE_CLIENT_ID` (server) and `VITE_GOOGLE_CLIENT_ID` (frontend), re-check
  the authorized redirect URIs, and rebuild/redeploy the frontend.
- **App JWT secret (`QB_JWT_SECRET`):** treat this as sensitive and avoid
  rotating it casually. It derives both the OAuth `state` HMAC key and the
  encryption key for stored refresh tokens; changing it makes existing stored
  tokens undecryptable, so every team must reconnect afterwards.

Never commit secret values to the repo and never log them. Rotation is a server
operation and does not require any change to volunteer-facing pages.
