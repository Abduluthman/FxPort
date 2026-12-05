# Factory and configuration contract

`app.create_app(test_config=None)` loads process settings, applies explicit Python overrides, validates before runtime directory/engine initialization, and registers extensions, domain routes and CLI commands. Importing application modules creates no app or runtime dataset. Changing a database URL after factory creation does not rebind the engine.

The factory reads environment variables and does not load `.env`. Flask CLI may optionally load dotenv files; use explicit private service configuration and `FLASK_SKIP_DOTENV=1`. `.env.example` contains names and disabled defaults, not credentials. Errors identify invalid fields without echoing secret values.

## Settings

| Environment setting | Contract |
|---|---|
| `FXPORT_ENV` | `development` (default), `testing` or `production`; testing selects Flask TESTING. Production must disable testing/debug. |
| `FXPORT_INSTANCE_PATH` | Required absolute instance directory. No original data location is inferred. |
| `DATABASE_URL` | Required valid SQLAlchemy URL. Relative SQLite filenames resolve under the instance directory. The accepted accounting target is file-backed SQLite on one host/local storage. |
| `UPLOAD_FOLDER` | Required absolute encrypted-document root. |
| `PUBLIC_BASE_URL` | Defaults to loopback HTTP for development. Rejects credentials/query/fragment; production requires HTTPS and a non-loopback hostname, which becomes Flask's trusted Host. |
| `SECRET_KEY` | Required signing secret, at least 32 characters. No fallback. |
| `JWT_SECRET_KEY` | Optional independent signing secret, at least 32 characters; otherwise uses SECRET_KEY. |
| `KYC_ENCRYPTION_KEY` | Required valid Fernet key. Preserve keys needed by retained records. |
| `KYC_KEY_ID` | Defaults to `primary`; opaque 1–80 character identifier using letters/digits/underscore/hyphen; cannot be `legacy`. |
| `KYC_DECRYPTION_KEYS` | JSON object of old key IDs to privately supplied Fernet keys. Cannot replace the primary key ID. `legacy` may identify the original retained key. |
| `DOCUMENT_SOURCE_ROOTS` | JSON array, default empty; at most eight absolute historic upload roots, excluding filesystem roots. Used only for explicit restored-storage relocation. |
| `BACKUP_ENCRYPTION_KEY` | Optional for ordinary startup; backup/restore commands require a separate valid Fernet key that differs from configured document keys. |
| `PAYSTACK_ENABLED` / `PAYSTACK_SECRET_KEY` | Disabled by default; enabling requires an externally supplied key. Live `sk_live_` keys are blocked. |
| `STRIPE_ENABLED` / `STRIPE_SECRET_KEY` / `STRIPE_WEBHOOK_SECRET` | Disabled by default; enabling requires both secrets. Live keys are blocked. Stripe remains outside first-release scope. |
| `ESIM_SIMULATION_ENABLED` | Disabled; permitted only in explicit testing outside production. Legacy simulation is not provider delivery. |
| `ESIM_PROVIDER_MODE` | `disabled` (default) or `fixture`; fixture requires explicit testing outside production. No real factory binding is enabled. |
| `REFUND_PROVIDER_MODE` | Same disabled/test-fixture restriction for external-refund transport. |
| `PAYMENT_REFUNDS_ENABLED` | Boolean, false by default. Enabling a local fixture is not real refund acceptance. |

Feature flags accept Boolean values in Python overrides or `true`/`false`/`1`/`0` strings, case insensitive. Unknown strings are rejected. Python overrides use Flask keys `ENVIRONMENT`, `INSTANCE_PATH`, `SQLALCHEMY_DATABASE_URI` and `TESTING`, alongside the other names above. Test fixtures must set isolated paths before factory creation.

## Runtime boundaries

The factory creates only configured instance/upload directories and never creates a schema, admin account or replacement key. Current model/head is `g03020261204`; the retained original DB remains `2044dec08b37`. Follow [FINANCIAL_MIGRATIONS.md](FINANCIAL_MIGRATIONS.md) before using retained data. The single-host target uses WAL, foreign keys, full synchronous writes and a five-second busy timeout; multi-host/network-filesystem deployments are unsupported.

Browser sessions use HttpOnly cookies, SameSite Lax and CSRF; cookies are Secure in production. Access sessions last 30 minutes and remain subject to current account/session-version checks. The request limit is 6 MiB; validated identity documents are limited to 5 MiB and bounded PNG/JPEG or passive PDF content. See [ACCOUNT_SECURITY.md](ACCOUNT_SECURITY.md) for exact identity, key and session rules.

