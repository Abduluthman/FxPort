# eSIM provider contract and pricing

FXP-021, 25 November 2026. One launch provider remains the goal. **The owner confirmed that no provider account exists yet and requested a recommendation.** eSIM Access is the recommended first technical integration, subject to commercial/account and approved test-environment confirmation. The implemented factory selects only disabled or explicit test-fixture modes; it cannot silently provision paid eSIMs.

## Provider decision and prerequisites

The eSIM Access documentation describes unique transaction IDs with request deduplication, asynchronous profile allocation, native USD prices scaled by 10,000, profile lookup and unused-profile cancellation. Its quick start requires account funding for testing. These features make it a useful provisional contract target; funded requests must not be mistaken for a free sandbox. [Official API](https://docs.esimaccess.com/), [unused-order refunds](https://esimaccess.com/docs/how-do-i-refund-an-unused-order/).

Airalo documents a no-charge simulated sandbox with account-mode controls. It is an alternative to evaluate if the owner already has an Airalo partnership, rather than a second integration to add to the launch scope. [Airalo sandbox](https://developers.partners.airalo.com/sandbox-mode-2114305m0).

Before real binding, confirm the chosen partner, account/environment, commercial agreement, available test credit/charges, catalog/coverage, credential storage, rate limits, idempotency and cancellation guarantees. Obtain authorized sandbox responses for actual activation/profile shape, missing-ID recovery, status finality, native cost/invoice data and refund behavior. Do not paste credentials in repository files or reports. Never enable funded calls merely to obtain test evidence.

The next owner action is to create the partner account through [the official site](https://esimaccess.com/), review its terms and confirm API/testing access. The provider says there is no minimum order quantity or monthly setup fee, but data plans and any testing orders still need commercial review; do not infer free provisioning. [Account/fee guidance](https://esimaccess.com/docs/do-i-need-to-sign-a-contract-and-a-moq-to-kickoff/). Before any funded test, agree on the specific bundle and charge limit. This batch did not create an account, accept terms, fund a balance or place an external order.

## Implemented adapter boundary

`esim_providers.Result` carries an outcome, immutable client reference, provider order/profile IDs, optional activation, native cost units/currency/exponent and a non-sensitive error code. Outcomes include ready, rejected, pending, unknown, not_found and cancelled. Transport failures and malformed/ambiguous responses become unknown, not success or confirmed failure. The explicitly test-only fixture adapter represents all outcomes and deduplicates creation by the original reference. Fixture activation addresses use example.invalid and cannot install service.

The provisional HTTP adapter implements catalog, order, profile query and cancellation contracts with a supplied transport, bounded requests, no redirects and generic errors. It is exercised with transport doubles and is **not selected for real traffic by configuration**. A successful creation request alone is pending; delivery requires a validated allocated profile and activation payload bound to the recorded provider order. Missing native cost evidence is reported separately; it does not fabricate an invoice. A cancellation error does not prove whether cancellation happened: query status, otherwise retain uncertainty. The adapter does not invent a query-by-client-reference capability where the contract only supplies an order-ID lookup.

On uncertain creation, recovery queries the original order. Only authoritative not_found plus an idempotent-create guarantee permits replay with the exact same reference. Missing provider IDs or unverified identity remain unknown for support review. Cancellation is not blindly repeated after an uncertain attempt; later lookup must establish its outcome. No unauthenticated eSIM webhook can mark delivery paid/ready; the current worker polls authoritative adapter status.

## Reviewed NGN pricing

Offers are operator-reviewed records, initially inactive. Admins explicitly choose a fixed all-inclusive NGN selling price and version, along with provider package, capacity, duration and native cost. The provisional target uses USD integer units with exponent four; those units are never posted as USD cents in the customer ledger. No runtime FX conversion or multi-currency customer feature is introduced. Provider catalog import normalizes metadata/cost only and cannot manufacture a selling price or activate a product.

Quotes bind the reviewed offer/version, NGN minor-unit price and immutable provider cost/package snapshot to an authenticated user for 15 minutes. Price/version/inactive changes invalidate unconsumed quotes. Once ordered, later catalog changes do not rewrite that order. Customer APIs disclose the NGN selling price; staff exception APIs show expected/observed native cost for reconciliation. There is no added FxPort wallet-funding fee.

Synthetic examples in fixtures/browser checks (including NGN 500 and USD-scaled 15000) are **test values, not commercial prices or live offers**. Provider-backed pricing, margins, taxes/fees and fulfillment terms require commercial review before activating a real catalog.

## Acceptance boundary

FXP-021's fixture contract and prerequisite documentation are complete locally. FXP-022's durable ordering/reservation acceptance is local and executable. FXP-023 through FXP-025 have substantial implemented and tested local workflows, but provider binding, provider-backed activation acceptance and external refund/cost reconciliation remain open until authorized account/environment evidence exists. FXP-024 specifically requires provider-backed sandbox activation; fixture payloads do not satisfy it. Keep those implementation-plan gates open rather than label simulations real delivery.
