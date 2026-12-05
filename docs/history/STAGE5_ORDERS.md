# FXP-021 through FXP-025 local implementation evidence

Historical implementation checkpoint. For current setup/status use [README](../../README.md), [the implementation plan](../IMPLEMENTATION_PLAN.md) and [staging acceptance](../STAGING_ACCEPTANCE.md).

25 November 2026. **FXP-021 and FXP-022 are complete locally. FXP-023, FXP-024 and FXP-025 have implemented local workflows and contract tests, but remain open for real provider binding and provider-backed acceptance.** The owner has no provider account yet; eSIM Access is the recommended first integration. A fixture activation is not provider-backed sandbox delivery, and a mocked processed refund is not cash repayment.

## Delivered code

- Reviewed/versioned NGN offers and immutable expiring quotes; unique user-bound order intents, reservations, pending transactions and durable jobs commit before external work.
- Leased workers query existing identifiers on recovery, fence stale responses, capture once for confirmed delivery, release once for confirmed failure and retain uncertainty. A changed adapter cannot substitute fake delivery for another provider's order.
- Encrypted activation, owner/admin authorization, audited support reads, locally generated private QR, installation guidance, history and linked transaction receipts. UI marks fixtures non-installable and distinguishes pending from delivered.
- Separate purchase-wallet and external Paystack refund intents/jobs. Exact receipt matching, provider-confirmed cancellation, partial/full limits, reserved cash returns, linked compensation and reversal/compensation guards prevent repeated credits. Signed refund notifications only wake a query.
- Read-only exception reporting covers unsettled orders/refunds, order/transaction/reservation agreement, capture/compensation links and native provider cost/cancellation-credit discrepancies. Unknown work is never silently replaced or refunded.
- An additive forward migration adds the durable records and a nullable compensation link without rewriting existing immutable journals or historical migration scripts. New tables do not manufacture real orders from old eSIM simulation rows.

## Validation

Full active regression result: **300 passed, zero expected failures, nine passing subtests**. The 55 new cases exercise quote ownership/expiry/repricing, KYC/session rechecks, duplicate and competing orders, simultaneous workers, malformed proof, timeout/pending/failure, stale leases, post-provider commit failure, an actual subprocess exit after fixture acceptance, activation/QR ownership/key recovery, refund races/limits, partial credits, uncertain cancellation, cash-refund holds and exact receipts, overlapping internal reversals, provider configuration changes and additive populated upgrades. The earlier wallet/account/document suites remain passing.

Playwright CLI on a temporary loopback app verified login, labelled fixture catalog, quote review/confirmation, reservation state, refresh to confirmed fixture delivery, private installation controls and receipts. No console errors occurred. The screenshot was inspected; the isolated browser/server were closed. This is a local fixture UI check, not FXP-024 provider-backed or FXP-026 full staging acceptance.

Source hygiene and JavaScript syntax checks pass. No dependency versions/locks changed. Original database, all three encrypted documents, historical migrations and the pre-batch scoped index remain hash-preserved. No original migration, external eSIM/payment/refund call, account creation, provider funding, staging, commit, push or deployment occurred.

## Remaining gate

Current code requires schema `f02520261125`; the original DB stays at `2044dec08b37` and requires a reviewed backup/rehearsal before use. Only disabled/test-fixture runtime provider modes are available. HTTP adapters are contract-tested targets and are not wired to real credentials. Worker supervision/deployment remains FXP-027/028.

Create/confirm the recommended provider account and approved testing environment, then bind its transport and validate authentic catalog/order/status/activation/cancellation/cost responses. Verify actual Paystack sandbox refund behavior before exposing external repayment. An eSIM Access funded-testing flow must not be called a free sandbox or invoked without a concrete agreed charge limit. These prerequisites keep FXP-023–025 open; the implementation checklist reflects **22 of 29 tasks complete**, rather than overstating delivery.

Read [ESIM_PROVIDER_CONTRACT.md](../ESIM_PROVIDER_CONTRACT.md) for the provider recommendation/prerequisites and [ORDER_REFUND_OPERATIONS.md](../ORDER_REFUND_OPERATIONS.md) for accounting, workers, privacy and recovery.
