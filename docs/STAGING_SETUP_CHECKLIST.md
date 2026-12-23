# AcademicConnect — Phase 14 Free-Tier Staging Setup Checklist (₹0 / No Card)

> **Status:** Code and configuration are **prepared**; cloud accounts and deployments have **not** been created yet. Complete these steps manually — **never paste passwords, API keys, or `DATABASE_URL` into chat or Git**.

## 1. Verified Free-Tier Provider Requirements

| Service | Tier | Region | Credit Card Required? | Important Limits / Terms |
|---|---|---|---|---|
| **Neon** | Free | Singapore (`ap-southeast-1`) | **No** | `1 GB` storage, `100 CU-hr/mo`, `6-hour` PITR history, `10 branches`, sleeps after 5 min idle |
| **Render** | Free Docker Web Service | Singapore | **No** | `512 MB RAM`, `750 hrs/mo`, sleeps after 15 min idle (~1 min cold start) |
| **Vercel** | Hobby | Global edge | **No** | **Non-commercial / personal staging only** — upgrade to Pro (or switch host) before commercial launch |
| **Cloudflare R2** | Free (10 GB) | `auto` | **YES — deferred** | Card required with no hard-stop spend cap; keep `STORAGE_PROVIDER=disabled` until approved |
| **Resend** | Free (3k/mo) | Global | No (card), **domain required** | Keep `EMAIL_PROVIDER=disabled` until a domain is owned & SPF/DKIM/DMARC verify |

---

## 2. Disabled-Provider Policy (Staging Only)

Both disabled adapters are **strictly rejected when `APP_ENV=production`** (enforced in `app/core/config.py`, `app/adapters/email.py`, and `app/adapters/storage.py`).

- **`EMAIL_PROVIDER=disabled`**
  - No external email is sent.
  - Enqueued `email_outbox` rows remain in status **`PENDING`** with `attempts=0` (no retry loops, no `FAILED`/`DEAD_LETTER` noise, no token/body logging).
  - Unverified users cannot trigger sensitive gated actions until verified via CLI/admin or once Resend is configured.
- **`STORAGE_PROVIDER=disabled`**
  - Upload (`POST /api/v1/documents`), download (`GET /api/v1/documents/{id}/download`), and download URL (`GET /api/v1/documents/{id}/download-url`) return **HTTP 503**.
  - Ownership checks (`403`) and malware-scan quarantine checks (`403`) still run **before** returning `503`.
  - Never falls back to local disk or exposes private files publicly.
  - `python -m app.cli.cleanup_orphan_documents` exits cleanly without errors.

---

## 3. Step-by-Step Manual Setup

### Step A — Neon Free (Staging PostgreSQL 16)
1. Create a free account at https://neon.tech (no card required).
2. Create a new project:
   - **Name:** `academicconnect-staging`
   - **Postgres version:** `16`
   - **Region:** `AWS Singapore (ap-southeast-1)`
3. Copy the **pooled** connection string (ensure `?sslmode=require` is present) and store it only in your password manager + Render env vars.
4. Change the SQLAlchemy scheme prefix from `postgresql://` to **`postgresql+psycopg://`** for the backend.
5. Run migrations once from your local shell (using your staging env var — never save it in `.env` permanently):
   ```powershell
   cd backend
   $env:DATABASE_URL="postgresql+psycopg://<neon-staging-connection>?sslmode=require"
   .\.venv\Scripts\python.exe -m alembic upgrade head
   .\.venv\Scripts\python.exe -m app.database.seed
   ```
6. Bootstrap your **initial administrator** (public registration is disabled by default in staging!):
   ```powershell
   $env:ADMIN_EMAIL="you@example.com"
   $env:ADMIN_NAME="Your Name"
   # Interactive password prompt via getpass (never logged or passed on CLI):
   .\.venv\Scripts\python.exe -m app.cli.bootstrap_admin
   ```
   *(Clear `$env:DATABASE_URL` afterward: `Remove-Item Env:DATABASE_URL`.)*

### Step B — Render Free (FastAPI Docker Backend)
1. Sign up at https://render.com with GitHub (no card required).
2. Create **New → Web Service → Build and deploy from a Git repository** (`panwar-22/AcademicConnect`, branch `main`).
3. Settings:
   - **Runtime:** `Docker`
   - **Root Directory:** `backend`
   - **Instance Type:** `Free`
   - **Health Check Path:** `/api/v1/health`
4. Generate a fresh 48+ char CSPRNG `JWT_SECRET_KEY` locally (never commit or share it):
   ```powershell
   .\backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
5. Set **Environment Variables** in Render (no real values in Git):
   - `APP_ENV=staging`
   - `LOG_LEVEL=INFO`
   - `LOG_FORMAT=json`
   - `DATABASE_URL=<neon-staging-postgresql+psycopg-url-with-sslmode=require>`
   - `DB_POOL_SIZE=5`
   - `DB_MAX_OVERFLOW=5`
   - `DB_POOL_RECYCLE_SECONDS=1800`
   - `DB_STATEMENT_TIMEOUT_MS=0` *(recommended if Neon transaction pooler rejects startup `options`)*
   - `JWT_SECRET_KEY=<generated-random-secret>`
   - `COOKIE_SECURE=true`
   - `COOKIE_SAMESITE=lax` *(same-origin via Vercel rewrite)*
   - `RATE_LIMIT_ENABLED=true`
   - `REGISTRATION_DISABLED=true` *(default in staging; leave `true` until security checks pass)*
   - `EMAIL_PROVIDER=disabled`
   - `STORAGE_PROVIDER=disabled`
   - `MALWARE_SCANNER_PROVIDER=noop_dev` *(ignored in staging; falls back to `UnconfiguredMalwareScanner` → `PENDING`, never `CLEAN`)*
   - `FRONTEND_BASE_URL=https://<your-vercel-project>.vercel.app`
   - `API_PUBLIC_URL=https://<your-vercel-project>.vercel.app`
   - `CORS_ORIGINS=https://<your-vercel-project>.vercel.app`
