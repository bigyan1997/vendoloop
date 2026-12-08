import { useMemo, useState } from 'react'
import { Link } from 'react-router'
import { apiPost, apiPut } from '../shared/api'
import Alert from '../shared/components/Alert'
import Button from '../shared/components/Button'
import Field from '../shared/components/Field'
import QtyStepper from '../shared/components/QtyStepper'
import { Badge, Card, ConfirmDialog, EmptyState, Loading } from '../shared/components/ui'
import { money, packText, shortDay } from '../shared/format'
import useApi from '../shared/useApi'
import { sizeText } from '../shared/orders'
import { useCart } from './cart'
import CustomerLayout from './CustomerLayout'
import { choicesValid, estimateCart, lineKey, missingOption, optionsText, parseKey, variantIndex, WEEKDAYS } from './ordering'
import { OptionPicker, Thumb } from './ProductViews'

// "Regular orders" (standing orders): a weekly order set up once. Each night the next two
// weeks of orders are made from it; they show in My orders and can be changed for one week
// there. Changes here apply to every week.
export default function RegularOrdersPage() {
  const standing = useApi('standing/')
  const browse = useApi('catalog/browse')
  const [editing, setEditing] = useState(null) // null, 'new' or a standing order

  const index = useMemo(() => variantIndex(browse.data || []), [browse.data])
  const loading = standing.status === 'loading' || browse.status === 'loading'
  const error = standing.error || browse.error
  const list = standing.data?.standing_orders || []
  const taken = list.map((s) => s.weekday)
  const freeDays = (standing.data?.delivery_weekdays || []).filter((d) => !taken.includes(d))

  function saved() {
    setEditing(null)
    standing.reload()
  }

  return (
    <CustomerLayout>
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.15em] text-primary">Every week</p>
          <h1 className="mt-1 text-3xl sm:text-4xl">Regular orders</h1>
          <p className="mt-2 max-w-2xl text-[15px] text-muted">
            Set up what you order each week once. We make the orders two weeks ahead; you can still change or skip any single week in My orders.
          </p>
        </div>
        {!editing && freeDays.length > 0 && list.length > 0 && <Button onClick={() => setEditing('new')}>Set up another day</Button>}
      </div>

      <div className="mt-8">
        {loading && <Loading>Loading your regular orders…</Loading>}
        {error && <Alert>{error.message}</Alert>}
        {!loading && !error && editing && (
          <Editor
            standing={editing === 'new' ? null : editing}
            freeDays={freeDays}
            index={index}
            categories={browse.data}
            onCancel={() => setEditing(null)}
            onSaved={saved}
          />
        )}
        {!loading && !error && !editing && list.length === 0 && (
          <EmptyState title="No regular orders yet" action={<Button onClick={() => setEditing('new')}>Set up a regular order</Button>}>
            Order the same things every week? Set it up once and it’s ordered for you, with every cutoff and price handled.
          </EmptyState>
        )}
        {!loading && !error && !editing && list.length > 0 && (
          <ul className="grid gap-5 lg:grid-cols-2">
            {list.map((s) => (
              <li key={s.id}>
                <RegularCard standing={s} index={index} onEdit={() => setEditing(s)} onChanged={standing.reload} />
              </li>
            ))}
          </ul>
        )}
      </div>
    </CustomerLayout>
  )
}

