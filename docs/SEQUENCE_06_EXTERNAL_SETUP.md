# Sequence 6: external setup and acceptance

5 December 2026. **Status: preparation documented; external implementation and acceptance pending. Release: HOLD.** This is remediation sequence 6, separate from stage 6 of the original FXP implementation plan.

The owner confirmed on this date that there is no eSIM provider account, Paystack test account, external email service or staging host available. This guide turns those dependencies into executable tasks. It does not record account creation, commercial agreement, deployment, mailbox delivery or provider acceptance as complete. FXP-023–029 remain unchecked; the implementation plan remains 22/29 complete locally.

## What is ready and what still needs building

| Area | Available locally | Work still required |
|---|---|---|
| Paystack funding | Initialization, verification, signed callbacks, exact NGN settlement and duplicate protection | Owner test account, controlled target/callback configuration and authentic test-mode evidence |
| eSIM delivery | Durable orders/jobs, reservation/capture/release, private activation screens and provisional eSIM Access HTTP adapter | Account and terms, authorized test access, real factory binding, accepted response contracts and provider-backed delivery/recovery |
| Refunds | Linked wallet compensation, durable external-refund workflow and provisional Paystack adapter | Confirm real reference/deduplication/finality contracts, bind transport and demonstrate actual test-mode outcomes |
| Account mail | Encrypted outbox, stable delivery identity and provisional Resend adapter | Sender/domain and approved recipients, real transport binding and inbox/recovery evidence |
| Hosting and CI | Windows workflow, Waitress entry, proxy/service templates and synthetic browser runner | Reviewable source candidate, hosted CI, selected single-host target, HTTPS, supervision and alerts |
| Customer information | Pre-release notices, owner-provided contacts/hours and versioned fixture conditions | Reviewed privacy/retention/support procedures and real supplier conditions/pricing |
| Retained data | Private recovery baseline and synthetic upgrade/restore checks | Separate retained-copy rehearsal with recovered original keys and a reviewed migration report |

Account creation alone does not complete the missing transport bindings. Current factory configuration accepts only `disabled` or test-only `fixture` for eSIM/refunds; no real mail mode is implemented. Do not invent `ESIM_PROVIDER_MODE=esimaccess`, `REFUND_PROVIDER_MODE=paystack` or a `MAIL_ENABLED` flag and expect integration to work. Paystack accepts externally supplied keys when enabled and blocks live keys, but flags alone do not establish test-account identity or launch acceptance. See [CONFIGURATION.md](CONFIGURATION.md).

## Owner setup checklist

These are owner actions, followed by engineering work. Keep account identifiers and credentials in the chosen private secret store. Share readiness and access arrangements with the developer, never secret values in chat, source or screenshots.

