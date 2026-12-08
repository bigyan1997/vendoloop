import { useMemo, useState } from 'react'
import { Link } from 'react-router'
import { apiPost } from '../../shared/api'
import Button from '../../shared/components/Button'
import CsvImportDialog from '../../shared/components/CsvImportDialog'
import { Badge, Card, ConfirmDialog, Dialog, EmptyState, Loading, PageHeader, SearchInput, SelectField, Toggle } from '../../shared/components/ui'
import { branchIds, categoryOptions, inTreeOrder } from '../../shared/categories'
import { datedName, downloadCsv } from '../../shared/csv'
import { countLine, money, plural } from '../../shared/format'
import useApi from '../../shared/useApi'
import { ProductPreview } from '../../portal/ProductViews'
import { ErrorAlert } from '../pricing/shared'

const ACTION = 'inline-flex min-h-11 items-center rounded-lg px-2.5 text-sm font-bold text-primary hover:bg-primary/10'

// The admin's product in the shape the customer catalogue uses, at base prices.
function asCustomerSees(product) {
  const variants = product.variants.filter((v) => !v.archived_at && v.is_active)
  return { ...product, image_url: product.photo_url, variants: variants.map((v) => ({ ...v, price: v.base_price, breaks: [] })) }
}

const IMPORT_PATHS = { preview: 'catalog/import/preview', commit: 'catalog/import/commit', template: 'catalog/import/template' }

const IMPORT_SOURCES = [
  {
    value: 'b2bwave',
    label: 'B2B Wave export',
    intro: (
      <>
        <p>Upload the file from B2B Wave (Products, Export) as it is. One row there becomes one product here.</p>
        <p className="mt-2">
          The first price column becomes the base price (other price lists are left out: set them up here). Categories like “Breads/Loaves” become “Breads – Loaves”. The size comes from
          the name (“Box of 12”), and options like Cut come across. We check the whole file first and list anything we had to leave out. Nothing is saved until you click Import.
        </p>
      </>
    ),
    inactiveLabel: 'Also bring in products that are switched off in B2B Wave (they come in hidden)',
  },
]

// What a B2B Wave file had that didn't come across as it was.
function B2BWaveNotes({ notes }) {
  const items = [
    notes.skipped_inactive > 0 && `${notes.skipped_inactive} switched-off ${plural('product', 'products')(notes.skipped_inactive)} left out.`,
    notes.hidden_private.length > 0 && `Private in B2B Wave, so hidden here until you choose who sees them: ${notes.hidden_private.join(', ')}.`,
    notes.duplicate_skus.length > 0 && `SKU used twice, kept once: ${notes.duplicate_skus.map((d) => `row ${d.row} (${d.sku}, ${d.name})`).join('; ')}.`,
    notes.renamed.length > 0 && `Same name as another product, so the SKU was added: ${notes.renamed.map((d) => d.to).join('; ')}. Rename them if you like.`,
    notes.options_to_add.length > 0 &&
      `B2B Wave didn't export the choices for these options. Add them on the product's page: ${notes.options_to_add.map((o) => `${o.product} (${o.option})`).join('; ')}.`,
    notes.descriptions_shortened > 0 && `${notes.descriptions_shortened} long ${plural('description', 'descriptions')(notes.descriptions_shortened)} shortened to 2,000 characters.`,
  ].filter(Boolean)
  if (!items.length) return null
  return (
    <div className="rounded-xl border border-line bg-canvas p-4 text-sm text-body">
      <p className="font-bold text-ink">Good to know</p>
      <ul className="mt-2 flex max-h-56 list-disc flex-col gap-1.5 overflow-y-auto pl-5">
        {items.map((text) => (
          <li key={text}>{text}</li>
        ))}
      </ul>
    </div>
  )
}

