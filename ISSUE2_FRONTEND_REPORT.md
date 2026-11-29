# Issue 2 — Frontend Report

Status: COMPLETE (frontend only). All requested UI, gating, guide, Drive creation fields and Vitest coverage are implemented; typecheck, full test suite and production build pass with a dummy Google client id.

Commit SHA: d2a721433da370082301669deb24a221b0d9a76a (commit that introduced the change; this SHA line was folded into the same commit via `--amend`, so the final HEAD is the SHA returned in the handoff summary).

## Commands and output (run from `frontend/`)

```
$ npm run check
> questboard-frontend@0.1.0 check
> tsc --noEmit -p tsconfig.json
exit 0

$ npm test -- --run
 ✓ src/tests/dashboard.test.tsx (2 tests)
 ✓ src/tests/attachments.test.tsx (7 tests)
 ✓ src/tests/issue2.test.tsx (13 tests)
 ✓ src/tests/phase2.test.tsx (10 tests)
 ✓ src/tests/admin.test.tsx (1 test)
 ✓ src/tests/team-context.test.tsx (2 tests)
 ✓ src/tests/basePath.test.ts
 ✓ src/tests/session.test.ts
 ✓ src/tests/theme.test.tsx
 ✓ src/tests/production-auth.test.tsx
 Test Files  10 passed (10)
      Tests  45 passed (45)

$ VITE_DEMO_MODE= VITE_GOOGLE_CLIENT_ID=dummy-client-id npm run build
> questboard-frontend@0.1.0 build
> vite build
vite v5.4.21 building for production...
✓ 1608 modules transformed.
dist/index.html                   1.51 kB │ gzip:  0.71 kB
dist/assets/index-BB0Dv2s1.css   18.73 kB │ gzip:  4.77 kB
dist/assets/index-CZDd1KCU.js   238.13 kB │ gzip: 73.23 kB
✓ built in 4.28s
exit 0

$ grep -rEil "demo mode|fake login|service_role|TOP_SECRET|FOLDER_SECRET|drive.google.com" frontend/dist
no matches
```

`npm ci --no-audit --no-fund` was run once to install the existing lockfile dependencies (234 packages). No backend, docs, lockfile or env files were changed.

## Files changed

Source:
- `frontend/src/api/types.ts` — `PermissionsOut`, `GuideStatusOut`, `DriveConnectOut`, `DriveDefaultsOut`; optional `drive_folder_id` on `TeamIn`.
- `frontend/src/api/client.ts` — leave multipart `FormData` boundaries to fetch (no forced JSON content type).
- `frontend/src/lib/tokens.ts` — `/guide` route constant.
- `frontend/src/lib/navigation.ts` — single external-redirect seam for the OAuth hand-off.
- `frontend/src/state/TeamContext.tsx` — replaces `/api/teams/{id}/members` probing with `GET /api/me/permissions`; exposes `canManageMembers`, `canPostGig`, `canReview`, `canPublishGuide`, `isAdmin`, `isOwner`, `myRole`; keeps the legacy `canManage` alias; role chip derived from server grants and `/roles`.
- `frontend/src/App.tsx` — authenticated `/guide` route inside `Layout`.
- `frontend/src/pages/Layout.tsx` — always shows Overview, Gigs, Guide, Leaderboard, Showcase; Create a team / Join with code / Team admin only when `canManageMembers`; theme toggle and team code remain manager-scoped.
- `frontend/src/pages/Dashboard.tsx` — volunteer cards (Your tasks, Due this week, Open the volunteer guide, plus Needs your reply for reviewers); managers keep create/join/admin cards.
- `frontend/src/pages/Gigs.tsx` — hides post form unless `canPostGig`; My work default for non-managers, Needs your reply filter for reviewers, Open board for everyone.
- `frontend/src/pages/GigDetail.tsx` — hides approve/request-changes unless `canReview`; version/comment/attachment controls unchanged.
- `frontend/src/pages/Admin.tsx` — redirects non-managers to the dashboard, skips member fetch and member rendering for them.
- `frontend/src/pages/Guide.tsx` — published status, opaque `/api/attachments/<token>` link only, multipart publish for those allowed to publish.
- `frontend/src/pages/CreateTeam.tsx` — optional Google Drive folder (link or ID) field, Connect this Drive now checkbox (checked by default), connect call and external navigation to `authorize_url`, generic `?drive=connected` / `?drive=error` notices.

Tests:
- `frontend/src/tests/issue2.test.tsx` — nav filtering, dashboard labels, hidden post/review controls, admin redirect, guide gating and opaque link, create-team fields/connect call, and assertions that no folder value, OAuth secret or Drive URL reaches the DOM.
- `frontend/src/tests/team-context.test.tsx` — permissions endpoint drives flags and role chip; no `/members` probe.
- `frontend/src/tests/dashboard.test.tsx`, `frontend/src/tests/admin.test.tsx` — updated for role-aware rendering.

Report: `ISSUE2_FRONTEND_REPORT.md`.

## Concerns

