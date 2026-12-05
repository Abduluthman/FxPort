# FxPort development instructions

## Active project and scope

- Active repository: `C:/Users/Abdulwahab Uthman/Documents/Projects/FxPort/Github/SwiftPort-3`. Use it as the working directory for application commands. The product is FxPort; directory/history names remain unchanged.
- The outer FxPort `_archive/2026-11-15` holds historical implementations. Do not modify/restore them during routine development.
- Run `git status --short` before editing. Preserve unrelated changes and the existing scoped index. Do not stage/reset, commit, push, deploy or rewrite history unless requested.
- Keep one Flask/Jinja backend with vanilla JavaScript. Avoid an unnecessary framework/package migration. Read README.md for module ownership, docs/IMPLEMENTATION_PLAN.md for task status and docs/PRODUCT_SCOPE.md for launch scope.

## Architecture and current state

- `app.create_app(test_config=None)` validates configuration before runtime storage/engine initialization. Importing modules creates no app/dataset. Changing a database URI after factory creation does not rebind the engine.
- `extensions.py` owns unbound db/JWT/migration extensions; `models.py` owns ORM declarations. Domain services are accounts/security/documents, money/payments, orders/refunds and operations/recovery. `routes.py` keeps HTML/receipts and compatibility endpoint names.
- The tested accounting target is file-backed SQLite/WAL on one host/local storage. PostgreSQL, shared network filesystems and multi-host deployments require an adapter and their own acceptance.
- Current head is `g03020261204`; the retained original DB is `2044dec08b37`. Never start the new model against the old schema. Only synthetic databases have been migrated in development.
- Plan status is 22/29; FXP-023–029 full external gates remain open and release is HOLD. The owner has no provider account; eSIM Access is recommended but no real transport is bound. Fixtures/simulation are not installable eSIM delivery. Real mail is unbound; pending messages remain durable. Live payment keys remain blocked.

## Data, keys and Git preservation

- `instance/fxport.db` and `uploads/kyc/` are retained private data, never disposable fixtures. Do not delete, overwrite, reseed, purge or migrate them incidentally. Preserve historical document versions and references.
- Existing encrypted records require their original keys. Never rotate document keys or generate a replacement key for retained data without a reviewed migration/recovery plan. Do not print actual secrets or copy them into examples/tests.
- Follow docs/RECOVERY_BASELINE.md and docs/FINANCIAL_MIGRATIONS.md for a private restored-copy rehearsal before a retained upgrade. Never use create_all as an upgrade. Historical migration scripts stay unchanged; previously lost rows require backups, not fabricated records.
- FXP-006 intentionally staged private-file removals, the obsolete provider helper deletion and sanitized setup/hygiene changes. Preserve this index. Existing local documents are still retained despite index deletions.
- Private runtime data, environment variants and recovery artifacts are ignored. Historical commits/raw deletion diffs still contain sensitive material. Read docs/SOURCE_HYGIENE.md before review/publication; never force-add private files or publish raw historical patches.
- Do not rotate external credentials, erase Git objects, send real provider requests, fund accounts or perform paid/refund transactions as incidental development work.

## Implementation invariants

