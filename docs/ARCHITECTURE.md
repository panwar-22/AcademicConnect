# AcademicConnect — System Architecture

## 1. Architecture Pattern: Modular Monolith

AcademicConnect intentionally uses a **modular monolith** to keep deployments simple, preserve ACID database transactions across marketplace workflows, and maintain clear module boundaries for future extraction if scale demands it.

```text
┌──────────────────────────────────────────────────────────┐
│  Frontend (React + TypeScript + Vite + Tailwind + shadcn)│
│  Hosted on Vercel | TanStack Query | Zod | React Router  │
└───────────────────────────┬──────────────────────────────┘
                            │ HTTPS JSON (/api/v1)
                            │ Bearer Access JWT + HttpOnly Refresh Cookie + CSRF Header
┌───────────────────────────▼──────────────────────────────┐
│  Backend (FastAPI Modular Monolith)                      │
│  ├── Middleware: Request ID, Security Headers, CORS,     │
│  │               Rate Limiting, Structured Logging       │
│  ├── API Layer (api/v1 routers, RBAC + ownership guards) │
│  ├── Service Layer (business rules, state machines,      │
│  │                  audit logging, transactions)         │
│  ├── Repository Layer (SQLAlchemy 2.x queries)           │
│  └── Adapters (swappable interfaces)                     │
│      ├── EmailProvider: Console (dev) | Resend/SMTP      │
│      ├── StorageProvider: LocalPrivate (dev) | S3/Cloud. │
│      └── MalwareScanner: NoOp (dev) | ClamAV/Cloud hook  │
└───────────────────────────┬──────────────────────────────┘
                            │ SQLAlchemy 2.x + psycopg v3 + Alembic
┌───────────────────────────▼──────────────────────────────┐
│  PostgreSQL 16                                           │
│  Dev: Docker Compose | Staging & Prod: Managed Postgres  │
│  UUID PKs | Full-Text Search (tsvector + GIN)            │
│  Future: pgvector for semantic search                    │
└──────────────────────────────────────────────────────────┘
```

## 2. Backend Module Layout (`backend/app/`)

```text
app/
├── core/         # Settings (dev/staging/prod), security, auth deps, rate limits, logging, errors
├── database/     # SQLAlchemy engine, session factory, Base, UUID/Timestamp/SoftDelete mixins
├── adapters/     # Interfaces & implementations for Email, Storage, Malware scanning
├── models/       # SQLAlchemy 2.x ORM models (one cohesive file per domain)
├── schemas/      # Pydantic v2 request/response schemas (strict input validation)
├── repositories/ # Data-access helpers enforcing soft-delete & scoping rules
├── services/     # Business logic, state transitions, notifications, audit log writes
├── api/          # FastAPI routers versioned under /api/v1
└── main.py       # App factory, middleware, lifespan, exception handlers, router registration
```

## 3. Frontend Module Layout (`frontend/src/`)

```text
src/
├── components/
│   ├── ui/        # shadcn/ui base primitives
│   └── shared/    # Reusable layout, badges, filters, guards, pagination, empty/error states
├── features/      # Domain modules (forms, Zod schemas, domain cards/tables)
├── pages/         # Public & auth route pages
├── dashboards/    # Expert, Organization (Institution/Community), and Admin dashboards
├── services/      # HTTP client (with token refresh & CSRF handling) + typed API modules
├── hooks/         # Auth state & TanStack Query hooks
├── routes/        # React Router definitions + ProtectedRoute / CapabilityGuard
├── types/         # Shared TypeScript interfaces matching backend OpenAPI
└── lib/           # Utilities (cn, formatters, INR currency, IST date display)
```

## 4. Environment Separation & Fail-Fast Rules

`APP_ENV` is strictly one of: `development`, `staging`, `production`.

| Concern | `development` | `staging` | `production` |
|---|---|---|---|
| **Database** | Docker Compose Postgres 16 | Separate Managed Postgres | Managed Postgres (automated backups, restricted network) |
| **Email Provider** | `console` (dev only) | `resend` or `smtp` | `resend` or `smtp` |
| **File Storage** | `local_private` (dev only) | `s3` or `cloudinary_private` | `s3` or `cloudinary_private` |
| **OpenAPI `/docs`** | Enabled | Optional / protected | Disabled by default |
| **Cookie `Secure`** | False on localhost HTTP | True (HTTPS) | True (HTTPS) |
| **Startup Guard** | Permits dev adapters | **Refuses** `console` / `local_private` | **Refuses** `console` / `local_private` |

## 5. Authentication & Authorization Model

- **Password hashing:** Argon2id (never plaintext, never MD5/SHA/bcrypt-truncated).
- **Sessions:** Short-lived signed JWT access token (in memory on client) + opaque rotating refresh token stored in an `HttpOnly`, `SameSite=Lax` (or `Strict`), `Secure` (non-dev) cookie. Only the **SHA-256 hash** of refresh, verification, and reset tokens is stored in PostgreSQL (`auth_tokens`).
- **CSRF protection:** Cookie-authenticated endpoints (`/auth/refresh`, `/auth/logout`) validate an `Origin`/`Referer` allowlist and a custom CSRF header (`X-CSRF-Token` matching a readable CSRF cookie).
- **Authorization (every protected endpoint):**
  1. Authenticate user and confirm `is_active = true` and `suspended_at IS NULL`.
  2. Check capability (`user_roles`) **and/or** organization membership role (`organization_members`: `OWNER`, `ADMIN`, `MEMBER`).
  3. Check resource ownership inside the **service layer** (never trust client-supplied `user_id` or `organization_id`).
  4. Check verification gate (e.g., `INSTITUTION` claim `VERIFIED` before publishing requirements).

## 6. Private Document Storage Flow

1. Client requests upload through an authenticated endpoint (`POST /api/v1/documents/upload` or presigned flow).
2. Backend validates file extension, **actual MIME/magic bytes**, max file size, and computes `sha256_checksum`.
3. File is saved via `StorageProvider` into a **private bucket/directory** using a generated UUID key (original filename sanitized and stored only as metadata).
4. Optional/configured malware scan updates `scan_status` (`PENDING → CLEAN | INFECTED`). Infected files are quarantined and blocked from download.
5. Authorized download checks RBAC/ownership/admin rights in PostgreSQL, records audit event (for sensitive docs), and returns a **short-lived signed URL** (cloud) or authenticated stream (dev only).
