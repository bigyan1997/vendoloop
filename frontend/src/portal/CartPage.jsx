import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { apiPost } from '../shared/api'
import { useAuth } from '../shared/auth'
import Alert from '../shared/components/Alert'
import Button from '../shared/components/Button'
import Field from '../shared/components/Field'
import QtyStepper from '../shared/components/QtyStepper'
import { Card, EmptyState, Loading, TextAreaField } from '../shared/components/ui'
import { auDateTime, longDay, money, packText, plural, shortDay } from '../shared/format'
import useApi from '../shared/useApi'
import { useCart } from './cart'
import CustomerLayout from './CustomerLayout'
import { lineKey, nextDelivery, optionsText, parseKey, variantIndex } from './ordering'
import { Thumb } from './ProductViews'

// The cart: products and quantities, a delivery day, then "Place order". Every price, total,
// cutoff and the minimum come from the server (orders/quote), which checks it all again when
// the order is placed.
export default function CartPage() {
  const cart = useCart()
  const checkout = useApi('orders/checkout')
  const browse = useApi('catalog/browse')

  let body
  if (checkout.status === 'error' || browse.status === 'error') {
    body = <Alert>{(checkout.error || browse.error).message}</Alert>
  } else if (checkout.status !== 'ready' || browse.status !== 'ready') {
    body = <Loading>Loading your cart…</Loading>
  } else if (cart.count === 0) {
    body = (
      <EmptyState
        title="Your cart is empty"
        action={
          <Link to="/" className="inline-flex min-h-11 items-center rounded-[10px] bg-primary px-5 font-bold text-white hover:bg-primary-hover">
            Browse products
          </Link>
        }
      >
        Add products from the catalogue, then come back here to choose a delivery day.
      </EmptyState>
    )
  } else {
    body = <Cart checkout={checkout.data} categories={browse.data} />
  }

  return (
    <CustomerLayout>
      <p className="text-xs font-bold uppercase tracking-[0.15em] text-primary">New order</p>
      <h1 className="mt-1 text-3xl sm:text-4xl">Your cart</h1>
      <div className="mt-8">{body}</div>
    </CustomerLayout>
  )
}

