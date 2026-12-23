# AcademicConnect — Monetization & Business Readiness Analysis

> **Policy:** No payment gateway (Razorpay) or paid subscription gates are implemented in the MVP. Validate engagement and trust first, then approve a pricing model before building billing.

## 1. Target Customers & Wedge Strategy (India)

- **Beachhead segment:** Tier-2 & Tier-3 engineering colleges, management institutes, polytechnics, and private universities (starting regionally, e.g., Madhya Pradesh: Bhopal–Indore corridor) that regularly host workshops, FDPs, guest lectures, and external viva panels but lack large corporate training networks.
- **Supply side:** PhD scholars, assistant professors, AI/ML/Data/Cybersecurity trainers, corporate engineers, and retired faculty seeking paid short engagements.
- **Communities:** Technical chapters, student/faculty associations, and boutique training organizations acting as multi-expert suppliers.

## 2. Competitive Positioning

| Alternative | Limitation AcademicConnect Solves |
|---|---|
| Personal referrals / WhatsApp groups | Low reach, no credential tracking, single-point bottlenecks |
| LinkedIn | No structured fee/mode/availability filtering, no academic requirement lifecycle |
| Generic job portals (Naukri/Indeed) | Built for full-time employment, not 2-day workshops or guest lectures |

**Differentiator:** Verified academic identity claims (`INSTITUTION`, `QUALIFICATION`, `AFFILIATION`), structured INR fee/mode discovery, and consent-based privacy.

## 3. Evaluating Pricing Suitability (Experimental Hypothesis)

| Plan | Proposed Price | Best Value Driver | Validation Metric Before Charging |
|---|---|---|---|
| Expert Basic | Free | Supply-side liquidity | Profile completion & monthly applications |
| Expert Pro | ₹199/month | Priority discovery, richer portfolio, early AI matching | Repeat engagements ≥ 2/quarter |
| Institution Starter | ₹499/month | Verified publishing + structured discovery | Time-to-shortlist < 7 days |
| Institution Pro | ₹1,499/month | Multi-member teams, unlimited active listings, priority verification | Repeat departments posting monthly |
| Community Plan | ₹999/month | Showcase affiliated experts + inbound enquiries | Inbound institutional enquiries/month |

**Practical recommendation:** Start with a **free pilot for the first 25–50 institutions and 200+ experts** in one regional cluster to solve the cold-start marketplace liquidity problem. Convert institutions first (higher willingness to pay and predictable annual budgets via department/FDP funds). Keep expert onboarding free so supply stays healthy.

## 4. Illustrative Early-Stage Infrastructure Cost (MVP / Low Traffic)

| Component | Early MVP Estimate (USD/mo) |
|---|---|
| Vercel Hobby / Pro | $0 – $20 |
| Backend Python host (Render/Railway 1 small container) | $5 – $15 |
| Managed PostgreSQL (Neon Launch or Supabase Pro) | $0 – $25 |
| Cloudflare R2 private storage (zero egress, early volume) | $0 – $5 |
| Resend transactional email (free tier up to ~3k/mo) | $0 – $20 |
| **Total baseline (pre-scale)** | **~$5 – $85/month** |

*(Prices are approximate; confirm vendor billing pages before provisioning.)*

## 5. Trust, Legal & Operational Prerequisites Before Taking Payments

- Registered business entity & GST invoicing compliance in India.
- Clear Terms of Service, refund/cancellation policy, and privacy/DPDP Act 2023 compliance review.
- Real verification SLA (e.g., 24–48 business hours for `INSTITUTION` claims).
- Clear dispute/report handling workflow before considering booking commissions or escrow.
