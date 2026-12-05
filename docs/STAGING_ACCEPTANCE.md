# First-release acceptance and decision

26 November 2026. **Decision: HOLD. No deployment or live-money release is approved by local tests.** FXP-026–029 have local implementation/evidence work; their full written acceptance remains open. The checklist remains 22/29 complete because FXP-023–025 also require authentic provider acceptance.

## Sequence 6 setup checkpoint

5 December 2026: the owner confirmed that no eSIM provider account, Paystack test account, email delivery service or staging host is available. Start with [the ordered external-setup guide](SEQUENCE_06_EXTERNAL_SETUP.md). Capture future results privately using [the acceptance record template](templates/EXTERNAL_ACCEPTANCE_RECORD.md). All external scenarios below remain pending; a blank template, account creation or local test result does not satisfy them. Current local regression evidence is recorded in [remediation sequence 5](history/REMEDIATION_05_2026-12-05.md).

## Local evidence prepared

- Clean Windows x64 CPython 3.12 installation with hash-locked dependencies, including Waitress 3.0.2; prior locked packages retained.
- Regression coverage of account ownership/KYC, cookie/CSRF/revocation, duplicate settlement, integer money/concurrency, durable order/refund recovery, fresh/populated migrations, encrypted restore and private logs. Exact final run counts are recorded in history/STAGE6_RELEASE.md and exported verification evidence.
- Playwright CLI on a synthetic loopback app exercises registration/email confirmation, administrator KYC rejection/resubmission/approval, funding rejection, duplicate signed settlement, insufficient funds, order rejection/reservation release, pending/recovery and private fixture activation. Mobile and keyboard/session checks are recorded separately; none is real provider-backed activation.
- Actual Waitress startup on loopback with a new empty migrated database, readiness, HTTPS headers, hostname rejection and landing-page response. The child server is stopped after the check. This is not target-host TLS acceptance.
- Encrypted snapshot/restore tests use only synthetic records/documents and separately generated keys. They check protected paths, wrong-key/tamper rejection and quarantine of failed decryption. No original database/upload/key was migrated or restored by this batch.
- A Windows GitHub Actions workflow is prepared with fixed action commits, read-only permissions, hashed installation and synthetic-only test artifacts. No remote workflow ran: nothing was committed/pushed/published.

## Required controlled staging matrix

Record date, operator, exact source revision/artifact hash, host/OS/runtime/database target, masked account/environment identifiers, configuration revision and evidence locations for every scenario. Keep secrets, documents and activation details in private evidence. Use original references for recovery; never include usable credentials in an acceptance report.

| Area | Required result | Current boundary |
|---|---|---|
| Clean install / CI | Clean install, fresh/populated upgrade and complete suite on hosted CI | Local clean install and workflow prepared; hosted run pending |
| Identity and mail | Real test verification/recovery links, one-use/expiry, current KYC review/resubmission | Synthetic browser/API accepted; external sender/delivery pending |
| Funding | Authorized Paystack sandbox checkout, exact ownership/amount/currency, failure and duplicate/delayed callbacks | Contract doubles/local signed callback evidence; authentic sandbox acceptance pending |
| Delivery | Accepted catalog, fixed NGN offer review, provider-confirmed activation, owner/support privacy | Fixture-only browser and transport contracts; provider account/binding pending |
| Uncertainty | Timeout/process death/late response recover with original ID and no duplicate order | Local independent-process evidence; provider-backed recovery pending |
| Refunds | Confirm cancellation, single partial/full wallet compensation, actual external refund processed/failure/uncertainty | Local contracts/limits pass; real cancellation/refund/cost evidence pending |
| Browser | User/admin registration-to-delivery plus failures, mobile, labels, keyboard, session expiry | Local synthetic subset recorded; complete target staging matrix pending |
| Hosting | Valid TLS, actual host/proxy/callbacks, restricted workers, readiness/alerts | Loopback service smoke and templates; target service/monitor pending |
| Recovery | Private restored legacy copy survives reviewed upgrade and keys/documents/journal reconcile | Synthetic restore/upgrade evidence; retained-copy/key transition pending |
| Business readiness | Provider/payment terms, support, privacy/retention/consent, credential rotations and owner review | Owner/external prerequisites pending; no legal or commercial approval implied |

## Executable local evidence summary

```powershell
.\.venv\Scripts\python.exe -m pytest -q --junitxml C:\FxPort\private-evidence\synthetic.xml
.\.venv\Scripts\python.exe tools\acceptance_report.py --junit C:\FxPort\private-evidence\synthetic.xml --output C:\FxPort\private-evidence\NEW-decision.json
```

The evaluator marks supplied nonempty failure/error/skip-free JUnit evidence locally passing, but always records release HOLD and the unresolved external gates. It is not a deployment toggle and does not turn a test report into provider evidence. Failed/empty/skipped suites produce a local failure. Output files are exclusive to preserve prior evidence.

After every external gate is demonstrated, prepare a reviewed release candidate with acceptance IDs, remaining exceptions, rollout steps, backup/key recovery location, monitor ownership and rollback/reconciliation responsibilities. Any future deployment remains a separate explicit action. Read OPERATIONS.md before selecting or promoting a service target.
