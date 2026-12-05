# FxPort source tracking and credential cleanup

FXP-006, 24 November 2026. Local source-tracking cleanup is complete. External credential rotation and historical publication cleanup are recorded below and have not been performed.

## Local changes and verified boundaries

- Added explicit ignores for `uploads/`, `instance/`, local secret/recovery directories, environment variants, database files/sidecars and protected recovery/key artifacts. `.env.example`, application source, dependency locks and migration scripts remain eligible for tracking.
- Removed the two previously tracked encrypted KYC files from the Git index using `git rm --cached`. All three local encrypted documents remain byte-for-byte unchanged and decrypt with the existing escrowed key. No database rows or document contents were printed or modified.
- Preserved an encrypted, round-trip-verified checkpoint of the original Git index in the access-restricted FXP-002 recovery run before altering staging.
- Staged the already approved, sanitized app factory/configuration and runtime dependency closure, the ignore/hygiene rules, and the pre-existing deletion of the obsolete credential-bearing provider-request helper. This removes old credential literals from the proposed index tree without staging unrelated UI or regression-test changes.
- Verified zero private runtime paths and zero flagged credential literals in the proposed index tree. The current exportable working files also pass the source-hygiene check.
- Application logic, dependency file contents, migration scripts, the original database and encrypted documents match the pre-task hashes. Staging changes what Git proposes to commit; it does not change the working file content.

No commit, push, provider/account change, key rotation or Git history rewrite was performed. The local removals are staged and do not remove documents or secrets from existing commits or remote copies. Earlier documentation/UI/test changes remain unstaged and still need their normal review before a complete project commit is prepared.

## Run the current-source guard

```powershell
.\.venv\Scripts\python.exe tools\source_hygiene.py
```

The standard-library-only utility checks existing working files selected by Git's tracked/untracked/ignore rules. It reports only categories, field names and nonprivate source paths, never credential values or value hashes. Private runtime paths are redacted.

Rules cover known Paystack/Stripe-shaped secret values, literal assignments to the application's signing/encryption/provider fields, private runtime/database/environment files, and unreadable or unparseable supported source text. Explicit synthetic fixture values under `tests/` are allowed; actual long provider-key patterns are still flagged. The utility scans Python, JavaScript, HTML, CSS, configuration, documentation and migration/template text formats.

This is a bounded project hygiene guard, not proof that every possible secret format is absent. It checks the current working content, not old index blobs, historical commits, remote branches or ignored private storage. FXP-006 separately inspected proposed index blobs and reachable local history without disclosing their values. No remote publication or credential validity was checked.

Keep this check in the local review workflow and add it to CI in FXP-027. Do not force-add ignored documents, real environment files, database snapshots or key escrow files. `.env.example` stays blank for secrets; actual values belong in private process/service configuration.

## Historical exposure and pending owner actions

The local reachable-history inventory found provider secret-key material, application/JWT signing secrets and the KYC encryption key, as well as historical encrypted-document objects. Its sanitized counts/categories are recorded in the verification summary. Original values remain recoverable in old Git objects and in the intentionally private FXP-002 recovery material; neither is a public deliverable.

| Action | Responsible party and implementation link | Completion evidence |
|---|---|---|
| Replace/revoke exposed Paystack credentials. | Account owner before enabling the provider in an actual environment; coordinate configuration with FXP-013. | Replacement stored privately, old key revoked through the account's supported workflow, and authorized sandbox verification succeeds. No credential values in evidence. |
| Replace/revoke exposed Stripe credentials if retained. | Account owner; Stripe remains disabled for the adopted first release. | Old credential revoked, any retained replacement stored privately, enabled integration checks satisfied. Disabling the feature alone is not revocation. |
| Replace any deployed application/JWT signing secrets that reused the historical values. | Deployment owner, coordinated with account/session work in FXP-016. | Strong private configuration applied to intended environments and old sessions invalidated according to the adopted session policy. A changed source file alone does not rotate a running service's secret. |
| Migrate documents away from the exposed KYC key. | FXP-017 storage/key transition with FXP-028 recovery verification. | New protected key, verified re-encryption and metadata mapping, backup/restore verification, and old-key retirement only after every dependent copy is accounted for. Preserve current escrow until then. |
| Review remote visibility and historical copies. | Repository owner; publication was not verified by this task. | Decision records affected remotes/branches/clones/forks and any access/notification action needed. No exposure scope is inferred solely from a local remote URL. |
| If needed, prepare a specific history-cleanup operation. | Repository owner after credential/document remediation and backup review. | Reviewed refs/paths and coordination plan, then separately authorized rewrite/force-push and clone recovery instructions. No history operation is implied by FXP-006 completion. |

Do not create a new KYC key and simply point it at existing encrypted documents. All three documents currently depend on the preserved original key; premature replacement would make them unreadable. The private recovery copy intentionally retains enough old material for restoration and must remain protected.

## Review and recovery of staging

The private index checkpoint is:

```text
C:\Users\Abdulwahab Uthman\Documents\Projects\FxPort-recovery\fxp002-2026-11-24-5970a08f\fxp006-index-74dd29cb.dpapi
```

It contains the pre-cleanup index encrypted with Windows DPAPI CurrentUser, inheriting the recovery run's current-user/LocalSystem access policy. Its decryption was verified byte-for-byte. It is not a backup of new application changes and does not replace the full recovery baseline.

Restoring an index checkpoint would replace staging, not working files. It would also reintroduce the earlier tracking/credential state. Before any deliberate rollback, preserve the current index separately, compare for subsequent user changes and decrypt only inside the protected recovery location. Do not overwrite `.git/index` automatically or use a blanket reset that discards unrelated work.

**Raw diffs are still sensitive.** A sanitized proposed tree can have old credentials on deleted lines in app/config/helper diffs. Avoid publishing those patches, full `git show` output or historical configuration. Use sanitized categories/counts for review summaries. A later commit can remove current-tree material but cannot by itself purge earlier Git objects or revoke credentials.

## Completion and next work

FXP-006's local acceptance is satisfied: ignore rules prevent routine re-addition of private artifacts, sensitive documents are absent from the index but preserved locally, the proposed new source tree has no flagged credentials/documents, decryption still succeeds and remaining rotation/history actions are explicit. The external actions remain pending release work rather than being represented as completed.

Next: FXP-007, fixing payment verification ownership and provider amount/currency/gateway/type validation using the registered regression cases.
