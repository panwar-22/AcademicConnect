# AcademicConnect

> *"The Right Expertise. The Right Institution. One Connection."*

AcademicConnect is an India-wide, two-sided academic services marketplace connecting educational institutions (universities, colleges, polytechnics, training institutes, schools) and communities with qualified experts (professors, lecturers, researchers, trainers, industry professionals).

## Project Status

**Current phase:** Phase 7 complete — MVP Production Hardening, Public Marketing Pages, Account Deletion, Lazy Code Splitting, Dockerfile, Vercel Config & GitHub Actions CI.

| Milestone | Status |
|---|---|
| Phase 0: Docs & Repository Skeleton | Complete |
| Phase 1: Foundation, Multi-Role Auth & Verification Claims | Complete |
| Phase 2: Expert & Organization Profiles + Private Storage | Complete |
| Phase 3: Expert Services & Institutional Requirements | Complete |
| Phase 4: Search & Discovery (PostgreSQL FTS + Filters) | Complete |
| Phase 5: Applications (with history), Invitations, Connections & Notifications | Complete |
| Phase 6: Verification Workflows, Audit Logs, Reviews, Reports & Admin Dashboard | Complete |
| Phase 7: Testing, Security Hardening & Deployment | Complete |
| Phase 8: Codebase Audit & Production Gap Analysis | Complete |
| Phase 9: Production Email Outbox, S3/R2 Storage & Malware Hook | Complete (mock-verified; live credentials pending) |
| Phase 10: Security Review and Hardening | Complete |
| Phase 11: Database & Infrastructure Preparation | Complete |
| Phase 12: Playwright E2E Testing, N+1 Fix & CI | Next |

## Repository Layout

```text
academic-connect/
├── backend/              # FastAPI modular monolith (SQLAlchemy 2.x, Alembic, Pydantic v2)
├── frontend/             # React + TypeScript + Vite + Tailwind CSS + shadcn/ui foundation
├── ai-engine/            # Reserved for post-MVP matching & embeddings
├── docs/                 # PRD, Architecture, DB Design, API Docs, Dev Plan, Operations
├── docker-compose.yml    # Local PostgreSQL 16 (development only)
└── README.md
```

## Documentation

- [docs/PRD.md](docs/PRD.md) — Product requirements, user capabilities, verification matrix, MVP scope
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Modular monolith, auth/CSRF, adapters, environment separation
- [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) — PostgreSQL UUID schema, constraints, partial indexes, audit & privacy
- [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) — `/api/v1` contract and error conventions
- [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md) — Dependency-aware phases, testing & launch checklist
- [docs/OPERATIONS_AND_SECURITY.md](docs/OPERATIONS_AND_SECURITY.md) — Environments, backups, monitoring, privacy & security runbook

## Local Development Setup

### Prerequisites

- Node.js 20+ and npm (detected: Node `v24.20.0`, npm `11.19.0`)
- Python 3.12+ (recommended; detected: `3.14.3` — monitor native wheel compatibility)
- Docker Desktop (for local PostgreSQL 16)

### 1. Start local PostgreSQL (development only)

```bash
docker compose up -d postgres
```

### 2. Backend

```bash
cd backend
python -m venv .venv

# Windows PowerShell:
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --port 8000
```

Health check: `http://localhost:8000/api/v1/health`

API docs (dev/staging only): `http://localhost:8000/docs`

Run backend tests:

```bash
pytest
```

### 3. Frontend

```bash
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

App URL: `http://localhost:5173`

> **Production notice:** Console emails and local private disk storage are **strictly development-only**. Staging and production configs require real transactional email (Resend/SMTP) and private cloud object storage (S3-compatible or Cloudinary private delivery).