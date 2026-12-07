# `pages`: a wholesaler's own website pages

## What it's for

Next to the landing page, a wholesaler can add their own pages, such as "About us", "Delivery
information", "FAQs" or "Terms of trade". They write each page in a **rich-text editor** (like
a simple Word): headings, bold/italic/underline, lists, quotes, divider lines, links, photos
and buttons. It's saved as checked JSON (`common/richtext.py`), never HTML, so a page can't
break the site's look or run code. Published pages show at `/pages/<address>` and can go in the site's top menu (more than
three fold under **More**), the footer, both, or neither (link only).

## Models

Both inherit `TenantModel`.

### `Page`

| Field | Meaning |
|---|---|
| `title` | Up to 80 characters. Shown as the page's heading and in the menu |
| `slug` | The address: `about-us` → `/pages/about-us`. Lowercase letters, numbers and single hyphens, up to 60. Unique per wholesaler (`page_slug_unique_per_tenant`) |
| `content` | The page as rich-text JSON (below), checked by `pages/content.py` on every save |
| `status` | `draft` (only the admin sees it) or `published` |
| `in_header`, `in_footer` | Where the published page is linked. New pages: top menu yes, footer no |
| `position` | Menu order (lowest first) |

### `PageImage`

A photo uploaded for one page (`page` FK, deleted with the page). Saved through `add_image`
only, so always a clean WebP of at most 1,600 px (see `common/images.py`). Stored under
`tenants/<tenant id>/pages/`. A photo in the content refers to it by id.

### Content

The editor's document (Tiptap's JSON). `pages/content.py` checks it with the **page** profile
from `common/richtext.py` and rebuilds it, so only these survive:

| Piece | Saved as |
|---|---|
| Paragraph, line break | `paragraph`, `hardBreak` |
| Heading, small heading | `heading` with `level` 2 or 3 |
| Bullet / numbered list | `bulletList` / `orderedList` (`start`) with `listItem`s |
| Quote, divider line | `blockquote`, `horizontalRule` |
| Bold, italic, underline, link | marks on text; a link keeps only `href` |
| Photo | `photo` with `image` (a `PageImage` id on this page), `alt`, `caption` (each up to 200) |
| Button | `button` with `label` (up to 40) and `link`: `apply`, `login`, `home` or `/pages/<slug>` |

Anything else (other node types, styles, colours, HTML, unknown settings) is refused or
dropped. At most 30,000 characters, 3,000 pieces and 8 levels of nesting on a page, and 30
photos. Blank lines at the start and end are dropped.

**Links in text** may go to `https://` websites (opened in a new tab, marked `nofollow`),
`mailto:` and `tel:` links, or the wholesaler's own site (`/welcome`, `/welcome#apply`,
`/login`, `/pages/<slug>`). `javascript:`, `data:`, plain `http://`, `//other-site` and
addresses with a username are refused. **Buttons** only go to places on their own site.

Pages saved in the earlier block format were converted by migration `0003_rich_text_content`.

## Functions to call

**Selectors** (`pages/selectors.py`):

| Function | Returns |
|---|---|
| `pages_for_admin(tenant)` | Every page, in menu order, with its photos |
| `page_count(tenant)` | How many pages count toward the plan (all of them, drafts too) |
| `published_page(tenant, slug)` | The published page, or `None` |
| `menu(tenant)` | `[{title, slug, in_header, in_footer}]` for published pages in the menu or footer. Used by `tenant-config` |
| `image_urls(page)`, `images_of(page)` | The page's photos |

**Services** (`pages/services.py`), all audit-logged:

| Function | What it does |
|---|---|
| `create_page(request, tenant, data)` | Locks the wholesaler row, checks the `pages` plan limit, adds the page at the end of the menu. `pages.page.created` |
| `update_page(request, page, data)` | Photos in the content must be this page's own photos (`unknown_image`). Photos no longer used are deleted (files too, after the save commits). `pages.page.updated` |
| `delete_page(request, page)` | Deletes the page, its photos and their files. `pages.page.deleted` |
| `add_image(request, page, upload)` | Checks and re-saves the photo (5 MB, 1,600 px). `too_many_images` past 30. `pages.image.uploaded` |
| `reorder_pages(request, tenant, ids)` | New menu order; `ids` must list every page exactly once (`bad_order`). `pages.reordered` |

Errors: `slug_taken` (another page has that address), `unknown_image`, `too_many_images`,
`bad_order`, and `plan_limit_reached` from entitlements.

## API endpoints

Under `/api/v1/pages/`. "Admin" = owner or staff with two-factor on.

| Method | URL | Who | What |
|---|---|---|---|
| GET | `/pages/` | Admin | Every page with `content` (photos carry `url` too, for the editor; it's ignored when saving) and `images` (`[{id, url}]`) |
| POST | `/pages/` | Owner | New page. 403 with an upgrade message at the plan limit |
| GET, PATCH, DELETE | `/pages/<id>` | GET admin, others owner | One page |
| POST | `/pages/<id>/images` | Owner (30 an hour) | Upload a photo (form field `file`). Returns `{id, url}` to put in a photo |
| PUT | `/pages/order` | Owner | `{"ids": [3, 1, 2]}`. Returns the list in its new order |
| GET | `/pages/public/<slug>` | Anyone | `{title, slug, content}` for a **published** page of this site. Photos carry `url` instead of `image`, and a photo whose file is gone is left out. Drafts, unknown addresses and other wholesalers' pages are all a plain 404 |

`tenant-config` includes `menu`, and the admin overview's `usage` includes `pages`.

## Business rules

- **Plan limit `pages`:** Starter 3, Growth 10, Pro unlimited (decided 07/12/2026, see
  decisions). Drafts count. Above the limit after a downgrade nothing is deleted; only new
  pages are blocked. Set on existing plans by migration `0002_plan_page_limits`.
- Only the owner changes pages; staff can look (same as the landing page and branding).
- Visitors only ever see published pages of the site they're on.
- All checks are in the serializer and services, not only the editor.

## Tests

`pages/tests/test_content.py` (every node, mark and attribute rule, bad links such as
`javascript:` and `http://`, size and nesting limits, converting old pages) and `pages/tests/test_pages_api.py`
(owner/staff/customer/visitor access, plan limit with drafts and unlimited, addresses unique
per wholesaler, photos from another page refused, non-images refused, unused photos and a
deleted page's photos cleaned up, reorder, drafts hidden, another wholesaler's pages
invisible, menu in tenant-config, page usage on the dashboard, a photo `url` sent back is
ignored, a missing photo is left out, bad content refused with a message).

```bash
cd backend && source .venv/bin/activate && pytest pages
```
