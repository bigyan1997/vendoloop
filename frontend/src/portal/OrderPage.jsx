import { useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router'
import { apiDelete, apiPatch, apiPost } from '../shared/api'
import Alert from '../shared/components/Alert'
import Button from '../shared/components/Button'
import QtyStepper from '../shared/components/QtyStepper'
import { Badge, Card, ConfirmDialog, Loading } from '../shared/components/ui'
import { auDateTime, longDay, money, packText, plural } from '../shared/format'
import { isOpen, ORDER_STATUS, sizeText } from '../shared/orders'
import useApi from '../shared/useApi'
import { useCart } from './cart'
import { lineKey } from './ordering'
import CustomerLayout from './CustomerLayout'

// One order. Before each product's cutoff the customer can change its quantity or remove it;
// cancelling the whole order goes through the wholesaler.
export default function OrderPage() {
  const { number } = useParams()
  const order = useApi(`orders/${number}`)
  const checkout = useApi('orders/checkout')

  return (
    <CustomerLayout>
      <Link to="/orders" className="inline-flex min-h-11 items-center text-sm font-bold text-primary hover:underline">
        ← My orders
      </Link>
      {order.status === 'loading' && <Loading>Loading order…</Loading>}
      {order.status === 'error' && (
        <div className="mt-4">
          <Alert>{order.error.message}</Alert>
        </div>
      )}
      {order.status === 'ready' && <Order order={order.data} onChange={order.setData} contact={checkout.data?.contact} />}
    </CustomerLayout>
  )
}

function Order({ order, onChange, contact }) {
  const placed = useLocation().state?.placed
  const cart = useCart()
  const navigate = useNavigate()
  const status = ORDER_STATUS[order.status]
  const open = isOpen(order)
  const changeable = order.lines.some((l) => l.can_change)
  const [skipping, setSkipping] = useState(false)
  // The server says until when; past that it refuses anyway.
  const [loadedAt] = useState(() => Date.now())
  const canSkip = open && order.skip_until && new Date(order.skip_until).getTime() > loadedAt

  function orderMore() {
    cart.setDate(order.delivery_date)
    navigate('/')
  }

  // Puts this order's products and quantities in the cart (replacing any amounts already
  // there for those products). The cart re-checks prices and what can still be ordered.
  const reorderable = order.lines.filter((l) => !l.removed_at)
  function orderAgain() {
    reorderable.forEach((l) => cart.setQty(lineKey(l.variant, l.options), l.quantity))
    navigate('/cart')
  }

  return (
    <>
      {placed && (
        <div className="mt-2">
          <Alert tone="success">Order #{order.number} is placed. We’ve emailed you a copy.</Alert>
        </div>
      )}
      <div className="mt-4 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.15em] text-primary">Order #{order.number}</p>
          <h1 className="mt-1 text-3xl sm:text-4xl">{longDay(order.delivery_date)}</h1>
          <p className="mt-2 flex flex-wrap items-center gap-2 text-[15px] text-muted">
            <Badge tone={status.tone}>{status.label}</Badge>
            {order.standing_order && <Badge tone="brand">Regular order</Badge>}
            Placed {auDateTime(order.created_at)}
            {order.placed_by_name && ` by ${order.placed_by_name}`}
            {order.placed_by_staff && ' (the wholesaler’s team)'}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {reorderable.length > 0 && (
            <Button variant="outline" onClick={orderAgain}>
              Order these again
            </Button>
          )}
          {open && (
            <Button variant="outline" onClick={orderMore}>
              Order more for this day
            </Button>
          )}
          {canSkip && (
            <Button variant="outline" onClick={() => setSkipping(true)}>
              Skip this delivery
            </Button>
          )}
        </div>
      </div>
      {order.standing_order && open && (
        <div className="mt-5">
          <Alert tone="info">
            This order was made from your{' '}
            <Link to="/regular-orders" className="font-bold underline underline-offset-2">
              regular order
            </Link>
            . Changes here are for this week only.
            {canSkip && ` You can skip it until ${auDateTime(order.skip_until)}.`}
          </Alert>
        </div>
      )}
      <ConfirmDialog
        open={skipping}
        onClose={() => setSkipping(false)}
        title="Skip this delivery?"
        confirmLabel="Skip this week"
        onConfirm={async () => {
          onChange(await apiPost(`standing/orders/${order.number}/skip`, {}))
          setSkipping(false)
        }}
      >
        Order #{order.number} for {longDay(order.delivery_date)} is cancelled. Your regular order carries on the week after.
      </ConfirmDialog>

      <div className="mt-8 grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <Card>
          <div className="border-b border-line px-6 py-4">
            <h2 className="text-xl">
              {order.lines.length} {plural('product', 'products')(order.lines.length)}
            </h2>
            {open && (
              <p className="mt-1 text-sm text-muted">
                {changeable ? 'You can change a product until its cutoff.' : 'Past the cutoff: quantities are locked.'}
              </p>
            )}
          </div>
          <ul className="divide-y divide-line">
            {order.lines.map((line) => (
              <Line key={line.id} order={order} line={line} onChange={onChange} />
            ))}
          </ul>
          {order.removed_lines.length > 0 && (
            <div className="border-t border-line px-6 py-4">
              <h3 className="text-sm font-bold text-muted">Removed</h3>
              <ul className="mt-1 text-sm text-muted">
                {order.removed_lines.map((line) => (
                  <li key={line.id}>
                    <s>
                      {line.product_name} · {sizeText(line)} × {line.quantity}
                    </s>{' '}
                    · removed {auDateTime(line.removed_at)}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <OrderTotals order={order} />
        </Card>

        <div className="flex flex-col gap-6">
          <Card className="p-6">
            <dl className="flex flex-col gap-3 text-[15px]">
              {order.reference && <Info label="Your reference" value={order.reference} />}
              {order.note && <Info label="Note" value={order.note} />}
              <Info label="Payment" value={`On account, ${order.payment_terms_days} ${plural('day', 'days')(order.payment_terms_days)}`} />
              {order.status === 'cancelled' && (
                <Info label="Cancelled" value={`${auDateTime(order.cancelled_at)}${order.cancel_reason ? `: ${order.cancel_reason}` : ''}`} />
              )}
              {order.status === 'delivered' && <Info label="Delivered" value={auDateTime(order.delivered_at)} />}
            </dl>
          </Card>
          {order.same_delivery.length > 0 && (
            <Card className="p-6">
              <h2 className="text-lg">Same delivery</h2>
              <p className="mt-1 text-sm text-muted">Your other orders for this day arrive together.</p>
              <ul className="mt-3 flex flex-col gap-1">
                {order.same_delivery.map((o) => (
                  <li key={o.number}>
                    <Link to={`/orders/${o.number}`} className="inline-flex min-h-11 items-center gap-2 font-bold text-primary hover:underline">
                      Order #{o.number} · {money(o.total)} <Badge tone={ORDER_STATUS[o.status].tone}>{ORDER_STATUS[o.status].label}</Badge>
                    </Link>
                  </li>
                ))}
              </ul>
            </Card>
          )}
          {open && (
            <Card className="p-6">
              <h2 className="text-lg">Need to cancel?</h2>
              <p className="mt-1 text-[15px] text-body">
                Please contact {contact?.name || 'us'}
                {contact?.phone && (
                  <>
                    {' '}on{' '}
                    <a href={`tel:${contact.phone.replace(/\s/g, '')}`} className="font-bold text-primary hover:underline">
                      {contact.phone}
                    </a>
                  </>
                )}
                {contact?.email && (
                  <>
                    {contact?.phone ? ' or ' : ' at '}
                    <a href={`mailto:${contact.email}`} className="font-bold text-primary hover:underline">
                      {contact.email}
                    </a>
                  </>
                )}
                .
              </p>
            </Card>
          )}
        </div>
      </div>
    </>
  )
}

function Info({ label, value }) {
  return (
    <div>
      <dt className="text-sm font-bold text-muted">{label}</dt>
      <dd className="break-words text-ink">{value}</dd>
    </div>
  )
}

export function OrderTotals({ order }) {
  const row = 'flex justify-between gap-4 py-1 text-[15px]'
  return (
    <dl className="border-t border-line px-6 py-4">
      <div className={row}>
        <dt className="text-body">Subtotal (ex GST)</dt>
        <dd className="tabular-nums text-ink">{money(order.subtotal)}</dd>
      </div>
      <div className={row}>
        <dt className="text-body">GST</dt>
        <dd className="tabular-nums text-ink">{money(order.gst)}</dd>
      </div>
      <div className={`${row} text-lg`}>
        <dt className="font-extrabold text-ink">Total</dt>
        <dd className="font-extrabold tabular-nums text-ink">{money(order.total)}</dd>
      </div>
    </dl>
  )
}

function Line({ order, line, onChange }) {
  const [qty, setQty] = useState(line.quantity)
  const [state, setState] = useState({ busy: false, error: null })
  const [removing, setRemoving] = useState(false)
  const name = `${line.product_name} ${sizeText(line)}`
  const url = `orders/${order.number}/lines/${line.id}`

  async function save() {
    setState({ busy: true, error: null })
    try {
      onChange(await apiPatch(url, { quantity: qty }))
      setState({ busy: false, error: null })
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  return (
    <li className="px-6 py-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="min-w-0 flex-1">
          <p className="font-bold text-ink">{line.product_name}</p>
          <p className="text-sm text-muted">
            {sizeText(line)} · {packText(line)} · {line.sku} · {money(line.unit_price)} each{line.gst_applicable ? ' + GST' : ', GST-free'}
          </p>
          {isOpen(order) && (
            <p className="mt-1 text-sm text-muted">{line.can_change ? `Change by ${auDateTime(line.lock_at)}` : `Locked ${auDateTime(line.lock_at)}`}</p>
          )}
        </div>
        <div className="flex items-center justify-between gap-4 sm:justify-end">
          {line.can_change ? (
            <QtyStepper value={qty} min={1} onChange={setQty} label={name} />
          ) : (
            <p className="text-[15px] text-body">× {line.quantity}</p>
          )}
          <p className="w-24 text-right font-extrabold tabular-nums text-ink">{money(line.line_total)}</p>
        </div>
      </div>
      {line.can_change && (
        <div className="mt-2 flex flex-wrap justify-end gap-2">
          {qty !== line.quantity && (
            <>
              <Button variant="ghost" onClick={() => setQty(line.quantity)}>
                Undo
              </Button>
              <Button busy={state.busy} onClick={save}>
                Save quantity
              </Button>
            </>
          )}
          {/* The last product can't be removed: that would cancel the order (contact the office). */}
          {qty === line.quantity && order.lines.length > 1 && (
            <Button variant="ghost" onClick={() => setRemoving(true)}>
              Remove
            </Button>
          )}
        </div>
      )}
      {state.error && (
        <div className="mt-2">
          <Alert>{state.error.message}</Alert>
        </div>
      )}
      <ConfirmDialog
        open={removing}
        onClose={() => setRemoving(false)}
        title={`Remove ${line.product_name}?`}
        confirmLabel="Remove"
        tone="danger"
        onConfirm={async () => {
          onChange(await apiDelete(url))
          setRemoving(false)
        }}
      >
        {sizeText(line)} × {line.quantity} comes off order #{order.number}.
      </ConfirmDialog>
    </li>
  )
}
