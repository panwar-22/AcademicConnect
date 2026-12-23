# AcademicConnect — Production Email, Private Storage & Malware Scanning Setup

> **Status:** Adapters are **implemented and tested with mocks**. No live email domain, cloud bucket, or ClamAV daemon has been provisioned or verified yet.

## 1. Transactional Email (Primary: Resend | Alternative: SMTP)

All application emails are queued in the PostgreSQL `email_outbox` table inside the originating business transaction and dispatched **after `db.commit()`**, so provider outages never roll back registrations, applications, or invitations.

To retry pending/failed outbox items from cron or a worker:
```bash
python -m app.cli.process_outbox
```

### Resend Setup
1. Own and verify a sending domain (e.g., `academicconnect.in`) in Resend.
2. Add the DNS records Resend issues:
   - **SPF** (`TXT` record authorizing Resend).
   - **DKIM** (`TXT` / `CNAME` selector records).
   - **DMARC** (`TXT` at `_dmarc.yourdomain.in`, e.g., `v=DMARC1; p=quarantine; rua=mailto:dmarc@yourdomain.in`).
3. Create a scoped sending API key and configure environment variables on staging/production (never commit keys):
   ```env
   EMAIL_PROVIDER=resend
   EMAIL_FROM=noreply@academicconnect.in
   EMAIL_FROM_NAME=AcademicConnect
   RESEND_API_KEY=<secret>
   ```

### SMTP Fallback
```env
EMAIL_PROVIDER=smtp
EMAIL_FROM=noreply@academicconnect.in
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USERNAME=<secret>
SMTP_PASSWORD=<secret>
SMTP_USE_TLS=true
SMTP_USE_SSL=false
```

### Logging Guarantee
Production adapters (`ResendEmailProvider`, `SMTPEmailProvider`) **never** log email bodies, verification links, or password-reset tokens. Only `provider`, `template`, `recipient_domain`, and `message_id` are logged.

## 2. Private Cloud Storage (S3-Compatible: Cloudflare R2 / AWS S3)

Buckets holding CVs, degrees, identity proofs, and registration letters **must be private** (block all public access). Authorized downloads use short-lived presigned URLs (`30..900` seconds, `ResponseContentDisposition: attachment`).

### Cloudflare R2 (Zero Egress)
```env
STORAGE_PROVIDER=s3
S3_BUCKET=academicconnect-private-prod
S3_REGION=auto
S3_ENDPOINT_URL=https://<account-id>.r2.cloudflarestorage.com
S3_ACCESS_KEY_ID=<secret>
S3_SECRET_ACCESS_KEY=<secret>
S3_USE_ACL_PRIVATE=false
SIGNED_URL_TTL_SECONDS=300
```

### AWS S3 (Mumbai `ap-south-1`)
```env
STORAGE_PROVIDER=s3
S3_BUCKET=academicconnect-private-prod
S3_REGION=ap-south-1
S3_ACCESS_KEY_ID=<secret>
S3_SECRET_ACCESS_KEY=<secret>
S3_USE_ACL_PRIVATE=false
S3_SSE_ALGORITHM=AES256
SIGNED_URL_TTL_SECONDS=300
```
- Enable **Block Public Access** (all 4 switches ON).
- Enable **Bucket Versioning** or backup replication for verification evidence.
- Grant the runtime IAM key **only** `s3:PutObject`, `s3:GetObject`, and `s3:DeleteObject` scoped to the private bucket.

### Orphan-File Cleanup Job
Soft deletes clear profile pointers (`cv_document_id`, `avatar_document_id`, `logo_document_id`) and perform a best-effort post-commit storage delete. Schedule retries for any deferred deletions:
```bash
python -m app.cli.cleanup_orphan_documents
```

## 3. Malware Scanning (ClamAV Hook)

- **Development default (`noop_dev`):** `is_operational = False`, sets `scan_status = 'SKIPPED_DEV'`. **Never marks files `CLEAN`.**
- **Unconfigured in staging/prod:** Sets `scan_status = 'PENDING'`. **Never marks files `CLEAN`.**
- **ClamAV (`clamav`):** Connects to a running `clamd` TCP daemon (`INSTREAM`). Marks `CLEAN` **only** after an explicit `stream: OK` reply; threats return `INFECTED` (upload rejected + audit-logged); unreachable daemon returns `ERROR`.

```env
MALWARE_SCANNER_PROVIDER=clamav
CLAMAV_HOST=clamav.internal
CLAMAV_PORT=3310
CLAMAV_TIMEOUT_SECONDS=15.0
```
