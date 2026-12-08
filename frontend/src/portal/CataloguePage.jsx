import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { useAuth } from '../shared/auth'
import Alert from '../shared/components/Alert'
import { Dialog, Loading, Toggle } from '../shared/components/ui'
import { useTenant } from '../shared/tenant'
import useApi from '../shared/useApi'
import { useCart } from './cart'
import { allSections, buildCatalogue, sectionsFor, uniqueProductCount } from './catalogueTree'
import CustomerLayout from './CustomerLayout'
import { choicesValid, estimateCart, nextDelivery, usualNotice, variantIndex } from './ordering'
import { CartBar, OrderAgain, OrderPanel, WelcomeBand } from './OrderingPanels'
import { CardsView, ListView } from './ProductViews'

const VIEW_KEY = 'vl_catalogue_view'

// The customer's ordering page: when the next delivery closes, what they usually order,
// then the products (a quick-order list or cards), with their order beside it.
// Categories form a tree (Breads › Loaves › Sourdough): choosing one shows only its products
// and its subcategories' (?category=<id>, so the page can be shared and Back works).
// `preview`: the wholesaler's team looking at it ("Visit site"): every product any customer
// can see, at base prices, nothing to order.
export default function CataloguePage({ preview = false }) {
  const browse = useApi(preview ? 'catalog/browse/preview' : 'catalog/browse')
  const checkout = useApi(preview ? null : 'orders/checkout')
  const usuals = useApi(preview ? null : 'orders/usuals')
  const { me } = useAuth()
  const { tenant } = useTenant()
  const cart = useCart()
  const [params] = useSearchParams()
  const [search, setSearch] = useState('')
  const [chosenView, setChosenView] = useState(() => localStorage.getItem(VIEW_KEY))
  const [treeOpen, setTreeOpen] = useState(false) // the Categories pop-up on smaller screens

  const customer = me?.viewing_as?.customer ?? me?.membership?.customer
  const paused = customer?.ordering_paused || checkout.data?.ordering_paused
  const categories = useMemo(() => browse.data || [], [browse.data])
  const catalogue = useMemo(() => buildCatalogue(categories), [categories])
  const index = useMemo(() => variantIndex(categories), [categories])
  const notice = useMemo(() => usualNotice(categories), [categories])

  const current = catalogue.byId.get(Number(params.get('category'))) || null
  const sections = useMemo(() => (current ? sectionsFor(current) : allSections(catalogue)), [current, catalogue])
  const shown = useMemo(() => filterSections(sections, search), [sections, search])
  useScrollToProducts(current?.id)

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
      <CustomerLayout preview={preview}>
        <Alert>{browse.error.message}</Alert>
      </CustomerLayout>
    )
  }

  const productCount = uniqueProductCount(categories)
  const ready = browse.status === 'ready'
  const showUsuals = !search && !current
  const shownCount = current ? catalogue.count(current.id) : productCount

  return (
    <CustomerLayout wide preview={preview}>
      {preview ? (
        <PreviewBand />
      ) : (
        <WelcomeBand name={customer?.business_name || 'there'} wholesaler={tenant?.name} next={next} minimum={minimum} have={have} />
      )}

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
        <div className={`mt-8 grid gap-8 ${preview ? 'xl:grid-cols-[240px_minmax(0,1fr)]' : 'lg:grid-cols-[minmax(0,1fr)_320px] xl:grid-cols-[240px_minmax(0,1fr)_320px]'}`}>
          <nav aria-label="Categories" className="hidden xl:block">
            <div className="sticky top-4 max-h-[calc(100dvh-2rem)] overflow-y-auto pb-4">
              <p className="px-3 text-xs font-bold uppercase tracking-[0.14em] text-muted">Categories</p>
              <CategoryTree catalogue={catalogue} current={current} total={productCount} />
            </div>
          </nav>

          <div className="min-w-0">
            {showUsuals && <OrderAgain usuals={usualItems} canOrder={!paused} />}

            <div id="products" className={`scroll-mt-4 ${showUsuals && usualItems.length ? 'mt-10' : ''}`}>
              {current && <Breadcrumb trail={catalogue.trail(current.id)} />}
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-2xl tracking-[-0.03em]">{current ? current.name : 'All products'}</h2>
                  <p className="text-sm text-muted">
                    {shownCount} {shownCount === 1 ? 'product' : 'products'} · {preview ? 'base prices' : 'your prices'}, ex GST
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <label htmlFor="search" className="sr-only">
                    {current ? `Search ${current.name}` : 'Search products'}
                  </label>
                  <input
                    id="search"
                    type="search"
                    placeholder={current ? `Search ${current.name}` : 'Search products or codes'}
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
            </div>

            <CategoryBar catalogue={catalogue} current={current} onOpenTree={() => setTreeOpen(true)} />
            {shown.length === 0 && <p className="mt-10 text-muted">{search ? `No products match “${search}”.` : 'Nothing here right now.'}</p>}
            {view === 'list' ? (
              <ListView categories={shown} canOrder={!paused && !preview} notice={notice} />
            ) : (
              <CardsView categories={shown} canOrder={!paused && !preview} notice={notice} />
            )}
            {!preview && <CartBar estimate={estimate} />}
          </div>

          {!preview && (
            <div className="hidden lg:block">
              <OrderPanel estimate={estimate} minimum={minimum} have={have} next={next} />
            </div>
          )}
        </div>
      )}

      <Dialog open={treeOpen} onClose={() => setTreeOpen(false)} title="Categories">
        <CategoryTree catalogue={catalogue} current={current} total={productCount} onPick={() => setTreeOpen(false)} />
      </Dialog>
    </CustomerLayout>
  )
}

