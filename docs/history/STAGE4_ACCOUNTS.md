# FXP-015 through FXP-020 evidence

Historical implementation checkpoint. For current setup/status use [README](../../README.md), [the implementation plan](../IMPLEMENTATION_PLAN.md) and [staging acceptance](../STAGING_ACCEPTANCE.md).

Completed locally on 25 November 2026. Progress: **20 of 29 tasks complete; FXP-021 next**. This is a tested local account/identity milestone, not a deployment or external-delivery acceptance result.

| Task | Delivered |
|---|---|
| FXP-015 | Shared normalized email, password, identity and country rules; atomic account/wallet/document metadata; unique-key race handling; separate display currency; rollback cleanup and guarded abandoned-file recovery. |
| FXP-016 | HttpOnly/CSRF browser sessions, expiring one-use email/recovery challenges, persistent throttles, current-password checks, new-address proof, session invalidation and encrypted durable mail outbox/test adapter. |
| FXP-017 | Opaque encrypted storage, real PNG/JPEG/PDF validation and size/format bounds, safe authorized attachment reads, audit records, controlled missing/corrupt/key failures and a legacy-key transition plan. |
| FXP-018 | Versioned KYC evidence/snapshots, explicit pending/approved/rejected/resubmission states, attributed reasons/reviews, stale-version rejection and financial approval enforcement. |
| FXP-019 | Shared cookie/CSRF API helper, expired-session login flow, removal of browser bearer-token storage and unsafe API-to-HTML interpolation, safe account/admin/notification/history rendering. |
| FXP-020 | Suspend/reactivate/close state machine, outstanding-obligation checks, preserved accounts/financial/document/audit history, atomic audit/notification/outbox records and idempotent retries. |

## Verification

The full active suite reports **245 passed, zero expected failures, nine passing subtests**, and no unexpected failures/errors. The 52 new lifecycle cases cover invalid inputs, rollback, uniqueness, CSRF/cookies, expired/replayed/concurrent challenge consumption, session revocation, throttles, recovery and email changes, versioned KYC, unsafe/content-disguised/oversized uploads, legacy key recovery, document identifier collisions, closure obligations, retained history, late funds and notification retry. Original D013, D014 and D019 reproducers are now ordinary passing regressions; the defect registry is empty. This does not imply every possible defect has been found.

Existing money/concurrency/process-crash tests remain passing. Fresh and populated predecessor upgrades are tested, including original revision 2044dec08b37, direct historical-to-current head preservation and the account predecessor d01420261125. Normalized-email collisions abort without schema/revision/record loss. Current schema head: e02020261125. Original database: unchanged at 2044dec08b37.

JavaScript syntax checks pass. Playwright CLI against an isolated loopback app verified synthetic login, CSRF-protected display-preference saving without changing NGN funds, correct sensitive-form fields, safe malicious notification/transaction text, no executable injected nodes, no localStorage token, unreadable HttpOnly auth cookie, logout and the expired-session login redirect. The browser and temporary server were closed. The screenshot was visually inspected. These targeted checks do not replace the full mobile/accessibility/provider-backed browser journeys in FXP-026.

Existing runtime pins/artifacts remain fixed; pypdf 7.1.1 is added with a verified wheel SHA-256 and Pillow 13.0.0 is promoted to a direct input (already present transitively). Runtime/development locks and the manifest are updated; pip check passes. No global environment was changed.

## Preservation and rollout limits

Original database, all three encrypted documents, historical migration scripts and pre-batch scoped Git index remain hash-preserved. No original-data migration, real payment, external email, staging, commit, push or deployment occurred. New source requires a reviewed retained-data upgrade before use. Existing migration/key recovery instructions still apply.

Non-testing mail has no sender configured and stays queued; a reviewed external adapter with message-ID deduplication and sandbox acceptance is required before real email delivery. Legacy emails require ownership proof, and legacy KYC evidence is retained but requires a current attributable review rather than being silently grandfathered into new approvals. Key rotation remains a separate private recovery/re-encryption procedure. Documents are retained for review on closure, not automatically erased.

The selected single-host/local-storage SQLite financial target is unchanged. Real eSIM provisioning, external refunds/reconciliation, full browser acceptance, production deployment and operational recovery remain FXP-021 through FXP-029. Next: select and establish the eSIM provider contract and launch NGN pricing under FXP-021.
