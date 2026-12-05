# Account, identity and closure contract

FXP-015 through FXP-020, 25 November 2026. Current schema head: `e02020261125` following `d01420261125`. These changes are implemented and verified locally with synthetic storage and a test mail adapter. Actual email delivery, provider sandbox acceptance and release operations remain separate integration gates.

## Registration and identity

Email addresses are trimmed, case-folded, validated and stored with a unique normalized key. Registration and admin creation use the same password/name/country policies; uniqueness races roll back rather than leave an account without a wallet. Passwords are hashed with Werkzeug's scrypt default, use 15–128 characters, allow spaces/Unicode and reject whole values from a pinned offline 100,000-entry public common-password source (96,517 normalized comparison hashes), plus explicit repeated/sequence/service-name weak values. This remains a finite corpus, not exhaustive breach detection; candidate passwords are never sent to an external service. See RESOURCE_CONTROLS.md for provenance and update boundaries. The length policy follows the single-factor guidance in [NIST SP 800-63B](https://pages.nist.gov/800-63-4/sp800-63b.html).

Names accept letters and common name punctuation, with a 50-character bound. Birth dates must be valid and correspond to an age of 18–120; phones use international `+` format. Supported country codes are NG/US/GB/CA/DE/FR/IN and document types are passport, national_id and drivers_license. New accounts receive an NGN wallet. Existing denominations remain unchanged. The inactive display-currency selector has been removed. Legacy `display_currency` API data is retained for compatibility, has no display/conversion effect, and never changes wallet funds or currency.

Registration validates content before creating a file, then creates user, wallet, pending KYC metadata and verification outbox together in one database transaction. Failed transactions remove only their newly created opaque encrypted file. File publication is exclusive, so identifier collisions cannot overwrite retained documents. A process interruption may leave an unreferenced encrypted file; the bounded cleanup command below handles old new-format staging files without touching referenced or legacy data.

## Browser sessions and recovery