function summariseImport(r) {
  const products = countLine(plural('product', 'products'), [
    [r.products_created, 'added'],
    [r.products_updated, 'updated'],
  ])
  const variants = countLine(plural('size', 'sizes'), [
    [r.variants_created, 'added'],
    [r.variants_updated, 'updated'],
    [r.variants_unchanged, 'unchanged'],
  ])
  // The server lists the names of new categories and suppliers.
  const named = (names, one, many) =>
    names?.length > 0 && `New ${names.length === 1 ? one : many}: ${names.slice(0, 8).join(', ')}${names.length > 8 ? ` and ${names.length - 8} more` : ''}`
  const extra = [named(r.categories_created, 'category', 'categories'), named(r.suppliers_created, 'supplier', 'suppliers')].filter(Boolean)
  return [products, variants, ...extra].join('. ')
}

// "$4.50" or "$4.50 – $12.00" across a product's live sizes.
function priceRange(variants) {
  const prices = variants.filter((v) => !v.archived_at).map((v) => Number(v.base_price))
  if (!prices.length) return ''
  const low = Math.min(...prices)
  const high = Math.max(...prices)
  return low === high ? money(low) : `${money(low)} – ${money(high)}`
}

export default function ProductsPage() {
  const [view, setView] = useState('live')
  const products = useApi(view === 'live' ? 'catalog/products' : 'catalog/products?archived=1')
  const categories = useApi('catalog/categories')
  const suppliers = useApi('catalog/suppliers')
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [visibility, setVisibility] = useState('')
  const [importing, setImporting] = useState(false)
  const [viewing, setViewing] = useState(null) // product shown as customers see it
  const [archiving, setArchiving] = useState(null) // product to archive or restore

  const names = useMemo(
    () => ({
      category: Object.fromEntries(inTreeOrder(categories.data).map((c) => [c.id, c.path])),
      supplier: Object.fromEntries((suppliers.data || []).map((s) => [s.id, s.name])),
    }),
    [categories.data, suppliers.data],
  )

  const shown = useMemo(() => {
    const term = search.trim().toLowerCase()
    const branch = category ? branchIds(categories.data, category) : null // with subcategories
    return (products.data || []).filter(
      (p) =>
        (!branch || branch.has(p.category)) &&
        (!visibility ||
          (visibility === 'showing' && p.is_active) ||
          (visibility === 'hidden' && !p.is_active) ||
          (visibility === 'restricted' && p.privacy_groups.length > 0)) &&
        (!term || p.name.toLowerCase().includes(term) || p.variants.some((v) => v.sku.toLowerCase().includes(term))),
    )
  }, [products.data, categories.data, search, category, visibility])

  // Same columns as the import template, so the file can be edited and imported back.
  function exportShown() {
    const rows = shown.flatMap((p) => p.variants.filter((v) => !v.archived_at).map((v) => ({ p, v })))
    downloadCsv(datedName(view === 'live' ? 'products' : 'archived-products'), [
      { label: 'sku', value: ({ v }) => v.sku },
      { label: 'product', value: ({ p }) => p.name },
      { label: 'variant', value: ({ v }) => v.name },
      { label: 'unit', value: ({ v }) => v.unit },
      { label: 'price_ex_gst', value: ({ v }) => v.base_price },
      { label: 'gst', value: ({ v }) => (v.gst_applicable ? 'yes' : 'no') },
      { label: 'category', value: ({ p }) => names.category[p.category] },
      { label: 'pack_size', value: ({ v }) => Number(v.pack_size) },
      { label: 'extra_categories', value: ({ p }) => (p.extra_categories || []).map((id) => names.category[id]).filter(Boolean).join('; ') },
      { label: 'supplier', value: ({ p }) => (p.supplier ? names.supplier[p.supplier] : '') },
      { label: 'description', value: ({ p }) => p.description },
      { label: 'active', value: ({ v }) => (v.is_active ? 'yes' : 'no') },
      { label: 'cutoff_days_before', value: ({ v }) => v.cutoff_days_before ?? '' },
      { label: 'cutoff_time', value: ({ v }) => (v.cutoff_time ? v.cutoff_time.slice(0, 5) : '') },
    ], rows)
  }

  const failed = [products, categories, suppliers].find((r) => r.status === 'error')
  const ready = [products, categories, suppliers].every((r) => r.status === 'ready')

  return (
    <>
      <PageHeader
        eyebrow="Catalogue"
        title="Products"
        intro="Everything customers can order. Each product has one or more sizes (e.g. 800g loaf, case of 6), each with its own SKU, base price and GST setting. Prices are ex GST."
        actions={
          <>
            <Button variant="outline" onClick={exportShown} disabled={!shown.length}>
              Export CSV
            </Button>
            <Button variant="outline" onClick={() => setImporting(true)}>
              Import
            </Button>
            <Link to="/admin/products/new" className="inline-flex min-h-11 items-center rounded-[10px] bg-primary px-5 font-bold text-white hover:bg-primary-hover">
              New product
            </Link>
          </>
        }
      />

      <div className="mt-8 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <Toggle
          label="Which products"
          value={view}
          onChange={setView}
          options={[
            { value: 'live', label: 'In catalogue' },
            { value: 'archived', label: 'Archived' },
          ]}
        />
        <div className="flex flex-col gap-3 sm:flex-row">
          <SelectField
            label="Category"
            hideLabel
            className="sm:w-56"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            options={[{ value: '', label: 'All categories' }, ...categoryOptions(categories.data)]}
          />
          <SelectField
            label="Who sees it"
            hideLabel
            className="sm:w-52"
            value={visibility}
            onChange={(e) => setVisibility(e.target.value)}
            options={[
              { value: '', label: 'Any status' },
              { value: 'showing', label: 'Shown to customers' },
              { value: 'hidden', label: 'Hidden' },
              { value: 'restricted', label: 'Only some customers' },
            ]}
          />
          <SearchInput className="sm:w-72" label="Search name or SKU" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
      </div>

      <div className="mt-4">
        {failed && <ErrorAlert error={failed.error} />}
        {!failed && !ready && <Loading>Loading products…</Loading>}
        {ready && products.data.length === 0 && (
          view === 'live' ? (
            <EmptyState
              title="No products yet"
              action={
                <div className="flex flex-wrap justify-center gap-2">
                  <Button variant="outline" onClick={() => setImporting(true)}>
                    Import
                  </Button>
                  <Link to="/admin/products/new" className="inline-flex min-h-11 items-center rounded-[10px] bg-primary px-5 font-bold text-white hover:bg-primary-hover">
                    New product
                  </Link>
                </div>
              }
            >
              Add products one by one, or import your whole price list from an Excel or CSV file.
            </EmptyState>
          ) : (
            <EmptyState title="Nothing archived">Archived products are kept here so old orders still make sense. You can restore them.</EmptyState>
          )
        )}
        {ready && products.data.length > 0 && (
          <Card className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-[15px]">
              <caption className="sr-only">Products</caption>
              <thead>
                <tr className="border-b border-line text-xs font-semibold text-muted">
                  <th scope="col" className="px-5 py-3 font-semibold">Product</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Category</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Supplier</th>
                  <th scope="col" className="px-3 py-3 text-right font-semibold">Sizes</th>
                  <th scope="col" className="px-3 py-3 text-right font-semibold">Base price</th>
                  <th scope="col" className="px-5 py-3 text-right font-semibold">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {shown.map((p) => {
                  const live = p.variants.filter((v) => !v.archived_at)
                  return (
                    <tr key={p.id} className="border-b border-line/70 last:border-0 hover:bg-canvas/60">
                      <td className="px-5 py-3">
                        <div className="flex items-center gap-3">
                          <span className="flex size-11 shrink-0 items-center justify-center overflow-hidden rounded-lg border border-line bg-canvas">
                            {p.photo_url && <img src={p.photo_url} alt="" className="size-full object-cover" loading="lazy" />}
                          </span>
                          <div>
                            <Link to={`/admin/products/${p.id}`} className="font-bold text-ink hover:text-primary hover:underline">
                              {p.name}
                            </Link>{' '}
                            {!p.is_active && !p.archived_at && <Badge>Hidden</Badge>}{' '}
                            {p.privacy_groups.length > 0 && <Badge tone="brand">Only some customers</Badge>}
                            <span className="block text-sm text-muted">{live.map((v) => v.sku).join(', ')}</span>
                          </div>
                        </div>
                      </td>
                      <td className="px-3 py-3 text-sm">{names.category[p.category]}</td>
                      <td className="px-3 py-3 text-sm">{p.supplier ? names.supplier[p.supplier] : <span className="text-muted">None</span>}</td>
                      <td className="px-3 py-3 text-right tabular-nums">{live.length}</td>
                      <td className="px-3 py-3 text-right tabular-nums">{priceRange(p.variants)}</td>
                      <td className="px-5 py-1.5">
                        <div className="flex items-center justify-end gap-1 whitespace-nowrap">
                          <button type="button" onClick={() => setViewing(p)} aria-label={`View ${p.name} as customers see it`} className={ACTION}>
                            View
                          </button>
                          <Link to={`/admin/products/${p.id}`} aria-label={`Edit ${p.name}`} className={ACTION}>
                            Edit
                          </Link>
                          <button type="button" onClick={() => setArchiving(p)} aria-label={`${p.archived_at ? 'Restore' : 'Archive'} ${p.name}`} className={ACTION}>
                            {p.archived_at ? 'Restore' : 'Archive'}
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
                {shown.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-5 py-8 text-center text-muted">
                      No products match.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </Card>
        )}
      </div>

      <Dialog open={Boolean(viewing)} onClose={() => setViewing(null)} title="How customers see it" wide>
        {viewing && (
          <>
            {(viewing.archived_at || !viewing.is_active) && (
              <p className="mb-4 rounded-xl bg-warning-bg px-4 py-3 text-sm font-semibold text-warning">
                {viewing.archived_at ? 'Archived' : 'Hidden'}: customers can’t see this product right now.
              </p>
            )}
            <ProductPreview product={asCustomerSees(viewing)} />
            <p className="mt-3 text-sm text-muted">Shows base prices. Each customer sees their own price, from their price list or customer prices.</p>
            <div className="mt-6 flex justify-end gap-3">
              <Button variant="outline" onClick={() => setViewing(null)}>
                Close
              </Button>
              <Link to={`/admin/products/${viewing.id}`} className="inline-flex min-h-11 items-center rounded-[10px] bg-primary px-5 font-bold text-white hover:bg-primary-hover">
                Edit product
              </Link>
            </div>
          </>
        )}
      </Dialog>

      <ConfirmDialog
        open={Boolean(archiving)}
        onClose={() => setArchiving(null)}
        title={archiving?.archived_at ? `Restore ${archiving?.name}?` : `Archive ${archiving?.name}?`}
        confirmLabel={archiving?.archived_at ? 'Restore product' : 'Archive product'}
        onConfirm={async () => {
          await apiPost(`catalog/products/${archiving.id}/${archiving.archived_at ? 'restore' : 'archive'}`)
          setArchiving(null)
          products.reload()
        }}
      >
        {archiving?.archived_at
          ? 'It goes back in your catalogue and counts towards your plan’s product limit.'
          : 'Customers won’t see it any more. Past orders and invoices keep it, and you can restore it from the Archived tab.'}
      </ConfirmDialog>

      <CsvImportDialog
        open={importing}
        onClose={() => setImporting(false)}
        title="Import products"
        intro={
          <>
            <p>One row per size. Rows with the same product name become one product with several sizes. A SKU you already have is updated, not duplicated.</p>
            <p className="mt-2">Use an Excel (.xlsx) or CSV file; we read the first sheet. We check the whole file first. Nothing is saved until you click Import.</p>
          </>
        }
        paths={IMPORT_PATHS}
        templateName="vendoloop-products"
        summarise={summariseImport}
        sources={IMPORT_SOURCES}
        details={(r) => r.notes && <B2BWaveNotes notes={r.notes} />}
        onImported={() => {
          products.reload()
          categories.reload()
          suppliers.reload()
        }}
      />
    </>
  )
}
