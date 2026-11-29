---
name: projecthandoff-drive-pattern
date: 2026-11-29
status: approved
reference: C:/Users/nilab/projecthandoff/ProjectHandoff @ c35c902
---

# Questboard Drive — same pattern as ProjectHandoff

## User instruction (verbatim)

> just see project handoff how jagrat has used drive and get me drive in sme way

## What Jagrat did (verified in his repo)

- At **team creation**, the creator enters their own Google OAuth client ID and client secret. Backend rejects creation in Drive mode when either is missing (HTTP 422).
- The redirect URI is shown to the creator from a public `/api/teams/drive/oauth/defaults` endpoint; they add it to their own Google Cloud OAuth client.
- Per team, server writes `.tokens/teams/<team_id>/oauth_client.json` and later `.tokens/teams/<team_id>/token.json`. No host/global Drive client is required.
- Signed state binds the consent request to the team. Callback exchanges the code with **that team's** client and saves **that team's** token.
- Folder is linked after consent by pasting a Drive folder link; all team storage is then scoped to that folder.
- Members never need Drive credentials; only the creator approves once.

## Questboard requirements

1. Team creation requires non-empty `drive_client_id` and `drive_client_secret`. No global Drive client secret or Drive client ID fallback anywhere.
2. `GOOGLE_CLIENT_ID` stays only for app Google sign-in; `GOOGLE_CLIENT_SECRET` is removed from Drive/config/docs.
3. Store per-team OAuth client and token under a gitignored server token dir `QB_DRIVE_TOKEN_DIR` (default `.tokens`), with `0600` permissions and atomic writes.
4. Existing callback path stays `GET /api/drive/oauth/callback` so registered URIs do not change. Redirect stays opaque: `?drive=connected` or `?drive=error`.
5. Add `POST /api/teams/{team_id}/drive/folder` to validate and pin the folder ID after consent. Never return folder URLs or IDs to students.
6. Attachment upload/download and guide publish use the team's stored client + refresh token + folder. Fail closed with 409 reconnect if any is absent.
7. Frontend create form shows the callback URI, asks for client ID + secret (password input), and immediately starts consent after team creation. Success view lets the creator paste their folder link.
8. Tests prove per-team isolation, no global fallback, no secret leakage, mandatory inputs, and opaque responses.
9. Docs describe the Jagrat-style flow with no real values.

## Non-goals

- No Supabase migration for credentials (files handle them, same as ProjectHandoff).
- No Google SDK calls in tests.
- No change to the app's Google sign-in flow.
