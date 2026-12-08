import { useMemo, useState } from 'react'
import { Link } from 'react-router'
import Button from '../../shared/components/Button'
import CsvImportDialog from '../../shared/components/CsvImportDialog'
import { Badge, Card, EmptyState, Loading, PageHeader, SearchInput, SelectField, Toggle } from '../../shared/components/ui'
import { datedName, downloadCsv } from '../../shared/csv'
import { countLine, money, plural } from '../../shared/format'
import useApi from '../../shared/useApi'
import { ErrorAlert } from '../pricing/shared'

const IMPORT_PATHS = { preview: 'catalog/import/preview', commit: 'catalog/import/commit', template: 'catalog/import/template' }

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
  const named = (names, one, many) => names?.length > 0 && `New ${names.length === 1 ? one : many}: ${names.join(', ')}`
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

  const names = useMemo(
    () => ({
      category: Object.fromEntries((categories.data || []).map((c) => [c.id, c.name])),
      supplier: Object.fromEntries((suppliers.data || []).map((s) => [s.id, s.name])),
    }),
    [categories.data, suppliers.data],
  )

  const shown = useMemo(() => {
    const term = search.trim().toLowerCase()
    return (products.data || []).filter(
      (p) =>
        (!category || String(p.category) === category) &&
        (!visibility ||
          (visibility === 'showing' && p.is_active) ||
          (visibility === 'hidden' && !p.is_active) ||
          (visibility === 'restricted' && p.privacy_groups.length > 0)) &&
        (!term || p.name.toLowerCase().includes(term) || p.variants.some((v) => v.sku.toLowerCase().includes(term))),
    )
  }, [products.data, search, category, visibility])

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
            options={[{ value: '', label: 'All categories' }, ...(categories.data || []).map((c) => ({ value: String(c.id), label: c.name }))]}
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
                  <th scope="col" className="px-5 py-3 text-right font-semibold">Base price</th>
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
                      <td className="px-5 py-3 text-right tabular-nums">{priceRange(p.variants)}</td>
                    </tr>
                  )
                })}
                {shown.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-5 py-8 text-center text-muted">
                      No products match.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </Card>
        )}
      </div>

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
        onImported={() => {
          products.reload()
          categories.reload()
          suppliers.reload()
        }}
      />
    </>
  )
}
