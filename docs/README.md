# Vendoloop docs

Plain-language notes on how Vendoloop is built and why. They're updated in the same commit
as the code they describe, so they should always match `main`.

| Doc | What's in it |
|---|---|
| [guide.md](guide.md) | **Start here:** every feature that works today and how to use it |
| [architecture.md](architecture.md) | The big picture: apps, API versioning, how a request finds its wholesaler |
| [decisions.md](decisions.md) | Dated log of decisions and the reasons behind them |
| [frontend.md](frontend.md) | The React app: which site, pages, signing in, token handling |
| [security.md](security.md) | Security headers, CI security checks, Dependabot, what's left before launch |
| [brand.md](brand.md) | Logo files, which one to use where, white-label rules |
| [modules/common.md](modules/common.md) | Shared helpers: money and GST, Sydney time, domain errors, images, rich text |
| [modules/tenants.md](modules/tenants.md) | Wholesalers (tenants), plans and limits, host lookup, `tenant-config` |
| [modules/catalog.md](modules/catalog.md) | Products, variants, categories, suppliers, cutoff fallback, CSV import, café browsing |
| [modules/accounts.md](modules/accounts.md) | People, cafés (customers), memberships and roles, passwords, audit log |
| [modules/pricing.md](modules/pricing.md) | Price lists and quantity breaks, customer groups, prices for one café, `get_price()` |
| [modules/orders.md](modules/orders.md) | Cart, checkout, orders, delivery days, minimum order, statuses, office changes, emails |
| [modules/standing.md](modules/standing.md) | Regular orders: the weekly template, the nightly job, holidays, pause and skip |
| [modules/pages.md](modules/pages.md) | A wholesaler's own website pages (About us, FAQs…): rich-text content, menu, photos, plan limit |
| [modules/marketing.md](modules/marketing.md) | Vendoloop's own website: homepage, pricing, the waitlist ("Start free trial") |

Setup and everyday commands are in the [main README](../README.md).

## Writing a module doc

Each backend app gets `docs/modules/<app>.md` with these sections:

1. **What it's for:** one paragraph.
2. **Models:** fields that matter and why.
3. **Functions to call:** services (writes) and selectors (reads) other apps may use.
4. **API endpoints:** method, URL, who can call it, example response.
5. **Business rules:** the rules it enforces, and where.
6. **Tests:** what is covered and how to run them.