| Item | Action | Ready when | Current state |
|---|---|---|---|
| Business domain and DNS | Confirm control of fxport.com and who can manage DNS; select a staging subdomain | Owner can make reviewed DNS changes and identify the domain administrator | Unverified; published email addresses do not prove domain control |
| eSIM partner | Create/review an [eSIM Access account](https://esimaccess.com/) and confirm API access, testing environment, charges, coverage and cancellation terms | Partner confirms test capabilities, account permissions and whether orders consume paid credit | Not available |
| Payments | Create a [Paystack account](https://dashboard.paystack.com/) and obtain test-mode access | Operator can distinguish test/live dashboards and privately supply a test secret for the isolated target | Not available |
| Transactional email | Use [Resend](https://resend.com/) as the provisional first implementation target, subject to owner approval; verify sender-domain control and choose test recipients | Sender is verified, scoped API access is stored privately and recipient consent is recorded | Not available; service choice not final |
| Support mailboxes | Provision/confirm info@fxport.com, support@fxport.com, billing@fxport.com and sales@fxport.com | Each address receives mail and has an assigned monitored queue/operator | Addresses supplied; delivery and staffing unverified |
| Staging host | Select one Windows x64 host with CPython 3.12, local persistent SQLite/document storage and an HTTPS hostname | Owner approves host/budget and an operator can configure restricted service/proxy/backup access | Not available; no hosting vendor selected |
| Source and CI access | Identify the private repository/CI owner and artifact access rules | Sanitized source candidate can be reviewed and submitted to hosted CI | Hosted run pending; source publication not authorized by this guide |
| Policy review | Identify the owner and qualified reviewer for privacy, retention, supplier terms and customer support | Named reviewers can approve actual procedures and public statements | Pending |

Resend is a transactional sender; configuring it does not create the four customer-support inboxes. Choose/provision an inbox service separately if needed. Domain ownership, mailbox access and API access are separate checks.

eSIM Access remains the provisional single-provider recommendation already recorded in [ESIM_PROVIDER_CONTRACT.md](ESIM_PROVIDER_CONTRACT.md). Its [account/fee guidance](https://esimaccess.com/docs/do-i-need-to-sign-a-contract-and-a-moq-to-kickoff/) does not establish that ordering data plans is free. Obtain written testing/charge confirmation before any order. No second supplier, customer FX service or extra payment gateway is added to first-release scope.

## Ordered action items

All items below are pending. An evidence record is required for each acceptance scenario; use [the record template](templates/EXTERNAL_ACCEPTANCE_RECORD.md). Independent owner account setup can proceed in parallel. Integration checks must use a new isolated staging dataset; retained-data rehearsal is a separate private activity.

| ID | Deliverable and responsible role | Depends on | Completion evidence |
|---|---|---|---|
| S6-01 | Owner establishes the accounts, domain access, operators and test-cost limits above | Owner action | Private readiness inventory; environment and account aliases; no secrets |
| S6-02 | Developer reviews provider/mail contracts and implements explicitly restricted staging transport bindings | Relevant S6-01 account; authorized contract access | Reviewed source changes, negative configuration tests, bounded transport tests and secret-safe errors; live traffic remains blocked |
| S6-03 | Developer/operator verifies a clean hosted build and isolated HTTPS staging target | Source review, S6-01 host/CI access | Hosted run/artifact ID, exact source fingerprint, TLS/Host/cookie/proxy checks, fresh synthetic schema and explicit storage isolation |
| S6-04 | Developer/operator verifies real account-mail submission, inbox delivery and recovery | S6-02 mail binding; S6-03 HTTPS | Verification/reset/change-email evidence, expiry/one-use checks and acknowledgment-loss recovery without duplicate delivery |
| S6-05 | Developer/operator verifies Paystack test funding and external-refund outcomes | S6-03; S6-04 customer setup; S6-02 refund binding | Exact owner/amount/currency, delayed/duplicate callback, timeout/restart and refund finality evidence; balanced local journals |
| S6-06 | Owner/reviewer approves actual supplier conditions, plan prices and customer procedures | S6-01 supplier/business facts | Versioned commercial offer worksheet, published terms and reviewed privacy/support procedures described below |
| S6-07 | Developer/operator verifies authentic eSIM ordering, delivery, cancellation and uncertainty recovery | S6-02 eSIM binding; S6-03; S6-06; explicit test-order authorization | Original provider/order IDs, one reservation/capture, private activation, native-cost and cancellation evidence; no duplicate creation |
| S6-08 | Operator/developer verifies supervision, alerts and private retained-copy recovery | S6-03; separate recovered original keys and approved rehearsal scope | Restart/heartbeat/alert drills and retained-copy upgrade/decryption/reconciliation report; original retained data untouched |
| S6-09 | Operator/developer runs complete customer/admin staging journeys | S6-04–08 | Browser/mobile/keyboard/session/CSP matrix against the accepted external integrations, with failures resolved |
| S6-10 | Owner/reviewers assess the concrete release candidate | S6-01–09 | Evidence index, known exceptions, financial reconciliation, rollout/rollback ownership and separate release decision |

S6-02 through S6-09 involve future implementation and execution, not completed work in this documentation update. A blocked dependency stays pending; it must not be replaced by a fixture result. Hosted CI can proceed without an eSIM account once the source/CI prerequisites are ready. Do not run browser/load checks concurrently with the financial race/crash suite.

## Integration acceptance details

### Contract review and transport bindings: S6-02

Compare the provisional adapters with the account's current official API, authorized captured responses and commercial permissions. Confirm request IDs, response identity, pagination, finality, costs, timeout semantics and rate limits. Add regression tests using sanitized captures and the existing default network guards before wiring real transports. Keep remote calls outside serialized money transactions and use bounded timeouts with redirects rejected.

For eSIM Access, verify reference deduplication and how to recover an order whose response/identifier was lost. The current adapter cannot look up a missing provider order ID by client reference; an uncertain creation with a missing ID remains unresolved until authoritative lookup/support evidence exists. Do not assume a fresh create is safe. Confirm actual activation/profile/package shapes and whether cancellation is final or only requested.

Before S6-07, record the exact test bundle, account, allowed number of orders and maximum total charge, and obtain authorization for that concrete test. Keep funded provisioning unavailable until those limits can be enforced by the staging setup. Test one accepted order through private activation and then the separately approved cancellation/recovery cases; an unplanned replacement order is not a recovery strategy. No test budget or paid action is authorized by the present account-setup checklist.

For Paystack refunds, confirm exact original-transaction identity, caller refund-reference behavior, lookup completeness, repeated-create semantics and terminal states using the account's supported test scenarios. The provisional adapter's `idempotent_create=True` must be justified by accepted evidence before binding; an empty lookup alone does not establish that a timed-out request never succeeded. HTTP success or a queued refund is not completed cash movement. The [official refund API](https://paystack.com/docs/api/refund/) documents caller references and refund statuses; those contracts still need account-backed acceptance.

For Resend, bind the existing durable delivery identity and immutable message payload to the actual HTTP transport with an explicit approved recipient set. The [documented idempotency window is 24 hours](https://resend.com/docs/dashboard/emails/idempotency-keys); the current adapter stops uncertain replay after 23 hours. Demonstrate that behavior and an operator recovery route for older messages. A provider submission ID is not inbox delivery. Real sender bindings must remain separate from test-memory mailboxes.

### Clean staging and hosted CI: S6-03

Use the supported single-host Windows/local-storage architecture in [OPERATIONS.md](OPERATIONS.md). Select a staging hostname only after domain control is confirmed. No hostname in an example is provisioned. Create new staging storage and new staging keys; never point the staging service at `instance/fxport.db`, retained uploads or a private recovery copy. Retained-copy rehearsal needs its original keys, handled separately.

Before any push or hosted artifact upload, follow [SOURCE_HYGIENE.md](SOURCE_HYGIENE.md): historical Git objects and raw deleted lines can contain sensitive data even when the working tree is clean. Preserve the existing staged index. A reviewed source-publication action is separate from this guide.

Run the existing workflow on an exact reviewed source candidate. This working tree contains uncommitted changes, so recording only its Git HEAD is insufficient: record the reviewed artifact/source-manifest SHA-256 as well. Retain clean-install, fresh/populated migrations, strict pytest, both CSP browser modes and dependency/source checks. Failed attempts remain part of the evidence. Local worker startup has shown intermittent deadline failures; preserve phase traces and original 20/25/30-second assertions rather than lengthening limits to obtain a pass.

Check actual TLS, trusted Host, Secure/HttpOnly/SameSite cookies, CSRF/origin rejection, nonce CSP and private attachment policy through the configured proxy. Prevent public access to the loopback application port. Verify provider callbacks using the route registered in source: Paystack webhook `/api/payments/paystack/webhook`; the funding return currently uses `/fund-wallet?reference=...`. Reconfirm these paths against the reviewed source before configuring the dashboard. Neither a browser return nor an unsigned callback proves settlement. Do not add access logs containing challenge links, activation credentials or sensitive query values.

### Email and support: S6-04

Follow [Resend's verified-domain setup](https://resend.com/docs/dashboard/domains/introduction) for the sender domain under the owner's DNS control. Obtain the required DNS records from that account and verify their status; do not invent records in source. Approve a small explicit test-recipient set before sending.

Test registration confirmation, password recovery and email change end to end. Check the HTTPS link origin, private link handling, one-use/expiry, resend behavior, delayed delivery and send-acknowledgment loss with the original durable ID. Demonstrate both a rejected recipient and an unavailable sender without leaking tokens or losing queued messages. Keep passwords, reset links, activation strings and identity documents out of evidence summaries.

Separately test incoming mail to each published mailbox, including a locked-out customer, billing issue and privacy request. Assign a case owner and escalation route. Owner-provided facts remain: FxPort, Nigeria, Monday–Friday 9 a.m.–5 p.m. WAT and a 48-hour response target. Before publishing stronger promises, confirm whether 48 hours means elapsed or business hours, holiday handling and escalation coverage. No guaranteed resolution time has been supplied. See [CUSTOMER_OPERATIONS.md](CUSTOMER_OPERATIONS.md).

### Paystack test acceptance: S6-05

Use test-mode credentials in private configuration and the [official test-payment scenarios](https://paystack.com/docs/payments/test-payments/). Do not use real cards, live credentials or real customer balances for these checks. Configure and inspect the actual signed callback using [the webhook contract](https://paystack.com/docs/payments/webhooks/).

Cover success, provider failure, abandoned return, wrong owner, wrong amount/currency, duplicate/delayed callback, invalid signature, verification timeout and process restart. Compare the original provider reference, exact expected NGN minor units, one customer credit and balanced postings. Repeat/reorder accepted events and show no duplicate credit.

For refunds, demonstrate pending/processed/failure/uncertainty, same-reference retries, partial/full limits and native provider receipt identity. Separate reservation release, wallet compensation and original-source payment refund in the evidence. If a scenario is unsupported in the provider's test environment, record that limitation and seek an approved alternative; never substitute a simulated success or silently perform a live transaction.

### Commercial offer and customer procedures: S6-06

Keep fixed, all-inclusive NGN selling prices as the first-release policy. No automatic customer currency conversion or extra FxPort wallet-funding fee is introduced. Supplier/native costs and an operator-reviewed internal pricing rate are inputs to price review, not customer wallet currencies. Actual prices cannot be approved before authentic supplier costs and charges are known.

Complete one worksheet per initial offer:

| Field | Required decision/evidence |
|---|---|
| Offer identity | Supplier/account alias, package code, countries/networks, data allowance and validity |
| Native cost | Exact integer units, currency/exponent, source timestamp and supplier evidence; preserve USD exponent-four units where applicable |
| Internal cost review | Reviewed procurement rate, supplier/payment charges, tax treatment, support/refund allowance and margin; record reviewer and effective date |
| Customer price | One fixed NGN minor-unit amount, total payable and offer version; no hidden later fee |
| Validity and compatibility | Activation/validity trigger, installation restrictions, compatible/unlocked devices, coverage and fair-use limitations |
| Delivery and refunds | Expected delivery, uncertainty/support route and installed/uninstalled cancellation/refund eligibility backed by supplier terms |
| Approval | Owner/reviewer, date, evidence reference, terms version and catalog activation decision |

The current customer-terms resolver accepts fixture conditions only. Implement/review the real versioned terms source and bind it to commercial quotes/orders before activating real offers. Do not reuse fixture terms, invent supplier conditions or label synthetic prices commercial. Preserve accepted orders and original-key retries when prices change.

For privacy, the supplied name FxPort is owner-provided, not verification of corporate registration. Obtain the registered/controller address and reviewed purposes, lawful bases, processors/transfers, identity/financial/backup retention, request verification and complaints procedure. Do not invent legal retention periods. The app currently retains history/documents on closure and has no scheduled purge. Implement any approved retention procedure separately and rehearse it before publishing a deletion promise. The production privacy guard must stay closed until a truthful reviewed notice and its procedures exist.

### Operations and retained-copy rehearsal: S6-08

Assign a service owner, worker scheduler owner, alert destination and backup/key-recovery custodian. Demonstrate restricted service identity, restart supervision, no overlapping mail jobs, missed-heartbeat/overdue-work alerts, actual notification receipt and read-only financial reconciliation. A health endpoint or disabled worker returning success does not prove delivery or monitoring.

Use [RECOVERY_BASELINE.md](RECOVERY_BASELINE.md) and [FINANCIAL_MIGRATIONS.md](FINANCIAL_MIGRATIONS.md) for a separately authorized private restored-copy rehearsal. The original database remains `2044dec08b37`; the new schema head is `g03020261204`. Do not start current models or run current-schema backup commands against the original old-schema database. Recover original keys, verify source/restore fingerprints, rehearse forward migration on the copy, compare preserved records/references/documents and reconcile exact balances/journals. Document ambiguities rather than fabricating repairs. Retain original uploads and all historical revisions.

Keep backup encryption keys separate from document keys and backups. Demonstrate decryption using independently recovered keys, failed-restore quarantine and storage-origin mapping. Agree explicit recovery-point and recovery-time targets, measure the drill and record any gap. Synthetic restore tests do not satisfy this retained-data exercise. Promotion/rollback and external-event reconciliation remain separate reviewed actions.

## Evidence and release decision: S6-09–10

Use [STAGING_ACCEPTANCE.md](STAGING_ACCEPTANCE.md) as the required scenario matrix and [the acceptance record template](templates/EXTERNAL_ACCEPTANCE_RECORD.md) for each executed scenario. Keep raw provider payloads, inbox contents and private recovery evidence in restricted storage. Source documentation should contain only sanitized record IDs, outcomes and evidence references. Hashes detect later changes; they do not prove a claim, authenticate its author or replace reviewer verification.

Every record needs the exact source artifact fingerprint, environment/account aliases, timestamp, operator, expected/actual result, original-reference alias, relevant accounting checks and reviewer. Mark a case `NOT RUN`, `BLOCKED`, `FAIL` or `PASS` truthfully. Distinguish fixture evidence from authentic provider evidence. Record failed attempts and follow-up actions; do not overwrite them with a later pass.

Before release, exercise customer registration through real test activation, KYC rejection/resubmission, funding failures/duplicates, insufficient funds, delayed/uncertain delivery, cancellation/refunds, owner/admin privacy, keyboard/mobile navigation and real session expiry. Verify CSP through the actual target proxy, plus support and privacy drills. Use only approved synthetic identities/documents on staging; no general public identity collection is authorized by this guide.

The release review must cover FXA-004–007 and FXP-023–029, credential/key transition, unresolved financial exceptions, external contracts, operator coverage, retained recovery and rollout/rollback responsibilities. `tools/acceptance_report.py` evaluates local JUnit evidence only and always returns HOLD; this guide does not change that tool or create an automatic deployment approval.

## Next practical handoff

The owner can start S6-01 by establishing eSIM Access API/testing access, Paystack test mode, a reviewed sender service and domain/host access. Return only which items are ready, any provider testing restrictions and the approved non-secret staging hostname. Engineering then starts S6-02 for the available service, with the corresponding account-backed acceptance steps. No credential, account creation, funded order, real mail, retained-data migration or deployment was performed for this documentation update.
