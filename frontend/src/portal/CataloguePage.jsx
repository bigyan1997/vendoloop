import { useMemo, useState } from 'react'
import { useAuth } from '../shared/auth'
import Alert from '../shared/components/Alert'
import { Loading, Toggle } from '../shared/components/ui'
import { useTenant } from '../shared/tenant'
import useApi from '../shared/useApi'
import { useCart } from './cart'
import CustomerLayout from './CustomerLayout'
import { choicesValid, estimateCart, nextDelivery, usualNotice, variantIndex } from './ordering'
import { CartBar, OrderAgain, OrderPanel, WelcomeBand } from './OrderingPanels'
import { CardsView, ListView } from './ProductViews'

const VIEW_KEY = 'vl_catalogue_view'

// The customer's ordering page: when the next delivery closes, what they usually order,
// then every product they can order (a quick-order list or cards), with their order beside it.
export default function CataloguePage() {
  const browse = useApi('catalog/browse')
  const checkout = useApi('orders/checkout')
  const usuals = useApi('orders/usuals')
  const { me } = useAuth()
  const { tenant } = useTenant()
  const cart = useCart()
  const [search, setSearch] = useState('')
  const [chosenView, setChosenView] = useState(() => localStorage.getItem(VIEW_KEY))

  const customer = me?.viewing_as?.customer ?? me?.membership?.customer
  const paused = customer?.ordering_paused || checkout.data?.ordering_paused
  const categories = useMemo(() => browse.data || [], [browse.data])
  const index = useMemo(() => variantIndex(categories), [categories])
  const shown = useMemo(() => filterCategories(categories, search), [categories, search])
  const notice = useMemo(() => usualNotice(categories), [categories])

  // "Order again": their usual products that they can still order.
  const usualItems = useMemo(
    () =>
      (usuals.data || [])
        .filter((u) => index[u.variant] && choicesValid(index[u.variant].product, u.options))
        .map((u) => ({ ...index[u.variant], quantity: u.quantity, options: u.options || {} })),
    [usuals.data, index],
  )

  // Regulars start in the quick list; new customers browse the cards. Their choice sticks.
  const view = chosenView || (usualItems.length ? 'list' : 'cards')
  function chooseView(value) {
    localStorage.setItem(VIEW_KEY, value)
    setChosenView(value)
  }

  const estimate = useMemo(() => estimateCart(cart?.items || {}, index), [cart?.items, index])
  const dates = checkout.data?.delivery_dates || []
  const next = dates.find((d) => d.date === cart?.date) || nextDelivery(dates)
  const minimum = Number(checkout.data?.minimum_order || 0)
  const have = Number(next?.ordered_total || 0) + estimate.subtotal

  if (browse.status === 'error') {
    return (
      <CustomerLayout>
        <Alert>{browse.error.message}</Alert>
      </CustomerLayout>
    )
  }

  const productCount = categories.reduce((sum, c) => sum + c.products.length, 0)
  const ready = browse.status === 'ready'

  return (
    <CustomerLayout wide>
      <WelcomeBand name={customer?.business_name || 'there'} wholesaler={tenant?.name} next={next} minimum={minimum} have={have} />

      {paused && (
        <div className="mt-6">
          <Alert tone="warning">
            {me?.viewing_as
              ? 'Ordering is paused for this customer, so orders can’t be placed for them either. Resume it on their customer page in the admin.'
              : `Ordering is paused on your account. You can still see products and prices. Please contact ${tenant?.name || 'your supplier'} to start ordering again.`}
          </Alert>
        </div>
      )}

      {!ready && <Loading>Loading products…</Loading>}
      {ready && productCount === 0 && <p className="mt-10 text-muted">No products are available to order yet.</p>}

      {ready && productCount > 0 && (
        <div className="mt-8 grid gap-8 lg:grid-cols-[minmax(0,1fr)_320px] xl:grid-cols-[180px_minmax(0,1fr)_320px]">
          <CategorySidebar categories={shown} hasUsuals={usualItems.length > 0} />

          <div className="min-w-0">
            {!search && <OrderAgain usuals={usualItems} canOrder={!paused} />}

            <div id="products" className={`flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between ${!search && usualItems.length ? 'mt-10' : ''}`}>
              <div>
                <h2 className="text-2xl tracking-[-0.03em]">All products</h2>
                <p className="text-sm text-muted">
                  {productCount} products · your prices, ex GST
                </p>
              </div>
              <div className="flex items-center gap-2">
                <label htmlFor="search" className="sr-only">
                  Search products
                </label>
                <input
                  id="search"
                  type="search"
                  placeholder="Search products or codes"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  className="block min-h-11 w-full rounded-[10px] border border-line bg-white px-3.5 text-[15px] text-ink outline-none placeholder:text-muted/70 focus:border-primary focus:ring-2 focus:ring-primary/20 sm:w-64"
                />
                <Toggle
                  label="Show products as"
                  value={view}
                  onChange={chooseView}
                  options={[
                    { value: 'list', label: 'List' },
                    { value: 'cards', label: 'Cards' },
                  ]}
                />
              </div>
            </div>

            <CategoryChips categories={shown} />
            {shown.length === 0 && <p className="mt-10 text-muted">No products match “{search}”.</p>}
            {view === 'list' ? (
              <ListView categories={shown} canOrder={!paused} notice={notice} />
            ) : (
              <CardsView categories={shown} canOrder={!paused} notice={notice} />
            )}
            <CartBar estimate={estimate} />
          </div>

          <div className="hidden lg:block">
            <OrderPanel estimate={estimate} minimum={minimum} have={have} next={next} />
          </div>
        </div>
      )}
    </CustomerLayout>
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
          category.name.toLowerCase().includes(term) ||
          p.variants.some((v) => v.sku.toLowerCase().includes(term) || v.name.toLowerCase().includes(term)),
      ),
    }))
    .filter((category) => category.products.length > 0)
}

// Big screens: categories down the left.
function CategorySidebar({ categories, hasUsuals }) {
  return (
    <nav aria-label="Categories" className="hidden xl:block">
      <div className="sticky top-4">
        <p className="px-3 text-xs font-bold uppercase tracking-[0.14em] text-muted">Categories</p>
        <ul className="mt-2 flex flex-col">
          {hasUsuals && <SideLink href="#order-again">Order again</SideLink>}
          <SideLink href="#products">All products</SideLink>
          {categories.map((category) => (
            <SideLink key={category.id} href={`#category-${category.id}`} count={category.products.length}>
              {category.name}
            </SideLink>
          ))}
        </ul>
      </div>
    </nav>
  )
}

function SideLink({ href, count, children }) {
  return (
    <li>
      <a href={href} className="flex min-h-11 items-center justify-between gap-2 rounded-lg px-3 text-[15px] font-bold text-ink hover:bg-white hover:text-primary">
        <span className="truncate">{children}</span>
        {count !== undefined && <span className="text-sm font-semibold text-muted">{count}</span>}
      </a>
    </li>
  )
}

// Smaller screens: categories as chips that stay at the top while scrolling.
function CategoryChips({ categories }) {
  if (categories.length < 2) return null
  return (
    <nav aria-label="Categories" className="sticky top-0 z-10 -mx-4 mt-4 bg-canvas/95 px-4 py-3 backdrop-blur sm:-mx-6 sm:px-6 xl:hidden">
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
