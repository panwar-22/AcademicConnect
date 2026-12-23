# AcademicConnect — Operations, Privacy & Security Runbook

## 1. Environments

- **Development:** Local machine + Docker Compose PostgreSQL 16 (`docker-compose.yml`). Console email & local private storage permitted *only* here.
- **Staging:** Isolated managed PostgreSQL database, separate secrets, real transactional email sandbox/test domain, private cloud storage bucket.
- **Production:** Managed PostgreSQL (e.g., Neon or Supabase Pro) with restricted network access, least-privilege DB user (no superuser for runtime app), TLS enforced (`sslmode=require`), real transactional email provider (Resend/SMTP), private cloud object storage (S3-compatible or Cloudinary private).

## 2. Database Backups & Recovery

- Enable automated daily backups + point-in-time recovery (PITR) on managed PostgreSQL before public launch.
- Run a quarterly restore drill into a fresh staging database and verify Alembic migration revision + row counts.
- Apply Alembic migrations as a deliberate CI/CD release step (never on app startup in production).

## 3. Secrets & Access Control

- Never commit `.env` files or hardcode secrets.
- Rotate JWT signing keys, storage keys, and DB credentials on schedule and immediately on suspected exposure.
- Enforce separate credentials across development, staging, and production.

## 4. Upload Security Checklist

- Allowlist extensions and verify **magic bytes / true MIME type** (not just `Content-Type` header).
- Enforce strict file size caps (e.g., CV/PDF ≤ 5 MB, logos/avatars ≤ 2 MB, verification docs ≤ 10 MB).
- Rename stored objects to random UUID keys; never trust user filenames in storage paths.
- Store SHA-256 checksum and `scan_status`; hook ClamAV or cloud malware scanner before production launch.
- Serve private files only through authenticated RBAC checks + short-lived signed URLs.

## 5. Privacy, Consent & Data Retention

- Capture explicit timestamped consent (`user_consents`) for Terms of Service, Privacy Policy, and contact-info sharing.
- Support user-initiated account deletion: suspend login, revoke sessions, anonymize personal fields after any required retention window, retain anonymized transactional/audit integrity where legally required.
- Document and display retention periods for withdrawn applications, rejected verification documents, and audit logs before public launch.

## 6. Monitoring & Incident Response (Pre-Launch)

- Structured JSON logging with `request_id` (redact `Authorization`, cookies, passwords, tokens, and PII).
- Health checks (`/api/v1/health`, `/api/v1/health/ready`).
- Configure uptime monitoring, error tracking (e.g., Sentry), and slow-query/connection alerts on managed PostgreSQL.
- Rate limit login, registration, password reset, resend verification, and upload endpoints.
