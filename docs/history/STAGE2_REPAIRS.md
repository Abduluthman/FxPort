# FXP-007 through FXP-009

Historical implementation checkpoint. For current setup/status use [README](../../README.md), [the implementation plan](../IMPLEMENTATION_PLAN.md) and [staging acceptance](../STAGING_ACCEPTANCE.md).

Implemented locally on 25 November 2026. Nine of the 29 implementation tasks are complete; FXP-010 is next. This is a local repair milestone, not financial release acceptance.

## Behavior delivered

Paystack verification first resolves the local reference and checks authenticated ownership, funding type, gateway, pending state, wallet denomination and valid amounts. A successful provider response must contain the exact reference, currency, integer minor-unit amount and successful status before credit. Unknown/wrong-owner/non-funding references, mismatches, malformed responses, HTTP errors and timeouts leave balances and transactions unchanged. Sequential repeated verification does not recredit; failed settlement commits roll back. Requests have a 10-second timeout and return generic provider errors without exposing exception details. [Paystack verification documentation](https://paystack.com/docs/payments/verify-payments/) defines the provider status and minor-unit response fields.

Funding initiation rejects invalid/inexact/nonfinite values before checkout and uses validated minor units. A mismatch between profile and wallet denomination requires review. Provider failures do not create paid records; a persisted pending request may remain uncertain for later reconciliation.

Stripe session IDs are mapped and persisted with a unique nullable field. Revision `c7f00825a001` follows `2044dec08b37` and adds the column/index without replacing the transaction table. The [Stripe session API](https://docs.stripe.com/api/checkout/sessions/create) supplies the session ID and checkout URL. Stripe remains outside the launch scope and disabled by default; incomplete configuration and live keys are rejected by existing startup validation. The funding screen reflects feature availability. Stripe callback arrival is presented as pending confirmation. eSIM simulation is hidden outside explicit test configuration and clearly labelled as simulated when available.

Authenticated `GET /api/wallet` returns the owner's actual wallet denomination. Example:

```json
{"balance":"125.50","balance_minor":"12550","currency":"NGN","balance_unit":"major","minor_unit_exponent":2}
```

Both amounts are strings to preserve API precision: `balance` is a decimal major-unit value; `balance_minor` is an integer minor-unit value. They describe the same stored balance. Missing wallets return 404; duplicate wallets, unsupported denominations or invalid stored amounts return 409 for review rather than inventing a balance. Wallet, dashboard, profile and funding callers use the wallet currency. This transitional contract does not change the Float database storage.

Admin creation hashes into the defined `User.password` field and creates user, wallet and required audit record in one database transaction. Duplicate/failed writes roll back. The list returns names needed by editing; edits cannot relabel the wallet denomination or promote roles. KYC requires an actual JSON Boolean, including a real `false` for revocation. Existing non-admin authorization checks remain enforced.

## Verification

- Candidate and active pytest suite: **133 passed, 10 strict expected failures, nine passing subtests**, no unexpected failures/errors. Providers are mocked, network denial remains active, and storage/identities/documents are disposable.
- Existing wrong-user/type/gateway/amount/currency, missing wallet, admin creation/list, invalid KYC and Stripe persistence reproducers remain as ordinary passing regressions. Resolved IDs: D001–D005, D009–D012 and D016.
- Fresh schema discovery and upgrades through the new head pass. Upgrading representative existing synthetic wallets and transactions preserves their values and permits persistent unique Stripe session mappings. Historical migration scripts were not rewritten.
- Node syntax and VM behavior checks pass for wallet helpers, authoritative denomination, authentication headers, unavailable balances, disabled/enabled checkout controls and request payloads. This is not full browser/visual acceptance.
- Bounded source hygiene passes. Original database, all three encrypted documents, original migration scripts, dependency locks, app/config/extensions and the pre-batch scoped Git index are hash-preserved. No staging, commit, push, live transaction or original-data migration was performed.

## Operational boundary and remaining work

The original DB remains at `2044dec08b37`. The updated model requires the new column: do not start it against an old retained schema until a backed-up, rehearsed, reviewed upgrade is complete. This task migrated synthetic databases only. FXP-011 still owns historical migration repair and monetary conversion.

Verification settlement is sequential only. Webhooks are still separate and retain D006–D008; Stripe paid-status reconciliation retains D017. Callback/verification races, Float balances, durable uncertain-payment recovery and ledger correctness remain FXP-010 through FXP-014. Payment integrations remain disabled by default and real-money operations stay blocked pending that gate. Real eSIM delivery, broader registration/profile validation, content-safe document handling and full browser/security acceptance remain on the plan. Remaining strict defects: D006–D008, D013–D015, D017–D020.

Next: FXP-010 specifies immutable wallet denomination, integer minor units, balanced ledger postings, state transitions, integration database and locking strategy before implementation of schema/settlement changes.
