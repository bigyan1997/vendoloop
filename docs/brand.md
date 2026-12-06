# Brand: logo, icons and white-label rules

All brand files are in `frontend/public/brand/` and are served at `/brand/...`.
The kit's own `README.md` in that folder lists every file and size.

## The logo

"V into loop": the V's second stroke keeps going and becomes an open loop, with a yellow dot at
the end (V = vendor, loop = the delivery run and repeat orders, dot = the van). The wordmark is
**VENDOLOOP** in Plus Jakarta Sans ExtraBold with **LOOP** in orange. The SVGs have the
letters converted to shapes, so no font is needed.

## Which file where

| Use | File (under `/brand/`) |
|---|---|
| Nav bar, anything under 64px tall, on light | `svg/vendoloop-logo-horizontal.svg` |
| Same, on charcoal `#1C222B` | `svg/vendoloop-logo-horizontal-on-dark.svg` |
| Hero sections, slides, signage (64px and up), on white | `svg/vendoloop-logo-stacked-outline.svg` |
| Same, on charcoal | `svg/vendoloop-logo-stacked-outline-on-dark.svg` |
| Icon only | `svg/vendoloop-mark.svg` / `svg/vendoloop-mark-on-dark.svg` (outline versions for large sizes) |
| Single colour (invoices, stamps, decals) | the `-black` and `-white` files |
| Places that don't take SVG | `png/` (horizontal by height, stacked and mark by width) |
| Browser tab, phone home screen | `favicon/` (already linked in `frontend/index.html`) |
| Link previews and social accounts | `social/` |
| Emails | `email/email-header-1200x200.png`, `email/email-signature-logo-h48.png` |
| Printers, van signage | `print/` (vector PDFs and 300 dpi PNGs) |

## Rules

- Use the colour logo by default; single-colour only where colour isn't possible.
- **Outline files** have a hollow centre filled with the background colour. Use the light file
  on white and the `-on-dark` file on charcoal `#1C222B` only. Never on photos.
- `-on-dark` PNGs look broken in an image viewer (white letters on transparent). That's expected.
- Never rotate the logo, recolour the dot, close the loop or add an arrow.

## White-label: whose brand shows where

| Where | Brand shown |
|---|---|
| Vendoloop's own site (`vendoloop.com.au`): homepage, pricing, signup | Vendoloop: full logo, favicon, social images |
| Billing emails from Vendoloop | Vendoloop |
| A wholesaler's site (`northside.vendoloop.com.au`): café portal, admin, rep app, landing page | **The wholesaler**: their logo (or initials), name and `brand_color` from `/api/v1/tenant-config` |
| Bottom of the sidebar and the landing-page footer on a wholesaler's site | Small "Powered by VENDOLOOP" |

So the favicon and page title in `index.html` are Vendoloop's defaults; on a wholesaler's site
the React app replaces them with the wholesaler's when it loads `tenant-config`.

## Still to do

- `og:image` / `twitter:image` tags need a full URL (`https://vendoloop.com.au/brand/social/...`).
  Add them when the domain is live.
- `favicon/site.webmanifest` is for an installable app. It says "Vendoloop" with `start_url: "/"`,
  which suits Vendoloop's site only. The rep app (later) needs a per-wholesaler manifest.

## Colours

Charcoal `#1C222B` · Burnt orange `#C2410C` · Flame (on dark only) `#F97316` · Sun (the dot) `#FBBF24`.
The full palette is in `frontend/src/index.css`.