// After choosing another category, bring its products into view (not on the first load).
function useScrollToProducts(categoryId) {
  const first = useRef(true)
  useEffect(() => {
    if (first.current) {
      first.current = false
      return
    }
    document.getElementById('products')?.scrollIntoView({ block: 'start' })
  }, [categoryId])
}

function PreviewBand() {
  return (
    <section className="rounded-2xl bg-ink px-6 py-6 text-white sm:px-8">
      <p className="text-xs font-bold uppercase tracking-[0.14em] text-flame">Preview</p>
      <h1 className="mt-1 text-2xl tracking-[-0.03em] text-white sm:text-3xl">Your catalogue, as customers see it</h1>
      <p className="mt-2 max-w-2xl text-[15px] text-on-dark">
        Every product a customer can see, at base prices. Each customer sees their own prices, and products marked “Only some customers” only show to their privacy groups. To order for a
        customer, use View as customer on their page in the admin.
      </p>
    </section>
  )
}

function filterSections(sections, search) {
  const term = search.trim().toLowerCase()
  if (!term) return sections
  return sections
    .map((section) => ({
      ...section,
      products: section.products.filter(
        (p) =>
          p.name.toLowerCase().includes(term) ||
          p.description.toLowerCase().includes(term) ||
          section.name.toLowerCase().includes(term) ||
          p.variants.some((v) => v.sku.toLowerCase().includes(term) || v.name.toLowerCase().includes(term)),
      ),
    }))
    .filter((section) => section.products.length > 0)
}

const link = (id) => ({ search: id ? `?category=${id}` : '' })

// All products › Breads › Loaves
function Breadcrumb({ trail }) {
  return (
    <nav aria-label="You are in" className="mb-1">
      <ol className="flex flex-wrap items-center gap-x-1.5 text-sm">
        <li>
          <Link to={link()} className="inline-flex min-h-9 items-center font-semibold text-primary hover:underline">
            All products
          </Link>
        </li>
        {trail.slice(0, -1).map((node) => (
          <li key={node.id} className="flex items-center gap-1.5">
            <span aria-hidden="true" className="text-muted">
              ›
            </span>
            <Link to={link(node.id)} className="inline-flex min-h-9 items-center font-semibold text-primary hover:underline">
              {node.name}
            </Link>
          </li>
        ))}
      </ol>
    </nav>
  )
}

