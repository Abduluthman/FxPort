# FxPort service and recovery operations

Local FXP-027/028 implementation, 26 November 2026. This is preparation for one Windows x64 host, CPython 3.12, file-backed SQLite/WAL and local encrypted document storage. PostgreSQL, shared network drives and multiple application hosts have not been accepted. No service, monitor or external account was installed by this batch.

## Start only a reviewed environment

Use the hash-locked installation in SETUP.md. `serve.py` uses Waitress 3.0.2, four threads, loopback port 8080, no debug/traceback exposure, a bounded request size and one explicitly trusted loopback proxy. The server refuses startup unless production settings, schema `g03020261204`, local storage and retained key-ID availability pass readiness. Factory startup does not migrate data. [Waitress arguments](https://docs.pylonsproject.org/projects/waitress/en/stable/arguments.html).

`deploy/service.env.example` and `deploy/Caddyfile.example` are templates. Supply an actual hostname and private external secrets; they are not a deployed service. Configure HTTPS at the local proxy, preserve the original Host, overwrite forwarded headers and prohibit outside access to port 8080. Flask accepts only the hostname from PUBLIC_BASE_URL in production. The proxy must never forward an untrusted client's forwarding chain as authoritative. Verify TLS, cookie Secure/HttpOnly/SameSite, callbacks and origin rejection on the selected host. The Caddy template was not installed or exercised against a domain; review current proxy documentation when configuring it.

```powershell
.\.venv\Scripts\python.exe serve.py
```

Run under a dedicated restricted service account with restart supervision. Keep secrets and the database/uploads/temp/backup volumes private using host ACLs and disk encryption; Python file modes do not establish Windows ACLs. Keep SQLite database, WAL and SHM together on local storage. Never run Flask's development server as the production service. Configure external mail/eSIM/refund transports only after their remaining acceptance gates pass.

## Workers and attention checks

Supervise these as separate, bounded recurring processes using the same private configuration. Do not start background workers inside web threads. A scheduler/service failure must alert rather than silently stop delivery. Existing leases recover interrupted order/refund work; preserve original references and consult ORDER_REFUND_OPERATIONS.md before retries.

```powershell
.\.venv\Scripts\python.exe -m flask --app app:create_app work-esim-orders --limit 10
.\.venv\Scripts\python.exe -m flask --app app:create_app work-refunds --limit 10
.\.venv\Scripts\python.exe -m flask --app app:create_app deliver-account-mail
.\.venv\Scripts\python.exe -m flask --app app:create_app ops-check --max-age 900
.\.venv\Scripts\python.exe -m flask --app app:create_app reconcile-money
```

Start with a 15-second order/refund polling cadence and a 60-second mail/ops cadence on the single-host staging target; measure before release. Each invocation is bounded; configure the host scheduler to prevent overlapping mail deliveries. External adapters must deduplicate repeated mail by the durable ciphertext-derived ID. Existing memory fixtures are process-local and cannot prove multi-process provider delivery. Workers correctly report disabled until real adapters are accepted and bound. A successful disabled/idle worker is not evidence of delivery.

`/health/live` reports only process liveness. `/health/ready` checks schema, SQLite/WAL/FK settings, configured storage access and key IDs, returning a generic 200/503 without details. Readiness does not prove provider, email, document decryption or financial reconciliation. Keep probes uncached. Configure the local monitor to alert on readiness 503, worker exit/failure, missed scheduler heartbeat and `ops-check` exit 2. The ops summary counts overdue order/refund jobs, expired leases, overdue mail, unsettled funding and financial exceptions. It is read-only and makes no provider requests. Pending/uncertain cases can require attention without proving a financial loss. No notification channel or paging service is bound yet.

HTTP logs contain generated request IDs, route endpoint names, method, status and duration. Known order/refund/payment responses also contribute a validated application-generated UUID reference. Order/refund CLI workers emit committed result state and that same reference; idle/disabled events can serve as local invocation heartbeats. Only a closed set of worker states is logged; arbitrary references/payloads are excluded. Arbitrary exception messages, query strings, bodies, tokens, document paths and activation credentials are excluded. Waitress uses the same restricted formatter. Use a request ID and its validated financial reference to correlate initiation with worker results; use authorized admin exceptions and local reconciliation for the underlying evidence. Do not add ordinary proxy access logs that retain challenge/query values. Alerts and provider callback/event correlation need verification on the target service; current structured request events are not a complete audit replacement.

## Account email acceptance

Non-testing mail remains unavailable by default, retaining encrypted pending messages. `mail_provider.ResendMailAdapter` is a transport-double-tested HTTP target, not an enabled sender or a selected commercial provider. It requires a reviewed sender, HTTPS account-link origin and explicit sandbox recipient allowlist. Resend documents idempotency retention of 24 hours; this adapter conservatively stops attempts 23 hours after the durable queued timestamp. Older/uncertain messages require provider review and a new user-requested challenge rather than an unbounded resend. [Official idempotency contract](https://resend.com/docs/dashboard/emails/idempotency-keys).

Credentials, sender-domain ownership, test-recipient approval, real verification/password-recovery delivery and send/ack-loss recovery must be accepted before factory binding. Changing sender/content while retrying a durable key can be rejected by the provider; do not mutate queued payloads to bypass this. A provider acceptance ID confirms submission, not inbox delivery. No real email was sent by this batch.

## Encrypted snapshots

These commands support the current migrated schema only. The retained original database remains older: use the existing RECOVERY_BASELINE.md and FINANCIAL_MIGRATIONS.md for private legacy backup and upgrade rehearsal first. Do not point new commands/models at the original database.

Provide a separately generated BACKUP_ENCRYPTION_KEY through private service configuration and escrow it independently of the snapshots. Reusing a configured document key is rejected. The snapshot contains the SQLite database and all retained referenced encrypted documents inside an authenticated Fernet envelope; document/mail/activation keys are never included. Back up signing/encryption key recovery separately. Loss of either backup or document keys prevents full recovery.

```powershell
.\.venv\Scripts\python.exe -m flask --app app:create_app backup-state C:\FxPort\private-backups\NEW-snapshot.fxpbak
.\.venv\Scripts\python.exe -m flask --app app:create_app restore-state C:\FxPort\private-backups\NEW-snapshot.fxpbak C:\FxPort\private-rehearsals\NEW-restore
```

Create the private parent directories and ACLs first. Both commands refuse existing destination files/directories. An exclusive SQLite writer boundary blocks application writes while the SQLite backup API and referenced-file collection run; staged unreferenced uploads are excluded. The supported snapshot envelope is at most 128 MiB and decoded DB/documents at most one third of that limit, deliberately bounded in memory. The temporary DB is plaintext on the service account's temporary volume until cleanup; secure that volume and retain no failed private temp artifacts. Larger data requires a separately reviewed streaming backup design.

The restore authenticates/validates the envelope and relative filenames, writes only a new directory, then checks SQLite integrity/FKs/schema, retained encrypted document digests and mail/activation decryption, and reports financial exception count. It leaves providers disabled and never starts a web service/worker. Restore is a rehearsal, not promotion. A failed validation leaves RESTORE_INCOMPLETE for private investigation; never serve that directory. Snapshot completion alone does not establish recoverability: test a restore with separately recovered keys.

Immutable evidence paths remain unchanged. `storage-map.json` contains DOCUMENT_SOURCE_ROOTS mappings for the new upload directory; it contains no keys. Set that explicit mapping if promoting a reviewed restored copy. Only absolute references under those original roots may be rebased; other outside paths remain forbidden. Up to eight historic roots are supported. Retain the map with recovery evidence and remove no original documents.

## Promotion and rollback

Keep the release decision at HOLD until STAGING_ACCEPTANCE.md is satisfied. Stop incoming writes and workers before a retained-data upgrade or promotion; take a private backup and rehearse restore with its keys. Run the reviewed forward migration on a restored copy first, compare row counts/IDs/contact/document references and reconciliation, then repeat only under an approved maintenance plan. Preserve old binaries and private configuration with the recovery point.

For rollback after a write-capable migration, stop all writes and workers. Restore the matching database, documents, key map and code version together to a new directory. Reconcile all external events since that recovery point by existing provider references before reopening; a backup cannot undo real provider orders or money movement. Do not downgrade the immutable journal or replace the database under active writers. Verify probes, authorization, queues and accounting on the restored copy, then make a separate promotion decision.
