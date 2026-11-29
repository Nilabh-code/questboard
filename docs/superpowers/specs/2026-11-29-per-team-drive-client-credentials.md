---
name: per-team-drive-client-credentials
date: 2026-11-29
status: approved
---

# Per-team Drive client credentials — spec

## Binding user requirement (verbatim)

> I don't want any of my personal information keep that secret as an input and the ID also as an input so the person who is making a team gets to add his own account none of my account or any of my known account will be connected universally to it OK so keep it as an input for the drive there should not be any predefined value for it do you understand that

## Problem

Issue #2 stores a per-team encrypted refresh token but still reads the **OAuth client ID and client secret** from one global server environment. That means the deployer's Google Cloud project is used by every team. The user rejects this: the person creating a team must supply their own Drive OAuth client ID and client secret, during team creation, with no predefined value.

## Requirements

1. `POST /api/teams` requires non-empty `drive_client_id`, `drive_client_secret` and `drive_folder_id`. Missing/invalid values fail with HTTP 422 and no secret is echoed.
2. Those values belong to the team, not the deployment. No global Drive client secret or Drive client ID fallback exists in any Drive code path.
3. `drive_client_secret` is encrypted at rest with the same server-derived Fernet key used for refresh tokens. It is never returned by any API, never logged, never placed in a URL, and never rendered after the initial input.
4. OAuth `connect`, `callback`, attachment upload/download and reconnect paths all use the **team's** client ID + decrypted client secret.
5. `GOOGLE_CLIENT_ID` remains only the app's Google **sign-in** audience. It is not a Drive credential and must not be used for Drive OAuth. `GOOGLE_CLIENT_SECRET` is removed from Drive/server config entirely.
6. Drive IDs, folder IDs, file IDs, refresh tokens, client secrets and email addresses remain server-side. Browser responses keep the frozen opaque shape `{token,name,mime_type,url}` with `url` like `/api/attachments/<token>`.
7. Migration `0005_per_team_drive_client.sql` adds the new team columns idempotently, keeps RLS deny-all, and never stores plaintext secrets.
8. The team is created only after the three Drive inputs are present. Consent happens after creation because Google's state must reference a persisted team ID; a failed consent keeps the team in a reconnectable state rather than creating a secret-less team.
9. Documentation tells each team creator to create their own Google Cloud OAuth client, whitelist the deployment callback URI, and enter the ID/secret/folder at team creation. No example real values.
10. Tests prove: mandatory inputs; per-team credential isolation; no global env fallback; encrypted storage; no secret leakage in responses or URLs; callback uses stored team credentials; storage adapter uses them.

## Non-goals

- No change to Google sign-in audience verification.
- No Google SDK calls in tests; no live Drive OAuth in this change.
- No deletion/rollback of teams after a consent failure.
