# Application design

The FxPort design kit is applied to all 15 Flask/Jinja page templates as of 3 December 2026. The application retains its existing backend, endpoint names, vanilla JavaScript request helpers, cookie/CSRF sessions and monetary contracts. No build tool or runtime dependency was added.

## Design ownership

- `design/fxport/` is the complete standalone reference kit, with its own README and interactive studies. Its examples are illustrative, not application code.
- `static/design/tokens.css` supplies the application palette, spacing, typography and shape values.
- `static/design/fonts/` contains self-hosted Public Sans and IBM Plex Mono, original licences and source/hash records.
- `static/design/logos/`, `icons/` and `patterns/` contain the project artwork. `route-reverse.svg` adapts the route graphic for the blue landing panel.
- `static/css/style.css` implements the responsive application layout and components. It replaces the earlier gradient/shadow styles. Field, button, panel and table shapes differ by function.
- `templates/base.html` owns the header, active navigation, SVG icon macro, footer, skip link, notification shell and loading treatment. `static/js/shell.js` owns presentation helpers and keyboard behaviour for the mobile menu.

When updating shared tokens or artwork, reconcile the corresponding kit and application copies. Keep the standalone manual's layout and sample scripts out of the application. The application uses live API data and does not import kit sample balances, people, activation credentials or purchase simulations.

## Applied screens

The landing, sign-in, registration, recovery, overview, wallet, funding, catalog, orders, transactions, identity/security, payment confirmation, administration and order/refund exception pages share the new system. Tables retain their own labelled, keyboard-focusable horizontal scroll regions on small screens. Forms keep their original IDs, names, validation rules and request payloads.

Catalog destinations are filtered locally from reviewed server offers. Quote confirmation requires the customer to acknowledge device compatibility. Cancelling an unsubmitted quote returns focus to its action. Once submission begins, cancellation and destination changes are blocked while its result is uncertain; retries retain the same quote and idempotency key. Installation details remain gated by the server's readiness flag and can be concealed by removing the revealed content from the page. Their print output is suppressed.

Navigation, notifications, status text and touch targets remain readable without relying on colour alone. There are no gradients, glass effects, shadows, emoji UI icons or decorative animation. Reduced-motion preferences disable colour transitions. Local fonts and icons require no third-party requests.

## Verification

- Full regression suite: 318 tests and nine subtests passed with warnings treated as errors.
- Real-browser checks: 56 layouts over 1440, 768, 390 and 320 px, spanning public/recovery, authenticated customer and administrator pages. No page-wide overflow, duplicate IDs, missing static assets, external runtime requests or script errors were detected in these checks.
- Interactions: real cookie login/logout, unavailable funding, destination filtering, exact quote price, device acknowledgement, quote cancellation focus, pending/failed/ready order distinctions, private activation reveal/conceal, receipt download, customer empty states, account editing/reset, mobile menu, notification dismissal and reduced motion.
- Recovery scenario: the server accepted a synthetic purchase, the browser lost its response, and a retry reused the same quote/key. Two submissions produced one order and one reservation.
- Original template IDs and form field attributes were compared before application. Existing backend source, migrations, locks, retained database/documents and Git index were fingerprinted for preservation.

These checks used new disposable databases, synthetic accounts and fixture adapters. External provider, mail, hosted staging and release acceptance remain open under the implementation plan. Visual adoption does not change the HOLD release decision. PDF receipt generation and the unbound external mail transport retain their existing backend implementation; kit communication specimens are references for later integration.
