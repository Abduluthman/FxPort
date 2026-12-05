# FxPort money and accounting contract

Adopted for FXP-010 through FXP-014, 25 November 2026. Launch scope stays NGN/Paystack and one future eSIM provider. No FX, remittance, transfer or withdrawal functionality is introduced.

## Amounts and denomination

Authoritative wallet balances (`balance_minor`, `reserved_minor`), transaction amounts and journal amounts are integer minor units. Supported historical denominations are NGN, USD, GBP, EUR, CAD and INR, each with exponent two. Funding in the first release uses NGN; retaining another denomination preserves historical records and sandbox Stripe behavior, not a multi-currency product promise. The supported bound is 9,000,000,000,000,000 minor units per stored amount/balance. Nonfinite, negative, inexact, Boolean, unsupported-currency and out-of-bound input fails. Positive operations require at least one minor unit.

Wallet `(user_id, currency)` is unique. Its owner and currency are immutable; transaction owner, reference, type, gateway, currency and minor-unit amount are immutable. Database constraints/triggers enforce these terms. A profile currency preference never reinterprets an existing wallet: financial operations use wallet currency, and funding rejects an inconsistent profile/wallet instead of guessing. FXP-015 now exposes display_currency separately and rejects financial currency edits. Multiple historical wallets are preserved, but the current single-wallet API requires review rather than selecting one arbitrarily.

`balance_minor` means available funds; `reserved_minor` means held funds. Reservation moves value between these buckets without spending it. APIs expose decimal major-unit strings and integer minor-unit strings; display formatting retains exact cents. Legacy Float columns remain for evidence and compatibility display, and are mirrored on new wallet operations. Financial decisions, provider payloads, journals, receipts and wallet/transaction APIs use the integers. New pending intent amounts are converted from validated minor units; provider money never comes from a Float conversion. Do not write legacy Float columns as a financial API.

## Journal and accounts

Each immutable `ledger_posting` is a complete two-leg journal: one debit account, one credit account, one positive integer amount and a single currency. Equal debit and credit are structural, rather than inferred from separate insertions. Composite foreign keys bind both accounts and the wallet to that currency. An operation key is unique; replay with different terms is rejected. Journal/account updates and deletes are blocked. A unique `reverses_id` permits at most one full internal reversal per supported posting.

| Account | Meaning | Normal increase |
|---|---|---|
| `clearing:paystack:NGN` / `clearing:stripe:USD` | Provider clearing asset; not proof of bank payout | Debit |
| `wallet:<id>:available` | Customer available liability | Credit |
| `wallet:<id>:reserved` | Customer reserved liability | Credit |
| `revenue:esim:<currency>` | Captured simulated sale; provider cost accounting follows provider integration | Credit |
| `opening:<currency>` | Explicit migration/fixture opening suspense; no claim of verified historical provider funding | Debit |

Opening journals reconcile retained wallet balances. Historical successful transactions are marked `legacy_imported`; their amounts are preserved, but their payment events are not invented and they are not replayed as new deposits. Historical eSIM rows lacked a reliable currency and are retained with `money_review_required`, nullable monetary conversion fields and no guessed denomination.

## Accounting examples and transitions

Examples below use one NGN wallet, with 10,000 kobo = NGN 100.00. Postings and materialized balance changes commit in the same transaction.

| Operation | Debit | Credit | Available / reserved effect |
|---|---|---|---|
| Funding 10,000 | Provider clearing 10,000 | Available liability 10,000 | +10,000 / 0 |
| Reserve purchase 3,000 | Available liability 3,000 | Reserved liability 3,000 | −3,000 / +3,000 |
| Capture reservation 3,000 | Reserved liability 3,000 | Revenue 3,000 | 0 / −3,000 |
| Release reservation 3,000 | Reserved liability 3,000 | Available liability 3,000 | +3,000 / −3,000 |
| Reverse captured purchase 3,000 | Revenue 3,000 | Available liability 3,000 | +3,000 / 0 |
| Internal funding reversal 10,000 | Available liability 10,000 | Provider clearing 10,000 | −10,000 / 0; insufficient available funds rejects it |

A reservation begins `reserved`, then becomes either `captured` or `released`. Repeating the same operation returns the recorded outcome. Switching between terminal states is rejected. Capture reversal returns value to available funds, not a closed reservation. A repeated reversal cannot create a second credit. The current primitive supports full internal reversals only; partial/external refunds and provider costs remain FXP-025.

