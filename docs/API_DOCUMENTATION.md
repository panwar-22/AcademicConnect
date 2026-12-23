# AcademicConnect — API Design (`/api/v1`)

All endpoints use the `/api/v1` prefix, JSON payloads, explicit Pydantic v2 schemas, UTC ISO-8601 timestamps, and consistent HTTP status codes.

## Standard Error Envelope

```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "message": "Requirement was not found.",
    "details": null,
    "request_id": "req_..."
  }
}
```

Never return raw stack traces, SQL errors, or secrets in API responses.

## Endpoint Plan

### System
- `GET /health` — liveness check (`status`, `environment`, `version`).
- `GET /health/ready` — readiness check (verifies PostgreSQL connectivity; added in Phase 1).

### Authentication & Sessions
- `POST /auth/register` — creates `users` row, grants initial capability (`EXPERT`, `INSTITUTION`, or `COMMUNITY`), captures initial consents, sends verification email.
- `POST /auth/login` — issues short-lived access JWT + sets HttpOnly refresh cookie + CSRF cookie.
- `POST /auth/refresh` — rotates refresh token (CSRF + Origin checked).
- `POST /auth/logout` — revokes refresh token family & clears cookies.
- `POST /auth/verify-email` — consumes single-use email token, marks `EMAIL` claim verified.
- `POST /auth/resend-verification` — rate-limited resend.
- `POST /auth/forgot-password` — constant-time generic success response (prevents email enumeration).
- `POST /auth/reset-password` — consumes reset token & revokes existing sessions.
- `GET /auth/me` — returns user, active capabilities, organization memberships, and verification claim summaries.
- `POST /auth/me/capabilities` — activate additional self-service capability (e.g., professor adding `EXPERT` or `INSTITUTION`). Never permits `PLATFORM_ADMIN`.
- `POST /auth/me/deletion-request` — initiates privacy deletion/anonymization workflow.

### Taxonomy
- `GET /categories`, `GET /skills` (filterable by `q`, `category_id`).
- Admin mutations under `/admin/categories` and `/admin/skills`.

### Experts & Services
- `POST /experts/profile`, `GET /experts/me`, `PUT /experts/me`
- `PUT /experts/me/skills`
- `GET /experts` (public structured + FTS search, pagination, sorting)
- `GET /experts/{id}` (public view — private contact masked unless consented/connected; verification claims listed individually)
- `POST /experts/me/services`, `PUT /experts/me/services/{id}`, `PATCH /experts/me/services/{id}/status`, `DELETE /experts/me/services/{id}`

### Organizations (Institutions & Communities)
- `POST /organizations`, `GET /organizations/me`, `PUT /organizations/{id}` (requires `OWNER`/`ADMIN` member role)
- `GET /organizations/{id}` (public profile with verification claim status)
- `GET /organizations/{id}/members`, `POST /organizations/{id}/members`, `PATCH /organizations/{id}/members/{member_id}`, `DELETE /organizations/{id}/members/{member_id}`

### Private Documents & Verification Claims
- `POST /documents` — authenticated multipart upload (strict validation, checksum, private storage).
- `GET /documents/{id}/download-url` — RBAC/ownership checked; returns short-lived signed URL (cloud) or authenticated stream (dev only).
- `DELETE /documents/{id}` — soft delete + audit log.
- `POST /verifications/claims` — submit a specific claim (`IDENTITY`, `QUALIFICATION`, `AFFILIATION`, `INSTITUTION`, `COMMUNITY`) with linked document IDs (`status=PENDING`).
- `GET /verifications/me` — view own claims & statuses.

### Requirements
- `POST /requirements` (draft allowed for pending orgs; `PUBLISHED` requires verified `INSTITUTION` claim)
- `GET /requirements` (public search + filters + sorting + pagination)
- `GET /requirements/{id}`
- `PUT /requirements/{id}`
- `PATCH /requirements/{id}/status` (enforces valid state machine + verification gate)
- `DELETE /requirements/{id}` (soft delete)

### Applications (History-Preserving)
- `POST /requirements/{id}/applications` (transactional; enforces partial unique active index; auto-increments `attempt_number` if prior attempt was withdrawn)
- `GET /experts/me/applications`
- `GET /requirements/{id}/applications` (org members only; supports showing current + withdrawn history)
- `PATCH /applications/{id}/status` (state machine guard: `PENDING → VIEWED → SHORTLISTED → ACCEPTED / REJECTED / WITHDRAWN`)

### Invitations
- `POST /invitations`
- `GET /experts/me/invitations`
- `GET /organizations/{id}/invitations`
- `PATCH /invitations/{id}/respond` (`ACCEPTED` / `DECLINED` / `WITHDRAWN`)

### Connections, Notifications, Reviews, Reports
- `POST /connections`, `GET /connections`, `PATCH /connections/{id}`
- `GET /notifications`, `PATCH /notifications/{id}/read`, `PATCH /notifications/read-all`
- `POST /reviews`, `GET /experts/{id}/reviews`, `GET /organizations/{id}/reviews`
- `POST /reports`

### Administration (`PLATFORM_ADMIN` only, audit-logged)
- `GET /admin/dashboard`
- `GET /admin/users`, `PATCH /admin/users/{id}/status` (suspend/activate)
- `GET /admin/verifications`, `PATCH /admin/verifications/{id}` (move to `UNDER_REVIEW`, `VERIFIED`, or `REJECTED` with review note)
- `GET /admin/requirements`, `PATCH /admin/requirements/{id}/moderate`
- `GET /admin/reports`, `PATCH /admin/reports/{id}`
- `GET /admin/audit-logs`
- `POST /admin/categories`, `PUT /admin/categories/{id}`, `POST /admin/skills`
