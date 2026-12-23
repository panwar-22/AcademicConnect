# AcademicConnect — Database Design

- **Database:** PostgreSQL 16
- **Primary keys:** UUID v4 (`gen_random_uuid()` / Python `uuid4`)
- **Timestamps:** All stored as `TIMESTAMPTZ` in UTC; displayed in `Asia/Kolkata` (IST) on the frontend.
- **Migrations:** Alembic (never auto-create tables in production).
- **Soft deletes:** `deleted_at TIMESTAMPTZ NULL` on user-facing entities, paired with **partial unique indexes** (`WHERE deleted_at IS NULL`).

## 1. Core Identity & Multi-Capability Tables

| Table | Purpose & Key Columns |
|---|---|
| `users` | Single identity per person: `id`, `email` (unique, lowercased), `password_hash`, `full_name`, `phone` (private), `is_active`, `is_email_verified`, `email_verified_at`, `suspended_at`, `suspension_reason`, `last_login_at`, `deletion_requested_at`, `anonymized_at`, `deleted_at` |
| `user_roles` | Flexible capabilities per user: `user_id` FK, `role` (`EXPERT`, `INSTITUTION`, `COMMUNITY`, `PLATFORM_ADMIN`), `granted_by` FK nullable, `granted_at`, `revoked_at`. Partial unique `(user_id, role) WHERE revoked_at IS NULL`. |
| `auth_tokens` | Server-side token hashes: `user_id` FK, `token_hash` (unique), `token_type` (`REFRESH`, `EMAIL_VERIFY`, `PASSWORD_RESET`), `family_id` UUID (refresh rotation reuse detection), `expires_at`, `revoked_at`, `consumed_at`, `user_agent`, `ip_hash` |
| `user_consents` | Explicit privacy/terms/contact-sharing consents: `user_id` FK, `consent_type` (`TERMS`, `PRIVACY_POLICY`, `CONTACT_SHARING`), `policy_version`, `accepted_at`, `revoked_at`, `ip_hash` |

## 2. Taxonomy

| Table | Purpose & Key Columns |
|---|---|
| `categories` | Academic/service categories managed by admins: `id`, `name` (unique), `slug` (unique), `description`, `is_active`, `sort_order` |
| `skills` | Normalized skills: `id`, `name` (unique), `slug` (unique), `category_id` FK nullable, `is_active` |

## 3. Organizations & Experts

| Table | Purpose & Key Columns |
|---|---|
| `organizations` | Institutions & communities: `id`, `created_by_user_id` FK, `org_kind` (`INSTITUTION`, `COMMUNITY`), `org_type` (university, college, polytechnic, association, etc.), `name`, `slug` (unique), `description`, `website`, `official_email` (private until consent where applicable), `phone` (private), `address` (private), `city`, `state`, `pin_code`, `logo_storage_key`, `contact_person_name`, `contact_designation`, `is_public`, `deleted_at` |
| `organization_members` | Multi-user org access: `organization_id` FK, `user_id` FK, `member_role` (`OWNER`, `ADMIN`, `MEMBER`, `AFFILIATE`), `status` (`INVITED`, `ACTIVE`, `REMOVED`), `invited_by` FK nullable, `joined_at`. Partial unique `(organization_id, user_id) WHERE status <> 'REMOVED'`. |
| `expert_profiles` | Optional 1:1 profile for users with `EXPERT` capability: `user_id` FK (unique), `headline`, `slug` (unique), `bio`, `qualification`, `current_organization`, `years_experience`, `city`, `state`, `pin_code`, `work_mode` (`ONLINE`, `OFFLINE`, `HYBRID`), `expected_fee` (INT, INR), `fee_type` (`FIXED`, `PER_HOUR`, `PER_DAY`, `PER_SESSION`, `NEGOTIABLE`), `availability_status` (`AVAILABLE`, `LIMITED`, `UNAVAILABLE`), `linkedin_url`, `portfolio_urls` (JSONB), `avatar_storage_key`, `cv_document_id` FK nullable, `is_public`, `search_vector` (`TSVECTOR`, GIN indexed), `deleted_at` |
| `expert_skills` | `expert_profile_id` FK, `skill_id` FK, `UNIQUE(expert_profile_id, skill_id)` |

## 4. Separate Verification Claims & Private Documents

| Table | Purpose & Key Columns |
|---|---|
| `verification_claims` | Independent claims (never collapsed into one boolean): `id`, `claim_type` (`EMAIL`, `IDENTITY`, `QUALIFICATION`, `AFFILIATION`, `INSTITUTION`, `COMMUNITY`), `subject_user_id` FK nullable, `expert_profile_id` FK nullable, `organization_id` FK nullable, `status` (`UNVERIFIED`, `PENDING`, `UNDER_REVIEW`, `VERIFIED`, `REJECTED`), `submitted_at`, `reviewed_by` FK nullable, `reviewed_at`, `review_note`, `evidence_summary` JSONB, `expires_at` nullable. `CHECK` ensures exactly one target entity matches `claim_type`. |
| `verification_documents` | Metadata + access control only (bytes live in private object storage): `id`, `owner_user_id` FK, `claim_id` FK nullable, `organization_id` FK nullable, `expert_profile_id` FK nullable, `doc_purpose` (`CV`, `DEGREE`, `ID_PROOF`, `AFFILIATION_LETTER`, `INSTITUTION_REG`, `LOGO`, `OTHER`), `storage_provider`, `storage_key` (unique), `original_filename` (sanitized), `mime_type`, `size_bytes`, `sha256_checksum`, `scan_status` (`PENDING`, `CLEAN`, `INFECTED`, `SKIPPED_DEV`), `visibility` (`PRIVATE`, `ADMIN_ONLY`, `CONSENT_SHARED`), `deleted_at` |

