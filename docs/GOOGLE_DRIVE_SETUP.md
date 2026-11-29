# Google Drive setup (one OAuth client per team)

Questboard stores each team's attachments in that team's **own** Google Drive
folder. There is no application-wide Drive credential: every team supplies its
own Google OAuth client when the team is created. That client and the resulting
refresh token are written only to private files on the server. Volunteers never
see Drive folders, links, file IDs or share dialogs.

Nothing in this guide contains a real client ID, secret, token or deployment
address. Use your own values, and never commit them.

## 1. One OAuth client per team

For each team that will store attachments:

1. In Google Cloud Console, create or select a project and enable the **Google
   Drive API**.
2. Configure the **OAuth consent screen**. Keep it in testing/unverified state
   for internal use. Add every owner/admin account that will connect a team as
   a **Test user**, otherwise Google will not issue a refresh token.
3. Create credentials → **OAuth client ID** with application type **Web
   application**.
4. Add the exact callback URI for your deployment to **Authorized redirect
   URIs**. The path is always `/api/drive/oauth/callback`; the scheme, host,
   port and any subpath must match the public URL of the server. `GET
   /api/drive/oauth/defaults` returns the URI the server will use, so you can
   copy that value into the OAuth client configuration. Set
   `DRIVE_OAUTH_REDIRECT_URI` if a proxy hides the public scheme or host;
   otherwise the server derives it from the incoming request.
5. Copy the client ID and client secret into the team creation form. They are
   submitted once, over HTTPS, and are never returned to the browser again.

Questboard uses **two different Google sign-in paths** that must not be
confused: the host's Google sign-in (for logging in) uses its own client, while
`/api/drive/oauth/callback` is exclusively for per-team Drive authorization.
The host's sign-in client is never used for Drive.

## 2. Server environment

Set in the **server** environment only:

- `QB_JWT_SECRET` — app token secret. It also derives the HMAC key for the
  short-lived, single-use OAuth `state` parameter. It is not used to encrypt
  Drive tokens.
- `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` — existing production variables;
  the service-role key stays server-side.
- `QB_DRIVE_TOKEN_DIR` — optional. Root for per-team credential files; defaults
  to `.tokens` relative to the server working directory. Keep it outside any
  web-served directory and back it up securely.
- `DRIVE_OAUTH_REDIRECT_URI` — optional override described above.
- `GOOGLE_CLIENT_ID` / `VITE_GOOGLE_CLIENT_ID` — the host's **sign-in only**
  client; not used for Drive.

The frontend needs only the sign-in client ID and, when the API is on another
origin, its API URL. It must never receive a team client secret, a refresh
token, a folder ID/file ID or a Drive URL.

## 3. Files written on the server

For team id `<team-id>` (a single path component; traversal is rejected), the
server writes under `QB_DRIVE_TOKEN_DIR/teams/<team-id>/`:

- `oauth_client.json` — that team's client ID, client secret and callback URI.
- `token.json` — that team's refresh token, access token, scope and account
  email, written after consent.

Both are written with 0600 intent via a temporary file and an atomic rename, so
a crash cannot leave a partial file. The directory is gitignored. The database
stores only coarse status and the chosen folder ID — never a secret or token.

## 4. Connect and choose a folder

1. The owner/admin creates a team with **Team name**, **Google OAuth client
   ID** and **Google OAuth client secret**. No folder is supplied at creation.
2. The server writes that team's client file and the team row starts in
   `not_connected` state.
3. The owner/admin calls `POST /api/teams/<team-id>/drive/connect`. The server
   signs a state bound to the team and caller, stores it server-side, and
   returns an authorize URL built **only** from that team's client.
4. Google redirects to `/api/drive/oauth/callback`. The callback verifies the
   signed, single-use state, exchanges the code with the stored team client,
   writes `token.json`, and marks the team connected. The redirect back to the
   app carries only `drive=connected` or `drive=error` — no token or ID.
5. The owner/admin calls `POST /api/teams/<team-id>/drive/folder` with
   `drive_folder_id` (a folder link or raw ID). Only the extracted folder ID is
   stored. Files are uploaded there and served through the authenticated
   attachment proxy at `/api/attachments/<token>`.

`GET /api/drive/status` (and the team-scoped variant) returns only
`{ "connected": bool, "status": "ok" | "reconnect" }`. Uploads and guide
publishes return **409** until the team has a client, a refresh token and a
folder.

## 5. Why the full Drive scope is requested

The flow asks for `https://www.googleapis.com/auth/drive` (full Drive access).
Google Drive has no OAuth scope limited to one folder, and the team needs to
list, upload, replace and read files inside its folder. The grant belongs to
that team; it is stored in that team's private token file and is never sent to
a volunteer's browser.

## 6. Reconnect and rotation

If access is revoked, the token expires or the folder becomes inaccessible,
uploads fail closed with a reconnect message. The owner/admin repeats the
connect flow for that team; the new token file replaces the old one. No member
needs to see a Drive URL or ID.

To rotate a team's OAuth client, regenerate the secret in Google Cloud Console,
create a replacement team client file through team creation/reconfiguration and
re-run consent. Rotating the app JWT secret invalidates outstanding OAuth
states; in-flight connections must be restarted. Never log or commit secret
values.
