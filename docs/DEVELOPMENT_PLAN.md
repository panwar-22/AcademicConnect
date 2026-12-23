# AcademicConnect — Development Plan

Each phase ends with passing automated tests, manual UI/API verification, and updated docs before starting the next phase.

| Phase | Scope | Exit Criteria |
|---|---|---|
| **0. Repo & Skeleton** *(current)* | Git init, docs, Docker Postgres, FastAPI `/api/v1/health`, Vite + React + TS + Tailwind skeleton, `.env.example` | Backend starts + pytest passes; frontend builds cleanly |
| **1. Foundation & Auth** | DB engine, Alembic baseline (`users`, `user_roles`, `auth_tokens`, `user_consents`, `audit_logs`, `categories`, `skills`), Argon2id + JWT + rotating HttpOnly refresh + CSRF, email adapter, Login/Register/Verify/Reset UI | Full auth lifecycle + negative auth tests pass; multi-capability activation works |
| **2. Profiles & Private Storage** | Storage adapter + upload validation + checksum + signed URLs, `expert_profiles`, `organizations`, `organization_members`, `verification_claims`, `verification_documents`, editors & public profiles | Cross-user/private-doc access blocked by tests; unverified never shown as verified |
| **3. Marketplace Listings** | `expert_services`, `requirements` CRUD + state machines, verification gate for publishing requirements & community public listings | Unverified org blocked from `PUBLISHED` (draft allowed); state transitions tested |
| **4. Search & Discovery** | `tsvector` + GIN indexes + triggers, combined filters, sorting, pagination for `/experts` & `/requirements`, public directory pages | Combined multi-filter queries work fast with empty/loading/error states |
| **5. Collaboration Workflows** | History-preserving `applications` (partial unique index + transactions), `invitations`, `connections` (consent-gated contact reveal), `notifications` + email hooks | End-to-end Bhopal university ↔ Indore AI expert workflow works; duplicate active application blocked |
| **6. Verification, Moderation & Admin** | Admin dashboard KPIs, verification review queue, user suspension, requirement moderation, `reports`, `reviews`, `audit_logs` viewer | Non-admin gets `403`; every admin decision creates an audit log entry |
| **7. Security, QA & Deployment** | Rate limiting, Playwright E2E suite, Vitest/RTL component tests, malicious upload tests, staging deploy on managed Postgres, backup/restore drill, prod deploy | Definition of Done met; launch checklist signed off |
| **8. Post-MVP AI & Billing** | `ai-engine`, embeddings + `pgvector`, Redis workers, Razorpay subscriptions | Only after MVP traction |
