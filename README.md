# FxPort

FxPort is a Flask/Jinja application for Nigeria-based customers purchasing travel eSIMs with an NGN wallet funded through Paystack. It uses vanilla JavaScript and a single-host SQLite/WAL accounting model.

Accounts, email challenges, versioned KYC, wallet journals, payment settlement, durable eSIM orders, private activation screens and refund workflows are implemented locally. Real eSIM/refund transports and external account email remain unbound; payment integrations default to disabled and live keys are blocked. **Release decision: HOLD; 22/29 implementation tasks are complete.** See the [implementation plan](docs/IMPLEMENTATION_PLAN.md) and [staging acceptance checklist](docs/STAGING_ACCEPTANCE.md).

## Setup and use

Supported lock target: **CPython 3.12, Windows x64**. From this directory, use a fresh virtual environment or verify the existing one; do not clear it blindly.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip --isolated install --require-hashes -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
```

Follow [SETUP.md](docs/SETUP.md) to configure a **new disposable database and new keys**, then start local development. The factory requires explicit storage paths, database URL and signing/document keys. It neither supplies original credentials nor upgrades data automatically. `.env.example` documents names; the factory reads process configuration rather than loading it as a credential file.

The current schema is `g03020261204`. The retained original database is still `2044dec08b37`: do not start the new model against it or run demo/bootstrap commands on it. Retained upgrades require the [migration runbook](docs/FINANCIAL_MIGRATIONS.md) and a private rehearsal. Existing encrypted documents require their original keys.

## Repository map

```text
app.py, config.py, extensions.py       factory, configuration and shared extensions
models.py                            ORM schema and invariants
accounts.py, account_security.py      identity, sessions, challenges and lifecycle
customer_information.py              public notices, versioned fixture conditions and owned support context
history.py, record_lists.py           bounded customer/admin/notification pages and exact filters
content_policy.py, read_indexes.py    nonce-based HTML policy and additive read indexes
upload_policy.py, password_screening.py
data/                                pinned offline common-password hashes, provenance and license
document_storage.py, identity_validation.py
money.py, payment_values.py, payments.py
orders.py, refunds.py                 durable purchase and compensation workflows
esim_providers.py, gateway_refunds.py, mail_provider.py
operations.py, recovery.py, serve.py   probes/logs, encrypted recovery and WSGI entry
routes.py                            pages, receipts and compatibility API routes
*_schema.py, migration_safety.py      SQL invariants and legacy upgrade protection
migrations/                          immutable revision history and migration environment
templates/, static/                  Jinja, vanilla JavaScript, CSS and favicon
tests/                               isolated regressions, process workers and synthetic browser fixtures
package.json, package-lock.json       locked development-only browser CLI; no application build
tools/                               lock maintenance, source hygiene and evidence evaluator
deploy/, .github/workflows/           service templates and prepared CI
docs/                                active contracts and runbooks
docs/history/                        dated implementation evidence
instance/, uploads/                  ignored retained private data; never test fixtures
```

The small Python modules remain at the root deliberately; no second backend or package migration is introduced. `app.create_app()` wires shared extensions and domain route/CLI registration. Models share `extensions.db`; `money.atomic()` serializes accounting writes. Remote calls stay outside write locks. Browser requests use shared cookie/CSRF helpers in `static/js/app.js` and exact money display in `wallet.js`.

## Development and verification

The regression baseline is **367 passed, zero expected failures, plus nine passing subtests**. Tests use synthetic identities/documents, disposable databases, explicit provider doubles and network guards. They cover fresh/populated migrations and independent-process recovery. See [TESTING.md](docs/TESTING.md). Deprecated ORM lookups and migration engine access have been replaced; deprecation warnings now fail the suite. The prepared Windows CI workflow has not run remotely.

Before review, run:

```powershell
.\.venv\Scripts\python.exe tools/source_hygiene.py
Get-ChildItem static/js/*.js | ForEach-Object { node --check $_.FullName }
```

Node is used for client-helper checks; there is no Node application/build pipeline, configured type checker or standalone lint dependency. Keep runtime pins in `requirements.in`, test pins in `requirements-dev.in`, and refresh generated wheel hashes deliberately using `tools/lock_dependencies.py`. The lock contains 29 runtime and six development-only distributions; runtime installations use `requirements.txt`.

## Interface design

The application uses the FxPort blue-and-white design system, self-hosted Public Sans typography, original SVG artwork and responsive customer/admin layouts. See [application design and validation](docs/UI_DESIGN.md) and the [complete standalone design kit](design/fxport/index.html).

## Dependency security and verification

Remediation sequence 1 updates only Werkzeug to 3.1.9 and cryptography to 50.0.2; the other 33 distributions retain their exact versions and wheel hashes. Fresh hash-locked installation, Windows static-device path rejection, legacy synthetic Fernet compatibility and worker timing diagnostics are documented in [the remediation record](docs/history/REMEDIATION_01_2026-12-04.md). Existing keys and retained data are unchanged. External release gates remain HOLD.

## Documentation and operations

- [Product scope](docs/PRODUCT_SCOPE.md), [implementation plan](docs/IMPLEMENTATION_PLAN.md) and [release acceptance](docs/STAGING_ACCEPTANCE.md).
- [Sequence 6 account setup and action items](docs/SEQUENCE_06_EXTERNAL_SETUP.md), with a [blank external-acceptance record](docs/templates/EXTERNAL_ACCEPTANCE_RECORD.md). Owner confirmed on 5 December 2026 that provider/payment-test/email/staging accounts are not yet available; external acceptance remains pending.
- [Setup](docs/SETUP.md), [configuration](docs/CONFIGURATION.md) and [testing](docs/TESTING.md).
- [Money model](docs/MONEY_MODEL.md), [migration runbook](docs/FINANCIAL_MIGRATIONS.md) and [account/document security](docs/ACCOUNT_SECURITY.md).
- [Provider contract](docs/ESIM_PROVIDER_CONTRACT.md), [orders/refunds](docs/ORDER_REFUND_OPERATIONS.md) and [service/recovery operations](docs/OPERATIONS.md).
- [Source hygiene](docs/SOURCE_HYGIENE.md), [original recovery baseline](docs/RECOVERY_BASELINE.md) and dated [implementation evidence](docs/history/STAGE6_RELEASE.md).

Production startup uses `serve.py` behind a reviewed local TLS proxy, with private environment configuration and a matching migrated schema. Deployment templates are preparation, not an installed service. Real provider/mail acceptance, hosted staging/CI, monitoring and retained-data/key recovery remain open. No local test result authorizes deployment.

Preserve the existing staged index and unrelated work. Private databases, encrypted documents, environment files and recovery material must stay outside source control. Historical commits/deletion diffs still require the owner credential/key transition described in SOURCE_HYGIENE.md; never publish raw historical patches or casually rotate retained document keys. Archives outside this active repository remain historical references.

## License

MIT; see [LICENSE](LICENSE).