function RegularCard({ standing, index, onEdit, onChanged }) {
  const [confirm, setConfirm] = useState(false)
  const estimate = estimateCart(Object.fromEntries(standing.lines.map((l) => [lineKey(l.variant, l.options), l.quantity])), index)
  const unavailable = standing.lines.filter((l) => !l.available)

  async function resume() {
    await apiPost(`standing/${standing.id}/resume`, {})
    onChanged()
  }

  return (
    <Card className="flex h-full flex-col p-6">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-xl">Every {standing.weekday_name}</h2>
          <p className="mt-1 text-sm text-muted">
            {standing.lines.length} {standing.lines.length === 1 ? 'product' : 'products'} · about {money(estimate.subtotal)} ex GST
            {standing.reference && ` · Ref ${standing.reference}`}
          </p>
        </div>
        <Badge tone={standing.active ? 'success' : 'warning'}>{standing.active ? 'On' : 'Paused'}</Badge>
      </div>

      {unavailable.length > 0 && (
        <div className="mt-4">
          <Alert tone="warning">
            {unavailable.map((l) => `${l.product_name} (${sizeText(l)})`).join(', ')} can’t be ordered at the moment, so {unavailable.length === 1 ? 'it’s' : 'they’re'} left out.
          </Alert>
        </div>
      )}

      <ul className="mt-4 divide-y divide-line border-y border-line">
        {standing.lines.map((l) => (
          <li key={lineKey(l.variant, l.options)} className={`flex justify-between gap-3 py-2 text-sm ${l.available ? '' : 'text-muted line-through'}`}>
            <span className="min-w-0 truncate">
              <span className="font-bold text-ink">{l.product_name}</span> · {sizeText(l)}
            </span>
            <span className="shrink-0 font-bold tabular-nums">× {l.quantity}</span>
          </li>
        ))}
      </ul>

      {standing.active ? (
        <div className="mt-4">
          <p className="text-sm font-bold text-ink">Coming up</p>
          {standing.upcoming.length === 0 ? (
            <p className="mt-1 text-sm text-muted">Nothing in the next two weeks.</p>
          ) : (
            <ul className="mt-2 flex flex-wrap gap-2">
              {standing.upcoming.map((o) => (
                <li key={o.number}>
                  <Link to={`/orders/${o.number}`} className="inline-flex min-h-11 items-center gap-2 rounded-full border border-line bg-white px-4 text-sm font-bold text-ink hover:border-primary hover:text-primary">
                    {shortDay(o.delivery_date)}
                    <span className="font-semibold text-muted">#{o.number}</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-2 text-xs text-muted">Open one to change or skip just that week.</p>
        </div>
      ) : (
        <p className="mt-4 text-sm text-muted">Paused: no orders are being made. Nothing has been deleted.</p>
      )}

      <div className="mt-auto flex flex-wrap gap-2 pt-5">
        <Button variant="outline" onClick={onEdit}>
          Change every week
        </Button>
        {standing.active ? (
          <Button variant="ghost" onClick={() => setConfirm(true)}>
            Pause
          </Button>
        ) : (
          <Button variant="outline" onClick={resume}>
            Resume
          </Button>
        )}
      </div>
      <ConfirmDialog
        open={confirm}
        onClose={() => setConfirm(false)}
        title={`Pause your ${standing.weekday_name} order?`}
        confirmLabel="Pause"
        onConfirm={async () => {
          await apiPost(`standing/${standing.id}/pause`, {})
          setConfirm(false)
          onChanged()
        }}
      >
        Upcoming {standing.weekday_name} orders that haven’t reached a cutoff are cancelled, and no new ones are made until you resume. Anything already past its cutoff still goes out.
      </ConfirmDialog>
    </Card>
  )
}

// One search result: the size, a choice picker when the product has options, then Add.
function ResultRow({ product, variant, lines, setQty }) {
  const [chosen, setChosen] = useState({})
  const missing = missingOption(product, chosen)
  const key = missing ? null : lineKey(variant.id, chosen)
  const name = [product.name, variant.name, missing ? '' : optionsText(chosen)].filter(Boolean).join(' ')
  return (
    <li className="px-4 py-2.5">
      <div className="flex items-center gap-3">
        <Thumb product={product} className="size-10 rounded-lg text-xs" />
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-bold text-ink">{product.name}</p>
          <p className="truncate text-xs text-muted">
            {variant.name} · {packText(variant)} · {money(variant.price)}
          </p>
        </div>
        {key && lines[key] ? (
          <QtyStepper value={lines[key]} onChange={(n) => setQty(key, n)} label={name} />
        ) : (
          <button
            type="button"
            disabled={!key}
            onClick={() => setQty(key, 1)}
            aria-label={missing ? `Choose ${missing.name.toLowerCase()} for ${product.name} first` : `Add ${name}`}
            className="inline-flex min-h-11 min-w-[138px] items-center justify-center rounded-[10px] border border-primary/30 bg-primary/10 px-4 text-sm font-bold text-primary hover:bg-primary hover:text-white disabled:cursor-not-allowed disabled:border-line disabled:bg-canvas disabled:text-muted"
          >
            {missing ? `Choose ${missing.name.toLowerCase()}` : 'Add'}
          </button>
        )}
      </div>
      <OptionPicker product={product} chosen={chosen} onChange={setChosen} className="mt-2 pl-[52px]" />
    </li>
  )
}

// Choosing the products and amounts. `standing` is null for a new one.
function Editor({ standing, freeDays, index, categories, onCancel, onSaved }) {
  const cart = useCart()
  const [weekday, setWeekday] = useState(standing ? standing.weekday : freeDays[0])
  const [lines, setLines] = useState(() =>
    standing ? Object.fromEntries(standing.lines.filter((l) => l.available).map((l) => [lineKey(l.variant, l.options), l.quantity])) : {},
  )
  const [reference, setReference] = useState(standing?.reference || '')
  const [note, setNote] = useState(standing?.note || '')
  const [search, setSearch] = useState('')
  const [state, setState] = useState({ busy: false, error: null })

  const estimate = estimateCart(lines, index)
  const cartItems = Object.entries(cart?.items || {}).filter(([key]) => {
    const parsed = parseKey(key)
    return parsed && index[parsed.variant] && choicesValid(index[parsed.variant].product, parsed.options)
  })
  const results = useMemo(() => searchVariants(categories, search), [categories, search])

  function setQty(id, qty) {
    setLines((current) => {
      const next = { ...current }
      if (qty > 0) next[id] = qty
      else delete next[id]
      return next
    })
  }

  async function save() {
    setState({ busy: true, error: null })
    const body = {
      lines: Object.entries(lines).map(([key, quantity]) => {
        const { variant, options } = parseKey(key)
        return { variant, quantity, options }
      }),
      reference,
      note,
    }
    try {
      if (standing) await apiPut(`standing/${standing.id}`, body)
      else await apiPost('standing/', { ...body, weekday })
      onSaved()
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_380px]">
      <Card className="p-6">
        <h2 className="text-xl">{standing ? `Every ${standing.weekday_name}` : 'New regular order'}</h2>
        {!standing && (
          <fieldset className="mt-5">
            <legend className="text-sm font-bold text-ink">Delivery day</legend>
            <div className="mt-2 flex flex-wrap gap-2">
              {freeDays.map((d) => (
                <label key={d} className={`inline-flex min-h-11 cursor-pointer items-center rounded-[10px] border px-4 text-sm font-bold ${weekday === d ? 'border-ink bg-ink text-white' : 'border-line bg-white text-ink hover:border-ink/40'}`}>
                  <input type="radio" name="weekday" value={d} checked={weekday === d} onChange={() => setWeekday(d)} className="sr-only" />
                  {WEEKDAYS[d]}
                </label>
              ))}
            </div>
          </fieldset>
        )}

        {!standing && cartItems.length > 0 && Object.keys(lines).length === 0 && (
          <button
            type="button"
            onClick={() => setLines(Object.fromEntries(cartItems.map(([id, qty]) => [id, qty])))}
            className="mt-5 inline-flex min-h-11 items-center rounded-[10px] border border-line bg-white px-4 text-sm font-bold text-ink hover:border-ink/40"
          >
            Start with what’s in my cart ({cartItems.length})
          </button>
        )}

        <div className="mt-6">
          <label htmlFor="regular-search" className="text-sm font-bold text-ink">
            Add products
          </label>
          <input
            id="regular-search"
            type="search"
            placeholder="Search products or codes"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="mt-1.5 block min-h-11 w-full rounded-[10px] border border-line bg-white px-3.5 text-[15px] text-ink outline-none placeholder:text-muted/70 focus:border-primary focus:ring-2 focus:ring-primary/20"
          />
          <ul className="mt-3 max-h-[420px] divide-y divide-line overflow-y-auto rounded-xl border border-line">
            {results.map(({ product, variant }) => (
              <ResultRow key={variant.id} product={product} variant={variant} lines={lines} setQty={setQty} />
            ))}
            {results.length === 0 && <li className="px-4 py-6 text-center text-sm text-muted">No products match “{search}”.</li>}
          </ul>
        </div>
      </Card>

      <Card className="flex flex-col gap-4 self-start p-6 lg:sticky lg:top-4">
        <h2 className="text-lg">Every week</h2>
        {estimate.lines.length === 0 ? (
          <p className="text-sm text-muted">Add the products you want each week.</p>
        ) : (
          <ul className="divide-y divide-line border-y border-line">
            {estimate.lines.map((line) => (
              <li key={line.id} className="flex items-center justify-between gap-3 py-2 text-sm">
                <span className="min-w-0">
                  <span className="block truncate font-bold text-ink">{line.product.name}</span>
                  <span className="block truncate text-xs text-muted">{[line.variant.name, optionsText(line.options)].filter(Boolean).join(', ')}</span>
                </span>
                <QtyStepper value={line.qty} onChange={(n) => setQty(line.id, n)} label={`${line.product.name} ${line.variant.name} ${optionsText(line.options)}`.trim()} />
              </li>
            ))}
          </ul>
        )}
        <p className="flex justify-between text-sm">
          <span className="text-muted">About, ex GST</span>
          <span className="font-extrabold tabular-nums text-ink">{money(estimate.subtotal)}</span>
        </p>
        <Field label="Your reference (optional)" value={reference} maxLength={50} onChange={(e) => setReference(e.target.value)} hint="Put on every order, e.g. a PO number" />
        <Field label="Note for the wholesaler (optional)" value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} />
        {standing && <p className="text-sm text-muted">Saving changes every upcoming {standing.weekday_name} order too, except products already past their cutoff.</p>}
        {state.error && <Alert>{state.error.message}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={onCancel}>
            Cancel
          </Button>
          <Button onClick={save} busy={state.busy} disabled={estimate.lines.length === 0 || weekday === undefined}>
            {standing ? 'Save for every week' : 'Start regular order'}
          </Button>
        </div>
      </Card>
    </div>
  )
}

function searchVariants(categories, search) {
  const term = search.trim().toLowerCase()
  const found = []
  const seen = new Set() // a product can sit in several categories
  for (const category of categories || []) {
    for (const product of category.products) {
      for (const variant of product.variants) {
        const text = `${product.name} ${variant.name} ${variant.sku} ${category.name}`.toLowerCase()
        if (!seen.has(variant.id) && (!term || text.includes(term))) found.push({ product, variant })
        seen.add(variant.id)
      }
    }
  }
  return found.slice(0, 60)
}
