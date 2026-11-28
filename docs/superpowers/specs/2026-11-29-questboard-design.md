# Questboard — universal team collaboration & work-offload platform — design

Date: 2026-11-29
Status: draft for user review (design approved in chat; not yet implemented)
Scope: architecture spec only. Implementation plan covers phase 1 after this spec is approved.

## 1. Purpose and success criteria

A universal web platform for running a school team, event, club or class: a lead posts documented work ("gigs"), students form groups and claim them, teachers/admins monitor progress, completed work is showcased and reviewed, and contributions are scored on a live public leaderboard. The first team is **Ecolosium** (school event, March 2027); the product must have no school-specific assumptions so it can be reused across the school or sold later.

Success for v1: a teacher can create a team, generate a join code, approve members, assign custom roles, post a gig with images, watch a group work through versions, approve it in Showcase, and see correct points on the leaderboard — with cross-team data inaccessible.

Non-goals for v1: payments, native mobile apps, AI features, public self-service team discovery, video streaming/transcoding, direct 1:1 DMs outside group chat.

## 2. Locked decisions (from this conversation)

- Product name: **Questboard** (GitHub repo `Nilabh-code/questboard`). Ecolosium is the first team, not a special mode.
- Login with Google via **Supabase Auth**; email verification goes to the Gmail account used to log in.
- **Supabase Postgres** holds structured data; **Google Drive** holds uploads, images, videos and backups, as in ProjectHandoff. No blobs in Postgres.
- Join flow: creator holds a short team code → person enters it → person appears as **pending** in the creator/admin dashboard → admin approves and assigns a role → only then does the person see anything.
- Roles are custom per team: name, colour, icon, **powers** and **category scope**. A "Techie" sees only coding gigs; Art & Craft and Photography gigs are invisible to that role. Teachers/admins see all categories.
- Leaderboard is **public and live**, with top-3 gold/silver/bronze crown treatment in the UI (visual detail deferred).
- Scoring: 100 base points per completed gig split equally among its group; +10 on-time bonus with no revision; **flat −60 per member for an overdue gig**; −10 per "changes requested" after the first.
- Design sections 1–5 approved by the user in chat on 2026-11-29.
- Google Drive is an **admin/teacher-only backend**. Students never see a Drive UI, Drive links, file IDs or share dialogs; every media request is served through app routes that re-check the caller's role and category scope. The old ProjectHandoff Team-page folder link must not appear in the new student UI.
- Attachment inputs are category-aware via an extensible adapter registry: Art & Craft offers gallery pick and camera capture; coding offers GitHub repo/link plus screenshots, images and video; every category accepts links and files.

## 3. Reuse from ProjectHandoff

Keep the proven pieces: structured handover record and state machine (accept / reject / clarify / cancel), task comments, attachment validation, activity feed, archived-team "memories", Drive folder layout and CSV export habit. Do **not** carry over the three audit blockers (anonymous host OAuth endpoints, open `/api/setup/drive-client`, default HMAC secret) — Supabase Auth replaces custom token handling, and every Drive endpoint must require an authenticated, role-checked caller.

## 4. Architecture

```
Browser (React + TypeScript + Vite, Tailwind)
  |  Supabase Auth session (Google OAuth), RLS-scoped reads
  |  REST calls to app API (service-role key only on server)
FastAPI service
  |-- auth/session middleware: JWT verified, membership loaded
  |-- authorization: can(role, power, category)
  |-- domain services: teams, roles, gigs, groups, reviews, scoring
  |-- Drive service: file keys, signed access, folder per team/gig
Supabase Postgres (source of truth for rows)
Google Drive (media + nightly CSV/JSON backups)
```

Postgres tables (minimum): `users`, `teams`, `memberships`, `roles`, `role_powers`, `role_categories`, `join_codes`, `categories`, `gigs`, `gig_groups`, `group_members`, `versions`, `comments`, `reviews`, `points_ledger`, `certificates`, `activity`, `events`, `handovers`, `team_settings`.

Every query is scoped by `team_id` and enforced twice: Supabase RLS policies keyed on `auth.uid()` + membership, and explicit server-side checks. Raw service-role key never reaches the browser. Media columns store Drive file IDs and display URLs only.

## 5. Components and flows

### 5.1 Onboarding and roles (phase 1)

- Fresh login shows exactly two choices: **Create team** and **Join with code**.
- Create team: name, preset (School event / Club / Class / Competition), logo/colour. Creator = owner/admin. Generates a code such as `ECO-7K4Q`, rotatable and expirable.
- Join: code lookup → pending membership row with name/email → admin approves and assigns a role. No team data is readable while pending.
- Admin panel: Members (pending/active/role/remove), Roles (create/edit/delete; owner role fixed), Categories (built-ins + custom).
- Role = powers (post gig, review, grade, manage members, manage roles, export) + category grants. Effective visibility is the union of grants; owner/admin implicitly have all categories.

### 5.2 Gigs, groups and progress (phase 2)