**Important invariant:** Uploading a row to `verification_documents` NEVER sets `verification_claims.status = 'VERIFIED'`. Only an authorized verification workflow (or token flow for `EMAIL`) may transition a claim to `VERIFIED`.

## 5. Marketplace Listings

| Table | Purpose & Key Columns |
|---|---|
| `expert_services` | `id`, `expert_profile_id` FK, `category_id` FK, `title`, `description`, `duration_text`, `expected_fee` (INT, INR), `fee_type`, `city`, `state`, `work_mode`, `availability_note`, `status` (`DRAFT`, `PUBLISHED`, `UNPUBLISHED`), `deleted_at` |
| `service_skills` | `service_id` FK, `skill_id` FK, `UNIQUE(service_id, skill_id)` |
| `requirements` | `id`, `organization_id` FK, `created_by_user_id` FK, `category_id` FK, `title`, `subject`, `description`, `qualification_required`, `min_experience_years`, `budget_min` (INT, INR), `budget_max` (INT, INR), `fee_type`, `city`, `state`, `work_mode`, `start_date`, `end_date`, `application_deadline`, `positions_count`, `status` (`DRAFT`, `PUBLISHED`, `PAUSED`, `CLOSED`, `EXPIRED`), `published_at`, `search_vector` (`TSVECTOR`, GIN indexed), `deleted_at` |
| `requirement_skills` | `requirement_id` FK, `skill_id` FK, `UNIQUE(requirement_id, skill_id)` |

## 6. Collaboration, History & Trust

| Table | Purpose & Key Columns |
|---|---|
| `applications` | **History-preserving applications:** `id`, `requirement_id` FK, `expert_profile_id` FK, `attempt_number` INT (default 1), `previous_application_id` FK nullable (self-ref), `proposal`, `proposed_fee` (INT, INR), `availability_confirmed` BOOL, `status` (`PENDING`, `VIEWED`, `SHORTLISTED`, `ACCEPTED`, `REJECTED`, `WITHDRAWN`), `status_changed_at`, `withdrawn_at`, `deleted_at` |
| `invitations` | `id`, `organization_id` FK, `sent_by_user_id` FK, `expert_profile_id` FK, `requirement_id` FK nullable, `message`, `proposed_budget`, `proposed_start_date`, `proposed_end_date`, `status` (`PENDING`, `ACCEPTED`, `DECLINED`, `WITHDRAWN`), `responded_at`, `deleted_at` |
| `connections` | `id`, `requester_user_id` FK, `recipient_user_id` FK, `status` (`PENDING`, `ACCEPTED`, `REJECTED`), `note`, `responded_at`, `CHECK (requester_user_id <> recipient_user_id)` |
| `notifications` | `id`, `user_id` FK, `notification_type`, `title`, `body`, `entity_type`, `entity_id`, `is_read`, `read_at`, `created_at` |
| `reviews` | `id`, `reviewer_user_id` FK, `expert_profile_id` FK nullable, `organization_id` FK nullable, `application_id` FK nullable, `invitation_id` FK nullable, `rating` (`1..5`), `comment`, `is_public`, `deleted_at` |
| `reports` | `id`, `reporter_user_id` FK, `target_type` (`USER`, `EXPERT`, `ORGANIZATION`, `REQUIREMENT`, `SERVICE`, `REVIEW`), `target_id` UUID, `reason`, `details`, `status` (`OPEN`, `REVIEWING`, `RESOLVED`, `DISMISSED`), `resolved_by` FK nullable, `resolution_note`, `resolved_at` |
| `audit_logs` | **Append-only:** `id`, `actor_user_id` FK nullable, `action`, `target_type`, `target_id`, `metadata` JSONB (redacted — never secrets/passwords/raw tokens), `ip_hash`, `request_id`, `created_at` |

## 7. Critical Partial Unique Indexes & Constraints

```sql
-- Only one ACTIVE application per expert per requirement; withdrawn/rejected history preserved
CREATE UNIQUE INDEX uq_applications_active
ON applications (requirement_id, expert_profile_id)
WHERE status IN ('PENDING', 'VIEWED', 'SHORTLISTED', 'ACCEPTED')
  AND deleted_at IS NULL;

-- Canonical unordered connection uniqueness (A->B blocks duplicate B->A)
CREATE UNIQUE INDEX uq_connections_pair
ON connections (LEAST(requester_user_id, recipient_user_id), GREATEST(requester_user_id, recipient_user_id));

-- Fast search & feed indexes
CREATE INDEX ix_expert_profiles_search ON expert_profiles USING GIN (search_vector);
CREATE INDEX ix_requirements_search ON requirements USING GIN (search_vector);
CREATE INDEX ix_requirements_filter ON requirements (status, state, city, work_mode, created_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX ix_notifications_unread ON notifications (user_id, is_read, created_at DESC);
CREATE INDEX ix_audit_logs_target ON audit_logs (target_type, target_id, created_at DESC);
```

## 8. Future Tables (Post-MVP)
`bookings`, `availability_slots`, `messages`, `subscriptions`, `payments`, plus `pgvector` embedding columns on `expert_profiles` and `requirements`.
