# FxPort recovery baseline and restore procedure

Task **FXP-002** completed 24 November 2026. This is the preserved starting point before application refactoring. The original source/data tree remained unchanged during capture and verification; only recovery documentation and the implementation checklist were updated afterward.

## Recovery locations

Active repository:

```text
C:\Users\Abdulwahab Uthman\Documents\Projects\FxPort\Github\SwiftPort-3
```

Private recovery run, outside the repository and archive:

```text
C:\Users\Abdulwahab Uthman\Documents\Projects\FxPort-recovery\fxp002-2026-11-24-5970a08f
```

| Item within the private run | Purpose |
|---|---|
| `snapshot.fxpvault` | AES-256-GCM encrypted package containing the full repository including `.git`, uncommitted/untracked files, raw SQLite database, uploaded documents, private inventory, working diff and an additional consistent SQLite snapshot. |
| `snapshot.sha256` | Hash of the encrypted package. |
| `keys/archive-key.dpapi` | Windows DPAPI CurrentUser-protected archive encryption key. |
| `keys/kyc-key.dpapi` | Separately DPAPI-protected copy of the existing document encryption key. |
| `recover.py` | Self-contained local capture/restore utility; it does not import or launch the application. |
| `verification-summary.json` | Verification outcomes and recovery locations; no document contents or secret values. |
| `restore-drill/` | Completed, access-restricted recovery exercise, containing the restored repository and private verification inventory. |

The run directory has inheritance disabled and permits the current Windows user and LocalSystem only. The archive, protected key files and restored sensitive files were checked for those restrictions. The restored repository contains real data and configuration secrets inside that protected directory; do not upload it, add it to Git, or use it as an automated-test fixture.

The private inventory records relative paths, content hashes, timestamps, source Git status/diff metadata, database/schema details, document decryption hashes and the recovery runtime versions. It is inside the encrypted package and its access-restricted restore. The documentation/exported verification summary intentionally excludes personal file paths, document content and key values.

## Verified baseline

- **243 repository files** restored with matching SHA-256 hashes, byte lengths and modification timestamps.
- Git HEAD: `08f4e356cd130d73e05c6f54cb10891cccbdbdc0`.
- Restored Git object verification (`git fsck --full --no-reflogs`) passed. HEAD, working-tree status and the binary diff against HEAD matched the capture.
- The source tree was rehashed after the recovery drill and remained unchanged.
- The SQLite source was opened read-only. Its database integrity check passed; an online backup was created through SQLite's backup API into memory and included in the encrypted package.
- Restored raw database and consistent snapshot both passed integrity checks and matched the baseline schema/data fingerprint.
- **Five migration scripts** were captured. Database revision: `2044dec08b37`.
- **All three encrypted KYC files** decrypted in memory using the restored/escrowed key; decrypted-content hashes matched the baseline. No decrypted document was written as a file or displayed.
- **Both database document-path references** resolved inside the restored repository. All uploaded files were preserved, including files not required by those references.
- Archive-key unwrap, document-key escrow and authenticated-encryption tamper rejection passed.

Encrypted archive SHA-256:

```text
1548984ffe0a8f729fec370a80dc1c28d56b6257a0a112bcc7f8d163aa1e745b
```

## Git and migration reconciliation

The baseline deliberately preserves the existing working state rather than replacing it with the last commit. It contains local changes to the application, templates and CSS, the existing deletion of the provider-request helper, and untracked project documentation, a notification migration and uploaded material. Do not discard those differences on the assumption that HEAD represents the complete application.

The database's recorded revision maps to:

```text
migrations/versions/2044dec08b37_add_notifications.py
```

Its predecessor is `6b8bdcb0ab1d`. The script exists locally and was applied to the existing database, but is not tracked in Git. The encrypted recovery package preserves it and the restore confirms that every recorded applied revision has its corresponding local script. A checkout of tracked files alone is therefore not the whole migration baseline. Include this script in the next specifically reviewed version-control change; no Git index changes, commits or pushes were made for FXP-002.

