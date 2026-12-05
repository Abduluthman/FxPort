# FXP-010 through FXP-014 implementation evidence

Historical implementation checkpoint. For current setup/status use [README](../../README.md), [the implementation plan](../IMPLEMENTATION_PLAN.md) and [staging acceptance](../STAGING_ACCEPTANCE.md).

Completed locally on 25 November 2026. Plan progress: **14 of 29 tasks complete; FXP-015 next**. This milestone establishes the selected single-host SQLite accounting behavior. It does not enable live money or claim external provider/staging acceptance.

| Task | Delivered |
|---|---|
| FXP-010 | MONEY_MODEL.md: exact units/bounds, immutable currency/terms, account types, balanced posting examples, payment/reservation/refund states and selected database/locking constraints. |
| FXP-011 | Forward head d01420261125, integer fields, constraints, opening journals, imported provenance, historical eSIM review flags, transactional preflight rejection and a preservation bridge around the unchanged destructive historical revision. |
| FXP-012 | Atomic, idempotent credit/reserve/capture/release/full internal reversal with immutable currency-bound journals and insufficient-funds enforcement. |
| FXP-013 | One settlement path for verification and both webhooks; exact amount/currency/type/gateway/reference/session/paid checks, durable intent/event records, one journal/notification, initiation idempotency and uncertain/failed outcomes. |
| FXP-014 | Independent connection/thread/process race and crash tests plus a read-only financial exception report and migration/reconciliation runbook. |

## Validation

The active project command `.\.venv\Scripts\python.exe -m pytest -q` reports **190 passed, three strict expected failures and nine passing subtests**, with no unexpected failures/errors. Fifty new financial cases supplement the existing regressions. Existing deprecation warnings remain visible.

Checks include:

- Balanced integer credit, reservation, capture, release and linked reversal; identical retry versus changed-key terms; insufficient funds and integer bounds; cross-currency, immutable journal/denomination and SQL constraint enforcement.
- Paystack callback-versus-verification races, multiple distinct simultaneous credits, same-key checkout initialization, competing and duplicate simulated purchases, paid/unpaid/wrong-session Stripe evidence, delayed success, early Stripe session persistence, event-key conflict and commit rollback.
- Four synchronized independent processes retrying one operation, and abrupt worker exit after flush but before commit followed by a successful same-key retry. All money/state is read after obtaining the database write transaction. Providers and network are absent from these workers.
- Fresh schema and populated 634ce2db6ed6, 6b8bdcb0ab1d, 2044dec08b37 and c7f00825a001 upgrades, preserving IDs, references, original amounts/currencies/timestamps and per-currency opening totals. Invalid precision, negative/unknown currency and duplicate wallets reject without schema/revision/value loss. Populated initial schemas without explicit currency require review.
- Read-only reporting of unsettled/unknown requests, event exceptions, reservation discrepancies and wallet/journal differences, without automatic repair or external calls.
- JavaScript syntax and isolated client VM checks for authoritative denomination, authentication/funding availability, idempotency headers, precise large-value cents and unavailable balance handling. These are not full browser/visual acceptance.

Resolved registered defects: D006–D008, D015, D017, D018 and D020. Their regression tests remain ordinary passing tests. Remaining strict defects: D013 (registration password policy), D014 (legacy profile preference validation), both FXP-015, and D019 (document content validation), FXP-017.

## Preservation and limits

Original database and all three encrypted documents, historical migration scripts, dependency locks and the pre-batch scoped Git index remain hash-preserved. No original-data migration, new package install, provider transaction, staging, commit, push or deployment occurred. Only disposable synthetic databases were migrated. New source/models require head d01420261125; the original database remains at 2044dec08b37 and must not be used with the new model until a backed-up, rehearsed, reviewed upgrade.

Legacy Float columns remain evidence/compatibility mirrors; integers drive all financial decisions and provider amounts. Opening journals establish imported balances rather than fabricate verified historical payment events. Historical eSIM denomination is not guessed. The new migration is forward-only; retained-data rollback requires the reviewed recovery procedure.

SQLite/WAL on a single host/local storage is the selected tested target. PostgreSQL, multiple hosts and network-shared SQLite are outside this result. SQLite write serialization trades throughput for a short, auditable atomic boundary. Provider calls do not hold that write lock; lock/storage errors remain retryable and do not report paid success. Capacity/deployment validation remains later work.

Unknown initiations retain their original reference/key and are reported instead of being blindly retried. Existing clients may omit Idempotency-Key for a new intent; safe retries must preserve one. The UI reuses keys within a page; after reload, retain/query the existing reference rather than create a replacement. Stripe stays outside launch scope; real-money defaults remain disabled and live keys blocked. Actual eSIM delivery, external refunds/partial reversals, provider/bank payout reconciliation, operational resolution tooling and full security/browser/staging acceptance remain on the plan.

Next: FXP-015 hardens account/profile validation and atomic registration before account recovery, document security and the broader KYC lifecycle.