function Cart({ checkout, categories }) {
  const cart = useCart()
  const { me } = useAuth()
  const navigate = useNavigate()
  const index = useMemo(() => variantIndex(categories), [categories])
  const dates = checkout.delivery_dates
  // Their chosen day, else the first day most products can still make.
  const date = dates.some((d) => d.date === cart.date) ? cart.date : (nextDelivery(dates) || dates[0])?.date
  // Each cart line: its key, plus what the server needs (size, quantity, choices).
  const cartLines = Object.entries(cart.items)
    .map(([key, qty]) => ({ key, quantity: qty, ...parseKey(key) }))
    .filter((l) => l.variant)
  const lines = cartLines.map(({ variant, quantity, options }) => ({ variant, quantity, options }))
  const quote = useQuote(date, lines)
  const [reference, setReference] = useState('')
  const [note, setNote] = useState('')
  const [placing, setPlacing] = useState({ busy: false, error: null })
  const paused = checkout.ordering_paused

  async function place(event) {
    event.preventDefault()
    setPlacing({ busy: true, error: null })
    try {
      const order = await apiPost('orders/', { delivery_date: date, lines, reference: reference.trim(), note: note.trim() })
      cart.clear()
      navigate(`/orders/${order.number}`, { state: { placed: true } })
    } catch (error) {
      setPlacing({ busy: false, error })
      quote.refresh()
    }
  }

  const q = quote.data
  const byKey = Object.fromEntries((q?.lines || []).map((l) => [lineKey(l.variant, l.options), l]))
  const canPlace = !paused && q?.ok && !quote.stale && !placing.busy

  return (
    <form onSubmit={place} className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_380px]">
      <div className="flex min-w-0 flex-col gap-6">
        {paused && (
          <Alert tone="warning">
            {me.viewing_as
              ? 'Ordering is paused for this customer. Resume it on their customer page in the admin.'
              : `Ordering is paused on your account. Please contact ${checkout.contact.name}.`}
          </Alert>
        )}
        <Card className="p-6">
          <h2 className="text-xl">Delivery day</h2>
          <p className="mt-1 text-[15px] text-muted">
            Each product has its own order cutoff. Pick a day and we’ll show anything that’s too late for it.
          </p>
          <DatePicker dates={dates} value={date} onChange={cart.setDate} />
        </Card>

        <Card>
          <div className="flex items-center justify-between gap-3 border-b border-line px-6 py-4">
            <h2 className="text-xl">
              {cart.count} {plural('product', 'products')(cart.count)}
            </h2>
            <Link to="/" className="inline-flex min-h-11 items-center text-sm font-bold text-primary hover:underline">
              Add more products
            </Link>
          </div>
          <ul className="divide-y divide-line">
            {cartLines.map((line) => (
              <CartLine key={line.key} line={line} item={index[line.variant]} priced={byKey[line.key]} date={date} />
            ))}
          </ul>
        </Card>
      </div>

      <div className="lg:sticky lg:top-6 lg:self-start">
        <Card className="p-6">
          <h2 className="text-xl">Summary</h2>
          <p className="mt-1 text-[15px] text-body">
            Delivery <span className="font-bold text-ink">{longDay(date)}</span>
          </p>

          <Totals quote={q} loading={quote.status === 'loading'} stale={quote.stale} />
          {quote.status === 'error' && (
            <div className="mt-4">
              <Alert>{quote.error.message}</Alert>
            </div>
          )}
          <Minimum quote={q} />
          {q?.problems?.length > 0 && (
            <div className="mt-4">
              <Alert tone="warning">
                {q.problems.includes('cutoff') && 'Some products are too late for this day: choose a later day or remove them. '}
                {q.problems.includes('unavailable') && 'Some products are no longer available: remove them to continue.'}
              </Alert>
            </div>
          )}

          <div className="mt-5 flex flex-col gap-4">
            <Field label="Your reference (optional)" hint="e.g. a purchase order number" maxLength={50} value={reference} onChange={(e) => setReference(e.target.value)} />
            <TextAreaField label="Note for the wholesaler (optional)" maxLength={500} rows={2} value={note} onChange={(e) => setNote(e.target.value)} />
          </div>

          <p className="mt-4 text-sm text-muted">
            On account: pay within {checkout.payment_terms_days} {plural('day', 'days')(checkout.payment_terms_days)} of the invoice.
          </p>
          {placing.error && (
            <div className="mt-4">
              <Alert>{placing.error.message}</Alert>
            </div>
          )}
          <Button type="submit" className="mt-4 w-full" busy={placing.busy} disabled={!canPlace}>
            {me.viewing_as ? `Place order for ${me.viewing_as.customer.business_name}` : 'Place order'}
          </Button>
          <p className="mt-3 text-center text-xs text-muted">
            You can change quantities until each product’s cutoff. To cancel, contact {checkout.contact.name}.
          </p>
        </Card>
      </div>
    </form>
  )
}

