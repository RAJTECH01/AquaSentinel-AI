# Upload review, email and recovery

## Database rollout

For an existing Phase 6 database, run upgrade_review.sql once as owner. It adds
columns and a private event queue, replacing the implementation of the existing
token-checked store while preserving its privileges. For a fresh installation
use cloud.sql instead and provision the application credential as in PHASE6.md.
Backfill the pinned statewide archive before running backup.sql.

## Review

All existing and new uploads start pending. From Dataset, inspect the JSON and
preview counts, then approve or reject. Approval publishes the aggregate summary
on Dashboard → Approved uploads. Withdrawal hides the summary from subsequent
requests. Prior viewers may have retained copies. Rejected uploads stay available
for admin review. No automatic merging, model retraining or statewide alert changes.
Only counts, a dataset digest and review time appear on the public API. Even
aggregate counts can reveal information about small datasets. Review before publishing.

The protected POST /api/admin/datasets/{id}/review accepts status (approved or
rejected) and expected (the current state). A stale or repeated decision returns
409. State changes and notification events commit together. Events include the
count of measured exceedances when approved. Pilot and statewide historical
flags do not trigger a bulk mailing.

## Delivery

Set AQUA_NOTIFY_TO to one recipient, RESEND_API_KEY to the sending key, and
optionally AQUA_EMAIL_FROM to a verified sender on the backend. Redeploy after
config changes. Never put keys in Vite, Git or logs. The default onboarding
sender is for testing with the Resend account owner. See
https://resend.com/docs/api-reference/emails/send-email and
https://resend.com/docs/dashboard/emails/idempotency-keys.

GET /api/admin/notifications returns configuration and queue counts.
POST /api/admin/notifications/test requests a single test to the configured
recipient. No recipient override is accepted. A provider acknowledgement does
not prove inbox delivery. Check bounces and delivery in the provider console.
The API worker wakes after upload/review and polls every minute while active.
It claims up to five events with a five-minute retry lease. Retries reuse the
same provider idempotency key. A prolonged outage beyond the provider's
deduplication window can produce a duplicate. Queued mail resumes on startup
after sleep or after configuring credentials. A sleeping Render service has
no always-on worker.

## Private application backup

Run backup.sql as the owner. The named pg_cron job runs daily at 20:30 UTC
(02:00 India time the next day) and keeps the most recent seven successful
daily snapshots. It stores one immutable archive copy with daily comparisons
and checksummed daily copies of uploads, observations, decisions, notification
events and acknowledgements. Snapshot format 2 also includes drift reports and
links to the corresponding email events. The scheduled capture and past daily
snapshots retain the same job and retention. It excludes secrets, ephemeral sessions, browser
history, provider settings and Postgres system data. Keep application code in
Git and credentials separately. This is same-project recovery, not offsite
disaster protection. A paused project cannot run its cron job. Check database
capacity, cron.job_run_details and the latest aqua_recovery.daily.taken_at.

Run restore_check.sql in one owner SQL session to validate and reconstruct data
in temporary tables. The final rollback leaves all application tables untouched. Check `drift_included`
to distinguish legacy snapshots. For a freshly assembled format 2 payload, use
the script's optional current mode. See [Phase 11](PHASE11.md).
For recovery, choose the desired backup_day in that script and copy the verified
temporary rows to a separate staging database before the rollback. Provision the
schema and credentials independently. Restore imports before observations or events. Restore drift runs after events and
preserve the linked event IDs. Reset the events identity sequence to above its restored maximum and
reconcile unsent notifications with provider logs before enabling mail.
Review the staged counts and data before any production replacement.
