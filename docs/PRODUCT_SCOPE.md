# FxPort first release product scope

Task: **FXP-001 — Define the first release contract**. Status: **Complete as a product definition; implementation remains open**. Baseline: 23 November 2026.

FxPort's first release lets Nigeria-based customers fund an NGN prepaid balance and buy real travel eSIM connectivity for themselves or someone else. The release is complete when account registration, identity review, funding, purchase, delivery and failure recovery work together under the acceptance criteria below.

This definition does not describe the current prototype as working or authorize deployment. The implementation backlog supplies the work required to satisfy it.

## Adopted decisions

| Decision | First release contract | Basis |
|---|---|---|
| Primary customers | Nigeria-based international travellers and Nigeria-based customers buying connectivity for themselves or others. | User selected both audiences. |
| Currency and funding | NGN wallet funding through Paystack. One NGN-denominated balance per customer; no user-facing currency conversion. | User confirmed the proposed first-release scope. |
| Connectivity | One real eSIM provider behind an adapter; select the supplier against the criteria below. | User confirmed one provider; supplier selection belongs to FXP-021. |
| Customer pricing | One all-inclusive NGN purchase price; FxPort adds no wallet-funding fee. Payment processing costs are borne by FxPort and included in business pricing calculations. | Pricing choice delegated by the user and adopted for the first release. |
| Interface | Responsive English-language web application using Flask, Jinja and the existing JavaScript interface. | Existing implementation plan. |
| Identity review | Manual KYC approval by an authorized administrator, required before funding or purchasing. Browsing plans and managing an account do not require approval. | Existing product flow, completed with rejection/resubmission states. |
| Launch rollout | Controlled sandbox/staging acceptance precedes any real-money launch. | Existing implementation gates. |

Nigeria-based describes the customer market, not a rule blocking customers once they travel overseas. eSIM destinations are a separate provider-backed catalog. The current prototype's three US plans are not the launch catalog.

## Included and excluded behavior

**Included:** account creation, verified email ownership, login/logout and recovery; identity submission/review/resubmission; NGN wallet visibility and Paystack funding; provider-backed catalog and quotes; wallet-funded eSIM orders; activation details and purchase history; transaction history/receipts; clear pending/failure states; safe recovery/refunds; administrator review, support and audit tools; operational reconciliation and recoverability.

**Excluded from this release:** FX trading or conversion for customers, remittances, person-to-person transfers, cash withdrawals, interest/rewards, subscriptions, multiple customer currencies, Stripe funding, multiple eSIM suppliers, physical SIM fulfillment, native mobile apps and a React/FastAPI/Express migration. Additional data top-ups, live usage tracking and direct recipient delivery are later features unless scope is explicitly amended.

Existing non-NGN records must remain preserved and accurately identified. Their balances cannot be silently relabelled or converted to fit launch restrictions. Legacy inconsistencies are reviewed through the migration/reconciliation work before affected accounts can transact.

## Roles and access

| Role | Allowed behavior | Boundary |
|---|---|---|
| Visitor | Read product/compatibility information, view available plans/prices, register and recover access. | No account, wallet, document or activation-data access. |
| Registered customer awaiting identity approval | Verify email, log in, submit/resubmit identity information, see review status and browse plans. | No funding or purchase until email ownership and KYC approval are satisfied. |
| Verified customer | Fund their NGN wallet, purchase plans, access their records and activation information, and request help/refund review. | Access to their own records only; no role or denomination changes. |
| Authorized administrator | Review KYC, manage permitted account details/status, investigate payments/orders, and execute defined audited recovery/refund actions. | No unrecorded balance edits, deletion of financial history or access outside explicitly authorized functions. |

Buying for someone else keeps the purchaser as account owner and payment/order owner. The purchaser can securely retrieve activation information and privately share it with the intended recipient. FxPort does not require a recipient account, collect recipient identity documents, or send messages to recipients in this release. Before purchase, the buyer confirms the intended device meets the selected plan's compatibility requirements. Installing a plan for someone else does not transfer ownership of the wallet or purchase record.

## Pricing and money rules

