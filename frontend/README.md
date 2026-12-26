# HelpX Frontend

React 19 + TypeScript + Vite front-end **client for the HelpX FastAPI backend** — a neighbourhood help network with three surfaces:

- **Citizen app** — onboarding & login, verification, home, new request + AI review, volunteer offers, active task, completion & feedback, SOS, notifications, profile.
- **Volunteer app** — registration/login (adult or student), verification, home with nearby requests + alert popups, request detail, active task with proof upload, points & certificates, profile.
- **Admin console** — login, overview, verification queue, requests, SOS monitor, reports & disputes, users, points & certificates, platform settings.

> **Connected to the backend.** The app talks to the FastAPI API in [`../backend`](../backend) (endpoint reference in [`../docs/api.md`](../docs/api.md)) through the fetch client in [`src/lib/api.ts`](src/lib/api.ts): email/password auth with rotating refresh tokens, requests/offers/tasks, SOS, verifications, points/rewards/certificates, the admin console and pre-signed document/proof uploads. **No SMS gateway exists** in this project and **no real push transport is wired**; certificate PDFs are generated client-side. See [Backend integration](#backend-integration) and [What is local / not integrated](#what-is-local--not-integrated).

Built with **React 19 + TypeScript + Vite 7 + React Router 7 + Zustand + lucide-react + jsPDF**, and a custom CSS design system (no Tailwind or UI kit). Fonts are bundled via Fontsource (Fraunces + Plus Jakarta Sans).

---

## Quick start

The client needs the backend running (see the root [`../README.md`](../README.md)), then:

```powershell
cd frontend
npm install
Copy-Item .env.example .env.local   # set VITE_API_BASE_URL, e.g. http://localhost:8001/api/v1
npm run dev        # http://localhost:5173
```

`VITE_API_BASE_URL` must include the `/api/v1` prefix and point at your running backend (default `http://localhost:8000/api/v1`; the local SQLite dev server uses `http://localhost:8001/api/v1`).

Other scripts:

| Command | What it does |
| --- | --- |
| `npm run dev` | Vite dev server on port 5173 (all interfaces). |
| `npm run typecheck` | `tsc -b` project check, no emit. |
| `npm run build` | Type-check + production build into `frontend/dist/`. |
| `npm run preview` | Serve the built `dist/` on port 4173. |

Requires Node 20.19+ or 22.12+ (Vite 7; developed on Node 24). The app is a single-page app with client-side routes; the dev/preview servers handle history fallback automatically.

---

## Signing in and exploring

1. Open `http://localhost:5173/` — the **role chooser** asks whether you are a citizen or a volunteer. The **Admin console** link in the top-right opens `/admin/login`.
2. Sign in with one of the seeded demo accounts below (email + password) or register a new account. You can switch between apps at any time from the sidebar footer ("Switch to volunteer app" / "Switch to citizen app").

### Seeded demo accounts

Created by `python -m app.cli seed`; the password is **`helpx-demo-123`** for all of them.

| Surface | Example accounts |
| --- | --- |
| Citizen | `citizen01@helpx.dev` … `citizen15@helpx.dev` |
| Volunteer | `volunteer01@helpx.dev` … `volunteer31@helpx.dev` |
| Admin | `admin@helpx.org`, `ops@helpx.org`, `safety@helpx.org` |

These credentials are also shown on the login screens for convenience. They are **development seed data** — do not ship them.

### Sign-in

- **Citizen / Volunteer:** register or sign in with **email + password** against the backend (`POST /auth/register`, `/auth/login`). A phone number is optional and **no SMS is sent** — there is no SMS gateway in this project.
- **Admin:** the same email/password login; staff accounts are created with `python -m app.cli create-admin ... --role admin|institution_reviewer`.
- Sessions use a short-lived access token plus a rotating refresh token; a single-flight refresh handles concurrent `401`s and the new pair is persisted.

---

## Screens and routes

| Route | Screen | Highlights |
| --- | --- | --- |
| `/` | Role chooser | Pick Citizen / Volunteer, Admin console link. |
| `/citizen/welcome` | Citizen onboarding + login | Intro slides → email + password (register or sign in). |
| `/citizen/verification` | Citizen verification | Not started / pending / rejected / approved states; ID document upload, centre choice, reviewer note on rejection, approved ID card. |
| `/citizen/home` | Citizen home | Greeting, Request help + Emergency SOS actions, active request cards, trusted-circle mini map, past requests. |
| `/citizen/requests/new` | New request | 3-step flow: describe → when & where (map picker + approximate area) → photo-proof consent. Common-phrase starters included. |
| `/citizen/requests/new/review` | AI review | Suggested category + editable priority (Low / Medium / High); **emergency text is intercepted here** and redirected to SOS. |
| `/citizen/requests/:id/offers` | Volunteer offers | AI-ranked volunteers, match ring & reasons, full-profile modal, confirm modal that spells out what is shared, cancel request. |
| `/citizen/requests/:id/task` | Active task | Live status timeline, volunteer card, call/message, report a concern, cancel. |
| `/citizen/requests/:id/complete` | Completion | Confirm the work, 1–5 rating, feedback, safety flag; no-photo mode shows the volunteer's written note only. |
| `/citizen/sos` | Emergency SOS | Always-visible **Call 112** card, emergency category, optional note, send SOS, live response state, past alerts, honest "nobody calls authorities for you" copy. |
| `/citizen/notifications` | Notifications (citizen) | Filterable inbox (All / Unread / SOS & safety / Updates), mark all read, links into tasks. |
| `/citizen/profile` | Profile & settings | Personal details, trusted contacts, accessibility/language prefs, notification prefs, privacy, sign out, account deletion request. |
| `/volunteer/welcome` | Volunteer onboarding + login | Intro slides → adult/student choice → email + password. |
| `/volunteer/verification` | Volunteer verification | Adult/student modes, document upload, pending / rejected / approved states, certificate-style verified ID. |
| `/volunteer/home` | Volunteer home | Availability toggle, nearby open requests with distance/priority/skills, search and filters; alert popups for new matches and SOS. |
| `/volunteer/requests/:id` | Request detail | Priority, approximate area + distance, skills needed, limited details notice, express interest with a short note. |
| `/volunteer/tasks` + `/volunteer/tasks/:id` | My tasks + task detail | Active/completed tabs; after confirmation the citizen's **exact address and phone unlock**; start, add completion photo proof, finish. |
| `/volunteer/points` | Points & certificates | Balance, badges, ledger, rewards to redeem, issued certificates with PDF download. |
| `/volunteer/profile` | Profile & preferences | Skills, qualifications, service radius, availability, history, notification prefs. |
| `/volunteer/notifications` | Notifications (volunteer) | Same shared inbox component with volunteer events. |
| `/admin/login` | Admin login | Email + password gate for staff accounts. |
| `/admin` | Overview | Live SOS strip, attention counters, operational stats, recent activity. |
| `/admin/verifications` | Verification queue | Pending / approved / rejected / all; review modal with approve or reject + note; shared across roles. |
| `/admin/requests` | Requests | Read-only ledger of every request with status/category/priority filters and row detail. |
| `/admin/sos` | SOS monitor | Live SOS cards, recipients & acknowledgements, close-with-outcome, **Log a manual call to authorities** (record-keeping only). |
| `/admin/reports` | Reports & disputes | Safety reports (resolve / dismiss, optional suspension) and disputes (complete / cancel / reopen with reasoning). |
| `/admin/users` | Users | Citizens, volunteers, suspended and deletion-requested accounts; suspend / restore / adjust points. |
| `/admin/points` | Points & certificates | Volunteer balances, adjustments with audit log, certificate registry with preview modal, PDF download. |
| `/admin/settings` | Platform settings | Matching radius, expiry, SOS radius, bonus values, proof-photo limits, support email; dirty-state save bar, load defaults. |

Shared building blocks live in `src/components/`: `ui.tsx` (buttons, fields, modals, badges, avatars, segmented control, empty states, inline notices), `shells.tsx` (citizen/volunteer/admin layouts with sidebar or bottom nav, top bar), `RequestCard`, `StatusTimeline`, `MapPicker`, `UploadBox`, `AlertPopup`, `CertificateArtwork`, `glyphs.tsx` (category glyphs, priority badges, score ring).

---

## Safety and privacy rules enforced in the UI

These are product-level constraints from the brief, implemented in the front end (and mirrored by the backend where applicable):

- **Medical emergencies never wait for matching.** Emergency wording detection (in `src/lib/ai.ts`) intercepts the AI review step and shows an emergency screen with **Call 112** only — there is no button to post the request to volunteers. Selecting the Medical emergency category does the same. SOS is one tap away from the top bar on every citizen screen.
- **No false claims about authorities.** The UI never says police/ambulance/fire were notified. The SOS flow only exposes `tel:112` ("Call 112") and honest copy; the only way the record shows "authorities contacted" is an admin entering a **manual call log** noting what the admin personally did and when. That is display-only and never dials or dispatches anything.
- **AI ranks, the citizen decides.** Offers are ordered and explained by the classifier, but only the citizen's explicit confirmation assigns a volunteer; the confirm modal lists exactly what will be shared.
- **Minimum necessary disclosure.** Before confirmation, volunteers see the citizen's first name, area and approximate distance only. The exact address and phone number unlock for the assigned volunteer **only after the citizen confirms** (and the offer cards show that rule up front). Age/date of birth is not shown to volunteers.
- **Photo proof is opt-in and face-free.** Photo proof is off unless the citizen explicitly consents, volunteers can never be required to photograph faces, and no-photo tasks use a written completion note instead. The completion screen reflects which mode applies.
- **Certificates come from backend records.** Certificate numbers, recipients, issue dates and revocation status are read from the API; PDFs are generated client-side with jsPDF from that data.
- **Student safeguards.** Student volunteers are told about guardian consent and are excluded from SOS alerts; the SOS recipient model only includes opted-in adult volunteers.
- **Deletion, suspension and reports are visible.** Reporting a concern never tells the volunteer who reported; suspension signs the account out and hides it from matching; deletion requests are represented in state and shown to the user.

---

## What is local / not integrated

| Area | Status |
| --- | --- |
| Data | Read and written through `/api/v1`. There is no browser demo dataset. Only the JWT session (`helpx.session.v2`), an in-progress request draft (`helpx.draft.v2`) and dismissed SOS alerts (`helpx.dismissedAlerts.v2`) are kept in `localStorage`. |
| Auth & sessions | Backend email/password, rotating refresh tokens with single-flight refresh on `401`, and logout (`POST /auth/logout`). |
| SMS / OTP | **No SMS gateway exists in this project.** Phone is collected but nothing is sent; the UI says so. |
| Notifications | The in-app inbox reads the backend notifications API; there is **no real push transport wired to the UI** and no WebSocket broadcast. |
| AI classification | The citizen review screen uses the deterministic keyword classifier (`src/lib/ai.ts`) with an emergency floor; the backend exposes the same advisory contract at `POST /api/v1/ai/classify`. |
| Uploads | ID documents and proof photos upload through the backend's pre-signed upload tickets, then are attached to the matching record. |
| Certificates | Rendered client-side (jsPDF) from backend certificate records. |
| Realtime | A WebSocket heartbeat reports availability **presence only**; there is no server-side broadcast yet. |
| Payments | None in scope. |

Other honest limitations:

- This UI is not accessibility-certified. It aims for semantic HTML, labelled controls, focus handling in modals, keyboard Escape to close and visible focus states, but has not been audited with a screen reader or a formal WCAG review.
- Only Chrome/Edge (Blink) was used during development QA.
- There is **no automated frontend test suite** checked into the repo and no on-device mobile build.

---

## Project structure

```text
frontend/
├── index.html
├── package.json / package-lock.json
├── tsconfig.json / vite.config.ts
├── .env.example                 VITE_API_BASE_URL sample
└── src/
    ├── main.tsx                 Entry; loads fonts + CSS; dev-only window.__helpxStore handle
    ├── App.tsx                  Routes, role guards, scroll restoration
    ├── types.ts                 View-model types (requests, offers, SOS, verifications, admin, settings…)
    ├── data/                    catalog.ts — static catalogue mirrored from the backend taxonomy
    ├── lib/
    │   ├── api.ts               Fetch client: base URL, tokens, rotating refresh, typed verbs
    │   ├── backend-types.ts      TypeScript mirrors of the FastAPI schemas
    │   ├── mappers.ts            Backend responses → view models
    │   ├── ai.ts                Rules classifier, emergency detection, titles (backend /ai/classify helper)
    │   ├── certificate.ts       Certificate PDF generation
    │   └── utils.ts             Formatting, dates, ids, class names
    ├── store/
    │   ├── useAppStore.ts       Zustand store that calls the API for every action
    │   └── useToast.ts          Toast queue
    ├── components/              Shared UI + shells (see above)
    ├── pages/
    │   ├── RoleGate.tsx, Welcome.tsx
    │   ├── citizen/             Home, NewRequest, AiReview, Offers, ActiveTask, Completion, Sos, Profile
    │   ├── volunteer/           Home, RequestDetail, Tasks, Points, Profile
    │   ├── admin/               Overview, Requests, VerificationQueue, SosMonitor, Reports, Users, PointsCerts, Settings, parts
    │   └── shared/              NotificationsPage, VerificationPage
    └── styles/
        ├── index.css            Import order: tokens → base → components → shells → auth → shared → feature CSS → responsive
        ├── tokens.css           Design tokens (colour, type, spacing, radius, shadow, motion)
        ├── base.css / components.css / shells.css / auth.css / shared.css
        ├── citizen.css / volunteer.css / admin.css   Feature styles
        └── responsive.css       Breakpoints (1280 / 1024 / 980 / 760 / 640 / 520 / 380 / ≥1600)
```

- Path aliases: none — imports are relative.
- `cn()` helper joins conditional class names.
- The only browser global exposed intentionally is `window.__helpxStore` in **development builds only** (`import.meta.env.DEV`) for debugging from the console; it is not present in the production build.

### Design system notes

- Ivory backgrounds (`#F6F1E8`), ink green text (`#13241D`), emerald primary (`#14634E`), marigold accent (`#F2A93B`), coral for SOS/danger (`#E24B32`), violet for AI accents.
- Fraunces (display) + Plus Jakarta Sans (UI) via `@fontsource-variable`.
- Custom CSS only: rounded cards, soft shadows, gradients on hero panels, sticky header/sidebar shells, mobile bottom navigation with floating SOS button on citizen screens.
- Responsive behaviour: admin sidebars become drawers, grids collapse to one column, horizontal progress timelines become vertical rails on phones, and modals become bottom sheets on small screens.

---

## Backend integration

- **Base URL:** `VITE_API_BASE_URL` (see `.env.example`), including the `/api/v1` prefix. Falls back to `http://localhost:8000/api/v1`.
- **Auth:** `src/lib/api.ts` stores `{ accessToken, refreshToken }` in `localStorage` (`helpx.session.v2`), attaches the bearer token to every request, and performs a single-flight refresh on `401` before retrying once.
- **Data:** `src/store/useAppStore.ts` calls the API for every action and maps backend responses to view models via `src/lib/mappers.ts`. `src/lib/backend-types.ts` mirrors the FastAPI schemas.
- **Uploads:** request/proof documents use the backend's pre-signed upload tickets (`uploadToTicket`), so files go to the configured storage backend (S3 or local HMAC storage), not the browser.
- **Endpoints reference:** [`../docs/api.md`](../docs/api.md) (auth, requests, offers, tasks, SOS, verifications, rewards, admin).

### Known backend-side gaps that affect the UI

Push delivery, SMS, realtime broadcast and certificate verification are backend concerns (see the root README). Trusted-contact SOS hand-offs are queued and completed as an explicit skip — **no SMS is sent** — and live LLM classification was only verified against a local Ollama model, so the UI's review step uses the local rules classifier with the `/ai/classify` contract available.

---

## QA performed during development

- `npm run typecheck` and `npm run build` pass (Vite production build; the build emits a harmless chunk-size warning because jsPDF is bundled locally).
- Automated scripted walkthroughs in headless Chrome via the DevTools Protocol (not shipped in this repo) covered:
  - all 30 public and signed-in routes (32 screenshots, because volunteer home was captured with the SOS popup, the match popup and no popup) at **1440×1000** and **390×844** — **0 console errors** and **0 horizontal-overflow pages** at both sizes;
  - modal and bottom-sheet screens (offer profile, confirm share explanation, cancel request, report concern, verification review, SOS manual-call log, SOS close, report resolve, dispute resolve, suspend user, adjust points, certificate preview);
  - the onboarding flows for citizen and volunteer;
  - verification states (pending / rejected / not started) for both roles;
  - the emergency interception path (emergency text → review screen → SOS, never matching) and the offer-confirm path;
  - certificate PDF generation and download.
- Screenshots were reviewed across both viewports for layout issues; bugs found that way (flex collapse in the SOS card on phones, overlapping timeline labels, clipped filter chips, unstyled checkbox rows, etc.) were fixed in the CSS before this README was written.

What was **not** done: real-device testing, Safari/Firefox testing, screen-reader or formal accessibility audit, or an automated unit/E2E suite checked into the repo.
