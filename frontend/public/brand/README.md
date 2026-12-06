# Vendoloop brand kit

Copy this whole folder into your project as `frontend/public/brand/`.
All SVGs have the wordmark converted to shapes, so they look the same everywhere
(no font needed).

## Folders

| Folder | What's in it | Use it for |
|---|---|---|
| `svg/` | Master vector files | Website, React components, anything that can scale |
| `png/` | Transparent PNGs at several sizes | Places that don't accept SVG (docs, slides, marketplaces) |
| `favicon/` | Browser, iOS, Android and PWA icons + `site.webmanifest` | The `<head>` of the site |
| `social/` | Open Graph, X/Twitter, LinkedIn, Facebook, profile picture | Link previews and social accounts |
| `email/` | Email header (600px wide @2x) + signature logo | Transactional emails, Gmail signature |
| `print/` | Vector PDFs + 300 dpi PNGs | Printers, invoices, stickers, van signage |

## Which logo where

- **Nav bar / small (under 64px):** `svg/vendoloop-logo-horizontal.svg` (on light) or `-on-dark.svg`
- **Hero / big (64px and up):** `svg/vendoloop-logo-stacked-outline.svg` (on white) or `-on-dark.svg` (on #1C222B)
- **Icon only:** `svg/vendoloop-mark.svg` / `-on-dark.svg`; outline versions for large sizes
- **Single colour:** `-black` and `-white` versions (invoices, stamps, vinyl decals)
- Outline files have a hollow centre in the background colour, so use them only on white
  (light file) or charcoal #1C222B (dark file). Never put them on photos.

## PNG sizes

- Horizontal logo: heights 32, 64, 128, 256 px (`-h32` … `-h256`)
- Stacked logo: widths 360, 720, 1440 px
- Mark: widths 64, 128, 256, 512 px

## Favicon / PWA set

| File | Size | For |
|---|---|---|
| `favicon.ico` | 16, 32, 48 | Old browsers, Windows |
| `favicon.svg` | vector | Modern browsers |
| `favicon-16x16.png` … `favicon-64x64.png` | 16–64 | Browser tabs |
| `apple-touch-icon.png` | 180 | iPhone / iPad home screen |
| `android-chrome-192x192.png`, `-512x512.png` | 192, 512 | Android, PWA install |
| `maskable-512x512.png` | 512 | Android adaptive icons (safe zone) |
| `mstile-150x150.png` | 150 | Windows tiles |
| `site.webmanifest` | — | PWA manifest (rep app) |

## Social

| File | Size |
|---|---|
| `og-image-1200x630.png` | Link previews (Facebook, LinkedIn, Slack, iMessage) |
| `twitter-card-1200x675.png` | X/Twitter large card |
| `linkedin-banner-1584x396.png` | LinkedIn company cover |
| `facebook-cover-1640x624.png` | Facebook page cover |
| `profile-avatar-1080.png` | Profile picture everywhere (gets cropped to a circle, the mark is centred) |

## Paste into `index.html` `<head>`

```html
<link rel="icon" href="/brand/favicon/favicon.ico" sizes="48x48">
<link rel="icon" href="/brand/favicon/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/brand/favicon/apple-touch-icon.png">
<link rel="manifest" href="/brand/favicon/site.webmanifest">
<meta name="theme-color" content="#1C222B">
<meta property="og:image" content="https://YOUR-DOMAIN/brand/social/og-image-1200x630.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="https://YOUR-DOMAIN/brand/social/twitter-card-1200x675.png">
```

## Colours

Charcoal `#1C222B` · Burnt orange `#C2410C` · Flame (on dark) `#F97316` · Sun (dot) `#FBBF24`

Font: Plus Jakarta Sans (ExtraBold 800 for the wordmark, Bold 700 for the tagline). Open Font License.