// Asks the server to price the cart for the day, a moment after the last change.
function useQuote(date, lines) {
  const body = JSON.stringify({ delivery_date: date, lines })
  const [state, setState] = useState({ body: null, status: 'loading', data: null, error: null })
  const [version, setVersion] = useState(0)

  useEffect(() => {
    if (!date || !lines.length) return
    let cancelled = false
    const timer = setTimeout(() => {
      apiPost('orders/quote', JSON.parse(body))
        .then((data) => !cancelled && setState({ body, status: 'ready', data, error: null }))
        .catch((error) => !cancelled && setState((s) => ({ ...s, body, status: 'error', error })))
    }, 250)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
    // `lines` is captured through `body`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [body, version, date])

  return {
    status: state.status,
    data: state.data,
    error: state.error,
    stale: state.body !== body, // the cart changed since this price was worked out
    refresh: () => setVersion((v) => v + 1),
  }
}

function DatePicker({ dates, value, onChange }) {
  if (!dates.length) return <p className="mt-4 text-[15px] text-muted">No delivery days are open at the moment.</p>
  return (
    <div role="group" aria-label="Delivery day" className="mt-4 flex flex-wrap gap-2">
      {dates.map((d) => {
        const selected = d.date === value
        const ordered = Number(d.ordered_total) > 0
        return (
          <button
            key={d.date}
            type="button"
            aria-pressed={selected}
            onClick={() => onChange(d.date)}
            className={`flex min-h-14 min-w-24 flex-col items-center justify-center rounded-xl border px-3 py-1.5 text-sm transition-colors ${selected ? 'border-ink bg-ink text-white' : 'border-line bg-white text-ink hover:border-ink/40'}`}
          >
            <span className="font-bold">{shortDay(d.date)}</span>
            {ordered && (
              <span className={`text-xs ${selected ? 'text-sun' : 'text-primary'}`}>{money(d.ordered_total)} ordered</span>
            )}
          </button>
        )
      })}
    </div>
  )
}

function CartLine({ line, item, priced, date }) {
  const cart = useCart()
  const remove = (
    <button type="button" onClick={() => cart.setQty(line.key, 0)} className="inline-flex min-h-11 items-center text-sm font-bold text-muted hover:text-danger">
      Remove
    </button>
  )
  if (!item) {
    return (
      <li className="flex items-center justify-between gap-4 px-6 py-4">
        <p className="text-[15px] text-muted">A product you added is no longer available.</p>
        {remove}
      </li>
    )
  }
  const { product, variant } = item
  const chosen = optionsText(line.options)
  const name = [product.name, variant.name, chosen].filter(Boolean).join(' ')
  return (
    <li className="flex flex-col gap-3 px-6 py-4 sm:flex-row sm:items-center">
      <div className="flex min-w-0 flex-1 gap-4">
        <Thumb product={product} className="size-14 rounded-lg text-sm" />
        <div className="min-w-0">
          <p className="font-bold text-ink">{product.name}</p>
          <p className="text-sm text-muted">
            {variant.name} · {packText(variant)} · {variant.sku}
          </p>
          {chosen && <p className="text-sm font-bold text-ink">{chosen}</p>}
          <LineStatus priced={priced} variant={variant} date={date} />
        </div>
      </div>
      <div className="flex items-center justify-between gap-4 sm:justify-end">
        <QtyStepper value={line.quantity} min={1} onChange={(n) => cart.setQty(line.key, n)} label={name} />
        <div className="w-24 text-right">
          {/* A line that can't be delivered on this day isn't counted in the total. */}
          <p className={`font-extrabold tabular-nums ${priced?.problem ? 'text-muted line-through' : 'text-ink'}`}>{priced ? money(priced.line_total) : '…'}</p>
          {priced && <p className="text-xs text-muted">{money(priced.unit_price)} each</p>}
        </div>
        {remove}
      </div>
    </li>
  )
}

function LineStatus({ priced, variant, date }) {
  if (!priced) return null
  if (priced.problem === 'unavailable') return <p className="mt-1 text-sm font-semibold text-danger">No longer available.</p>
  if (priced.problem === 'options') {
    return <p className="mt-1 text-sm font-semibold text-danger">The choices for this product have changed. Remove it and add it again.</p>
  }
  if (priced.problem === 'cutoff') {
    return (
      <p className="mt-1 text-sm font-semibold text-danger">
        Too late for {shortDay(date)}: orders closed {auDateTime(priced.lock_at)}.
      </p>
    )
  }
  return (
    <p className="mt-1 text-sm text-muted">
      {variant.gst_applicable ? '+ GST' : 'GST-free'} · order or change by {auDateTime(priced.lock_at)}
    </p>
  )
}

function Totals({ quote, loading, stale }) {
  if (loading && !quote) return <Loading>Working out prices…</Loading>
  if (!quote) return null
  const row = 'flex justify-between gap-4 py-1 text-[15px]'
  return (
    <dl className={`mt-4 border-t border-line pt-3 ${stale ? 'opacity-60' : ''}`} aria-busy={stale || undefined}>
      <div className={row}>
        <dt className="text-body">Subtotal (ex GST)</dt>
        <dd className="tabular-nums text-ink">{money(quote.subtotal)}</dd>
      </div>
      <div className={row}>
        <dt className="text-body">GST</dt>
        <dd className="tabular-nums text-ink">{money(quote.gst)}</dd>
      </div>
      <div className={`${row} mt-1 border-t border-line pt-2 text-lg`}>
        <dt className="font-extrabold text-ink">Total</dt>
        <dd className="font-extrabold tabular-nums text-ink">{money(quote.total)}</dd>
      </div>
    </dl>
  )
}

function Minimum({ quote }) {
  if (!quote || Number(quote.minimum) <= 0) return null
  const other = Number(quote.other_orders_total) > 0
  return (
    <div className="mt-4 rounded-xl bg-canvas px-4 py-3 text-sm text-body">
      <p>
        Minimum order for a delivery day: <span className="font-bold text-ink">{money(quote.minimum)}</span> ex GST.
      </p>
      {other && <p className="mt-1">You already have {money(quote.other_orders_total)} ordered for this day, and it counts.</p>}
      {Number(quote.shortfall) > 0 ? (
        <p className="mt-1 font-bold text-warning">Add {money(quote.shortfall)} more to place this order.</p>
      ) : (
        <p className="mt-1 font-bold text-success">Minimum reached.</p>
      )}
    </div>
  )
}
