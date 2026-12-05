# FXP-026 through FXP-029 local implementation evidence

Historical implementation checkpoint. For current setup/status use [README](../../README.md), [the implementation plan](../IMPLEMENTATION_PLAN.md) and [staging acceptance](../STAGING_ACCEPTANCE.md).

26 November 2026. **Local implementation checkpoint; release decision HOLD.** FXP-026–029 remain unchecked because the written gates require authentic provider, hosted staging, external mail, target monitoring and retained-data recovery evidence. The plan remains **22/29 complete**. FXP-023–025 also remain open despite implemented order/refund workflows.

## Delivered locally

- **FXP-026:** Consistent FxPort branding, a truthful first-release landing page, exact shared currency formatting, readable narrow-screen navigation/tables, visible keyboard focus/skip link, labelled notification controls with Escape dismissal, explicit expired-session guidance and retry states. Quotes allow a fresh review after a definitive invalid/expired/insufficient-funds result, retaining the original intent on uncertain failures. Orders explain reservation/pending/failure/refund states and keep private details unavailable until confirmed fixture delivery.
- **FXP-027:** Windows/Python hash-locked CI workflow with fixed official action commits, read-only permissions, synthetic fresh/populated migration coverage and bounded evidence artifacts. Waitress 3.0.2 entry point requires production configuration and local readiness; loopback/proxy/hostname/HTTPS/service templates are supplied. Provisional allowlisted Resend transport contract has durable message keys and a conservative replay cutoff; no external sender is bound or enabled.
- **FXP-028:** Restricted structured request/worker logs, request IDs and validated order/refund/payment correlation references, generic liveness/readiness probes, read-only attention/expired-lease/queue/reconciliation summaries and a service/worker/alert runbook. Authenticated encrypted snapshots collect a SQLite backup and referenced encrypted documents under the writer boundary. Restore refuses existing destinations, preserves evidence paths with explicit storage mappings, validates integrity/keys/digests and reports financial exceptions. Invalid restores remain quarantined; providers never start automatically.
- **FXP-029:** A controlled-staging matrix, recorded HOLD decision, promotion/rollback/reconciliation steps and an executable local JUnit evaluator that cannot approve release from synthetic evidence.

## Validation

Full final active-repository target: **318 passed, zero expected failures and nine passing subtests**, including 18 new operations/recovery/mail-contract cases. Final observed counts and preservation checks are exported in FxPort-FXP026-029-verification.json. The clean candidate run passed 317 tests before the additional concurrent-backup case; that case and the complete 18-case focused suite passed before application. The final active run includes all cases. Existing deprecation warnings remain visible.

The clean Windows x64 CPython 3.12 environment installed all reviewed hashes and passed dependency checking. Waitress is the only added runtime distribution: **29 runtime / six development-only**, with every prior package version/hash preserved. The existing project environment is not replaced: only the reviewed Waitress wheel is added, preserving every prior installed pin. New service environments must install the updated lock before using serve.py.

The actual Waitress subprocess started on loopback against a new migrated empty database, passed readiness, hostname rejection, HTTPS headers and landing-page checks, then stopped. This is local startup evidence, not hosted TLS/proxy/callback acceptance. The GitHub workflow was inspected and its equivalent installation/test steps run locally; no remote CI run, commit or push occurred.

Playwright CLI used synthetic identities, a synthetic PDF, loopback storage and blocked external providers. It verified registration, one-use email confirmation via a memory mailbox, admin rejection/reason, customer resubmission, admin approval, funding rejection, insufficient funds, duplicate signed payment callback credited once, order rejection/release, pending then lookup recovery, owner-only installation controls, mobile/desktop layouts, keyboard skip link/notification dismissal/table scrolling, offline retry and expired-session guidance. Screenshots were inspected; both temporary servers and the browser were closed. Browser network errors for deliberately rejected/aborted/expired requests were expected; the QA-control page also generated a favicon 404. No unexpected script exception was observed. This is not real installable eSIM delivery or a complete hosted browser matrix.

Synthetic recovery tests cover correct encrypted backup/restore with retained documents, mail and journal evidence; separate backup key; wrong key/authenticated invalid path rejection; missing document/key quarantine; source-root containment; and a concurrent writer held until snapshot completion, with the restored database showing the prior consistent balance. Logging checks reject query/header/exception-text leakage and preserve early authentication rejection behavior. Production tests verify correct hostname use, Secure cookies and rejection of an untrusted Host.

Original database, all retained encrypted uploads, prior migration scripts and the scoped index remain hash-preserved. No original migration/upgrade, credential rotation, real provider request, external email, account signup, funding, payment/refund, commit, push, service installation or deployment occurred. Current schema remains f02520261125; the original DB remains 2044dec08b37.

## Next acceptance work

1. Obtain the recommended eSIM Access account and approved testing access; bind and verify authentic catalog/order/status/activation/cancellation/cost evidence under an agreed funded-test limit when applicable. Complete Paystack sandbox settlement/refund acceptance.
2. Select/approve the email sender and staging host/domain, configure secrets privately, and verify real test verification/recovery delivery and target TLS/callbacks/workers/alerts. The prepared workflow requires a separately reviewed commit/push before a hosted run.
3. Rehearse the retained legacy database/document/key upgrade on a private restored copy, reconcile external obligations and verify backup recovery with separately recovered keys.
4. Finish the controlled-staging matrix and owner business/security/support readiness review. Reassess the release decision using authentic evidence; deployment remains a separate action.

Read [OPERATIONS.md](../OPERATIONS.md), [STAGING_ACCEPTANCE.md](../STAGING_ACCEPTANCE.md) and [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md).
