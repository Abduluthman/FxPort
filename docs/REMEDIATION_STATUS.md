# Post-overhaul remediation status

Updated 5 December 2026. Original audit: 3 December 2026. The audit remains historical evidence. The FXP implementation plan and its external launch gates are separate; release remains HOLD.

## Sequence 1

Completed locally: reviewed dependency fixes, isolated hash-locked installation, Windows/NTFS device-path regression, cross-version synthetic Fernet compatibility, startup diagnostics and full regression verification. See [the sequence record](history/REMEDIATION_01_2026-12-04.md). Hosted CI, actual retained-data migration/key recovery and deployed acceptance remain separate release work.

The critical financial race/crash assertions and their 20/25/30-second limits are unchanged. No accounting fix, key rotation or original-data upgrade was performed.

## Sequence 2

Completed locally: purchase-intent recovery across cards, tabs and reloads; bounded requests; stable account-link confirmation; preservation of delayed profile edits; independent notification keyboard handling; and session warning with in-place reauthentication. See [the sequence record](history/REMEDIATION_02_2026-12-04.md). No submitted write is replayed automatically.

## Sequence 3

Implemented locally, with external policy/operational acceptance still open: public privacy and purchase-information pages, pre-upload disclosure, production collection guard, versioned fixture terms preserved in quotes/orders, and owner-checked reference-aware support drafts. Owner supplied Nigeria and the public email addresses. Registered business address, approved retention/rights procedures, supplier terms, demonstrated support staffing and mailbox/escalation drills remain outstanding. See [the sequence record](history/REMEDIATION_03_2026-12-04.md) and [customer operations](CUSTOMER_OPERATIONS.md). The owner also supplied FxPort as the business name, 9 a.m.–5 p.m. WAT support hours and a 48-hour response target; service days are Monday–Friday, confirmed by the owner. No P1 finding is closed merely by adding pages.

## Sequence 4

Implemented and verified locally: exact reserved balances and freshness controls, removal of the inactive currency selector, public read-only plan browsing, bounded/deduplicated identity uploads, bounded durable throttles, offline common-password screening and paginated customer financial history. See [the sequence record](history/REMEDIATION_04_2026-12-04.md) and [resource controls](RESOURCE_CONTROLS.md). FXA-021 remains partial until admin/notification lists and scale/index acceptance are completed in sequence 5. No historical records were purged or migrated.

## Sequence 5

Implemented locally: complete admin/notification cursor lists and exact filters, aggregate unread counts, additive read indexes, distinct named admin table regions, maintained synthetic browser journeys and sequential CI steps, and tested nonce-based CSP enforcement. See [the sequence record](history/REMEDIATION_05_2026-12-05.md) and [browser/read-path operations](BROWSER_SECURITY.md). Hosted CI and deployed/provider/native-AT acceptance remain open; the original data has not been upgraded to the new index head.

## Sequence 6

External setup is pending. On 5 December 2026 the owner confirmed that no eSIM provider account, Paystack test account, external email service or staging host is available and requested the necessary documentation. The [setup and execution guide](SEQUENCE_06_EXTERNAL_SETUP.md) defines owner prerequisites, ten ordered action items, missing transport bindings, commercial/privacy/support decisions and acceptance evidence. A [blank acceptance record](templates/EXTERNAL_ACCEPTANCE_RECORD.md) supports future private evidence collection. This documentation completes preparation only: no external scenario has run, FXA-004–007 and FXP-023–029 external gates remain open, and release remains HOLD. See [the sequence checkpoint](history/REMEDIATION_06_2026-12-05.md).

## Finding ledger

| Finding | Priority | Status | Scope |
|---|---|---|---|
| FXA-001 | P2 | Addressed locally in sequence 1 | Critical resilience verification is sensitive to audit-host execution conditions |
| FXA-002 | P1 | Addressed locally in sequence 1 | Affected Windows static-serving dependency remains pinned |
| FXA-003 | P1 | Addressed locally in sequence 2 | Other plans remain actionable while a purchase is uncertain |
| FXA-004 | P1 | Implemented locally; external acceptance open | Identity collection lacks a published privacy and retention explanation |
| FXA-005 | P1 | Implemented locally; external acceptance open | Purchase review omits activation, coverage and delivery/refund terms |
| FXA-006 | P1 | Implemented locally; external acceptance open | Order/payment support is referenced but no published support route exists |
| FXA-007 | P1 | Open; setup documented, external prerequisites pending | Authentic provider, payment, mail and hosted acceptance gates remain open |
| FXA-008 | P2 | Addressed locally in sequence 1 | Cryptography pin has multiple current advisory matches |
| FXA-009 | P2 | Addressed locally in sequence 2 | No bounded application wait for stalled requests |
| FXA-010 | P2 | Addressed locally in sequence 2 | Repeated account confirmation overwrites success with token error |
| FXA-011 | P2 | Addressed locally in sequence 2 | Same-document account recovery link is not initialized |
| FXA-012 | P2 | Addressed locally in sequence 2 | Late profile responses discard edits typed during loading |
| FXA-013 | P2 | Addressed locally in sequence 2 | Notification outage prevents later Escape dismissal |
| FXA-014 | P2 | Addressed locally in sequence 4 | Reserved wallet funds are not visible to the customer |
| FXA-015 | P2 | Addressed locally in sequence 4 | Financial snapshots lack freshness cues or direct refresh |
| FXA-016 | P2 | Addressed locally in sequence 4 | Display currency preference has no implemented display effect |
| FXA-017 | P2 | Addressed locally in sequence 4 | Visitors cannot inspect the plan catalog before registration |
| FXA-018 | P2 | Addressed locally in sequence 4 | Authenticated identity uploads have no rate or storage quota |
| FXA-019 | P2 | Addressed locally in sequence 4 | Rejected login attempts continue growing the durable throttle table |
| FXA-020 | P2 | Addressed locally in sequence 4 | Only three example passwords are screened as common passwords |
| FXA-021 | P2 | Addressed locally in sequence 5 | Core record lists are unbounded and dashboard loads complete history |
| FXA-022 | P2 | Addressed locally in sequence 5 | Browser interaction checks are not part of the source-controlled regression pipeline |
| FXA-023 | P3 | Addressed locally in sequence 5 | HTML lacks a Content Security Policy |
| FXA-024 | P3 | Addressed locally in sequence 5 | Admin scroll regions share an indistinguishable landmark name |
| FXA-025 | P2 | Addressed locally in sequence 2 | Session loss drops the active task without a warning or return destination |
| FXA-026 | P4 | Optional enhancement; not started | Cold landing payload increased; optimise fonts without losing the identity |
| FXA-027 | P4 | Optional enhancement; not started | Clarify whether unaccepted quotes survive catalog repricing |

Current sequence: 6 — setup documentation prepared; authentic integrations, commercial pricing/terms, hosted operations and retained-data recovery acceptance remain pending external prerequisites. This requires real external accounts and owner-approved business/policy decisions; no live transaction, migration or deployment is authorized merely by these local checks. Optional sequence 7 enhancements remain separate.