The complete local revision chain is:

```text
7eece2e8f8be
  -> 634ce2db6ed6
  -> fe61849b54c3
  -> 6b8bdcb0ab1d
  -> 2044dec08b37
```

The known destructive historical migration `fe61849b54c3` remains unchanged. It creates `transactions` and drops `transaction` without transferring rows. Capturing the current state cannot establish or recover what may have been lost before this baseline. FXP-011 owns the data-preserving upgrade strategy and investigation of any available historical evidence.

No migration, schema reset, database stamp, seed operation, account change, key rotation or provider transaction was performed against the existing database. Existing application defects remain for their assigned backlog tasks.

## Restore to a new protected location

Use the Windows user profile that created this recovery run. Use Python 3.12 or newer with `cryptography` installed and Git available on PATH. The runtime versions used for the successful drill are recorded in the private inventory. Do not install or run the application to inspect recovery integrity.

1. Locate the private recovery run and verify the encrypted archive hash against the hash above and `snapshot.sha256`. Confirm the run directory's access restrictions are intact.
2. Choose a new, nonexistent destination inside the protected recovery run. The utility refuses to overwrite an existing restore or extract outside that run.
3. Run the following in PowerShell. This decrypts and restores into the new location; it does not modify the active application.

```powershell
$recoveryRun = 'C:\Users\Abdulwahab Uthman\Documents\Projects\FxPort-recovery\fxp002-2026-11-24-5970a08f'
Get-FileHash -LiteralPath (Join-Path $recoveryRun 'snapshot.fxpvault') -Algorithm SHA256
python (Join-Path $recoveryRun 'recover.py') restore --run $recoveryRun --destination (Join-Path $recoveryRun 'manual-restore-01')
```

4. Require a zero process exit code and inspect the new restore's `verification.json`. The utility verifies archive authentication, all repository file hashes/metadata, Git history/status/diff, database integrity/fingerprint, applied migration availability, document path resolution and document decryption.
5. Treat the new `repository/` as a recovery candidate. Compare its preserved state with current work before any deliberate replacement or selective restoration. Keep the baseline immutable and restore into another new directory for a later drill; do not merge it blindly into the active application.
6. If DPAPI unwrap, integrity, migration, path or decryption checks fail, keep the captured files and investigate privately. Do not print secret values or identity data while diagnosing. A failed verification is not a valid restoration.

The restore includes `consistent-database.sqlite3` as an additional known-consistent database copy. Its logical fingerprint matched the restored `repository/instance/fxport.db`. Do not substitute database files in the active application as an incidental part of testing.

## Recovery boundary

Windows DPAPI binds the protected keys to Windows user/profile key material. Recovery succeeded locally under the creating account; independent recovery after loss of the machine/profile was not tested. Copying the archive and key blobs to another machine is not a proven disaster-recovery strategy. Retain the relevant Windows recovery capability and plan independent/off-device key and backup recovery under FXP-028 before release.

This snapshot is the FXP-002 baseline, not a recurring backup service. It predates the recovery documentation and checklist completion recorded after verification. Future application/data changes require additional protected snapshots; do not overwrite this one.

## Completion and next work

FXP-002's acceptance criteria are satisfied: current source/Git state and sensitive dependencies are captured in a protected backup, the backup was restored separately, database/documents verified, migration provenance explained, and a restore procedure recorded. The next implementation tasks are FXP-003 (isolated app configuration/factory) and FXP-004 (reproducible dependencies and setup).

## FXP-006 index hygiene checkpoint

Local source-tracking cleanup on 24 November 2026 changed only ignore/tool/documentation files and Git staging, not this recovery snapshot, original database or encrypted documents. A DPAPI-protected original-index checkpoint was added under the same restricted recovery run. See [SOURCE_HYGIENE.md](SOURCE_HYGIENE.md) for its location and rollback boundaries. The full recovery snapshot intentionally retains historical credential/document material and must remain private; recovering its index would reintroduce the pre-cleanup tracking state.