- Categories built in: Tech/Coding, Art & Craft, Graphic Design, Photography, Content, Logistics, Sponsors, Documentation; teams may add their own.
- Gig fields: title, rich brief (text, demo images/files), category, deadline, points, status, max groups, required role/category scope.
- Gig pool is filtered by the caller's role category grants. A Techie cannot list, search, deep-link or receive notifications for Art & Craft gigs.
- Claim: one group per gig by default; "open gig" allows parallel groups with separate submissions. Claim is atomic (unique constraint on active claim).
- Group space: members, chat, checklist, files uploaded to a gig-specific Drive folder, versions `v1, v2, ...` with change notes, comments.
- State machine: Open → Claimed → In progress → Submitted → Review → Done / Changes requested. Deadline flags and in-app reminders; existing handover flow reused when a member leaves mid-gig.
- **Attachment adapters:** `gallery`, `camera`, `github`, `link`, `image`, `video`, `screenshot`, `file`, `text`. Camera uses `<input type="file" accept="image/*" capture="environment">` with a `getUserMedia` fallback; no camera permission is requested on desktop. GitHub input accepts a repo URL with optional server-side metadata fetch; no OAuth token is exposed in the browser. Each adapter validates input, stores bytes in a gig-specific Drive folder, saves only a file key in Postgres, and renders a safe preview inside the app.

### 5.3 Scoring and leaderboard (phase 3)

- Points are awarded **once**, on approval in Showcase, never on submission.
- Base 100 split equally across the approved group; +10 if submitted before deadline with zero revisions; flat −60 per member if the gig was overdue; −10 per change request after the first.
- Append-only `points_ledger` rows: amount, reason, gig, recipient, timestamp, actor. Admin adjustments require a written reason. No self-approval: a reviewer cannot approve a gig their own group claimed.
- Public live leaderboard per team: total points, rank, top-3 crowns, filters for all-time / event / category, deterministic tie-break by earliest approval. Certificate PDF per eligible volunteer (name, team, points, rank, date, signature area).

### 5.4 Showcase and review (phase 4 with monitoring)

- Submitted gig becomes a Showcase entry: cover image, write-up, demo links/video, contributors, category, linked brief and version history.
- Review queue for teachers/admins: Approve / Request changes / Reject, each with a comment. Request changes returns the gig to the group and increments revision count.
- Approve publishes the entry to the gallery and fires the ledger. Only teachers/admins can approve; others may comment.
- Admin dashboard: pending joins, gigs by status, overdue list, member load (points + active gigs), category progress, activity feed, CSV export.
- Presets seed starter roles, categories and gig templates at team creation. Archive turns a finished team into read-only memories.

### 5.5 Packaging and commercial readiness (phase 4)

- No school-specific strings in code; per-team name, logo and colour are configuration.
- Supabase project with RLS is the tenant boundary; each team's rows and Drive folder are isolated.
- Notifications: in-app first; Supabase verification email from auth; Telegram/WhatsApp integration later.
- Billing, tiers and ToS/privacy are later work; any merchant-of-record arrangement runs through the user's father's proprietorship, not the user's own KYC.

## 6. Error handling and concurrency

- Invalid/expired code → 400/404 with no membership created; pending member accessing team data → 403.
- Gig claim race → 409 "already claimed" from a unique active-claim constraint.
- Double approval → 409; ledger writes are idempotent on `(gig_id, recipient, reason)`.
- Role/category change takes effect on the next request; no client-side permission decisions.
- Drive upload failure leaves the gig in draft, never a half-published Showcase entry.
- Stale concurrent edits → 409 with a clear "reload and retry" message; all mutating endpoints are role-checked server-side.

## 7. Testing strategy

Per-phase gates; exact commands will be in each phase plan.

- Phase 1: Google login/email verification, code + pending approval, owner role protection, RLS cross-team isolation, role-category grant filtering.
- Phase 2: claim atomicity, version ordering, state transitions, overdue flags, role scope on list and deep-link.
- Phase 3: split math (100/5 = 20 each), +10 bonus, flat −60 overdue, −10 change-request penalty, no double award, no self-approval, leaderboard ties.
- Phase 4: approve/request-changes transitions, comment permissions, export contents, preset seeding, archive read-only behavior.
- Continuous: frontend typecheck + production build; backend pytest; all integration tests use a fake Drive service, no external network.
- Adapter tests: gallery/camera/GitHub/link validation, camera fallback on desktop, student HTML contains no Drive URLs or file IDs, admin-only Drive controls.

## 8. Implementation phases

1. **Auth + onboarding + roles + admin panel** — tenant isolation and RLS first; this is phase 1's plan.
2. Gigs, categories, groups, versions, progress, handovers.
3. Scoring, leaderboard, certificates.
4. Showcase, review, monitoring, presets, white-label, archive.
5. Hardening and load checks; remaining ProjectHandoff audit fixes that still apply.

Each phase gets its own written plan and approval before code. This spec is the only shared design artifact.

## 9. Self-review notes

- No placeholders; UI crown styling explicitly deferred but the ranking behavior is specified.
- Flat −60 penalty supersedes the earlier −5/day proposal; all point examples use the approved rule.
- Supabase replaces custom HMAC tokens; the old app's auth vulnerabilities are excluded, not inherited.
- Scope is large but decomposed into five independently plannable phases; phase 1 is a single bounded implementation plan.
- Name checked on GitHub under `Nilabh-code`: `questboard` is free. DNS check: `questboard.app` and `questboard.com` have nameservers, `questboard.dev` appears free but must be confirmed at a registrar before use.
