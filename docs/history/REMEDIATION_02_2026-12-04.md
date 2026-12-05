# Remediation sequence 2: request and task recovery

Implemented and verified locally on 4 December 2026. Findings addressed: FXA-003, FXA-009, FXA-010, FXA-011, FXA-012, FXA-013 and FXA-025. The original 3 December audit remains unchanged. Release is HOLD.

## Purchase intent

A submitted order retains its original quote and idempotency key through uncertain responses, navigation, reloads, logout and other tabs. Other plans pause while that request needs review. Checking or retrying uses the original references; no write is replayed automatically. Existing pending or uncertain orders require an explicit acknowledgement before a separate purchase. Same-origin Web Locks coordinate submission across tabs; unavailable storage or tab coordination disables purchasing while leaving browsing/history accessible. Failed cross-tab synchronization also keeps purchasing paused until a successful reload.

One account-scoped localStorage item contains only the opaque account subject, quote reference, random idempotency key and quote deadline. It contains no credentials, names, email, payment amount, identity document, profile draft or activation data. These references confer no authorization: the server authenticates and checks ownership. An unresolved marker survives logout intentionally and is removed only after authoritative resolution or a definite insufficient-funds rejection. Users can remove browser storage themselves; pending server orders still require acknowledgement on return. This storage is a minimal recovery aid, not a replacement for server history or a complete published retention/privacy policy (FXA-004 remains open).

The new authenticated, read-only `/api/orders/intent` takes the original references in headers, validates account ownership and returns an existing order or the original quote deadline with server time. The absence check is serialized with order creation. An absent request may be cleared only after the server confirms its quote has expired. Immutable quote records, create/reserve accounting, schema and migrations are unchanged. A submitted request is not described as cancelled.

## Requests, recovery and edits

The shared request helper limits reads to 20 seconds, writes to 30 seconds, and document transfers to 60 seconds, including response bodies. Client timeout or interruption means a submitted write may have completed. Funding retries retain the original key and amount in the open page. Existing server financial idempotency remains authoritative.

One-time recovery confirmation is single-flight; success cannot be overwritten by a duplicate submission. Account fragments initialize on same-document navigation and are immediately removed from the URL. Tokens stay only in the active closure, never DOM attributes or browser storage. Superseded responses cannot replace a newer link's state. An uncertain confirmation directs the customer to check sign-in before obtaining a new link.

Profile field revisions protect input typed before load or during save/reload. Dirty forms warn before leaving, and an explicit discard restores known server values. Drafts stay only in the open DOM. Notification Escape/click handlers are registered before network work, with retryable inline failures.

## Session recovery

The profile endpoint exposes only current-token expiry, server time and an exact string account subject alongside existing profile data. Credentials remain HttpOnly; cookie, CSRF, active-account, session-version, KYC and role checks remain in force. The existing 30-minute JWT lifetime is unchanged. A warning appears two minutes before expiry. Expiry hides private main content and opens a native modal, clearing passwords and selected files. Reauthentication must be for the same account and does not resubmit any action. Unsaved non-secret fields remain in the open page; leaving/reloading may discard them. Return destinations are an exact path allowlist without query, fragment or external URL. Specialist assistive-technology and formal timing/accessibility acceptance remain unverified.

## Validation and boundaries

The candidate and main checkout each pass 331 pytest tests with nine subtests and all warnings as errors. The seven Node request/action checks are included in that suite. Local Chromium completed the recovery journeys with zero page-script errors. An accepted response-loss retry made two HTTP attempts with the same key/body, one order and one 50,000-minor-unit reservation. Repeated confirmation made one consume request. Desktop and 320px screenshots were inspected.

Retained customer data, original keys/configuration, historical migrations and the existing Git index were fingerprinted and preserved. No migration, provider call, real payment, credential rotation, deployment, staging or commit was performed. Sequence 3 and all authentic provider/payment/mail/hosted acceptance gates remain open. Browser test state, synthetic harness endpoints and private fingerprint manifests are excluded from application source.