An external refund is a separate provider action: authorize a refund up to the paid and unreversed amount; record its pending/uncertain state; query ambiguous provider results; recognize the external cash movement only once after provider confirmation. The internal funding reversal example is its accounting effect, **not an implementation of a provider refund API**. No external refund endpoint or automated refund repair is enabled here. These states and compensating references must be implemented under FXP-025 before offering refunds to customers.

Payments begin `pending` with an initiation marker before provider I/O. A known rejection becomes `failed`; transport/malformed response uncertainty becomes `unknown`. These states cannot credit by themselves. Exact, authenticated successful provider evidence can transition pending/unknown/failed to `success` (including a delayed authoritative success after an initiation error). Success is terminal and cannot be undone by a stale initiation error. Verification of a locally failed request requires reconciliation; an authoritative signed late-success webhook can settle it. Repeated success produces one journal and one notification. Internal reversal is linked accounting, not rewriting the historical successful payment.

## Database and locking decision

The selected and tested target for this local/sandbox milestone is file-backed SQLite on **one host, local storage**, using WAL, full synchronous commits, foreign keys and a five-second busy timeout. Each financial operation opens a fresh session, obtains `BEGIN IMMEDIATE` before reading money/state, and commits the complete operation or rolls it back. This serializes writers across connections and processes; no Python-only mutex or assumed row lock is used. Network I/O occurs outside this short boundary. Lock/storage errors return retryable responses with the same operation/reference; they do not report a completed payment.

SQLite supports one writer at a time; `BEGIN IMMEDIATE` obtains the write transaction before balance/state reads. WAL permits readers alongside that writer. This decision intentionally limits the deployment shape; it is not a PostgreSQL concurrency claim. Network filesystems, multiple hosts and distributed workers against shared SQLite files are unsupported. PostgreSQL remains the candidate for a larger deployment and requires a dedicated locking adapter, migrations and the same concurrency suite before adoption. [SQLite transaction semantics](https://www.sqlite.org/lang_transaction.html), [WAL constraints](https://www.sqlite.org/wal.html).

The financial service and migration chain reject unsupported database dialects. Capacity, staging operations, backups and provider sandbox acceptance remain FXP-027 through FXP-029 before a release decision. Live payment keys remain blocked.

## Initiation, settlement and evidence

Clients should send `Idempotency-Key` for a payment/purchase intent. It is scoped to the authenticated user and gateway; repeated identical requests reuse one durable intent, while changed terms reject. The updated UI reuses its key for retries on the same page. For payment-initiation backward compatibility, omission creates a new intent; eSIM order and refund intents require a key. Clients must retain a key/reference across retries and reloads rather than submit a replacement for an uncertain payment. Uncertain intents are reported and are never automatically reinitialized. Stripe additionally receives the durable reference as its provider idempotency key.

Verification and both webhooks use the same settlement function. It rechecks transaction type/gateway, wallet denomination, exact integer amount, currency and local state under the write lock. Verification enforces authenticated ownership before contacting the provider and again at settlement. Paystack HMAC and Stripe signature verification precede webhook settlement; Stripe additionally requires the stored session ID, payment mode and paid status. A Stripe event arriving before session persistence remains retryable. Provider event IDs (or deterministic evidence keys), minimal evidence digests and outcomes are stored without raw payment instruments, credentials or identity documents. Reusing an event ID with different evidence creates a visible conflict rather than another credit. [Paystack verification contract](https://paystack.com/docs/payments/verify-payments/), [Stripe fulfillment and delayed events](https://docs.stripe.com/checkout/fulfillment).

`flask --app app:create_app reconcile-money` reads a single snapshot and reports unsettled/uncertain requests, rejected/conflicting evidence, missing/mismatched payment postings, reservation totals and wallet-versus-journal discrepancies. It performs no provider calls or repairs. Exceptions return exit code 2; a balanced result returns 0. A balanced local report is not external bank/provider reconciliation or release acceptance.


## Local FXP-025 compensation implementation

Refund records and durable jobs now distinguish reservation release, linked sale-to-wallet credits and external funding repayment. Partial purchase credits and held/completed external refunds cannot exceed their original amount; compensates_id links partial/cash postings and blocks overlap with full reversals. Cash refunds hold available funds, then debit reserved liability and credit provider clearing only after exact processed evidence. Native provider USD exponent-four costs remain separate from customer ledger units. These workflows are fixture/contract tested; actual provider binding and refund acceptance remain open. See ORDER_REFUND_OPERATIONS.md.