1. All customer prices, wallet balances, charges, reservations and refunds are explicitly denominated in NGN. Store money in integer kobo. Displaying a different currency symbol never changes the meaning of money.
2. A plan page and the purchase confirmation show the final NGN price before commitment. That total includes FxPort's service margin and any applicable configured components; no added FxPort service/checkout fee appears after confirmation.
3. FxPort adds no funding fee. For a verified NGN funding amount, successful settlement credits that full expected amount to the customer's wallet exactly once. The processor's deduction from merchant settlement is a business expense, not a reason to reduce the promised wallet credit.
4. Configure the payment account so processor fees are not automatically passed to the customer. FxPort cannot promise that an unrelated bank or issuer will impose no separate charge; do not make that claim in product copy.
5. A quote records the plan/version, final currency/price and expiry. A valid accepted quote is honored; an expired or unavailable quote requires explicit customer reconfirmation before reserving funds. Catalog price changes cannot rewrite previous purchases.
6. Treat provider billing cost, payment-processing cost, the cost of recovering failures/refunds and required margin as business pricing inputs. If the provider bills in another currency, its cost conversion is an internal pricing input, not a customer FX service. Record the cost basis needed for reconciliation.
7. Publish only plans whose price/cost basis has been approved. No pricing rules or fee rates are invented from prototype constants. Validate viability with the selected provider and actual Paystack account/channel settings before launch, including small and repeated wallet top-ups. A catalog with unapproved pricing remains unavailable for paid purchase.
8. Funding/purchase limits, quote duration and recovery escalation thresholds must be configurable, shown where relevant, and assigned reviewed values before staging acceptance. Exact values belong to the pricing and money-model tasks; leaving a required value unset must not enable a financial flow.

