import { useEffect, useMemo, useState } from 'react'
import { apiGet } from '../shared/api'
import Alert from '../shared/components/Alert'
import PoweredBy from '../shared/components/PoweredBy'
import PortalHeader from './PortalHeader'

// Everything this café can order from the wholesaler, grouped by category.
export default function CataloguePage() {
  const [state, setState] = useState({ status: 'loading', categories: [] })
  const [search, setSearch] = useState('')

  useEffect(() => {
    apiGet('catalog/browse')
      .then((categories) => setState({ status: 'ready', categories }))
      .catch((error) => setState({ status: 'error', categories: [], error }))
  }, [])

  const categories = useMemo(() => filterCategories(state.categories, search), [state, search])
  const productCount = state.categories.reduce((sum, c) => sum + c.products.length, 0)

  return (
    <div className="flex min-h-dvh flex-col bg-canvas">
      <PortalHeader />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.15em] text-primary">Catalogue</p>
            <h1 className="mt-1 text-3xl sm:text-4xl">Products</h1>
            {state.status === 'ready' && (
              <p className="mt-1 text-sm text-muted">
                {productCount} products in {state.categories.length} categories
              </p>
            )}
          </div>
          <div className="w-full sm:w-72">
            <label htmlFor="search" className="sr-only">
              Search products
            </label>
            <input
              id="search"
              type="search"
              placeholder="Search products or codes"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="block min-h-11 w-full rounded-[10px] border border-line bg-white px-3.5 text-[15px] text-ink outline-none placeholder:text-muted/70 focus:border-primary focus:ring-2 focus:ring-primary/20"
            />
          </div>
        </div>

        {/* TODO(phase1): show this café's prices once pricing.get_price() exists. */}
        <div className="mt-6">
          <Alert tone="warning">
            Prices and ordering are coming next. For now you can browse everything available to
            you.
          </Alert>
        </div>

        {state.status === 'loading' && <p className="mt-10 text-muted">Loading products…</p>}
        {state.status === 'error' && (
          <div className="mt-8">
            <Alert>{state.error.message}</Alert>
          </div>
        )}
        {state.status === 'ready' && state.categories.length === 0 && (
          <p className="mt-10 text-muted">No products are available to order yet.</p>
        )}
        {state.status === 'ready' && state.categories.length > 0 && (
          <>
            <CategoryNav categories={categories} />
            {categories.length === 0 && (
              <p className="mt-10 text-muted">No products match “{search}”.</p>
            )}
            {categories.map((category) => (
              <CategorySection key={category.id} category={category} />
            ))}
          </>
        )}
      </main>
      <footer className="flex justify-center border-t border-line bg-white py-6">
        <PoweredBy />
      </footer>
    </div>
  )
}

function filterCategories(categories, search) {
  const term = search.trim().toLowerCase()
  if (!term) return categories
  return categories
    .map((category) => ({
      ...category,
      products: category.products.filter(
        (p) =>
          p.name.toLowerCase().includes(term) ||
          p.description.toLowerCase().includes(term) ||
          p.variants.some((v) => v.sku.toLowerCase().includes(term)),
      ),
    }))
    .filter((category) => category.products.length > 0)
}

function CategoryNav({ categories }) {
  if (categories.length < 2) return null
  return (
    <nav aria-label="Categories" className="sticky top-0 z-10 -mx-4 mt-6 bg-canvas/95 px-4 py-3 backdrop-blur sm:-mx-6 sm:px-6">
      <ul className="flex gap-2 overflow-x-auto">
        {categories.map((category) => (
          <li key={category.id} className="shrink-0">
            <a
              href={`#category-${category.id}`}
              className="inline-flex min-h-11 items-center rounded-full border border-line bg-white px-4 text-sm font-bold text-ink hover:border-primary hover:text-primary"
            >
              {category.name}
              <span className="ml-2 text-muted">{category.products.length}</span>
            </a>
          </li>
        ))}
      </ul>
    </nav>
  )
}

function CategorySection({ category }) {
  return (
    <section id={`category-${category.id}`} className="mt-8 scroll-mt-20" aria-labelledby={`h-${category.id}`}>
      <h2 id={`h-${category.id}`} className="text-xl">
        {category.name}
      </h2>
      <ul className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {category.products.map((product) => (
          <li key={product.id}>
            <ProductCard product={product} />
          </li>
        ))}
      </ul>
    </section>
  )
}

function ProductCard({ product }) {
  return (
    <article className="flex h-full flex-col rounded-2xl border border-line bg-white">
      {product.image_url && (
        <img
          src={product.image_url}
          alt=""
          loading="lazy"
          className="aspect-[4/3] w-full rounded-t-2xl object-cover"
        />
      )}
      <div className="flex flex-1 flex-col p-5">
        <h3 className="text-base leading-snug tracking-[-0.01em]">{product.name}</h3>
        {product.description && (
          <p className="mt-1 line-clamp-2 text-sm text-muted">{product.description}</p>
        )}
        <ul className="mt-4 divide-y divide-line border-t border-line">
          {product.variants.map((variant) => (
            <li key={variant.id} className="flex items-start justify-between gap-3 py-2.5">
              <div className="min-w-0">
                <p className="text-sm font-bold text-ink">{variant.name}</p>
                <p className="text-xs text-muted">
                  {packText(variant)} · {variant.sku}
                </p>
              </div>
              <span
                className={`shrink-0 rounded-full px-2.5 py-0.5 text-xs font-bold ${variant.gst_applicable ? 'bg-canvas text-body' : 'bg-tint text-primary'}`}
              >
                {variant.gst_applicable ? '+ GST' : 'GST-free'}
              </span>
            </li>
          ))}
        </ul>
      </div>
    </article>
  )
}

const MEASURES = new Set(['kg', 'g', 'l', 'ml'])

// "Each", "6 per box", "2.5 kg"
function packText(variant) {
  const amount = Number(variant.pack_size)
  if (MEASURES.has(variant.unit)) return `${amount} ${variant.unit === 'l' ? 'L' : variant.unit}`
  if (variant.unit === 'each') return amount === 1 ? 'Each' : `${amount} each`
  if (variant.unit === 'dozen') return amount === 1 ? 'Dozen' : `${amount} dozen`
  return `${amount} per ${variant.unit}`
}
