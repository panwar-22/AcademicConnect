# AcademicConnect — Product Requirements Document (PRD)

## 1. Vision & Positioning

- **Tagline:** *"The Right Expertise. The Right Institution. One Connection."*
- **Product:** A trusted, India-wide two-sided academic collaboration marketplace (not a traditional job portal).
- **Primary use case:** A university in Bhopal publishes a 2-day offline AI & Generative AI workshop requirement (₹10,000 budget); a qualified AI trainer in Indore discovers it and applies — or the university searches, inspects verified claims, and sends an invitation.

## 2. Flexible Multi-Capability Account Model

One person = **one `users` account** — never duplicate accounts for wearing multiple hats.

A single user (e.g., a university professor) can simultaneously:
- Hold the `EXPERT` capability and maintain an `expert_profiles` record.
- Belong to one or more organizations (`INSTITUTION` or `COMMUNITY`) via `organization_members` with organization-level roles (`OWNER`, `ADMIN`, `MEMBER`, `AFFILIATE`).
- Apply to external opportunities as an individual expert while managing requirements for their home institution.
- Hold `PLATFORM_ADMIN` capability (controlled, non-self-assignable access only).

Registration stays simple: a user picks an initial intent (`EXPERT`, `INSTITUTION`, or `COMMUNITY`) and can activate additional capabilities or join/create organizations later.

## 3. Verification Policy & Capability Matrix

Verification claims are **independent** and **never implied** simply by uploading a document.

**Claim types:**
- `EMAIL` — email address ownership verified via single-use token.
- `IDENTITY` — government/official identity check (only when genuinely needed).
- `QUALIFICATION` — academic degrees/credentials reviewed against documents.
- `AFFILIATION` — employment or institutional affiliation verified.
- `INSTITUTION` — legitimate educational institution verification.
- `COMMUNITY` — legitimate community/association verification.

**Claim lifecycle:** `UNVERIFIED → PENDING → UNDER_REVIEW → VERIFIED | REJECTED`

| Account / Entity | Can Register? | Can Publish / Apply? | Verification Rule |
|---|---|---|---|
| **Institution** | Yes | `DRAFT` requirements only until verified | `INSTITUTION` claim must be `VERIFIED` before publishing public requirements or sending public invitations |
| **Expert** | Yes | Yes, with clear limitations & unverified labeling | Verification recommended; never displayed as verified unless specific claims are `VERIFIED` |
| **Community** | Yes | Limited until verified | `COMMUNITY` claim required for public listings |
| **Platform Admin** | Controlled (seeded/CLI only) | Administrative & moderation actions | Privileged account; actions recorded in `audit_logs` |

## 4. MVP Scope

### In Scope (MVP)
1. **Authentication & Account Security:** Register, login, logout, rotating refresh sessions, email verification, password reset, account activation/suspension, consent capture, account deletion/anonymization request.
2. **Profiles:** Comprehensive expert profiles (skills, bio, fees, availability, links, private CV/credentials) and organization profiles (`INSTITUTION` and `COMMUNITY`, logo, private verification docs, member roles).
3. **Listings:** Expert services CRUD + publish toggle; Institutional requirements CRUD + lifecycle (`DRAFT → PUBLISHED → PAUSED / CLOSED / EXPIRED`).
4. **Discovery:** Two separate structured + PostgreSQL full-text search directories (experts & requirements) with filtering, sorting, pagination, and proper empty/loading/error states.
5. **Collaboration:**
   - **Applications** preserving full history across withdrawals and re-applications (max one active application per expert per requirement).
   - **Invitations** from verified institutions to experts with accept/decline/withdraw flows.
   - **Connections** with explicit consent before revealing private contact details.
6. **Trust & Operations:**
   - In-app notifications + transactional email adapter.
   - Verification document upload (private storage, validated, checksummed) and admin review workflow.
   - Audit logs for security- and trust-critical actions.
   - Reviews linked to completed/accepted collaborations.
   - Abuse/content reporting & admin moderation dashboard.
7. **Public Pages:** Homepage, About, How It Works, Pricing (experimental tiers only — no payments), public expert & opportunity directories, public profile/requirement detail views.

### Out of Scope (Post-MVP)
- AI matching engine, embeddings, `pgvector`, CV parsing, natural-language search.
- Real-time chat/messaging.
- Bookings & calendar slot scheduling.
- Real payment processing (Razorpay), subscription billing, featured listings.
- Microservices architecture.

## 5. Privacy, Consent & Retention Highlights

- Private contact info (email, phone, street address) is never exposed publicly; revealed only after accepted connection/application/invitation and explicit consent.
- CVs, certificates, and identity documents are never served via public URLs.
- Soft deletion preserves legal/audit integrity; personal data anonymization policy covers user-initiated account deletion.
- Full details tracked in [OPERATIONS_AND_SECURITY.md](OPERATIONS_AND_SECURITY.md).

## 6. Monetization Hypothesis (No Billing in MVP)

Expert Basic (Free), Expert Pro (₹199/mo), Institution Starter (₹499/mo), Institution Pro (₹1,499/mo), Community Plan (₹999/mo). Validate demand before integrating Razorpay.
