# Financial schema upgrade and reconciliation

Current head: `g03020261204`. The financial revision `d01420261125` follows `c7f00825a001`, then account revision `e02020261125` and additive order/refund revision `f02520261125`. Implementation tests use disposable synthetic databases only. The original database remains at `2044dec08b37`; its bytes and encrypted documents must remain unchanged during development.

## Supported upgrade paths

Fresh databases and populated revisions `634ce2db6ed6`, `6b8bdcb0ab1d`, `2044dec08b37` and `c7f00825a001` are tested through the financial revision and subsequent current head. Existing IDs, owner/reference, currency, original Float amounts and timestamps are preserved. All exact conversions and opening balances reconcile. The historical revision files remain hash-identical.

The migration environment protects populated `transaction` rows before the historical `fe61849b54c3` replacement. It retains them in a temporary safety table, restores the original fields immediately after that step, and continues the upgrade. The environment uses one explicit SQLite transaction so failed validation/DDL rolls back the schema and Alembic revision as well. The already-applied destructive migration file is not silently rewritten. Ordinary revision inspection does not create a safety table.

Populated initial revision `7eece2e8f8be` lacks explicit transaction currency and is not automatically convertible: review provenance first. Records already lost by a previously applied historical migration cannot be reconstructed from an empty table; use the private recovery inventory/backups rather than fabricate them. Unknown, partially migrated or inconsistent starting states require review. Offline SQL generation and downgrading across the financial head are unsupported; the new financial migration is forward-only.

## Review before any retained-data upgrade

1. Stop application writers. Preserve a private restorable database/document/key backup using the FXP-002 procedure. For WAL databases, use a consistent SQLite backup/checkpoint procedure; copying only the main database while writers run is not sufficient.
2. Configure a separate restored/rehearsal database and uploads root with its correct key, never the original paths. Confirm configuration and revision before invoking migrations.
3. Run the read-only preflight on that copy:

```powershell
.\.venv\Scripts\python.exe -m flask --app app:create_app money-preflight
```

Preflight reports table/record IDs and reasons for invalid/inexact/nonfinite/negative/out-of-bound money, missing owners and duplicate `(user_id,currency)` wallets. It does not print identities or modify values. The conversion migration repeats this validation before changing money columns. Review issues from underlying records/provenance; do not silently round, relabel, merge or delete them. A rejected upgrade must leave the old revision/schema/values intact.

4. On the isolated reviewed copy, run:

```powershell
.\.venv\Scripts\python.exe -m flask --app app:create_app db upgrade
.\.venv\Scripts\python.exe -m flask --app app:create_app reconcile-money
```

5. Compare original IDs/references/timestamps, exact per-currency converted totals, opening journals, row counts and SQLite integrity/foreign-key checks. Reconcile all pending/unknown payments with provider evidence under authorized sandbox/operations procedures; the report never guesses a repair. Review historical eSIM rows marked `money_review_required` separately.
6. Only after successful rehearsal and a separately reviewed rollout should the retained environment be upgraded. Point the new model at a matching schema. Do not run the updated model against the original old revision, and do not use `db.create_all` as an upgrade substitute.

The application now uses integer authoritative balances. Opening journals establish an explicit imported baseline, not a reconstruction of historical deposits or proof that earlier payments were correct. Legacy monetary columns remain evidence. Rollback across this head uses the reviewed backup/restore procedure and reconciliation of any subsequent provider activity, not deletion of journals or automatic downgrade.

## Report use

`reconcile-money` emits JSON, does not call providers, and never updates records. Exit 0 means the internal checks balance; exit 2 means exceptions need review. Unsettled records include reference, gateway, local state, last error and a suggested next action. Wallet discrepancies include integer strings for stored and journal totals. Rejected provider evidence is retained as an exception even if a different valid event later settles the payment, so it remains available for review. Raw provider payloads and payment instruments are not stored by this report.

For an uncertain initiation, query the provider using the existing reference/session before any retry. For a journal mismatch, inspect the linked operation, payment and reservation records; do not overwrite a balance to force agreement. Local partial-refund and encrypted recovery tooling is implemented; see [ORDER_REFUND_OPERATIONS.md](ORDER_REFUND_OPERATIONS.md) and [OPERATIONS.md](OPERATIONS.md). Authentic provider/bank reconciliation and target-host automation/alerts remain acceptance gates.


## Account migration and access transition

The account revision `e02020261125` preserves contact/document/money evidence, rejects normalized-email collisions and retains old KYC decisions for current review. Rehearse current email ownership, KYC resubmission, key mappings and pending-mail handling before a retained upgrade. Follow [ACCOUNT_SECURITY.md](ACCOUNT_SECURITY.md); the runtime model requires the latest head, not just the account revision.

## Additive order/refund head f02520261125

This head follows e02020261125, adds empty durable offer/quote/order/job/refund tables and a nullable compensates_id reference on the immutable journal. Existing rows/IDs/amounts/currencies and original history scripts remain unchanged; old simulated purchases are not promoted to real delivery. Compensation bounds prevent partial/external refunds and full reversals from exceeding an original posting. Rehearse supported upgrades and key access on isolated copies before any retained environment. See ORDER_REFUND_OPERATIONS.md. The original database was not migrated.

## Additive read indexes g03020261204

This revision follows f02520261125 and creates sixteen non-unique indexes for owner/cursor history, state-filtered operational lists, unread notification counts, current KYC lookup and expired authentication-throttle batches. It performs no row updates, table replacements or key/document transformation. The model metadata declares matching indexes for fresh synthetic create_all fixtures; create_all remains forbidden as a retained upgrade. The revision freezes its own declarations independently of runtime helper metadata.

Fresh migration and a populated f02520261125 synthetic upgrade (5,001 transactions) are tested, with every transaction column/row preserved, integrity_check OK and expected read-index query plans. Earlier revision files are unchanged. The migration environment recognizes the new destination without weakening the legacy transaction bridge or rollback-on-rejection behavior. Downgrading remains refused; restore a separately reviewed backup when required.

No original database has been upgraded. Before any retained deployment, rehearse the complete original-schema-to-current upgrade, key recovery and provider reconciliation on an approved restored copy. Readiness now requires g03020261204. Release remains HOLD.
