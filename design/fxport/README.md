# FxPort design kit v1.0

Proposed identity and interface system, prepared 3 December 2026. This local kit does not modify the Flask application, connect providers, create accounts or move money.

Open `index.html` with its neighbouring files intact. For a predictable local preview, serve this directory: `python -m http.server 5082 --bind 127.0.0.1`, then open `http://127.0.0.1:5082/`. No package installation or build is required. All fonts are local; the kit makes no external runtime requests.

## Contents

- `index.html`: 25 chapters and 11 interactive customer/admin screen studies.
- `tokens.json`, `tokens.css`: portable typed design values and prefixed CSS variables.
- `components.css`: scoped application-facing components; `kit.css` styles the reference manual.
- `screen-studies.js`, `kit.js`, `icon-data.js`: standalone illustrative interactions, with no application API calls or credential persistence.
- `assets/logos/`: outlined horizontal/stacked/monochrome/reverse lockups and SVG favicons.
- `assets/icons/`: 24 original line icons and an SVG sprite.
- `assets/fonts/`: original Public Sans / IBM Plex Mono files, their SIL OFL licences and source/hash records.
- `assets/communications/`: fictional verification-email and receipt specimens.
- `assets/patterns/`: a restrained route graphic.

Use the kit's “Print guide” control for a print-friendly view. Interactive states are only printed as currently displayed; the live HTML is the complete reference.

## Adoption

The blue/white foundation is retained with stronger ink text, Public Sans typography, distinct functional corner treatments and open layouts. No gradients, glowing decoration, glass effects, default dark interface, generic drop shadows, decorative left-stripe cards, default Inter, emoji UI, pulsing markers, marquees or spring motion are used.

Integrate tokens and components screen by screen in the existing Flask/Jinja/vanilla-JavaScript application. Keep endpoint names, required DOM IDs, cookie/CSRF/session checks, exact monetary values, immutable references and payment/order recovery contracts intact. Do not replace the application's existing CSS/markup wholesale with this manual's shell.

All prices, balances, people, dates and activation details in the studies are fictional. Example installation addresses end in example.invalid and cannot activate service. Product, provider, legal and hosted staging acceptance remain separate from approval of this design direction.

## Asset rights

FxPort artwork and interface examples were created for this project. Reference kits informed breadth and documentation structure; their logos/assets were not copied. Font files retain their original licences. SVG wordmarks are outlined. Brand registration/clearance is a separate owner decision. No proprietary icon or stock-image dependency is bundled.
