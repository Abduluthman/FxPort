# Testing and verification

Current local baseline: **367 passed, zero expected failures, nine passing subtests**. Use the project CPython 3.12 Windows x64 environment. No existing customer database, upload, encryption key or actual provider credential is test data.

## Commands

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe tools/source_hygiene.py
Get-ChildItem static/js/*.js | ForEach-Object { node --check $_.FullName }
```

Runtime-only environments can select the original factory subset with `python -m unittest discover -s tests -p test_app_factory.py -v`; unrestricted discovery needs pytest. Node is used for client-helper checks. No separate application build, type checker or lint tool is configured; do not imply these checks were run.

The prepared Windows GitHub Actions workflow installs reviewed hashes, checks source/dependencies/JavaScript, runs the suite and records the local acceptance boundary. It has not run remotely. Local passing tests are not staging, provider or deployment approval.

## Coverage and fixtures

| Area | Executable coverage |
|---|---|
| Factory/configuration | Import side effects, isolated factories, required settings, integration restrictions, route discovery and production Host/cookies. |
| Accounts/KYC | Validation, normalized uniqueness, current-password proof, email challenges, expiry/replay/throttling, versioned review/resubmission and retained lifecycle. |
| Privacy/storage/browser helpers | Owner/admin authorization, bounded document content, encryption/key mappings, cookie/CSRF/revocation and text-only API rendering. |
| Money/payments | Exact units, immutable journals, reservations, ownership/denomination/evidence, duplicate settlement, rollback and thread/process races. |
| Orders/refunds | Immutable quotes, idempotent intents, leased jobs, uncertain provider outcomes, crash recovery, private activation/QR, bounded linked compensation and no duplicate credit. |
| Migrations | Fresh and supported populated upgrade paths, legacy transaction preservation and rejection without partial data/schema loss. |
| Operations/recovery | Safe logs/correlation, probes, alert summaries, encrypted snapshot/restore, key/digest/path checks, quarantine, concurrent-writer consistency and HOLD evidence evaluation. |

`tests/conftest.py` provides temporary paths, generated keys, synthetic identities/documents and explicit provider doubles. It clears app configuration from the test environment and blocks in-process socket/HTTP access, including swallowed attempts. Test process workers also use synthetic explicit settings and deny provider networking. Never remove these guards to make a test pass.

Patch providers at their owning service boundary, such as `payments.requests` or `payments.stripe`; avoid relying on incidental imports in `routes.py`. Preserve current-session/role/KYC/CSRF checks when constructing fixtures. `tests/original_routes.json` is a compatibility contract, not an obsolete duplicate implementation. Worker scripts in `tests/` are process-crash fixtures, not deployment workers.

## Defects and evidence

`tests/known_defects.json` is currently empty. New strict expected failures need a registered identifier and owner; collection rejects unknown/uncovered entries. When a fix causes strict XPASS, retain the reproducer as a passing regression and remove its resolved marker/registry entry. Never blanket-xfail tests or suppress unrelated exceptions/deprecation warnings to obtain a green result.

The former SQLAlchemy `Query.get()` calls now use `db.session.get()`, and migration engine access uses the current extension engine property. DeprecationWarning and PendingDeprecationWarning are errors through pyproject.toml; warnings are not suppressed. Run `python -m pytest -q -W error` to require every warning category to fail during verification. A passing suite establishes the local behavior tested, not provider billing, inbox delivery, target-host TLS, multi-host accounting or real-money safety.

Local Playwright journeys and actual loopback Waitress startup were checked during the release-preparation batch; dated results are in [history/STAGE6_RELEASE.md](history/STAGE6_RELEASE.md). The original stage-6 browser helpers lived outside this checkout. Remediation sequence 5 adds the maintained synthetic runner in `tools/run_browser_checks.py` and `tests/browser/`; see [BROWSER_SECURITY.md](BROWSER_SECURITY.md). It is prepared for CI but does not establish a hosted run or authentic provider acceptance. Keep browser traces, session state and generated reports out of source control. Complete the controlled [STAGING_ACCEPTANCE.md](STAGING_ACCEPTANCE.md) matrix with authorized external accounts before closing release gates.

For a synthetic JUnit decision, use `tools/acceptance_report.py --junit <private-report.xml> --output <new-private-decision.json>`. It checks supplied local evidence but always records release HOLD; it cannot authorize deployment. Historical batch results live under [history/](history), while the implementation plan remains the source of task status.

## Verification host and dependency regressions

Run one verification workload at a time on the supported Windows x64 / CPython 3.12 host, using local storage. Do not overlap the process-race/crash suite with browser performance, load or stress work. Before the suite, record startup diagnostics outside the source tree:

```powershell
.\.venv\Scripts\python.exe tools/verification_host.py --output <private-output-directory>/verification-host.json
.\.venv\Scripts\python.exe -m pytest -q -W error
```

The diagnostic measures three sequential interpreter starts, three sequential application imports and four concurrent imports against a 20-second readiness reference. It records platform, Python, logical CPU count, elapsed times and child exit/timeout states, cleans up its children, and does not instantiate an application or access a database/provider. It does not prove production capacity or replace actual factory/race/crash tests. An unsupported platform or missed reference fails the preflight; investigate conditions rather than silently changing budgets.

The existing 20-second financial race gate, 25-second financial subprocess limits and 30-second order subprocess limit remain unchanged. Synthetic workers emit only phase, elapsed milliseconds and process ID on stderr, including before/after imports, factory readiness, race readiness and flush/provider acceptance. Set `FXPORT_WORKER_DIAGNOSTICS_ROOT` to a private output directory to also retain one JSONL file per child, including when a parent misses its readiness gate before reading pipes. CI uses its temporary directory and uploads these traces. This is test-fixture telemetry, not application configuration or a production worker feature. Workers never log configuration, keys, references, documents or activation data. Preserve failed-run evidence as well as successful quiet reruns.

`tests/test_dependency_security.py` reproduces the Windows empty-ADS device-name boundary without opening a device. It checks pure rejection before guarded Flask static serving, plus a normal static asset. It also reads a public deterministic synthetic ciphertext produced by cryptography 46.0.5 to protect legacy-format compatibility without rotating or reading retained keys. Fixture data is not a real identity document.

The Windows workflow now captures `verification-host.json`, retains JUnit/acceptance evidence and runs all warnings as errors. It is prepared source, not evidence of an executed hosted run. See [remediation sequence 1](history/REMEDIATION_01_2026-12-04.md) for reviewed dependency scope and preserved audit history.

## Request and task recovery regressions

`tests/test_intent_recovery.py` checks safe session timing metadata, authenticated and account-owned intent lookup, original-key replay, quote expiry and a single reservation. `tests/test_browser_recovery.py` runs nine Node tests from `browser_request_recovery.test.cjs` against the actual request helper: CSRF/cookies, stalled headers and bodies, interrupted writes, allowlisted return destinations, in-place expiry handling and single-flight forms. Node is required for the full suite, including CI.

The sequence 2 local Chromium journey additionally exercised notification outage/recovery/Escape, edits during initial loading and saving, actual signed-token expiry and reauthentication, accepted purchase response loss across cards/reload/another tab, one original-key retry, explicit separate purchases, same-document recovery links and repeated confirmation, plus a 320px session dialog. Its temporary server used only synthetic accounts, database, keys and fixture providers; test-only endpoints are not application routes. This is local evidence, not a hosted browser pipeline or assistive-technology certification. Those earlier external harnesses are historical; sequence 5 now maintains the critical journeys in source.

## Customer information and support regressions

`tests/test_customer_information.py` covers public/pre-upload notices, owner-provided contact links, complete/invalid publication inputs, production collection rejection before document I/O, owner-only minimal support context (including rejection of an admin accessing another customer's record), immutable quote/order disclosures, fresh review after terms change, and refusal to quote plans with unreviewed nonfixture conditions. These six tests increase the local baseline to 337 with nine subtests. Existing money, migration, session and request-recovery regressions remain required with all warnings as errors.

Local Chromium checks exercise anonymous support rejection, exact plan conditions and acknowledgement, retained order conditions, a fragment-scrubbed original reference, an owner-checked email draft and 320px reflow. Opening a `mailto:` draft is not verified mailbox delivery, ticket creation or an external support escalation drill. Privacy/legal/provider review remains open. No claim of formal accessibility certification is made.

## Sequence 4 regressions

`tests/test_sequence4.py` adds 19 cases covering exact available/reserved funds and capture/release, public safe catalog projection/private write protection, deduplicated uploads and rate limits, count/global quotas before parsing, concurrent admission, IP-first bounded throttles/TTL reclamation, concurrent key-cap enforcement, whole-password screening with passphrase/Unicode/password-manager acceptance, account/resource-bound complete history pages, legacy bounds and complete public catalog continuation. Existing financial process deadlines and warning policies are unchanged.

Local Chromium also checked anonymous plan browsing, cross-tab confirmed financial change/focus revalidation, stale/offline feedback and recovery, older history, removal of the inactive selector, five-record dashboard and 320px wallet layout. This remains local evidence, not browser CI or native assistive-technology certification. Sequence 5 now completes the remaining list/index work; production scale acceptance remains open.

## Maintained browser suite and sequence 5

Install the development-only npm lock with `npm ci --ignore-scripts --no-audit --no-fund`, then `npm run browser:install`. Run `.\.venv\Scripts\python.exe tools/run_browser_checks.py --csp-mode report-only` and then the same command with `--csp-mode enforce`. These are separate from pytest and must run after process-race/crash verification, not concurrently. The Windows workflow performs those sequential steps and uploads synthetic JSON/log/PNG artifacts, failing on a journey or policy regression; it has not been run remotely.

The CLI is pinned at @playwright/cli 0.1.25 with exact locked upstream browser tooling. There is no @playwright/test framework, frontend build or Node production runtime. The runner uses its local reviewed bin, explicit isolated Chromium configuration and no idle timeout; it removes inherited browser attachment settings and app configuration. It starts only an isolated temporary SQLite fixture on a random loopback port with generated keys, synthetic users/documents and fixture transports. Browser/server external network attempts are blocked. It never reads original runtime data or selects the retained database. A normal parent stop releases server resources and cleans its owned temporary data. Test-only endpoints exist only in the fixture script, never create_app.

Twelve browser journey groups cover public catalog/conditions; native registration/cookies/CSRF/KYC; notification outage, pagination/unread and Escape; delayed input and real JWT expiry/reauthentication; accepted-response loss across cards/tabs/reload with one reservation; status errors/private reveal; support/disabled funding/inline scripts; older history/mobile nav; hash-link/double-confirmation lifecycle; distinct admin landmarks/users/filters; order search/mobile table scrolling; and report-only/enforced untrusted-script probes. Legitimate CSP violations, unexpected page errors and external network attempts must be zero. Native assistive-technology research and authentic staging/provider acceptance are still separate.

Eleven `test_sequence5.py` cases cover nonce/HTML and report-only contracts, absence of fixture routes and an off switch, all admin role boundaries, complete/scoped/filter-bound cursors, complete notifications and accurate unread totals, the additive populated index upgrade and query plans, and current-KYC filtering including accounts with no document version. Current expected suite: 367 passed and nine subtests, with all warnings treated as errors. Prior browser shutdown failures remain in local evidence. A captured failure showed a headless-shell network-service crash; the runner selects full pinned Chromium in headless mode and isolated driver state. Failed CI assertions are not silently retried.
