# Development setup

Use CPython 3.12 on Windows x64, the verified wheel-lock target. Other platforms/Python versions need their own reviewed lock and checks. All commands below run from the active repository, `C:/Users/Abdulwahab Uthman/Documents/Projects/FxPort/Github/SwiftPort-3` on this machine.

## Install

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip --isolated install --require-hashes -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
```

Use a fresh environment or verify the existing one; never clear it blindly. No activation, shell-policy change, global package installation or system-site-packages access is required. Runtime-only environments install `requirements.txt` instead. The lock enforces the selected PyPI index, exact wheel hashes and binary packages.

## New disposable development data

This example creates a unique temporary dataset and fresh keys. **Never use it with the original database/uploads or retained data.** Configure persistent environments through a private secret store instead. The factory does not load `.env` itself; set `FLASK_SKIP_DOTENV` to avoid optional CLI dotenv loading.

```powershell
$python = Join-Path (Get-Location) '.venv\Scripts\python.exe'
$developmentRoot = Join-Path $env:TEMP ('fxport-dev-' + [guid]::NewGuid().ToString('N'))
$env:FLASK_SKIP_DOTENV = '1'
$env:FXPORT_ENV = 'development'
$env:FXPORT_INSTANCE_PATH = Join-Path $developmentRoot 'instance'
$env:UPLOAD_FOLDER = Join-Path $developmentRoot 'uploads\kyc'
$env:DATABASE_URL = 'sqlite:///development.db'
$env:PUBLIC_BASE_URL = 'http://127.0.0.1:5000'
$env:SECRET_KEY = & $python -c 'import secrets; print(secrets.token_hex(32))'
$env:JWT_SECRET_KEY = & $python -c 'import secrets; print(secrets.token_hex(32))'
$env:KYC_ENCRYPTION_KEY = & $python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
$env:KYC_KEY_ID = 'primary'
$env:KYC_DECRYPTION_KEYS = '{}'
$env:DOCUMENT_SOURCE_ROOTS = '[]'
$env:PAYSTACK_ENABLED = 'false'
$env:STRIPE_ENABLED = 'false'
$env:ESIM_SIMULATION_ENABLED = 'false'
$env:ESIM_PROVIDER_MODE = 'disabled'
$env:REFUND_PROVIDER_MODE = 'disabled'
$env:PAYMENT_REFUNDS_ENABLED = 'false'
# Only this newly generated empty database is being bootstrapped.
& $python -m flask --app app:create_app db upgrade
& $python -m flask --app app:create_app run --host 127.0.0.1 --port 5000
```

This starts local pages without contacting payment/eSIM providers. Verification mail remains queued because a development sender is not bound. Do not fabricate verified accounts or enable test fixtures as a workaround in retained environments. Use the isolated test fixtures to exercise approved account/purchase flows. Keep any disposable data you choose to retain together with its private keys; transient shell variables are not key escrow.

Required settings, flags and test restrictions are in [CONFIGURATION.md](CONFIGURATION.md). Existing datasets require [FINANCIAL_MIGRATIONS.md](FINANCIAL_MIGRATIONS.md) and the private [RECOVERY_BASELINE.md](RECOVERY_BASELINE.md). Never use `db.create_all` as an upgrade.

## Verification and dependency maintenance

Run the commands in [TESTING.md](TESTING.md). Baseline: 367 passing tests and nine subtests, with no expected failures. The clean Windows installation and local service startup evidence are recorded in [history/STAGE6_RELEASE.md](history/STAGE6_RELEASE.md); a hosted CI run is still pending.

`requirements.in` contains direct runtime pins; `requirements-dev.in` adds test pins. `requirements.txt`, `requirements-dev.txt` and `requirements-lock.json` are generated artifacts. The current closure is 29 runtime and six development-only distributions. Do not remove a transitive distribution merely because no application file imports it.

To deliberately refresh locks, use CPython 3.12 Windows x64 and `tools/lock_dependencies.py --output-dir <separate-review-directory>`. Review every changed package/hash, install into a new environment and run the complete suite before replacing repository locks. For a targeted security update, pass `--constraints <reviewed-retained-pins.txt>` to retain every unrelated runtime/development pin. Review the resulting manifest delta and validate its source hashes before installation. Do not run a lock refresh as routine startup or housekeeping.

Production/service preparation is in [OPERATIONS.md](OPERATIONS.md); `python serve.py` is not a substitute for target-host TLS, provider, email, migration and release acceptance.