// The category tree: a branch opens when it (or something in it) is chosen, or with its arrow.
function CategoryTree({ catalogue, current, total, onPick }) {
  const onPath = new Set(current ? catalogue.trail(current.id).map((n) => n.id) : [])
  const [opened, setOpened] = useState(() => new Set())
  const toggle = (id) =>
    setOpened((was) => {
      const next = new Set(was)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  return (
    <ul className="mt-2 flex flex-col">
      <li className="flex">
        <TreeLink to={link()} active={!current} count={total} onPick={onPick}>
          All products
        </TreeLink>
        <span aria-hidden="true" className="w-11 shrink-0" />
      </li>
      {catalogue.roots.map((node) => (
        <TreeNode key={node.id} node={node} depth={0} catalogue={catalogue} current={current} onPath={onPath} opened={opened} toggle={toggle} onPick={onPick} />
      ))}
    </ul>
  )
}

function TreeNode({ node, depth, catalogue, current, onPath, opened, toggle, onPick }) {
  const hasChildren = node.children.length > 0
  // Chosen or on the way to it: open, unless closed with the arrow.
  const open = hasChildren && onPath.has(node.id) !== opened.has(node.id)
  return (
    <li>
      <div className="flex items-center" style={{ paddingLeft: `${depth * 0.875}rem` }}>
        <TreeLink to={link(node.id)} active={current?.id === node.id} count={catalogue.count(node.id)} onPick={onPick} strong={depth === 0}>
          {node.name}
        </TreeLink>
        {hasChildren && (
          <button
            type="button"
            onClick={() => toggle(node.id)}
            aria-expanded={open}
            aria-label={`${open ? 'Hide' : 'Show'} ${node.name} subcategories`}
            className="inline-flex size-11 shrink-0 items-center justify-center rounded-lg text-muted hover:bg-white hover:text-ink"
          >
            <svg aria-hidden="true" viewBox="0 0 20 20" className={`size-4 transition-transform ${open ? 'rotate-90' : ''}`} fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M7.5 5l5 5-5 5" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>
        )}
        {!hasChildren && <span aria-hidden="true" className="w-11 shrink-0" />}
      </div>
      {open && (
        <ul className="flex flex-col">
          {node.children.map((child) => (
            <TreeNode key={child.id} node={child} depth={depth + 1} catalogue={catalogue} current={current} onPath={onPath} opened={opened} toggle={toggle} onPick={onPick} />
          ))}
        </ul>
      )}
    </li>
  )
}

function TreeLink({ to, active, count, onPick, strong = true, children }) {
  return (
    <Link
      to={to}
      onClick={onPick}
      aria-current={active ? 'page' : undefined}
      className={`flex min-h-11 min-w-0 flex-1 items-center justify-between gap-2 rounded-lg px-3 text-[15px] ${strong ? 'font-bold' : 'font-semibold'} ${active ? 'bg-white text-primary' : 'text-ink hover:bg-white hover:text-primary'}`}
    >
      <span className="min-w-0 truncate" title={typeof children === 'string' ? children : undefined}>
        {children}
      </span>
      <span className="text-sm font-semibold text-muted">{count}</span>
    </Link>
  )
}

// Smaller screens: a Categories button (the whole tree) and chips for the next level down,
// staying at the top while scrolling.
function CategoryBar({ catalogue, current, onOpenTree }) {
  const chips = current ? current.children : catalogue.roots
  return (
    <nav aria-label="Categories" className="sticky top-0 z-10 -mx-4 mt-4 bg-canvas/95 px-4 py-3 backdrop-blur sm:-mx-6 sm:px-6 xl:hidden">
      <ul className="flex gap-2 overflow-x-auto">
        <li className="shrink-0">
          <button
            type="button"
            onClick={onOpenTree}
            className="inline-flex min-h-11 items-center gap-2 rounded-full bg-ink px-4 text-sm font-bold text-white hover:bg-ink-2"
          >
            <svg aria-hidden="true" viewBox="0 0 20 20" className="size-4" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M3 5h14M3 10h14M3 15h9" strokeLinecap="round" />
            </svg>
            Categories
          </button>
        </li>
        {chips.map((node) => (
          <li key={node.id} className="shrink-0">
            <Link
              to={link(node.id)}
              className="inline-flex min-h-11 items-center rounded-full border border-line bg-white px-4 text-sm font-bold text-ink hover:border-primary hover:text-primary"
            >
              {node.name}
              <span className="ml-2 text-muted">{catalogue.count(node.id)}</span>
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  )
}
