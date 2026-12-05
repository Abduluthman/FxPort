# Durable orders, installation privacy and refund operations

FXP-022 through FXP-025 local implementation, 25 November 2026. Current schema head: `g03020261204`, following the order/refund revision `f02520261125` and additive read indexes. Real eSIM/refund transports are unbound; fixtures are explicitly test-only. The original database remains unchanged at `2044dec08b37`.

## Purchase and worker contract

An active user with verified email/current KYC requests `/api/esim/quotes`, then submits its reference and an Idempotency-Key to `POST /api/orders`. Server-owned price/currency are authoritative. The quote can create one order; repeated identical keys reuse the order and changed terms reject. A serialized transaction creates the durable order, NGN reservation, pending transaction and job before external work. Concurrent purchases cannot overspend. New order tables do not reinterpret old simulated EsimPurchase rows as actual delivery.

States are reserved → provisioning → pending/unknown → succeeded or failed. Success stores encrypted activation/profile IDs, captures the reservation, marks the transaction successful and creates one notification in one commit. Confirmed failure releases the reservation once. Pending, malformed, mismatched and uncertain responses retain funds and never expose installation data. A succeeded order means provider-confirmed delivery/ready to install, **not proof that the customer has installed or activated it on a network**.

Jobs use durable leases and fencing tokens. A worker obtains the SQLite write transaction before claiming, then releases it before provider I/O. Recovery after lease expiry queries the original remote reference/ID before any permitted same-key replay. A stale worker cannot apply a result over a newer lease. Changing the configured adapter cannot fake delivery for an order belonging to another provider. A crash after remote acceptance or before local commit is recovered by lookup; no replacement order is guessed.

```powershell
.\.venv\Scripts\python.exe -m flask --app app:create_app work-esim-orders --limit 10
.\.venv\Scripts\python.exe -m flask --app app:create_app work-refunds --limit 10
.\.venv\Scripts\python.exe -m flask --app app:create_app reconcile-money
```

These are bounded worker commands, not automatically installed background services. Supervision/scheduling, alerting and deployment remain FXP-027/028. Use disabled mode for retained environments until real provider prerequisites are reviewed. `ESIM_PROVIDER_MODE=fixture` and `REFUND_PROVIDER_MODE=fixture` are allowed only in explicit testing; PAYMENT_REFUNDS_ENABLED defaults false. No sample setup should enable funded API calls.

## Order visibility and activation

`/orders` and owner-scoped `/api/orders` show title, price, reference and truthful status, with linked transaction receipts. Pending/failed/refund-pending orders never offer activation. Installation/QR endpoints recheck owner or admin access; cross-user calls are forbidden. Support reads are audited. LPA, SM-DP+ address, activation code and ICCID are decrypted only for authorized reads, never included in list/admin exception responses or operational logs. QR is generated locally; no secret is sent to an external QR service. Missing keys return a controlled recovery error. Preserve old KYC key-ID mappings until all dependent documents, outbox payloads and encrypted activation records have been recovered/re-encrypted and verified.

The new browser catalog requires quote review and confirmation. It reuses a key on retries and tells users to check existing orders before creating another intent. Fixture catalogs/activation are visibly labelled non-installable. API values use DOM text rendering and the existing cookie/CSRF helper. The new admin exception screen exposes status/native cost evidence and can queue lookup of an existing order; it cannot arbitrarily declare an unknown delivery successful or attach an unverified remote ID.

## Distinct recovery and refund operations

| Operation | Evidence and accounting |
|---|---|
| Release unused reservation | Confirmed provisioning failure; reserved liability returns to available. No purchase capture or external cash refund is invented. |
| Internal full reversal | Linked existing credit/capture compensation; refuses an original with refund intents or partial/external compensation. |
| Cancelled purchase wallet credit | Confirmed cancellation of the original delivered profile, then linked NGN compensation from sale revenue to available liability. Partial/full credits cannot exceed the sale; pending intents count toward that limit. |
| External funding refund | Settled NGN Paystack funding with its original posting; reserve available funds first, then debit reserved liability/credit Paystack clearing only after exact processed-refund evidence. A failed refund releases its reservation; uncertainty holds it. |

Refunds require an authorized admin, reason, amount and idempotency key. They preserve the original order/payment and requested-by attribution. State, compensation, audit and notification commit together. A distinct nullable compensates_id links partial/external postings to originals without misusing the unique full-reversal link. Service and database guards prevent partial refunds plus a full reversal from double-compensating the same posting. Successful/failed refunds are terminal in this workflow; conflicting/reordered evidence remains a review issue, not a new credit.

Purchase cancellation jobs for the same order are serialized. After an uncertain cancel attempt, a later worker queries status and does not blindly call cancel again. Confirmed cancellation may justify the customer's agreed wallet credit while the provider's own billing credit remains separately unverified; reconciliation reports that distinction. Already cancelled profiles are not cancelled again for a second approved partial customer credit.

The Paystack refund contract uses a durable merchant refund reference, exact original transaction, amount and currency, then queries status. Signed refund webhooks only wake a job; they cannot post cash movement directly. An accepted request/redirect is not processed payment. Transport doubles exercise processed, failed, pending and unknown receipts. The real adapter is not selected by the factory pending sandbox acceptance. [Paystack refund lifecycle/idempotency](https://paystack.com/docs/payments/refunds/), [refund API](https://paystack.com/docs/api/refund/).

## Reconciliation and retained data

`reconcile-money` stays read-only. It reports unsettled orders/refunds, missing captures/reservations/compensations, expected-versus-observed native provider costs, and unverified cancellation credits, alongside existing wallet/payment discrepancies. It never overwrites balances or guesses whether uncertain delivery should be refunded. Provider costs remain in native USD exponent-four units, separate from NGN customer amounts and from exponent-two USD wallet accounting.

Account closure now also blocks pending/uncertain order and refund obligations. Retained delivered histories/installation records are not deleted. No arbitrary provider IDs, manual success switches or automatic refunds of unknown delivery are exposed.

The forward migration adds new tables and one nullable compensation-reference column, without rebuilding or rewriting existing immutable journals, financial rows, identity documents or history scripts. Fresh and populated upgrades are tested only on synthetic databases. Before running the new model against retained data, follow the private backup/rehearsal/key-access process and review current account/KYC transitions. Do not apply the migration to the original DB during development. Rollback across retained financial heads uses the reviewed backup/restore procedure.
