# LifeLink – Blood Donation Network (Dhaka)

**Live demo:** https://blood-donation-backend-eta.vercel.app/app/

LifeLink connects blood donors, recipients and blood banks so urgent requests reach the right donors quickly.
A recipient posts a request, an admin approves it, and matching donors are alerted in the app and by SMS.
A donor taps **"I can donate"**, and the requester gets their contact details right away.

**Try it:** on the login page, click **Admin**, **Donor** or **Recipient** to sign in with a demo account.
(SMS runs in demo mode on the live site: alerts appear inside the app.)

## Features

- **Smart donor matcher:** ranks donors 0–100 by blood compatibility, distance, reliability and readiness,
  with weights that change by urgency and a reason for every score
- **Health-screening chatbot:** checks whether a donor can donate today (Gemini or Groq, with a built-in fallback)
- **Medical rules enforced:** blood-group compatibility, a 90-day gap between donations, and admin approval of donors
- **Request workflow:** pending → approved → fulfilled, with automatic SMS and in-app alerts
- **Admin tools:** user management, hospitals and blood stock, audit log, and analytics dashboard
- **Live map** of nearby donors and facilities

**Tech:** FastAPI, SQLAlchemy, Alembic, PostgreSQL (Neon), JWT, JavaScript, Tailwind CSS, Leaflet, Chart.js,
pytest. Deployed on Vercel.

Built for CSE471 (System Analysis and Design) at BRAC University.

---

# Developer guide

## Quick start

```bash
python -m venv .venv && .venv/Scripts/activate      # recreate if the venv was moved
pip install -r requirements-dev.txt                 # app + pytest/httpx/playwright
cp .env.example .env                                # then set SECRET_KEY
python seed.py                                      # migrates + Dhaka sample data (--reset to rebuild)
python run.py                                       # http://127.0.0.1:$PORT/app/  (API docs: /docs)
```

The app never migrates or seeds on startup. `python seed.py` does both once; after a later schema change run
`python migrate.py`.

### Deploy to Vercel (database on Neon)

`vercel.json` selects the FastAPI preset and `pyproject.toml` points it at `api/index.py`, so one function serves
the API, `/app` and `/docs`. Vercel installs from `pyproject.toml`: when you change `requirements.txt`, change it
there too (a test enforces this).

1. Put Neon's pooled connection string in `.env` as `DATABASE_URL`, and choose a private `SEED_ADMIN_PASSWORD`.
2. Prepare the database once, from your machine: `python migrate.py`, then `python seed.py`.
3. In Vercel > Project Settings > Environment Variables, set:
   - `DATABASE_URL`: the same pooled string
   - `SECRET_KEY`: a new random value (see `.env.example`)
   - `SMS_MODE=demo`: keep this while the database holds seeded donors, whose random phone numbers may belong to
     real people
4. Deploy. `vercel.json` pins the function to `cle1` (Cleveland), next to the Neon database in AWS us-east-2.

Running the app locally against Neon works but is slow from Bangladesh (about 0.3 s per query to Ohio).
`.env` now points at the production branch, so run the writing test scripts (`scripts/e2e_browser.py`,
`scripts/smoke_test.py`) only against a throwaway Neon branch: `neon branches create --name test --expires-at ...`.

Alerts are sent and saved before the HTTP response, because serverless functions can freeze afterwards.

**Demo logins** (fresh DB): `admin@blooddonation.com` / `Admin@12345`, `donor@example.com` / `Password@123`,
`recipient@example.com` / `Password@123`.

### Features (3 divisions, 12 features)

| # | Feature | Where |
|---|---------|-------|
| 1 | Registration & role-based login (Admin / Donor / Recipient, JWT) | `/auth/*`, Log in / Register pages |
| 2 | Donor profile & **90-day cooldown** eligibility tracker | `/donors/me/*`, My profile |
| 3 | Blood inventory & stock-level monitor (critical/low alerts) | `/inventory*`, `/admin/inventory/{id}` |
| 4 | Emergency request submission & status workflow | `/requests/*`, `/admin/blood-requests/*` |
| 5 | Live donor map (Leaflet + OpenStreetMap, group filter, radius) | `/donors/search`, Live donor map |
| 6 | Hospital & blood bank geo-locator | `/facilities` |
| 7 | Automated SMS alerts (Textbelt, demo-console fallback) | `app/services/notifications.py`, SMS console |
| 8 | Live in-app notification feed (bell polls every 10 s) | `/notifications` |
| 9 | AI #1 Smart donor-recipient matcher | `/matcher/requests/{id}` |
| 10 | AI #2 Eligibility screener (rules engine + Gemini/Groq chat) | `/screener/*` |
| 11 | Admin analytics (supply vs demand, fulfilment rate, trends) | `/admin/analytics/overview` |
| 12 | Automated audit logs & CSV exports | `/admin/audit-logs*`, `/admin/reports/{kind}.csv` |

**Optional keys** (`.env`): `TEXTBELT_API_KEY` for real SMS (otherwise every SMS goes to the demo console;
Textbelt failures also fall back there), `GEMINI_API_KEY` or `GROQ_API_KEY` for the screener chat
(otherwise a deterministic built-in assistant answers). The eligibility *verdict* never depends on an LLM.

### Tests

```bash
python -m pytest                                    # 66 tests; also fails if any API route is untested
python scripts/e2e_browser.py http://127.0.0.1:PORT # drives Chrome through every page; fails on any console error
python scripts/smoke_test.py http://127.0.0.1:PORT  # live HTTP smoke test
```

The E2E and smoke scripts expect the `seed.py` demo accounts and **write data** - run them against a throwaway DB
(e.g. `DATABASE_URL=sqlite:///./e2e.db python seed.py --reset`).

### Frontend

Vanilla JS modules + Tailwind in `frontend/`, served by FastAPI at `/app` (no separate dev server). Leaflet and
Chart.js are vendored in `frontend/vendor/`. `frontend/css/app.css` is prebuilt; after changing classes run
`npm install && npm run build` from the project root.

## Project structure

```
app/
  main.py            App setup: middleware, routers, /app static site
  models.py          Database tables (SQLAlchemy)
  auth.py            Password hashing, JWT tokens, role checks
  routers/           API endpoints (auth, donors, requests, admin, AI tools, ...)
  services/          Business logic: blood rules, matcher, screener, alerts, audit
alembic/versions/    Database migrations
frontend/            Website (vanilla JS modules + Tailwind)
api/index.py         Vercel entry point
tests/               pytest suite
scripts/             Browser end-to-end and smoke tests
```

## More documentation

- Interactive API docs: `/docs` on a running server (e.g. the live site's `/docs`)
- [PROJECT_DOCUMENTATION.md](PROJECT_DOCUMENTATION.md): architecture and design decisions
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md) and [API_QUICK_REFERENCE.md](API_QUICK_REFERENCE.md)

## License

This project is for academic purposes.

## Future plans

1. Login rate limiting to stop password guessing
2. A safe demo admin with sample data that resets every night
3. Automatic tests on every push (GitHub Actions)
4. A background job queue for sending SMS at scale
5. Donor reservation: show when a request is already covered
6. Tune the matcher's weights using which donors actually showed up
7. Installable mobile app (PWA) with push notifications
8. Bangla language support