- Integer minor units and immutable wallet/transaction currencies are authoritative; legacy Floats are evidence/display mirrors. Use `money.atomic()` and balanced journal/reservation primitives, never direct financial Float writes.
- Keep external I/O outside the serialized write transaction. Idempotency/reference terms, provider proof, required audit and financial state must remain consistent under duplicates/reordering/crashes.
- Browser auth uses HttpOnly cookies and CSRF through `static/js/app.js`. Header JWT clients still need current session_version/active state. Do not bypass authentication, role, KYC or CSRF in tests. Render API values with text nodes, not unsafe HTML.
- Sequence 4 controls: wallet API exposes exact available/reserved snapshots; browser freshness is account-aware. Customer history uses history.py cursor pages; legacy arrays cap at 100. Upload admission uses one nonblocking filesystem lock on the supported single host, before content validation/publication and outside money.atomic(). Keep offline password corpus/provenance/license together. Read docs/RESOURCE_CONTROLS.md; never delete retained documents to clear a quota. Admin/notification pagination and additive read indexes are now implemented in sequence 5.
- Sequence 5: HTML uses per-response script nonces and enforced CSP by default, with no unsafe-inline/eval. Preserve the independent KYC attachment sandbox. Maintained synthetic browser journeys live in tests/browser and tools/run_browser_checks.py; install the locked dev-only CLI with npm ci and npm run browser:install. Run browser workloads after backend race/crash tests, never concurrently. CI is prepared source until a hosted run occurs. Read docs/BROWSER_SECURITY.md.
- Customer information is owned by `customer_information.py`. Production identity collection requires a complete reviewed notice; this flag is not legal or launch approval. Preserve quote/order customer-terms snapshots. Owner-provided support contacts still require external mailbox/staffing acceptance; an email draft is not a submitted case. Read docs/CUSTOMER_OPERATIONS.md.
- Identity changes invalidate current KYC; display currency must not relabel balances. Preserve content validation/encryption and attributable versioned document review. Closure retains accounts/history and rejects outstanding obligations.
- Workers query original provider references before permitted retry, fence leases and retain uncertainty. Native USD exponent-four costs stay separate from NGN accounting. Partial compensation must not overlap full reversals or exceed originals.
- Use safe structured logs; never log raw errors, query strings, tokens, documents or activation credentials. Ops/reconciliation are read-only and must never guess repairs.
- Backup commands require a separate backup key and current schema; restore writes only a new private directory. Preserve explicit document-origin mappings and never serve RESTORE_INCOMPLETE. Reconcile external events before promoting a restored snapshot.
- `serve.py` is the loopback Waitress entry point behind one reviewed local TLS proxy. Do not auto-migrate or run background workers in web threads. Production Host comes from PUBLIC_BASE_URL; production tests must use its base_url.

## Development and validation

Use the project CPython 3.12 Windows x64 `.venv` explicitly. Read docs/SETUP.md and docs/CONFIGURATION.md before startup. Requirements are hash-locked: 29 runtime and six development-only distributions. Refresh deliberately in an isolated review environment, not as routine cleanup.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe tools/source_hygiene.py
```

- Baseline: 367 passed, zero expected failures and nine subtests. Deprecated ORM/engine calls are removed; pytest treats deprecations as errors. docs/TESTING.md describes fixtures, Node checks and strict known-defect handling. Never execute archived paystack_test.py; it makes provider calls.
- Preserve autouse configuration/network guards and isolated paths/keys. Use representative populated migrations, ownership/evidence checks and meaningful concurrency tests for money changes. Patch providers in their owning service modules.
- Check calling templates/JavaScript when changing APIs. Run suitable checks and fix introduced failures; do not suppress warnings or weaken tests. No standalone lint/type/build setup exists.
- The prepared Windows CI workflow has not run remotely. Local fixtures and browser checks cannot satisfy authentic provider or full staging acceptance. Read docs/OPERATIONS.md and docs/STAGING_ACCEPTANCE.md for remaining service, mail, monitoring and recovery gates.
- Use `rg` for searches, excluding historical archives unless needed. Keep current instructions in active guides; dated implementation evidence belongs in docs/history/. Report actual checks and remaining limitations, with intentional diffs only.

- Sequence 6 external setup is documented in docs/SEQUENCE_06_EXTERNAL_SETUP.md. Owner confirmed on 5 December 2026 that provider, Paystack test, email and staging-host accounts are unavailable. Keep FXP-023–029 and FXA-007 open; no account creation, paid test, real mail, source publication, retained migration or deployment was performed by documentation preparation. Record future authentic scenarios privately using docs/templates/EXTERNAL_ACCEPTANCE_RECORD.md.

- For worker timing investigations, use `tools/verification_host.py` and retain its report. Run one verification workload at a time; do not change the existing race/crash deadlines to hide a failed verification-host condition. Synthetic worker phase output contains no app configuration or customer data.
