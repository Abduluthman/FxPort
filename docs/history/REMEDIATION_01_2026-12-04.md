# Remediation sequence 1 — dependency security and verification reliability

Date: 4 December 2026. Scope: FXA-001, FXA-002 and FXA-008 from the 3 December audit. The audit remains a historical baseline; later remediation does not erase its failed or successful evidence. This record describes local remediation, not release authorization.

## Dependency decisions

Werkzeug moves from 3.1.8 to the reviewed security fix 3.1.9 for [GHSA-g6x2-hccm-hh4m](https://github.com/pallets/werkzeug/security/advisories/GHSA-g6x2-hccm-hh4m). Cryptography moves from 46.0.5 to 50.0.2, a stable release in the 50.x family outside the six advisory families identified in the audit. The newer 51.x feature release was not required for these reviewed fixes. See [upstream cryptography changes](https://cryptography.io/en/50.0.2/changelog/).

All other 33 runtime/development distributions keep their exact versions and wheel hashes. The closure remains 29 runtime plus six development-only distributions. The lock generator accepts an explicit reviewed constraints file so targeted updates do not refresh unrelated transitives. Direct-input source hashes, exact Windows/Python wheels and runtime/development agreement remain enforced.

Fresh OSV querybatch review on 4 December found no advisory matches for the 35 proposed exact pins. This is a current package-advisory result, not a security certification or an assessment of every interpreter, OS, installer or deployed component.

The six cryptography families are GHSA-537c-gmf6-5ccf (bundled OpenSSL wheel), GHSA-g6cj-pr64-35w5 (PKCS#7 decryption oracle), GHSA-jwv3-5hgf-82ww (X.509 path building), GHSA-m2h6-j472-rp4c (wildcard constraints), GHSA-m959-cc7f-wv43 (DNS constraints), and GHSA-p423-j2cm-9vmq (non-contiguous buffers). Inspected application use is principally Fernet with contiguous bytes; PKCS#7/X.509/non-contiguous exploitation was not demonstrated. All six package matches are removed by the reviewed pin rather than dismissed solely on reachability assumptions.

## Verification and safeguards

- Six reserved-name cases fail against the old Werkzeug before filesystem access. They pass with 3.1.9, and normal static serving remains usable. A separate bounded loopback probe on Windows records NTFS and verifies the six 404 results, one valid static response and one missing-file response without accessing a reserved device.
- A deterministic public test fixture produced by cryptography 46.0.5 is decrypted by the candidate. A separate synthetic cross-version bridge checks old-to-new and new-to-old compatibility with the same fixture key. Original keys/documents are neither read nor rotated for these tests.
- A clean hash-locked environment runs the full expanded suite: 326 tests plus nine subtests, with all warnings treated as errors. Upload, encryption, backup/restore, migration, financial, ownership and worker-crash tests remain included.
- Startup diagnostics record sequential and four-process import behaviour. Actual synthetic workers emit safe phase timing; existing business assertions and 20/25/30-second limits are unchanged. The CI workflow records diagnostics and fails on an unsupported/unready verification host instead of weakening assertions.

The audit initially observed 315 passing tests and three deadline failures, then another three failed unchanged retries. Under quieter conditions the same three passed, followed by the original full 318-test suite. Measured startup supported environment-sensitive timing; the exact earlier resource bottleneck was not proved. This remediation adds observability and documented verification conditions; it does not invent an accounting fix or claim production-load acceptance.

## Finding disposition

| Finding | Local disposition | Remaining boundary |
|---|---|---|
| FXA-002 | Addressed by reviewed Werkzeug pin and device-path regression | Verify the actual hosted static/proxy deployment during staging. |
| FXA-008 | Addressed by reviewed cryptography pin, advisory scan and compatibility/recovery tests | Original retained-data/key migration rehearsal remains a separate release gate. |
| FXA-001 | Addressed locally with reproducible suite runs, host preflight and safe worker timing | Hosted CI and representative production-load/recovery acceptance remain unverified. |

The active environment is updated only after candidate verification. The original database, uploads, keys/configuration, immutable migrations, financial application code and Git index are preserved. No stage/reset, commit, push, deployment, provider request, real payment or refund is part of this sequence. The product release decision remains HOLD; sequence 2 and the other audit findings remain open.