- The frozen contract has no per-user "my work" endpoint. `My work` filters gigs by `group.lead_id === getUserId()` using the read-scoped `/api/gigs/{id}/groups` projection; a non-lead group member will not see their claimed gig there, but `Open board` remains available. A dedicated server filter would make this exact.
- The permissions response carries no role name, so the role chip is inferred by matching reported powers/category grants against `/api/teams/{id}/roles`, falling back to `Member`.
- `can_publish` comes from `/api/guide/status`; `canPublishGuide` is also derived from permissions (`admin`, `manage_content`, `post_gig`) for immediate context gating. The server remains authoritative for publish.
- The Drive callback `reason` query value is deliberately discarded; users get a generic notice so no identifier or OAuth detail can leak into the DOM.
- No-team users still see create/join cards on the dashboard (they need an entry point), while the sidebar follows the brief strictly and gates those links on `canManageMembers`.
- Backend endpoints are being implemented in parallel; frontend behaviour was verified with API mocks only, not against a live backend.
- No controller ruling conflict was encountered against the measured code.

## Fix — Task 2 re-review round 1

Commit SHA: c44b2efc2720e39a774ee5d59123a4f0204af4f2
Base HEAD before the fix: `b965f20a9825d842209687dba4138e267c0bc9f9` on `issue2/frontend`. The SHA above is recorded by a docs-only follow-up commit because a commit cannot contain its own hash; the code fix itself is in the commit that added this section.

Controller rulings applied:

- `GroupOut` gained additive `member_ids?: string[]`. `Gigs.tsx` "My work" now includes a group when `group.lead_id === userId || group.member_ids?.includes(userId)`, guarded for a null user id. When `member_ids` is absent (older backend), the filter fails closed to leads only.
- `Guide.tsx` now uses only `Boolean(status?.can_publish)`. `canPublishGuide` and the `useTeam` dependency were removed from the component: a volunteer with `post_gig` power can no longer open the publish form when the server says `can_publish: false`, and the form stays hidden until `/api/guide/status` resolves.
- No backend, docs, lockfile or env files were changed. No demo mode, fake credentials, Supabase SDK, raw Drive URLs/IDs or secrets in the DOM.

Verification commands and output (run from `frontend/`):

```
$ npm run check
> questboard-frontend@0.1.0 check
> tsc --noEmit -p tsconfig.json
exit 0

$ npm test -- --run
> questboard-frontend@0.1.0 test
> vitest --run
 ✓ src/tests/team-context.test.tsx (2 tests)
 ✓ src/tests/session.test.ts (2 tests)
 ✓ src/tests/basePath.test.ts (2 tests)
 ✓ src/tests/theme.test.tsx (4 tests)
 ✓ src/tests/admin.test.tsx (1 test)
 ✓ src/tests/production-auth.test.tsx (2 tests)
 ✓ src/tests/dashboard.test.tsx (2 tests)
 ✓ src/tests/attachments.test.tsx (7 tests)
 ✓ src/tests/phase2.test.tsx (10 tests)
 ✓ src/tests/issue2.test.tsx (16 tests)
 Test Files  10 passed (10)
      Tests  48 passed (48)
   Duration  8.48s
exit 0

$ VITE_DEMO_MODE= VITE_GOOGLE_CLIENT_ID=dummy-client-id npm run build
> questboard-frontend@0.1.0 build
> vite build
vite v5.4.21 building for production...
✓ 1608 modules transformed.
dist/index.html                   1.51 kB │ gzip:  0.71 kB
dist/assets/index-BB0Dv2s1.css   18.73 kB │ gzip:  4.77 kB
dist/assets/index-BCA0MtNa.js   238.17 kB │ gzip: 73.24 kB
✓ built in 4.94s
exit 0

$ grep -rEil "demo mode|fake login|service_role|TOP_SECRET|FOLDER_SECRET|drive.google.com" frontend/dist
no matches (grep exit 1)
```

The existing pre-fix `act(...)` warnings in `team-context.test.tsx` and React Router v7 future-flag warnings in other suites remain; none fail the run. Test count rose from 45 to 48.

Files changed in the fix commit:

- `frontend/src/api/types.ts` — additive `member_ids?: string[]` on `GroupOut`.
- `frontend/src/pages/Gigs.tsx` — "My work" matches leads and non-lead members from `member_ids`; fails closed when the field is absent.
- `frontend/src/pages/Guide.tsx` — publish form gated solely on server `can_publish`; no `useTeam` import or `canPublishGuide` fallback.
- `frontend/src/tests/issue2.test.tsx` — new tests: non-lead member appears in My work while leads still appear and member-less/absent groups fail closed; volunteer with `post_gig`/`canPublishGuide` but `can_publish: false` sees no publish form; publish form hidden until status resolves; manager with server `can_publish: true` can still publish multipart.
- `ISSUE2_FRONTEND_REPORT.md` — this Fix section.

Remaining concerns:

- The `member_ids` field depends on the backend fixer's additive `GET /api/gigs/{gig_id}/groups` projection being deployed; until then, non-lead members still see an empty "My work" (fail-closed by design).
- Verified with API mocks only; no live backend run.
- The earlier concerns about role-chip inference, generic Drive callback notices and no-team dashboard entry cards are unchanged.
