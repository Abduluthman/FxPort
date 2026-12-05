# External acceptance record template

Copy this template to the approved private evidence store for each scenario in [the staging matrix](../STAGING_ACCEPTANCE.md). Do not populate private results or raw captures inside this repository. This blank template is not executed evidence. See [Sequence 6 setup](../SEQUENCE_06_EXTERNAL_SETUP.md) for dependencies.

## Record identity

| Field | Value |
|---|---|
| Record ID / scenario ID | Pending |
| Sequence task / FXP / FXA references | Pending |
| Scenario and acceptance criterion | Pending |
| Status | NOT RUN |
| Evidence class | Pending: fixture / authentic provider test / hosted / retained-copy / business procedure |
| Operator / reviewer | Pending |
| Start and finish | Pending; ISO 8601 with UTC offset; WAT is +01:00 |
| Target account and host aliases | Pending; no secrets or personal identifiers |
| Provider mode / permissions / authorized budget | Pending; state if paid actions are possible |
| Source artifact SHA-256 and manifest location | Pending; HEAD alone is insufficient for a dirty working tree |
| Git revision, if applicable | Pending |
| Config revision / schema / runtime / OS / database target | Pending; no secret values |
| Dependencies and authorizations | Pending; link the actual scope/charge limit where relevant |

## Before execution

- [ ] Exact source/configuration and target identity are established.
- [ ] Test accounts, approved recipients and synthetic identities/documents are identified privately.
- [ ] Storage is isolated from retained production/original data; retained-copy tests have a separate approved private scope.
- [ ] Required dependencies are accepted; test actions and any paid limits are authorized.
- [ ] Expected results and failure/recovery criteria are written before the test.
- [ ] Evidence storage/access and operator/reviewer are assigned.

Do not tick a prerequisite because a fixture, prepared workflow or environment flag exists. An unavailable or unsupported scenario remains BLOCKED with an explicit next action.

## Execution and results

| Step | Action / controlled fault | Expected result | Observed result | Evidence ID | Status |
|---|---|---|---|---|---|
| 1 | Pending | Pending | Not run | Pending | NOT RUN |

Record retries and failed attempts as separate rows or linked records. For provider timeout/process death, include whether the provider accepted the original request, which identifier survived, what authoritative lookup returned and why any replay was safe. A successful HTTP response alone does not demonstrate final delivery, refund or inbox receipt.

## Accounting and identity checks, where applicable

| Check | Expected / actual / evidence |
|---|---|
| Original payment/order/refund reference alias and provider identity match | Pending |
| Exact expected and observed amount, currency and exponent | Pending |
| Before/after available and reserved balance in integer minor units | Pending |
| Journal operation/posting identity and reconciliation | Pending |
| Retry/reordered event produces no duplicate order, credit or refund | Pending |
| Provider completion versus pending/unknown state | Pending |
| Native supplier cost versus customer NGN price kept separate | Pending |
| Purchaser access, other-user denial and authorized admin boundaries | Pending |

Mark a check N/A only with a reason and reviewer agreement. Keep raw references, activation payloads, documents, card data and challenge links in restricted evidence; use non-sensitive aliases here.

## Evidence index

| Evidence ID | Restricted-store reference | SHA-256, if a file | Collected at / collector | Redaction / access notes |
|---|---|---|---|---|
| Pending | Pending | Pending | Pending | Pending |

Do not embed API keys, secrets, passwords, usable verification/reset links, identity documents, raw personal provider responses or eSIM installation credentials. File hashes detect changes; they do not independently establish authenticity or correctness. A reviewer must inspect the relevant private evidence.

## Review and follow-up

| Field | Decision |
|---|---|
| Observed result meets criterion? | Pending |
| Open defects / unsupported scenarios | Pending |
| Residual risk / proposed exception and approver | Pending; do not silently waive a required gate |
| Cleanup / stopped workers / test-resource disposition | Pending; retained records are preserved |
| Next action / responsible person / dependency | Pending |
| Reviewer / review date / supporting evidence IDs | Pending |
| Gate status after review | Pending; one scenario pass does not close the whole gate |
| Release decision | HOLD pending complete cross-gate review and a separate decision |

A completed record is evidence for the named scenario only. It does not deploy FxPort, enable live keys, approve legal notices or authorize retained-data promotion.