Relative legacy `uploads/kyc/...` document references resolve under the configured upload root; other relative paths remain confined to that root. Absolute paths outside it are rejected unless explicitly mapped from DOCUMENT_SOURCE_ROOTS after a reviewed restore. A fresh key cannot decrypt old records; consult [RECOVERY_BASELINE.md](RECOVERY_BASELINE.md) rather than regenerating keys for retained uploads.

Disabled integrations return unavailable responses without initiating provider calls. Real eSIM/refund HTTP adapters and the email adapter are contract targets, not enabled factory modes. Non-testing email has no sender and remains in the encrypted durable outbox; the test memory mailbox is not external delivery.

Use [SETUP.md](SETUP.md) for one canonical disposable-data example, [OPERATIONS.md](OPERATIONS.md) for server/proxy, worker, backup and restore commands, and [STAGING_ACCEPTANCE.md](STAGING_ACCEPTANCE.md) for remaining release gates. `serve.py` refuses startup without production configuration and local readiness; configuration alone never authorizes publication or paid traffic.

## Customer information publication

`FXPORT_CUSTOMER_INFORMATION` is an optional JSON object; Python factory overrides use `CUSTOMER_INFORMATION`. An absent object publishes factual pre-release information and owner-provided contacts (Nigeria; info@fxport.com, support@fxport.com, billing@fxport.com and sales@fxport.com). These addresses were provided by the owner on 4 December 2026; mailbox delivery and response staffing have not been externally verified. Owner also supplied the business name FxPort, support hours 9 a.m.–5 p.m. Nigeria time (WAT), and a 48-hour response target. Service days are Monday–Friday, confirmed by the owner. This is a response target, not guaranteed resolution.

`reviewed` must be a real Boolean. Setting it to true requires all of these nonempty string fields: `version`, `business_name`, `country`, `business_address`, `privacy_email`, `support_email`, `purposes`, `lawful_basis`, `recipients`, `transfers`, `identity_retention`, `financial_retention`, `backup_retention`, `rights_process`, `complaints`, `support_expectations`. Strings are bounded at 4,000 characters; mail addresses must be single addresses without query/header injection. Unknown fields are rejected before runtime directory creation. These are public disclosures, not secrets. Jinja escapes their contents. Configuration validation checks structure, not truth, legal adequacy or operational readiness.

Do not set `reviewed` merely to enable collection. The owner and qualified reviewer must approve the actual disclosures and the procedures they describe. Production registration and identity resubmission return `503 PRIVACY_NOT_READY` before document processing if no reviewed publication exists. Synthetic development/tests remain available. Existing retained documents and financial history are not deleted or migrated by this guard. A reviewed notice does not enable payment/provider integrations or authorize launch.

Current real eSIM transports remain unbound. New quotes require explicit versioned customer conditions. Only the clearly labelled fixture terms are supplied in this implementation; unknown/nonfixture terms fail closed. Never reuse fixture terms for a commercial plan.

## Upload admission budgets

Optional Python factory overrides (not new environment settings): `KYC_GLOBAL_STORAGE_BYTES` defaults to 1,073,741,824 bytes (1 GiB), `KYC_ACCOUNT_STORAGE_BYTES` to 67,108,864 (64 MiB), and `KYC_MAX_DOCUMENTS_PER_ACCOUNT` to 20. Values must be real integers: global 7 MiB–1 TiB, account 7 MiB–1 GiB, count 1–1,000. Existing referenced files are counted, never deleted. Admission conservatively reserves 7 MiB for the largest permitted encrypted document before content validation/publication, so a small upload may be refused near a byte limit. See RESOURCE_CONTROLS.md. Supported topology remains one host and local storage; the upload lock is not a multi-host guarantee.

Include `data/common-password-sha256.txt`, its provenance JSON and SecLists license alongside `password_screening.py` in deployments. Startup verifies the pinned dataset digest and fails closed if unavailable/corrupt. No new package, online password lookup or external service credential is required.

## HTML Content Security Policy

`FXPORT_CSP_MODE` is `enforce` by default or `report-only` for a controlled trial; Python overrides use `CSP_MODE`. No off/unsafe-inline mode exists. Each HTML response creates a fresh random script nonce and no-store cache header. All current page scripts carry that nonce, including bounded inline configuration scripts. Assets, fonts, images, connections and native form destinations are same-origin; objects, frames, workers, base URL changes and inline script/style attributes are blocked. Existing inline presentation attributes were replaced by classes; trusted JavaScript uses CSSOM for presentation. No external violation collector is configured, avoiding accidental forwarding of private URLs or policy samples. Local browser tests observe only directive/disposition for policy checks.

Report-only and enforced journeys are both run by the maintained synthetic browser runner. A successful local trial is not deployed header/proxy acceptance; verify the actual target response and integrations in staging. The independent sandbox CSP on identity-document downloads remains unchanged. See BROWSER_SECURITY.md.