Browser login/registration set a 30-minute HttpOnly session JWT cookie and readable double-submit CSRF cookie. Cookies use SameSite=Lax and Secure in production; production configuration already requires HTTPS. Protected mutations require `X-CSRF-TOKEN`. The legacy GET verification route also checks CSRF for cookie authentication because it can settle money. Authentication POSTs reject an explicit cross-origin Origin header. Browser credentials are no longer returned in JSON or stored in localStorage. The shared helper sends same-origin cookies/CSRF and redirects expired sessions to login. Header JWT authentication remains available to explicitly issued API/test clients, subject to the same current session-version and account-state checks; browser code does not use that path. [Flask-JWT-Extended cookie/CSRF design](https://flask-jwt-extended.readthedocs.io/en/stable/token_locations.html).

Every session is bound to the user's monotonic `session_version` and active state. Logout revokes all current sessions. Password changes verify the current password; reset, email confirmation/change, suspension and closure invalidate prior sessions. Financial operations and sensitive account mutations recheck the current session/state inside the serialized write boundary. Identity-detail edits invalidate KYC and require a new review; they do not relabel funds.

`/account` requests and consumes email verification/password recovery links. Recovery requests return the same eligibility-neutral response for existing and unknown valid addresses. Persistent per-IP and per-subject throttles limit login/challenge attempts. Challenges use random 256-bit tokens; only SHA-256 digests, purpose, target, expiry and session version are stored in the token table. Reset links expire after 30 minutes; email links after 24 hours. New issuance supersedes older challenges of the same purpose. Consumption is atomic and one-use, including simultaneous requests. Links use URL fragments and the browser removes the fragment immediately; referrers and API responses do not expose the token. Sensitive email changes require the current password and proof of the new address before changing it.

Mail is queued durably in the same business transaction, with encrypted payload and key ID. `deliver-account-mail` retries outside long-held database transactions. The adapter contract requires deduplication by durable message ID so send/ack failures do not repeat business actions or deliver duplicate mail. Testing uses an in-memory deduplicating mailbox; non-testing defaults to **no sender**, leaving mail pending. Do not claim an email was delivered until a reviewed external adapter and sandbox delivery are configured and accepted. The application only reports that eligible requests were queued. No real messages were sent during this batch.

## Documents and key recovery

New uploads use flat random opaque filenames under the configured root, never an email-derived directory or original filename. Filenames containing separators, drive/ADS colons or nulls are rejected. Limits are 5 MiB per document, 6 MiB per HTTP request, 20 million image pixels, and 1–20 PDF pages. Pillow decodes/verifies PNG/JPEG and rewrites them without source metadata. pypdf parses PDFs strictly; encrypted PDFs, scripts/actions, forms and embedded attachments are rejected. Extension/content mismatches and malformed content fail before persistence. This is bounded format validation, not a claim of antivirus scanning. Downloads are attachments with nosniff, no-store and a sandbox policy. [OWASP upload guidance](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html), [pypdf strict parsing](https://pypdf.readthedocs.io/en/stable/user/robustness.html).

New documents and encrypted outbox payloads record `KYC_KEY_ID` (default primary). Existing document paths are anchored to the configured upload root and retain the legacy key identity. `KYC_DECRYPTION_KEYS` is a private JSON mapping from old key IDs to their Fernet keys. The active ID must not appear in that old-key map. To rotate later, preserve every required old key, select a new active ID/key, map old IDs (including legacy), inventory dependent documents/outbox records, and rehearse authorized reads on a private copy before retiring any key. Missing/wrong keys or corrupt files return controlled recovery errors. No old document or key was rewritten in this batch; original recovery dependencies remain in the FXP-002 baseline.

Run staging cleanup first as a dry run:

```powershell
.\.venv\Scripts\python.exe -m flask --app app:create_app cleanup-staged-documents
# Only after reviewing the intended configured root and dry-run counts:
.\.venv\Scripts\python.exe -m flask --app app:create_app cleanup-staged-documents --apply
```

Cleanup considers only root-level `d-<24 hex digits>.tmp/.enc` files older than 24 hours that have no User or historical KycSubmission reference. It skips symlinks, all legacy filenames and referenced versions. It prints counts, not identity filenames. These commands were exercised only on synthetic files during implementation. They are not general document-retention deletion tools.

## Versioned KYC

Each submission records a unique per-user version, identity snapshot, encrypted document reference, key ID/digest, submitted time and state. States are pending, approved, rejected and needs_resubmission. Admin review requires the exact current version; stale decisions reject. Approval requires a current pending readable document, a named reviewer and review time. Self-review is forbidden. Rejection/revocation requires a reason; resubmission creates a new version and retains previous evidence/reviews. Identity changes create a needs_resubmission version. Audit events preserve each decision and document read; submission evidence and audit history cannot be deleted or rewritten through normal database updates.

Funding and test spending require an active account, verified email and current approved KYC, checked server-side under the financial write lock. Boolean input compatibility still requires an actual JSON Boolean; the admin UI uses explicit state/version/reason fields.

Legacy approvals are **not fabricated into attributable new reviews**. Migration preserves the old Boolean in `legacy_kyc_completed`, retains document references under a legacy version, and requires current resubmission/review. Existing email addresses are not marked verified without proof. This is a deliberate access transition to rehearse and communicate before upgrading retained accounts.

## Suspension and closure

Admin lifecycle operations support suspend, reactivate and close, with required reasons. Admin/self closure is forbidden here. Suspension preserves funds and history while revoking access. Reactivation increments the session version again; old sessions remain invalid. Closed accounts cannot be reopened by this API.

Closure requires zero available/reserved funds, no open reservations, no pending/unknown transactions and no pending/active eSIM orders. It retains user, wallets, postings, references, document versions, notifications and audits. No user DELETE occurs; database triggers also forbid deleting accounts/history. State, required audit, local notification and queued email commit together. Repeated closure is idempotent. External notification retries operate on the outbox, not by repeating closure.

Document retention is explicitly retain_for_review: closure is not an automatic erasure of identity or financial records. A later separately reviewed retention policy must govern any purge. Unexpected late authenticated payment success for an inactive account is recorded rather than discarded, and reconcile-money reports inactive-account funds for support review. There is no silent refund or balance deletion.

## Retained-data upgrade

The original database remains unchanged at `2044dec08b37`; the current model requires `g03020261204` (the account revision is `e02020261125`). Follow FINANCIAL_MIGRATIONS.md and the private recovery procedure on a separate restored copy first. The account migration rejects invalid or colliding normalized email keys before applying schema changes; the complete migration environment rolls back values/schema/revision on rejection. Historical migration scripts are unchanged. Original contact spelling, document references, amounts, IDs and old KYC evidence remain recoverable. Plan current email verification, KYC resubmission, key mappings and pending-mail handling before any retained environment switches to this model. Financial/account heads are forward-only; rollback uses reviewed private backups and reconciliation.

Sequence 4 adds upload budgets, pending-copy deduplication, bounded durable throttles and an offline password corpus. These are operational abuse controls, not a retention/purge policy. See [RESOURCE_CONTROLS.md](RESOURCE_CONTROLS.md).
