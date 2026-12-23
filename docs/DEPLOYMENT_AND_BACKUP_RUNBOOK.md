# AcademicConnect — Deployment, Managed PostgreSQL & Backup Runbook

> **Status:** Infrastructure **not yet provisioned** (no paid resources created). Use this runbook during Phase 14 (Staging) and Phase 16 (Production Launch).

## 1. Environment Separation

| Environment | Frontend | Backend | PostgreSQL | Email | Storage |
|---|---|---|---|---|---|
| **Development** | Local Vite (`:5173`) | Local uvicorn (`:8000`) | Docker Compose PG 16 | `console` | `local_private` |
| **Staging** | Vercel Preview / Staging domain | Managed Python Docker (e.g., Render/Railway) | Dedicated Managed PG 16 (separate creds!) | Resend (test domain) | Separate private S3/R2 bucket |
| **Production** | Vercel (`app.academicconnect.in`) | Managed Python Docker (`api.academicconnect.in`) | Dedicated Managed PG 16 (TLS + PITR + backups) | Resend (verified domain) | Dedicated private S3/R2 bucket |

**Cookie rule:** Hosting frontend and API under the same root domain (`app.` + `api.`) lets cookies stay `COOKIE_SAMESITE=lax` + `COOKIE_SECURE=true`. If hosted on different domains (e.g., `*.vercel.app` vs `*.onrender.com`), `config.py` requires `COOKIE_SAMESITE=none` + `COOKIE_SECURE=true`.

## 2. Managed PostgreSQL Provider Comparison (India Startup Focus)

*(Verify current pricing before provisioning — approximate public tiers only.)*

| Provider | Nearest Region | Daily Backups & PITR | Pooling | Notes |
|---|---|---|---|---|
| **Neon** *(initial preference)* | Singapore (`ap-southeast-1`) | Free: limited history; Launch (~$19+/mo): 7-day PITR; Scale: up to 30 days | Built-in PgBouncer | Instant database branching for staging/restore drills; scale-to-zero reduces idle cost |
| **Supabase** | **Mumbai (`ap-south-1`)** | Free: no backups; Pro (~$25/mo): daily backups + optional PITR add-on | Built-in Supavisor | Lowest India latency; keep AcademicConnect's own FastAPI auth |
| **AWS RDS PG 16** | **Mumbai (`ap-south-1`)** | Automated snapshots + up to 35-day PITR | RDS Proxy (extra) | Strongest compliance/VPC isolation; higher baseline cost & ops |
| **Render Postgres** | Singapore | Paid tiers include daily backups + PITR | External/managed | Simplest if backend runs on Render |

**Important when using Neon/Supavisor transaction poolers:**
- Use `DB_POOL_SIZE=5`, `DB_MAX_OVERFLOW=5`, `DB_POOL_RECYCLE_SECONDS=1800`.
- Always append `?sslmode=require` to `DATABASE_URL` in staging/production.
- If a transaction pooler does not support startup `options=-c statement_timeout=...`, set `DB_STATEMENT_TIMEOUT_MS=0` and configure `statement_timeout` on the database role instead.

## 3. Backup Retention Policy & Restore Drill

### Policy
- **Production:** Daily automated snapshots (minimum 7–30 day retention) + PITR enabled.
- **Pre-migration snapshot:** Always take a manual snapshot/branch **before** running `alembic upgrade head` in production.
- **Database user:** Runtime app uses a least-privilege role (no `SUPERUSER`, no `CREATEDB`).

### Quarterly Restore Drill (Validate Real Recovery)
1. Provision an isolated temporary PostgreSQL 16 database (or Neon restore branch).
2. Restore the latest snapshot (or via `pg_dump` / `pg_restore`):
   ```bash
   pg_restore --no-owner --no-privileges --clean --if-exists -d "$RESTORE_DB_URL" backup.dump
   ```
3. Verify schema & integrity:
   ```bash
   DATABASE_URL="$RESTORE_DB_URL" alembic current
   # Verify row counts on users, organizations, expert_profiles, requirements, applications, audit_logs
   ```
4. Boot a staging API instance against the restored DB and verify `/api/v1/health/ready` returns `200`.
5. Record drill date, recovery time (RTO), data loss window (RPO), and drop the temporary DB.

## 4. Production Release Sequence

1. Confirm CI is green (`backend` pytest + `downgrade/upgrade` roundtrip + `docker-build` + `frontend` build).
2. Take a managed PostgreSQL snapshot/branch.
3. Run migrations as a deliberate release step: `alembic upgrade head`.
4. Deploy backend container & verify `GET /api/v1/health` (liveness) and `GET /api/v1/health/ready` (DB readiness).
5. Deploy frontend on Vercel (`VITE_API_BASE_URL=https://api.academicconnect.in/api/v1`).
6. Schedule recurring CLI jobs:
   - `python -m app.cli.process_outbox` (every 1–2 minutes)
   - `python -m app.cli.cleanup_orphan_documents` (daily)

## 5. Monitoring & Alerting Checklist

- **Uptime probes:** `GET /api/v1/health` (liveness) and `GET /api/v1/health/ready` (readiness).
- **Job observability:** Monitor `GET /api/v1/admin/jobs/summary` — alert if `DEAD_LETTER > 0`, `FAILED > 5`, or `pending_orphan_deletes > 10`.
- **Logs:** Set `LOG_FORMAT=json` in staging/production; ship stdout JSON logs to your host log drain (sensitive values automatically redacted).
- **Error tracking:** Connect Sentry (or equivalent) before public launch.
- **Database alerts:** CPU, storage utilization (>80%), active connections, and backup failure notifications.