Paystack allows merchants to absorb processing fees or pass them to customers; FxPort chooses to absorb them for this release. Paystack's actual pricing depends on transaction context, so implementation must use verified account terms rather than a fixed rate assumed by this scope. See [Paystack's fee-bearing policy](https://support.paystack.com/en/articles/2130306) and [published pricing](https://paystack.com/pricing), checked 23 November 2026.

### Illustrative accounting behavior

These amounts illustrate behavior, not launch prices or limits.

| Event | Expected customer outcome |
|---|---|
| A verified NGN 5,000 top-up settles. | Wallet is credited NGN 5,000 once, regardless of the processor's separate merchant fee. |
| Wallet has NGN 8,000 and an NGN 5,000 order is accepted. | Reserve NGN 5,000; available balance becomes NGN 3,000 while provisioning is pending. |
| Provisioning succeeds. | Capture the reservation once; available balance remains NGN 3,000, with a linked successful order/transaction. |
| Provider confirms rejection before delivery. | Release the reservation once; available balance returns to NGN 8,000. |
| Provider response times out and delivery is unknown. | Show a pending/under-review order and its reserved amount; reconcile before creating another order, refunding or claiming activation. |

## Required journeys and acceptance scenarios

Each scenario below becomes an automated test, browser acceptance case or operator/provider sandbox check in the mapped backlog tasks. All are required unless a later approved scope revision replaces them. A successful HTML response or mocked happy path alone does not satisfy release acceptance.

### Accounts and identity

| ID | Observable acceptance criterion | Implementation tasks |
|---|---|---|
| ACC-01 | Valid registration creates one account and one NGN wallet and returns a clear email-verification/identity-review next step. A repeated request cannot create duplicate users/wallets. | FXP-015 |
| ACC-02 | Invalid identity fields, disallowed values, weak passwords and duplicate emails return actionable validation errors. Failure after document receipt leaves no partially usable account or orphaned temporary file. | FXP-015, FXP-017 |
| ACC-03 | Correct credentials authenticate; incorrect credentials do not. Logout and expiry end browser access as defined by the session policy; automated abuse triggers configured throttling. | FXP-016, FXP-019 |
| ACC-04 | Email verification and password recovery use expiring one-use tokens. Reuse/expiry is rejected. Sensitive changes invalidate sessions as specified and do not expose credentials. | FXP-016 |
| ACC-05 | Uploading supported identity content yields a pending submission with a recorded version. Disallowed, oversized or path-manipulating content is rejected without writing outside approved storage. | FXP-017, FXP-018 |
| ACC-06 | An administrator can retrieve the encrypted submission through an authorized audited endpoint and approve or reject it with a recorded reviewer/time and rejection reason. A customer or unauthorized administrator cannot fetch protected documents. | FXP-017, FXP-018 |
| ACC-07 | A rejected customer sees a usable reason, resubmits a corrected version and returns to pending review. Reviews remain linked to the version reviewed. API strings such as `"false"` are not accepted as approval Booleans. | FXP-009, FXP-018 |
| ACC-08 | An account without verified email or approved KYC cannot initiate funding or purchase, including by directly calling the API. An approved customer can proceed without being blocked merely for travelling abroad. | FXP-016, FXP-018 |

### Wallet and funding

| ID | Observable acceptance criterion | Implementation tasks |
|---|---|---|
| PAY-01 | An authenticated customer sees their own NGN available balance and any reserved amount. History uses each record's currency. Profile edits cannot change wallet denomination. | FXP-009, FXP-010, FXP-015 |
| PAY-02 | An allowed NGN funding request creates one pending payment and an authentic provider checkout session for the recorded amount/reference. Cancellation, invalid values and provider initialization failure do not credit the wallet. | FXP-007, FXP-013 |
| PAY-03 | Confirmed provider success matching the expected owner/payment, reference, gateway, amount and currency credits the intended wallet once. Another user's reference, mismatched amount/currency, invalid signature or failed outcome never credits a wallet. | FXP-007, FXP-013 |
| PAY-04 | Webhook-first, redirect-first, duplicate/reordered callbacks and concurrent settlement attempts all produce one financial result. Redirecting the browser alone cannot establish payment success; settlement still completes if the browser never returns. | FXP-013, FXP-014 |
| PAY-05 | A successful top-up shows the full promised wallet credit, the transaction reference/status, a notification and an accessible receipt. No FxPort funding fee is added or deducted. Missing provider confirmation shows pending, not success. | FXP-013, FXP-026 |
| PAY-06 | Disabled Stripe and unsupported currencies return a clear unavailable response with no balance change, paid record or misleading checkout. Historical non-NGN records remain accurately preserved. | FXP-008, FXP-011 |
| PAY-07 | Wallet amounts reconcile to ledger postings. Competing purchases cannot overspend; a rollback or crash cannot leave a half-posted credit/debit. A financial discrepancy appears in an operator exception queue. | FXP-012, FXP-014 |

Provider API success is not by itself evidence that a payment succeeded. Settlement must inspect the transaction outcome and expected amount; Paystack documents amounts in the currency's smallest denomination. See [Paystack payment verification](https://paystack.com/docs/v2/payments/online/verify-payments), checked 23 November 2026.

### Catalog purchase and activation

| ID | Observable acceptance criterion | Implementation tasks |
|---|---|---|
| ORD-01 | The catalog contains only approved provider-backed plans and shows destination/coverage, data allowance, validity and activation rules, relevant compatibility information and final NGN price. Unsupported destinations show an honest empty state. | FXP-021, FXP-024, FXP-026 |
| ORD-02 | Before confirmation, the buyer can review the intended plan/device requirements, price and delivery/refund conditions. Expired quotes, changed availability or insufficient funds stop purchase before provisioning. | FXP-021, FXP-022 |
| ORD-03 | Confirming a valid order creates a durable order and reservation once. Repeated clicks/retries cannot create multiple reservations or provider purchases for the same intent. | FXP-022, FXP-023 |
| ORD-04 | The order becomes ready only after the provider confirms delivery and usable activation details are stored. Its reservation is captured once. Dummy plan data never qualifies as delivery. | FXP-023, FXP-024 |
| ORD-05 | A network timeout or restart leaves a traceable pending/under-review order. Status reconciliation or an authorized operator resolves it without blindly provisioning again or prematurely refunding. | FXP-023, FXP-025 |
| ORD-06 | The purchaser can retrieve their activation information, installation instructions, order reference and status from history. Another account cannot access them. A purchase for someone else remains owned by the purchaser; no recipient account is required. | FXP-019, FXP-024 |
| ORD-07 | The interface distinguishes activation details being ready from installation or actual network activation. It claims installed/active only where provider evidence supports that status. Usage, expiry or remaining-data values are not invented. | FXP-024, FXP-026 |

### Failure refunds and support

| ID | Observable acceptance criterion | Implementation tasks |
|---|---|---|
| REC-01 | Confirmed non-delivery releases the reservation once. If an earlier completed internal debit requires compensation, one linked NGN wallet credit restores the correct amount. Repeated failure events cannot increase the balance twice. | FXP-023, FXP-025 |
| REC-02 | A refund request for a delivered/installed plan enters an auditable review flow governed by the disclosed provider-backed policy; the UI does not promise automatic refunds that the supplier cannot support. Unknown delivery is reconciled first. | FXP-021, FXP-025 |
| REC-03 | Reservation release, internal compensation and an external Paystack refund are distinct actions. A refunded external payment cannot leave both a spendable wallet credit and returned external funds. Multiple attempts cannot exceed the refundable remainder. | FXP-012, FXP-025 |
| REC-04 | An unspent top-up is not presented as freely withdrawable. An administrator can handle a justified reversal/refund to the original payment source after checking unsettled orders and unspent amounts; no arbitrary third-party payout is supported. | FXP-020, FXP-025 |
| REC-05 | The customer can identify an affected order/payment and request help through a published support route. Pending exceptions have a configured escalation threshold; an operator can locate and resolve them without editing balances directly. | FXP-014, FXP-025, FXP-028 |

### Administration and release operation

| ID | Observable acceptance criterion | Implementation tasks |
|---|---|---|
| OPS-01 | Administrators can list and inspect permitted users, submissions, payments and orders, edit defined profile fields and initiate supported review/recovery actions. Customer APIs reject admin actions. Admin-created accounts enter the same verification/identity requirements as self-registered accounts. | FXP-009, FXP-018, FXP-020 |
| OPS-02 | Account suspension/closure blocks new financial activity, preserves past financial references and handles outstanding balances/orders explicitly. It cannot orphan history or erase required audit records. | FXP-020 |
| OPS-03 | KYC reads/reviews and financial recovery/account actions record actor, target, time and outcome consistently. Notification retries do not repeat financial operations. | FXP-018, FXP-020, FXP-028 |
| OPS-04 | The principal customer/admin journeys work at mobile and desktop sizes, with labelled controls, keyboard operation, clear progress/errors and predictable session expiry. | FXP-019, FXP-026 |
| OPS-05 | A clean environment can install/start/test the application and upgrade supported populated schemas without losing records or silently changing currency. Financial concurrency tests run on the selected target database. | FXP-004, FXP-005, FXP-011, FXP-014, FXP-027 |
| OPS-06 | Staging uses external configuration, correct provider callbacks and debug disabled. Logs omit tokens, document content and activation secrets. An isolated restore proves the database, document and encryption-key recovery procedure. | FXP-006, FXP-027, FXP-028 |

## Choosing the single eSIM provider

This scope requires one supplier. FXP-021 recommends eSIM Access provisionally; no provider account or approved commercial/testing environment is established. See [ESIM_PROVIDER_CONTRACT.md](ESIM_PROVIDER_CONTRACT.md). The code's historical Airalo comments are not evidence of a working agreement or supported integration.

The supplier must satisfy the following criteria before its paid catalog is enabled:

- Supports the intended reseller use case, launch destination catalog and purchaser-to-recipient installation flow under documented terms.
- Supplies a catalog, exact plan terms, pricing/cost currency and usable activation details through documented APIs.
- Provides sandbox/test access or another agreed way to demonstrate provisioning/failure/recovery without charging live customer balances.
- Offers native idempotency or a demonstrably safe merchant-reference/status-query recovery path that prevents duplicate orders after timeouts.
- Lets FxPort distinguish confirmed success, confirmed failure and uncertain delivery, with documented installation/activation/expiry semantics.
- Defines billing/pre-funding requirements, refund/cancellation limits, service support and a process for reconciling supplier charges with customer orders.
- Allows the required activation details to be delivered privately to the buyer for installation by the intended recipient.

Catalog selection is an approved allowlist of provider-backed plans/destinations, not a promise of worldwide coverage. Choose the initial destinations and exact plans after checking availability and sustainable NGN pricing. If no supplier meets the criteria, real provisioning remains disabled and the product cannot pass release acceptance.

## Parameters to finalize in the implementation tasks

The first-release product scope is adopted. The following operational values are intentionally not fabricated here; each has an owner task and a release-blocking completion check.

| Parameter | Owner task | Required before |
|---|---|---|
| Funding/purchase limits, wallet/accounting invariants and target database | FXP-010 | Financial integration acceptance. |
| Actual supplier, initial destinations/plans, provider credentials and billing terms | FXP-021 | Real sandbox provisioning and paid catalog enablement. |
| NGN selling prices, approved cost/margin basis and quote duration | FXP-010, FXP-021 | Quote/purchase acceptance. |
| Accepted document policy, review rules and document retention handling | FXP-017, FXP-018, FXP-020 | KYC/account lifecycle acceptance. |
| Authenticated sender, recovery/session/throttle policy and support contact | FXP-016, FXP-028 | Account recovery and support acceptance. |
| Provider-backed refund rules and payment/order exception escalation thresholds | FXP-025, FXP-028 | Failure/refund acceptance. |
| Relevant Paystack account/channel terms, merchant-funded fees and enabled payment channels | FXP-013, FXP-029 | Funding sandbox/staging acceptance and launch pricing validation. |

## Release acceptance and FXP-001 completion

FXP-001 is complete when the audience, initial currency/provider scope, pricing policy, included/excluded behavior, provider-selection criteria and observable journey criteria are recorded. Those definition requirements are satisfied by this baseline; later parameter selection does not imply that features or provider integrations are implemented.

The application itself is ready for a release decision only when every acceptance scenario above passes in the appropriate local/integration/browser/provider-sandbox environment; uncertain financial cases are reconciled; required operational parameters have reviewed values; data-preserving migration and restoration are demonstrated; and the FXP-029 acceptance record names any remaining limitations. Mocked provider responses alone cannot prove actual eSIM delivery.

Any change to customer market, currencies, additional providers, fees or included financial services must update this scope and its mapped acceptance scenarios before it changes implementation priorities. Current execution status and remaining external acceptance gates are maintained in [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).
