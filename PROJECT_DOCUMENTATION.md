# LifeLink — Blood Donation Management System

**Project documentation · CSE471 · Version 2.0 · November 2026**

LifeLink connects blood donors, recipients and blood banks across Dhaka. Recipients post emergency requests; the system finds compatible, eligible donors nearby, alerts them by SMS and in-app notification, tracks blood stock at hospitals and blood banks, screens donor eligibility with an AI assistant, and gives administrators analytics and a complete audit trail.

---

## Contents

1. [System architecture & tech stack](#1-system-architecture--tech-stack)
2. [The 12 features, by division](#2-the-12-features-by-division)
   - [Division 1 — Core donor & blood bank management](#division-1--core-donor--blood-bank-management)
   - [Division 2 — Real-time geo-location & instant alerts](#division-2--real-time-geo-location--instant-alerts)
   - [Division 3 — AI intelligence & admin analytics](#division-3--ai-intelligence--admin-analytics)
3. [Live demo walkthrough script (under 5 minutes)](#3-live-demo-walkthrough-script-under-5-minutes)
4. [Appendix A — Complete API reference](#appendix-a--complete-api-reference)
5. [Appendix B — Configuration reference](#appendix-b--configuration-reference)

---

## 1. System architecture & tech stack

### 1.1 Overview

LifeLink is a single deployable FastAPI application. The same process serves the REST API and the browser frontend (a vanilla-JavaScript single-page app at `/app/`), so there is no separate frontend server and no cross-origin configuration. Data lives in SQLite for development or PostgreSQL in production; the schema is managed by Alembic migrations, applied with `python migrate.py` rather than on startup. The app can deploy to Vercel as a single function backed by Neon PostgreSQL.

External services are all optional and all have a built-in fallback, so the complete system runs offline with no paid accounts:

| External service | Used for | Without a key / when it fails |
|---|---|---|
| OpenStreetMap tiles | Map background (Leaflet) | Maps show markers on a blank background |
| Textbelt | Real SMS delivery | Message is recorded in the SMS demo console |
| Google Gemini or Groq | Conversational screener replies | Deterministic built-in assistant answers |
| Nominatim (OSM geocoder) | Geocoding typed addresses | Request is saved without coordinates |

### 1.2 Architecture diagram

```
 ┌──────────────────────────────── Browser ─────────────────────────────────┐
 │  LifeLink SPA  (frontend/: vanilla JS modules + Tailwind CSS)            │
 │  hash router · role-based navigation · notification bell (polls 10 s)    │
 │  Leaflet maps (OSM tiles) · Chart.js charts                              │
 └───────────────┬──────────────────────────────────────────────────────────┘
                 │  HTTPS / JSON      Authorization: Bearer <JWT>
 ┌───────────────▼──────────────── FastAPI (app/) ──────────────────────────┐
 │  Middleware:  CORS  →  AuditMiddleware (logs every write + export)       │
 │                                                                          │
 │  Routers (app/routers/)              Services (app/services/)            │
 │  ├─ auth_router        /auth         ├─ blood.py      compatibility,     │
 │  ├─ donors_router      /donors       │                90-day cooldown    │
 │  ├─ requests_router    /requests     ├─ workflow.py   status machine,    │
 │  ├─ facilities_router  /facilities,  │                alert dispatch     │
 │  │                     /inventory    ├─ matcher.py    AI #1 scoring      │
 │  ├─ notifications_router             ├─ screener.py   AI #2 rules + LLM  │
 │  ├─ ai_router          /matcher,     ├─ notifications.py  in-app + SMS   │
 │  │                     /screener     ├─ audit.py      audit middleware   │
 │  ├─ admin_*            /admin/...    ├─ geo.py        haversine, geocode │
 │  └─ static files       /app/         └─ analytics.py  event log          │
 │                                                                          │
 │  Alert dispatch: SMS and in-app alerts finish before the response        │
 └───────┬──────────────────────────────┬───────────────────────┬──────────┘
         │ SQLAlchemy 2.0               │ HTTPS (optional)       │ HTTPS (optional)
 ┌───────▼────────┐            ┌────────▼────────┐     ┌────────▼─────────┐
 │ SQLite / Postgres│          │ Textbelt SMS API │     │ Gemini / Groq LLM│
 │ (Alembic schema) │          └──────────────────┘     └──────────────────┘
 └──────────────────┘
```

### 1.3 How a request flows through the system

1. **Browser.** A page calls `api()` in `frontend/js/api.js`, which attaches the JWT from login and turns errors into readable toasts. A 401 logs the user out cleanly.
2. **Middleware.** CORS runs first. `AuditMiddleware` lets the request through, and after the response it records an audit row for every `POST/PUT/PATCH/DELETE` and every CSV export.
3. **Authentication & roles.** Protected endpoints declare `Depends(get_current_user)` or `Depends(require_roles(...))`. The JWT is decoded, the user is loaded, deactivated users are rejected (403), and the role is checked (403 if wrong).
4. **Router → service.** Routers validate input with Pydantic schemas and call services for domain logic (eligibility, compatibility, scoring, workflow).
5. **Database.** SQLAlchemy writes through a per-request session.
6. **Alert dispatch.** Donor alerts are sent and saved before the response is returned, because serverless functions can freeze afterwards. SMS messages go out in parallel to keep the wait short.

### 1.4 Tech stack

| Layer | Technology | Why |
|---|---|---|
| Language | Python 3.13 | Course standard; rich ecosystem |
| Web framework | FastAPI 0.12x + Uvicorn | Async, automatic OpenAPI docs at `/docs`, dependency-injected auth |
| Validation | Pydantic v2 | Request/response schemas, readable 422 errors |
| ORM / DB | SQLAlchemy 2.0; SQLite (dev) or PostgreSQL (prod) | Same models on both databases |
| Migrations | Alembic (`python migrate.py`) | Reproducible schema; 5 revisions |
| Auth | JWT (python-jose, HS256), passlib `pbkdf2_sha256` | Stateless tokens; salted password hashing |
| Frontend | Vanilla ES modules, Tailwind CSS 3.4 (prebuilt) | No build step to run the app; served by FastAPI |
| Maps | Leaflet 1.9.4 + OpenStreetMap tiles | Free, no API key |
| Charts | Chart.js 4.4.1 | Lightweight, accessible tooltips |
| SMS | Textbelt REST API + demo console fallback | Free test mode, unlimited demo alerts |
| AI (LLM) | Google Gemini or Groq (Llama 3.1) — optional | Free tiers; deterministic fallback |
| Testing | pytest + FastAPI TestClient; Playwright (Chrome) | 66 tests + full browser end-to-end run |

### 1.5 Project structure

```
blood_donation_backend/
├── app/
│   ├── main.py              App setup: middleware, routers, /app static mount
│   ├── auth.py              JWT creation/validation, require_roles()
│   ├── database.py          Engine/session (SQLite or PostgreSQL)
│   ├── models.py            SQLAlchemy models (9 tables)
│   ├── schemas.py           Pydantic request/response schemas
│   ├── routers/             HTTP endpoints, grouped by area
│   └── services/            Business logic (blood, workflow, matcher, screener, notifications, audit, geo)
├── api/index.py             Vercel entry point
├── alembic/versions/        5 migrations (initial → geo/notifications → indexes → Phase 2 → timezone-aware timestamps)
├── frontend/
│   ├── index.html           App shell
│   ├── js/                  api.js, app.js (router), ui.js, components.js, views/*.js (18 pages)
│   ├── css/app.css          Prebuilt Tailwind CSS
│   └── vendor/              Leaflet + Chart.js (no CDN dependency)
├── tests/                   pytest suite (66 tests, includes a route-coverage check)
├── scripts/                 e2e_browser.py (Playwright), smoke_test.py (live HTTP)
├── seed.py                  Realistic Dhaka sample data
├── migrate.py               Apply migrations (never run on startup)
├── vercel.json              Vercel configuration
├── pyproject.toml           Vercel entry point + dependencies
├── run.py                   Start the server
└── .env.example             All configuration options
```

### 1.6 Data model

| Table | Purpose | Key columns |
|---|---|---|
| `users` | Every account (admin, donor, recipient) | `email` (unique), `password` (hash), `role`, `blood_group`, `phone`, `location`, `latitude`, `longitude`, `is_active`, `is_approved` |
| `donors` | Donor profile, one per donor user | `user_id` → users, `availability_status` (available / unavailable / donated_recently), `last_donation_date`, `total_donations`, `is_approved` |
| `blood_requests` | Emergency requests | `requester_id` → users, `blood_group`, `quantity`, `urgency_level`, `status`, `hospital_name`, `facility_id` → facilities, `latitude`, `longitude`, `alerts_dispatched_at`, `fulfilled_at` |
| `donations` | Completed donations | `donor_id` → users, `recipient_id`, `blood_request_id`, `facility_id`, `units`, `donation_date` |
| `facilities` | Hospitals and blood banks | `name`, `facility_type` (hospital / blood_bank), `address`, `phone`, `latitude`, `longitude`, `open_24h` |
| `blood_stock` | Units per blood group per facility | `facility_id` → facilities, `blood_group`, `units` (unique per facility + group) |
| `notifications` | In-app feed **and** SMS log | `user_id`, `channel` (in_app / sms), `kind`, `title`, `message`, `is_read`, `provider` (textbelt / demo), `status` (delivered / sent / demo / demo_fallback / failed), `meta` (JSON) |
| `audit_logs` | Automatic audit trail | `user_id`, `user_email`, `action`, `method`, `path`, `status_code`, `ip_address`, `details` (JSON), `created_at` |
| `analytics_events` | Domain event log | `event_type` (e.g. `donation_recorded`, `request_approved`), `user_id`, `meta` |

Relationships: a **user** has at most one **donor** profile and many **blood_requests**, **donations**, and **notifications**. A **facility** has up to 8 **blood_stock** rows (one per blood group). Requests and donations can point to a facility.

### 1.7 Security & role-based access

| Capability | Recipient | Donor | Admin |
|---|:-:|:-:|:-:|
| Register yourself | ✓ | ✓ (pending approval) | ✗ (promoted by an admin) |
| Edit own profile, view map / facilities / stock, use screener, notifications | ✓ | ✓ | ✓ |
| Create blood requests, view matched donors for own requests | ✓ | ✗ | ✓ |
| See open requests, respond, set availability, view eligibility | ✗ | ✓ | ✗ |
| Approve donors & requests, record donations, edit stock, view analytics / audit / SMS console, export CSV | ✗ | ✗ | ✓ |

Security measures:

- **Passwords.** Salted `pbkdf2_sha256` hashes, with at least 8 characters required at registration.
- **Tokens.** JWT with a configurable expiry (default 60 minutes). The `SECRET_KEY` comes from `.env`, and there is no hard-coded fallback key.
- **Who sees what.** Donor phone numbers are visible only to admins. A recipient gets a donor's number when that donor taps "I can donate".
- **Audit log.** Every state change is logged automatically. Request bodies are never logged, so passwords never reach the audit table.
- **Secrets.** The Gemini key is sent in a request header, never in the URL, so it can't leak through error messages. `.env` and database files are excluded by `.gitignore`.
- **Input validation.** Blood groups, urgency levels, coordinates, units and phone formats are validated server-side.

### 1.8 Testing & quality

| Check | Command | What it proves |
|---|---|---|
| Unit + API tests | `python -m pytest` | 60 tests across all 12 features (auth/RBAC, cooldown, stock, workflow transitions, SMS fallback, matcher ranking, screener rules + LLM fallback, analytics, audit). A final test **fails if any API route is untested**. |
| Browser end-to-end | `python scripts/e2e_browser.py http://127.0.0.1:PORT` | Drives Chrome through 25 flows for all roles and fails on **any** console error, page exception, failed request or HTTP error. It also checks 14 pages at phone width (390 px) for horizontal overflow. |
| Live HTTP smoke test | `python scripts/smoke_test.py http://127.0.0.1:PORT` | 65 checks against a running server. |

---

## 2. The 12 features, by division

Each feature lists **what it does**, **how it works**, the **endpoints** it uses, the **database tables** involved, and **where it appears in the UI**.

### Division 1 — Core donor & blood bank management

#### Feature 1 · User registration & role-based login

- **What it does.** People register as a **Donor** or a **Recipient** and log in to a role-specific dashboard and navigation. Admins can't self-register; an existing admin promotes them.
- **How it works.**
  - Registration validates the input: email format, password of at least 8 characters, and a blood group (required for donors).
  - The password is hashed, and a JWT is returned immediately so the user is logged in.
  - Recipients are active at once. Donors get a `donors` row with `is_approved = false`, and every admin receives a "New donor registration" notification.
  - Login compares emails case-insensitively and rejects deactivated accounts with 403.
  - Every protected endpoint checks the token and role through `require_roles(...)`.
- **Endpoints:** `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `PUT /auth/me`. Admin side: `GET /admin/users/`, `POST /admin/users/{id}/activate|deactivate|assign-admin|approve-donor`, `PUT /admin/users/{id}/role`.
- **Tables:** `users`, `donors`, `notifications`, `audit_logs` (both login and registration are audited).
- **UI:** the Log in page (with one-click demo-account buttons), the Register page (role cards, Dhaka area picker or GPS), and Administration → Users.

#### Feature 2 · Donor profile & 90-day cooldown eligibility tracker

- **What it does.** A donor sees whether they can donate today. A ring counts down the 90 days after their last donation, alongside their next eligible date, total donations and approval status. Donors can pause themselves (unavailable), but they **can't mark themselves available during the cooldown**.
- **How it works.**
  - `services/blood.py::eligibility()` calculates `next_eligible = last_donation + 90 days`, plus days remaining and progress (0 to 1). The cooldown length is configurable with `DONATION_COOLDOWN_DAYS`.
  - When an admin records a donation, the donor's `last_donation_date` and `total_donations` are updated and their status becomes `donated_recently`.
  - When the cooldown ends, the status flips back to `available` automatically the next time the profile or search reads it.
  - Donors in cooldown are excluded from the map, the matcher and alerts.
- **Endpoints:** `GET /donors/me`, `GET /donors/me/eligibility`, `PUT /donors/me/availability` (409 during cooldown), `GET /donors/me/donations`, `POST /admin/donations`, `GET /admin/donations`.
- **Tables:** `donors`, `donations`, `users`, `notifications` (a thank-you message with the next eligible date).
- **UI:** My profile (eligibility ring, availability, donation history), the Donor dashboard, and Administration → Donors & donations.

#### Feature 3 · Blood inventory & stock level monitor

- **What it does.** Shows units of each blood group across all 16 hospitals and blood banks, city-wide totals with **critical / low / adequate** levels, and open demand per group. Admins update stock from the grid, and a facility dropping below its threshold alerts every admin.
- **How it works.**
  - City-wide levels: critical below 10 units, low below 25 (both configurable).
  - Each grid cell is a `blood_stock` row. An admin can **set** an exact number or **add/remove** units with a reason; going negative is refused (409).
  - When a facility's stock crosses below `FACILITY_LOW_UNITS` (default 3), admins get a `stock` notification.
  - Recording a donation at a blood bank adds one unit automatically.
- **Endpoints:** `GET /inventory/summary`, `GET /inventory`, `PUT /admin/inventory/{facility_id}`.
- **Tables:** `blood_stock`, `facilities`, `blood_requests` (for open demand), `notifications`, `analytics_events` (`stock_adjusted`, with before/after values).
- **UI:** Geo & alerts → Blood inventory. Admins click any cell to edit it.

#### Feature 4 · Emergency blood request submission & status workflow

- **What it does.** Recipients request a blood group, a number of units, an urgency level and a hospital, then follow the request through a timeline. Admins move requests through a strict workflow, and donors can respond.
- **How it works.** `services/workflow.py` enforces these transitions:

  ```
  pending  → approved | rejected | cancelled
  approved → fulfilled | cancelled | rejected
  rejected → approved | pending          (re-review)
  fulfilled, cancelled                    (final)
  ```

  - Any other change is refused with 409.
  - **High** and **critical** requests alert matched donors immediately. **Low** and **medium** requests alert them once an admin approves.
  - The requester is notified of every status change, by SMS for approved and fulfilled.
  - Donors see compatible open requests near them, most urgent first, and can respond with **"I can donate"**. This sends the requester the donor's name and phone number by in-app notification and SMS.
- **Endpoints:**
  - Recipient: `POST /requests/`, `GET /requests/mine`, `GET /requests/{id}`, `POST /requests/{id}/cancel`.
  - Donor: `GET /requests/open`, `POST /requests/{id}/respond`.
  - Admin: `GET /admin/blood-requests`, `GET /admin/blood-requests/{id}`, `POST …/{id}/approve|reject`, `PUT …/{id}/status`.
- **Tables:** `blood_requests`, `facilities`, `notifications`, `donations`, `analytics_events`, `audit_logs`.
- **UI:** My blood requests (form + timeline), Open requests (donor), Administration → Manage requests.

### Division 2 — Real-time geo-location & instant alerts

#### Feature 5 · Interactive live donor map

- **What it does.** A Leaflet map on OpenStreetMap tiles (no API key) shows available, eligible donors as dots colour-coded by blood group. Users can:
  - filter by blood group, either by **exact group** or by **"can donate to this group"** (compatibility);
  - set a radius from 1 to 30 km, shown as a circle;
  - centre on GPS, or click anywhere to move the search centre;
  - toggle hospital and blood bank layers.

  A side list shows the nearest donors, and the map refreshes every 20 seconds.
- **How it works.**
  - `GET /donors/search` filters to approved, active donors who are not unavailable and have passed their cooldown.
  - It computes great-circle distance (haversine) from the centre, drops donors outside the radius, and sorts nearest first.
  - `compatible_with=A+` expands to the donor groups that can give to A+ (A+, A−, O+, O−).
- **Endpoints:** `GET /donors/search?blood_group|compatible_with&lat&lon&radius_km`, `GET /facilities`.
- **Tables:** `donors`, `users` (coordinates), `facilities`.
- **UI:** Geo & alerts → Live donor map.

#### Feature 6 · Hospital & blood bank geo-locator

- **What it does.** Finds the nearest of 16 real Dhaka facilities (10 hospitals and 6 blood banks). Results can be filtered by type, name, distance and **"has blood group X in stock"**. Each result shows a stock grid, phone number, 24-hour status and an OpenStreetMap directions link.
- **How it works.** `GET /facilities` computes the distance to each facility, applies the type, name and stock filters (with `min_units`), and sorts nearest first.
- **Endpoints:** `GET /facilities`, `GET /facilities/{id}`, `POST /admin/facilities`.
- **Tables:** `facilities`, `blood_stock`.
- **UI:** Geo & alerts → Hospitals & blood banks. Requests can also pick a facility directly, which sets the request's location.

#### Feature 7 · Automated SMS alert dispatch (Textbelt + demo console)

- **What it does.** Sends SMS automatically when:
  - an emergency request is created (to matched donors);
  - a request is approved or fulfilled (to the requester);
  - a donor responds (to the requester);
  - a donor is approved (to the donor);
  - a donation is recorded (a thank-you to the donor).

  Admins can see every message in the **SMS console** and send test messages.
- **How it works.** `services/notifications.py::send_sms()`:
  1. Normalises Bangladeshi numbers to `+8801XXXXXXXXX`.
  2. If `TEXTBELT_API_KEY` is set (or `SMS_MODE=textbelt`), it posts to `https://textbelt.com/text`.
  3. Without a key, or **whenever Textbelt fails** (no credit, network error, rejected number), the message is recorded with provider `demo` and status `demo` or `demo_fallback` (plus the Textbelt error). Test alerts are therefore unlimited and free.
  4. Every SMS is stored as a `notifications` row with `channel = 'sms'`.
  5. Alerts are sent in parallel and all finish before the HTTP response, so none are lost on serverless hosting.
- **Endpoints:** triggered by the request, approval, response and donation endpoints. Console: `GET /admin/sms/status`, `GET /admin/sms-log`, `POST /admin/sms/test`.
- **Tables:** `notifications` (`channel='sms'`, `provider`, `status`, `meta.phone`).
- **UI:** Administration → SMS console (mode banner, test form, log that refreshes every 10 s).

#### Feature 8 · Live in-app notification feed

- **What it does.** A bell in the top bar shows an unread count and a dropdown of recent notifications. New alerts pop up as toasts within about 10 seconds. A full feed page supports All / Unread filters and mark-as-read.
- **How it works.**
  - The frontend polls `GET /notifications?limit=8` every 10 seconds, pausing while the tab is hidden.
  - Any notification newer than the last one seen raises a toast and refreshes open pages (for example, My requests).
  - Notification kinds: request, match, status, stock, donation, donor and system.
- **Endpoints:** `GET /notifications?since_id&unread_only&limit`, `POST /notifications/{id}/read`, `POST /notifications/read-all`.
- **Tables:** `notifications` (`channel='in_app'`).
- **UI:** the bell (every page) and Overview → Notifications.

### Division 3 — AI intelligence & admin analytics

#### Feature 9 · AI Tool #1 — Smart donor-recipient matcher

- **What it does.** Ranks donors for a request with a 0–100 score, a per-factor breakdown and plain-language reasons, for example "Exact blood group match · 2.9 km from Dhaka Medical College Hospital · 4 previous donations". Admins pick donors and alert them in one click.
- **How it works.** `services/matcher.py` is a transparent weighted scoring model:
  1. **Candidates:** approved, active, not unavailable, past the 90-day cooldown, and with a red-cell-compatible blood group.
  2. **Factors (each 0–1):**
     - compatibility: exact match 1.0, compatible 0.75, O− for a non-O− patient 0.6 (to preserve scarce universal-donor supply);
     - distance: `e^(−km / decay)`;
     - reliability: number of past donations on a log scale;
     - readiness: rest time since the cooldown ended.
  3. **Urgency changes the weights and radius:**

     | Urgency | Distance weight | Decay | Radius |
     |---|---|---|---|
     | critical | 50 % | 4 km | 25 km |
     | high | 40 % | 6 km | 30 km |
     | medium | 30 % | 9 km | 40 km |
     | low | 25 % | 12 km | 50 km |

  4. The response reports how many candidates were excluded (cooldown, out of range).

  Recipients see their own matches but not donors' phone numbers.
- **Endpoints:** `GET /matcher/requests/{id}`, `POST /matcher/requests/{id}/notify`.
- **Tables:** `blood_requests`, `donors`, `users`, `notifications`.
- **UI:** the **Match** button in Manage requests, or **Matched donors** in My blood requests. The page shows the request card, factor weights, a map of ranked donors, the ranked list with score bars, and "Alert selected donors".

#### Feature 10 · AI Tool #2 — Donor eligibility & health screener

- **What it does.** A screening form (age, weight, sex, hemoglobin, last donation, recent illness, medication, tattoos, surgery, pregnancy, malaria/dengue, alcohol, sleep, and permanent conditions) returns a verdict: **eligible**, **temporarily deferred** (with the date you can donate) or **not eligible**, with a pass/defer/fail line per rule. A chat assistant answers free-text questions, in Bangla too when an LLM key is set, and can explain the result.
- **How it works.**
  - **The verdict always comes from the deterministic rule engine** (`services/screener.py::assess()`), so it is reproducible and auditable:
    - limits: age 18–60, weight at least 50 kg, hemoglobin at least 12.5 g/dL (women) or 13 g/dL (men), 90 days since the last donation;
    - temporary deferrals: fever 14 days, antibiotics 7 days, tattoo/surgery/dengue 6 months;
    - permanent deferrals: HIV/hepatitis, cancer, heart disease, bleeding disorders, insulin-treated diabetes, epilepsy.
  - For logged-in donors, the last donation date is filled in from their record.
  - **Chat** uses Gemini (`GEMINI_API_KEY`) or Groq (`GROQ_API_KEY`) when configured. The rule-engine result is passed to the model as authoritative context, and the system prompt forbids contradicting it or diagnosing.
  - With no key, or on any API error, a built-in assistant answers instead. It matches keywords against a curated FAQ and extracts age and weight from the message to run the rules. The page shows which assistant answered.
- **Endpoints:** `GET /screener/status`, `POST /screener/assess`, `POST /screener/chat`.
- **Tables:** `donors` (last donation), `analytics_events` (`screening_completed`, verdict only; no health answers are stored).
- **UI:** AI tools → Eligibility screener.

#### Feature 11 · Admin analytics dashboard

- **What it does.** Shows KPI cards (fulfillment rate with average hours to fulfil, open requests, eligible donors now, donors in cooldown, stock units) and four charts:
  - **blood supply vs. demand** by group;
  - **monthly activity** (requests, fulfilled, donations);
  - **requests by outcome**;
  - **donations by blood group**.

  Every chart has a "View as table" option. There is a range selector (3, 6 or 12 months) and an SMS delivery summary.
- **How it works.** `GET /admin/analytics/overview` aggregates in one call:
  - supply = units in stock + eligible available donors;
  - demand = units in pending and approved requests;
  - fulfillment rate = fulfilled ÷ (all requests − cancelled);
  - monthly buckets come from `created_at`, `fulfilled_at` and `donation_date`.

  The chart colours are a palette validated for colour-vision deficiency.
- **Endpoints:** `GET /admin/analytics/overview?months=`, plus `GET /admin/system-activity` and `GET /admin/donors/availability`.
- **Tables:** `blood_requests`, `donors`, `donations`, `blood_stock`, `notifications`.
- **UI:** Administration → Analytics, and the Admin dashboard.

#### Feature 12 · Automated audit logs & CSV report export

- **What it does.** Records every state-changing action (who, what, when, from which IP, and the outcome), including failed attempts such as a wrong password (401) or an invalid status change (409). Admins filter the log by action, method and date, export the filtered log to CSV, and download four reports: donors (with eligibility), requests, inventory and donations.
- **How it works.**
  - `services/audit.py::AuditMiddleware` wraps every request.
  - After the response, for `POST/PUT/PATCH/DELETE` and any export, it writes an `audit_logs` row. That row holds the route name as the action, the route template, path parameters, query string, status code, client IP and the acting user (from the JWT, or set explicitly on login and registration).
  - Request bodies are never stored, so passwords never reach the log.
  - Because it runs automatically, new endpoints are audited without any extra code.
- **Endpoints:** `GET /admin/audit-logs?action&method&date_from&date_to&limit&offset`, `GET /admin/audit-logs/export`, `GET /admin/reports/{donors|requests|inventory|donations}.csv`.
- **Tables:** `audit_logs` (plus the tables being exported).
- **UI:** Administration → Audit logs & reports. Analytics also has quick export buttons.

---

## 3. Live demo walkthrough script (under 5 minutes)

### 3.1 Preparation (do this before the audience arrives, about 2 minutes)

Use a fresh demo database so IDs and names match this script exactly. In **PowerShell**, from the project folder:

```powershell
.venv\Scripts\activate
$env:DATABASE_URL = "sqlite:///./demo.db"
python seed.py --reset
python run.py
```

(Git Bash / macOS / Linux: `DATABASE_URL=sqlite:///./demo.db python seed.py --reset && DATABASE_URL=sqlite:///./demo.db python run.py`.)

The seed prints:

```
Seed complete:
  donors:      41 (36 approved, 5 pending)
  recipients:  8
  requests:    18
  donations:   123
  facilities:  16 (hospitals + blood banks with stock)
```

Open **two browser windows** side by side. They need separate logins, so make one a normal window and the other a private/incognito window:

| Window | URL | Log in as (click the demo button) |
|---|---|---|
| **A** (normal) | `http://127.0.0.1:<PORT>/app/` | starts at the login page |
| **B** (incognito) | same URL | **Donor**, then leave it on the Dashboard |

`<PORT>` is the `PORT` value in your `.env` (for example 1273). Allow location access if the browser asks.

**Test credentials** (also available as one-click buttons on the login page):

| Role | Email | Password | Person in the seed data |
|---|---|---|---|
| Admin | `admin@blooddonation.com` | `Admin@12345` | System Admin |
| Donor | `donor@example.com` | `Password@123` | Tanvir Ahmed · **O+** · Dhanmondi · 4 previous donations · last donated 196 days before seeding · eligible |
| Recipient | `recipient@example.com` | `Password@123` | Nadia Islam · Dhanmondi |

> Seeded dates are relative to the day you run `seed.py`, so **seed on the demo day**. Example dates below assume seeding and demo on **20 Nov 2026**. Match scores can differ by about ±1 point on a different day because "readiness" depends on the date.

### 3.2 Timeline at a glance

| Time | Window | Feature(s) shown |
|---|---|---|
| 0:00 | A | 1 — Register a donor (pending approval) |
| 0:25 | A | 4, 7 — Recipient submits a critical request; alerts dispatched |
| 0:55 | A | 9 — Smart matcher ranks donors |
| 1:20 | B | 8, 4 — Donor gets the live alert; responds "I can donate" |
| 1:45 | B | 2, 10 — Donor eligibility ring; AI screener form + chat |
| 2:30 | A | 7 — Admin: SMS console shows every dispatched SMS |
| 2:45 | A | 4, 2 — Approve → record donation → fulfil; donor enters 90-day cooldown |
| 3:15 | A | 1 — Approve the new donor |
| 3:25 | A | 3 — Edit stock; low-stock alert |
| 3:45 | A | 5, 6 — Live donor map; blood bank locator |
| 4:15 | A | 11, 12 — Analytics; audit log + CSV export |
| 4:50 | — | Wrap up |

### 3.3 Step-by-step script

**Step 1 · Registration & role-based login (Feature 1) · Window A · 0:00**

1. Click **Create an account**.
2. Choose **Donate blood**, then enter:
   - **Full name:** `Demo Donor`
   - **Email:** `demo.donor@example.com`
   - **Mobile:** `01911000000`
   - **Password:** `Demo@12345`
   - **Blood group:** `AB-`
   - **Location:** `Gulshan`
3. Click **Create account**.

**Expected:**
- A toast: *"Account created! An admin will approve your donor profile shortly."*
- The donor dashboard with an amber banner: *"Your donor profile is awaiting admin approval."*
- The sidebar shows only donor pages; there is no Administration section.

> Say: "Roles are enforced on the server, not just hidden in the UI. This donor can't reach any admin endpoint."

Click **Log out**.

**Step 2 · Emergency request + automatic SMS dispatch (Features 4 & 7) · Window A · 0:25**

1. Click the **Recipient** demo button (Nadia Islam).
2. Open **My blood requests** and fill in the form:
   - **Blood group needed:** `O+`
   - **Units:** `2`
   - **Urgency:** `Critical`
   - **Hospital:** `Dhaka Medical College Hospital`
   - **Patient notes:** `Emergency surgery`
3. Click **Submit request**.

**Expected:**
- A toast: *"Request #19 submitted - nearby compatible donors are being alerted now."*
- Request **#19** appears on the right with the timeline **pending** and *"donors alerted just now"* (refresh if it still says pending).

> Say: "Critical and high requests alert donors immediately, before the confirmation appears. Low and medium ones wait for admin approval."

**Step 3 · AI Tool #1, Smart matcher (Feature 9) · Window A · 0:55**

Click **Matched donors** on request #19.

**Expected:**
- The header reads *Smart matcher · Request #19*.
- Compatible groups: `O+, O-`; search radius: `25 km`.
- The weights for critical urgency show **Distance 50 %** as the largest bar.
- **6 ranked donors**. The top three:

| Rank | Donor | Group | Distance | Score (≈) |
|---|---|---|---|---|
| #1 | **Tanvir Ahmed** | O+ | 2.9 km | 67 |
| #2 | Ayesha Talukder | O+ | 2.7 km | 66 |
| #3 | Nabila Bhuiyan | O+ | 5.1 km | 57 |

- Shirin Bhuiyan (O−) is ranked lower with the reason *"Universal donor (O-) - ranked lower to preserve scarce O- supply"*.
- The map shows the hospital, a 25 km circle and the ranked donors.

> Say: "It isn't a black box. Every score has a factor breakdown and reasons. Tanvir beats a slightly closer donor because of his stronger donation record, and donors in cooldown are excluded automatically: 8 here."

**Step 4 · Live alert + donor responds (Features 8 & 4) · Window B · 1:20**

Switch to Window B (Tanvir).

**Expected, within about 10 s:**
- The bell badge increases.
- A toast pops up: *"CRITICAL: O+ blood needed — 2 unit(s) needed at Dhaka Medical College Hospital (2.9 km away). Open LifeLink to respond."*

Then:
1. Click the bell to show the dropdown, then open **Open requests** in the sidebar. Request **#19** (O+, critical, 2.9 km) is listed among the compatible requests, critical ones first.
2. Click **I can donate**.

**Expected:**
- A toast: *"Thank you! The requester has been notified with your contact number."*
- In Window A, within about 10 s, a toast: *"A donor responded to request #19 — Tanvir Ahmed (O+) can donate at Dhaka Medical College Hospital. Call +8801…"*

**Step 5 · Eligibility tracker + AI Tool #2 (Features 2 & 10) · Window B · 1:45**

1. Open **My profile**.
   - **Expected:** the ring says **Ready** (to donate), status **eligible**, last donation **196 days before seeding** (8 May 2026 in the example), total donations **4**, approval **approved**.
2. Open **Eligibility screener** and fill in the form:
   - **Age:** `26`
   - **Weight:** `68`
   - **Sex:** `Male`
   - Tick **"Tattoo or piercing in the last 6 months"**
3. Click **Check my eligibility**.
   - **Expected:** **temporarily deferred**, *"Eligible from 19 May 2027"* (demo day + 180 days), with these checks:
     - pass: *Age 26 is within 18-60.*
     - pass: *Weight 68 kg meets the 50 kg minimum.*
     - defer: *Tattoo/piercing in the last 6 months - wait 6 months (infection window).*
4. In the chat box, type `How long after dengue can I donate?` and click **Send**.
   - **Expected:** the reply includes *"After dengue or malaria, wait 6 months after full recovery."* It is labelled **Built-in rules engine**, or **Google Gemini** / **Groq (Llama)** if a key is configured.

> Say: "The verdict always comes from fixed medical rules, so it's reproducible. The LLM only explains it, and it falls back to the built-in assistant if there's no key or the API fails."

**Step 6 · SMS console (Feature 7) · Window A · 2:30**

1. Log out, then click the **Admin** demo button.
2. Open **SMS console**.

**Expected:**
- A blue banner: **Mode: Demo console**.
- The log lists the messages just sent: *"CRITICAL: O+ blood needed"* to the matched donors, and *"A donor responded to request #19"* to Nadia. Each has provider **demo** and status **demo**, with a `+8801…` number.

Click **Send test SMS**. **Expected:** a toast *"Logged to the demo console (no credits used)."* and a new row at the top.

> Say: "With a Textbelt key these go out as real SMS. If Textbelt fails or runs out of credit, the message still lands here as `demo_fallback`, so alerts are never lost."

**Step 7 · Request workflow + cooldown (Features 4 & 2) · Window A · 2:45**

1. Open **Manage requests**. Filter **pending** shows #19. Click **Approve**.
   - **Expected:** a toast *"Request #19 → approved"*.
2. Click the **approved** filter. On #19, click **Record donation**, choose **Tanvir Ahmed · O+**, keep **Units 1**, and click **Record donation**.
   - **Expected:** a toast *"Donation recorded. Donor eligible again from 2027-02-18."* (demo day + 90 days).
3. Click **Mark fulfilled** on #19.
   - **Expected:** the status becomes **fulfilled**. Nadia is notified, and the actions disappear because fulfilled is a final state.
4. In **Window B**, reload **My profile**.
   - **Expected:** the ring shows **90 days left**, status **in cooldown**, next eligible **18 Feb 2027**, total donations **5**. **Mark available** is greyed out with *"Locked until 18 Feb 2027 (cooldown)"*.

**Step 8 · Approve the new donor (Feature 1) · Window A · 3:15**

Open **Donors & donations**. Under **Pending approvals (6)**, find **Demo Donor · AB-** and click **Approve**.

**Expected:** a toast *"Donor approved and notified by SMS."* The donor moves to the approved list.

**Step 9 · Inventory & low-stock alert (Feature 3) · Window A · 3:25**

1. Open **Blood inventory**. The 8 group cards show city-wide units and levels; **AB-** is marked **low**.
2. In the **Stock by facility** table, find **Quantum Blood Lab** and click the **O-** cell (value **3**).
3. Set **Action** to `Set exact`, **Units** to `1`, **Reason** to `Issued to DMCH`, and click **Update stock**.

**Expected:**
- A toast: *"O- at Quantum Blood Lab: 3 → 1 units"*.
- The cell turns amber.
- Within about 10 s, the bell shows **"Low stock: O- at Quantum Blood Lab — Only 1 unit(s) left (threshold 3)."**

**Step 10 · Live donor map + facility locator (Features 5 & 6) · Window A · 3:45**

1. Open **Live donor map**.
   - **Expected:** the map is centred on Dhaka with coloured donor dots, 🏥 hospitals and 🩸 blood banks, plus a "Live · Updated hh:mm:ss" indicator.
2. Click the **O+** chip and drag **Radius** to **5 km**.
   - **Expected:** the circle shrinks, and the list shows the O+ donors within 5 km, nearest first.
3. Click a list entry to open that donor's popup (admins see the phone number). Optionally click elsewhere on the map to move the search centre.
4. Open **Hospitals & blood banks**. Set **Has blood group** to `O-` and **Type** to `Blood banks`.
   - **Expected:** blood banks holding O−, nearest first, each with an 8-group stock grid and a **Directions ↗** link. Quantum Blood Lab now shows **O- 1**.

**Step 11 · Analytics + audit trail (Features 11 & 12) · Window A · 4:15**

1. Open **Analytics**.
   - **Expected KPIs:** fulfillment rate **56 %** (10 of 18 non-cancelled requests), open requests **7**, eligible donors now **≈ 22**, stock **764 units**.
   - The four charts render. Hover a bar to see the tooltip, and open **View as table** under one chart.
2. Open **Audit logs & reports**.
   - **Expected:** the newest rows include *adjust stock*, *approve donor registration*, *update blood request status*, *record donation*, *respond to request*, *create blood request*, *register* and *login*, each with the user's email, IP and status code.
3. Type `status` in **Action contains** and click **Filter**.
4. Click **Export**. **Expected:** `audit_logs.csv` downloads.
5. Click **Download CSV** on **Donors**. **Expected:** `donors.csv` downloads, including each donor's eligibility and next donation date.

> Closing line: "Everything you just saw (every approval, donation, stock change and export) is in this audit log automatically, and each feature is covered by the automated test suite."

### 3.4 Expected-output cheat sheet

| Check | Expected value (fresh `seed.py --reset`) |
|---|---|
| New request ID | **#19** |
| Matcher top donor | **Tanvir Ahmed**, O+, 2.9 km, score ≈ 67 (6 ranked, 8 excluded by cooldown) |
| Donor alert title | `CRITICAL: O+ blood needed` |
| Tanvir before donation | Eligible ("Ready"), 4 donations, last donated 196 days before seeding |
| Tanvir after donation | 90 days left, next eligible = demo day + 90, 5 donations |
| Screener (26 y, 68 kg, tattoo) | temporarily deferred, eligible from demo day + 180 |
| Quantum Blood Lab O− | 3 → 1, triggers "Low stock" admin alert |
| Pending donors at start | 5 (Rakib Siddique, Rafiq Haque, Ehsan Sultana, Mithila Akter, Karim Siddique), +1 Demo Donor |
| Analytics after demo | Fulfillment 56 %, open requests 7, stock 764 units |
| Invalid transition (try fulfilled → approved via `/docs`) | 409 `Cannot change request from 'fulfilled' to 'approved'` |

### 3.5 If something goes wrong

| Symptom | Fix |
|---|---|
| Map shows grey tiles | No internet. Markers, filters and distances still work. Mention that tiles come from OpenStreetMap. |
| Request ID isn't #19 | The database wasn't freshly seeded. Rerun `python seed.py --reset` with the same `DATABASE_URL`. |
| Window B shows no alert | Wait 10 s; the bell polls every 10 seconds. You can also open **Notifications**. |
| "You are in the 90-day cooldown" | You already recorded a donation for that donor in a previous run. Reseed. |
| Both windows show the same user | They share browser storage. Use an incognito/private window or a different browser for Window B. |
| Login fails after reseeding | Log out, or clear the site data; an old token belongs to the previous database. |

---

## Appendix A — Complete API reference

Interactive documentation with request and response schemas is at **`/docs`** (Swagger UI) while the server is running. Unless marked *public*, every endpoint requires `Authorization: Bearer <token>`.

| Area | Method & path | Role | Purpose |
|---|---|---|---|
| Auth | `POST /auth/register` | public | Register donor or recipient → JWT |
| | `POST /auth/login` | public | Email + password → JWT |
| | `GET /auth/me` · `PUT /auth/me` | any | Read / update own profile |
| Donors | `GET /donors/search` | any | Live map search (group / compatibility / radius) |
| | `GET /donors/me` · `GET /donors/me/eligibility` | donor | Profile; 90-day tracker |
| | `PUT /donors/me/availability` | donor | Available / unavailable (409 in cooldown) |
| | `GET /donors/me/donations` | donor | Donation history |
| Requests | `POST /requests/` | recipient, admin | Submit request |
| | `GET /requests/mine` · `GET /requests/{id}` | owner, admin | Track requests |
| | `POST /requests/{id}/cancel` | owner, admin | Cancel |
| | `GET /requests/open` · `POST /requests/{id}/respond` | donor | Compatible open requests; volunteer |
| Facilities & stock | `GET /facilities` · `GET /facilities/{id}` | any | Geo-locator with stock |
| | `POST /admin/facilities` | admin | Add facility |
| | `GET /inventory/summary` · `GET /inventory` | any | City totals & levels; per-facility grid |
| | `PUT /admin/inventory/{facility_id}` | admin | Set or adjust units |
| Notifications | `GET /notifications` | any | Feed (`since_id`, `unread_only`) |
| | `POST /notifications/{id}/read` · `POST /notifications/read-all` | any | Mark read |
| AI | `GET /matcher/requests/{id}` | admin, owner | Ranked donors |
| | `POST /matcher/requests/{id}/notify` | admin | Alert selected donors |
| | `GET /screener/status` · `POST /screener/assess` · `POST /screener/chat` | any | AI screener |
| Admin: users | `GET /admin/users/` · `GET /admin/users/{id}` | admin | List / view users |
| | `PUT /admin/users/{id}/role` | admin | Change role / active / approved |
| | `POST /admin/users/{id}/approve-donor·activate·deactivate·assign-admin` | admin | Account actions |
| Admin: donors | `GET /admin/donors/pending·all·availability·{id}` | admin | Donor registrations & stats |
| | `POST /admin/donors/{id}/approve` · `…/reject` | admin | Approve / reject donor |
| Admin: requests | `GET /admin/blood-requests` · `GET /admin/blood-requests/{id}` | admin | List / view |
| | `POST …/{id}/approve` · `POST …/{id}/reject` · `PUT …/{id}/status` | admin | Workflow transitions |
| | `GET /admin/system-activity` | admin | System counters |
| Admin: operations | `POST /admin/donations` · `GET /admin/donations` | admin | Record / list donations |
| | `GET /admin/analytics/overview` | admin | Analytics dashboard data |
| | `GET /admin/audit-logs` · `GET /admin/audit-logs/export` | admin | Audit trail; CSV |
| | `GET /admin/reports/{donors·requests·inventory·donations}.csv` | admin | CSV reports |
| | `GET /admin/sms/status` · `GET /admin/sms-log` · `POST /admin/sms/test` | admin | SMS console |
| Legacy dashboards | `GET /dashboard/user` · `GET /dashboard/admin/analytics` · `GET /dashboard/admin/export-report` | any / admin | Phase 1 dashboard endpoints |
| App | `GET /` → `/app/` · `GET /api` · `GET /health` | public | Frontend redirect, API info, health check |

## Appendix B — Configuration reference

All options live in `.env` (copy `.env.example`). Only `SECRET_KEY` is required.

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./blood_donation.db` | SQLite, `postgresql+psycopg2://…` or `mysql+pymysql://…` |
| `SECRET_KEY` | *(required)* | JWT signing key: `python -c "import secrets; print(secrets.token_urlsafe(64))"` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Login session length |
| `PORT` | `9090` | Port used by `run.py` |
| `CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173` | Extra allowed origins (the built-in frontend doesn't need any) |
| `DONATION_COOLDOWN_DAYS` | `90` | Days between donations |
| `STOCK_CRITICAL_UNITS` / `STOCK_LOW_UNITS` | `10` / `25` | City-wide stock levels per group |
| `FACILITY_LOW_UNITS` | `3` | Per-facility low-stock alert threshold |
| `ALERT_TOP_N_DONORS` | `10` | Donors alerted automatically per request |
| `SMS_MODE` | `auto` | `auto` (Textbelt if a key is set), `textbelt`, or `demo` |
| `TEXTBELT_API_KEY` | *(unset)* | Textbelt key (`textbelt` = 1 free SMS/day) |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | *(unset)* / `gemini-2.0-flash` | Google Gemini for screener chat |
| `GROQ_API_KEY` / `GROQ_MODEL` | *(unset)* / `llama-3.1-8b-instant` | Groq for screener chat |
| `LLM_PROVIDER` | `auto` | `auto`, `gemini`, `groq` or `fallback` |
| `SEED_ADMIN_PASSWORD` / `SEED_USER_PASSWORD` | `Admin@12345` / `Password@123` | Passwords created by `seed.py` (the admin one must be set explicitly for a remote database) |