6. Deploy and record your Render hostname (`https://<service-name>.onrender.com`). Confirm `https://<service-name>.onrender.com/api/v1/health/ready` returns `{"status":"ok","database":"connected"}`.

### Step C — Vercel Hobby (React Frontend + Same-Origin `/api` Rewrite)
1. Replace the placeholder hostname in [vercel.json](file:///c:/Users/panwa/OneDrive/Desktop/ACADEMICCONNECT/frontend/vercel.json):
   ```json
   "destination": "https://<your-actual-render-service>.onrender.com/api/:path*"
   ```
   Commit & push that single URL update.
2. Sign up at https://vercel.com with GitHub (**Hobby / Free**, no card required).
3. Import `panwar-22/AcademicConnect`:
   - **Root Directory:** `frontend`
   - **Framework Preset:** `Vite`
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
4. Set Vercel Environment Variable:
   - `VITE_API_BASE_URL=/api/v1`
5. Deploy and record your `https://<your-vercel-project>.vercel.app` URL.
6. Verify Render's `FRONTEND_BASE_URL`, `API_PUBLIC_URL`, and `CORS_ORIGINS` exactly match that Vercel URL (no trailing slash).

---

## 4. Live Staging Security & Smoke Verification Checklist

- [ ] `GET /api/v1/health` returns `200`, `environment: "staging"`, `registration_enabled: false`.
- [ ] `GET /api/v1/health/ready` returns `200`, `database: "connected"`.
- [ ] Visiting `/register` shows **"Registration is currently closed"**.
- [ ] `POST /api/v1/auth/register` returns `403` `"Public registration is currently disabled."`.
- [ ] Logging in with the bootstrapped `PLATFORM_ADMIN` account succeeds, sets `HttpOnly; Secure; SameSite=Lax` refresh cookie and readable `ac_csrf_token` cookie on the Vercel origin.
- [ ] Reloading `/admin` triggers same-origin `POST /api/v1/auth/refresh` with `X-CSRF-Token` → `200`.
- [ ] `/api/v1/admin/jobs/summary` loads cleanly in the Admin Console Overview tab.
- [ ] Calling `/api/v1/auth/refresh` without `X-CSRF-Token` returns `403`.
- [ ] Uploading or downloading a document returns `503` (not `500`, never writes local files).
- [ ] Public `/experts` and `/opportunities` search pages return `200` with clean empty states.
- [ ] Response headers include `Strict-Transport-Security`, `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Permissions-Policy`.

---

## 5. Neon Backup & Restoration Drill Worksheet (Record Actual Values)

1. Insert a harmless marker record (e.g., an admin audit entry or test organization) and note UTC timestamp + row counts across `users`, `organizations`, `expert_profiles`, `requirements`, `applications`, `audit_logs`, `email_outbox`.
2. Start timer. In **Neon Console → Branches**, create a new branch restored from the current PITR timestamp (or run `pg_dump -Fc` + `pg_restore` into a separate temporary branch/database).
3. Point a local check at the restored DB URL:
   - `alembic current` == `ab83a13c90a5`
   - `pg_indexes` contains both `ix_expert_profiles_fts` and `ix_requirements_fts`
   - Row counts match step 1
   - Local API smoke check against restored URL returns `/api/v1/health/ready` → `200`
4. Stop timer and record:
   - **Drill date:** `__________`
   - **Actual RPO:** `__________` *(must be `≤ 6h` on Neon Free)*
   - **Actual RTO:** `__________` *(target `≤ 30 min`)*
   - **Operator sign-off:** `__________`
5. Delete the temporary restore branch afterward to stay within Neon Free limits.

---

## 6. Unavailable Functionality on ₹0 Staging (Documented Honestly)

- **Live transactional emails** (verification, password reset, notifications) — disabled until a domain is purchased and Resend DNS verifies.
- **Private document uploads & downloads** — disabled (`503`) until Cloudflare R2 (card required) or AWS S3 is approved.
- **Malware scanning (`clamd`)** — not provisioned; files remain fail-closed (`PENDING` / `403`).
- **Scheduled cron jobs** (`process_outbox`, `cleanup_orphan_documents`) — manual only on free tier; note `dispatch_due_outbox` assumes a single worker replica.
- **Always-on availability** — Render Free sleeps after 15 min idle (~1 min cold start); Neon Free scales to zero after 5 min.
- **Commercial use** — Vercel Hobby is non-commercial only; upgrade or move hosting before public commercial launch.
