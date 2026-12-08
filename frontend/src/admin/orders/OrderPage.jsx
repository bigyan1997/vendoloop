import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { apiDelete, apiPatch, apiPost } from '../../shared/api'
import Alert from '../../shared/components/Alert'
import Button from '../../shared/components/Button'
import Field from '../../shared/components/Field'
import { Badge, Card, ConfirmDialog, Dialog, Loading, PageHeader, SelectField, TextAreaField } from '../../shared/components/ui'
import { auDateTime, longDay, money, packText, plural, sydneyToday } from '../../shared/format'
import { isOpen, ORDER_STATUS, sizeText } from '../../shared/orders'
import useApi from '../../shared/useApi'
import { useVariants } from '../pricing/helpers'
import { ErrorAlert, VariantPicker } from '../pricing/shared'

// One order, for the office. The office can change an open order at any time, even after the
// cutoff (those changes are flagged for the production list), and is the only one who can
// cancel it or mark it delivered.
export default function OrderPage() {
  const { number } = useParams()
  const order = useApi(`orders/admin/${number}`)

  return (
    <>
      <Link to="/admin/orders" className="inline-flex min-h-11 items-center text-sm font-bold text-primary hover:underline">
        ← All orders
      </Link>
      {order.status === 'loading' && <Loading />}
      {order.status === 'error' && (
        <div className="mt-4">
          <ErrorAlert error={order.error} />
        </div>
      )}
      {order.status === 'ready' && <Order order={order.data} onChange={order.setData} />}
    </>
  )
}

function Order({ order, onChange }) {
  const [dialog, setDialog] = useState(null) // 'add' | 'cancel' | 'delivered'
  const status = ORDER_STATUS[order.status]
  const open = isOpen(order)
  const canDeliver = open && order.delivery_date <= sydneyToday()
  const close = () => setDialog(null)

  return (
    <>
      <PageHeader
        eyebrow={`Order #${order.number}`}
        title={order.customer_name}
        intro={
          <>
            <Badge tone={status.tone}>{status.label}</Badge> {order.standing_order && <Badge tone="brand">Regular order</Badge>}{' '}
            {order.below_minimum && order.status !== 'cancelled' && <Badge tone="warning">Under minimum</Badge>}{' '}
            <span className="ml-1">Delivery {longDay(order.delivery_date)}</span>
          </>
        }
        actions={
          open && (
            <>
              <Button variant="outline" onClick={() => setDialog('cancel')}>
                Cancel order
              </Button>
              <Button variant="dark" onClick={() => setDialog('delivered')} disabled={!canDeliver} title={canDeliver ? undefined : 'Available from the delivery day'}>
                Mark delivered
              </Button>
            </>
          )
        }
      />

      <div className="mt-8 grid gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
        <Card>
          <div className="flex flex-col gap-3 border-b border-line px-6 py-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="text-xl">
                {order.lines.length} {plural('product', 'products')(order.lines.length)}
              </h2>
              {open && <p className="mt-1 text-sm text-muted">Changes after a product’s cutoff are flagged for the production list.</p>}
            </div>
            {open && (
              <Button variant="outline" onClick={() => setDialog('add')}>
                Add product
              </Button>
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
              <ul className="mt-2 flex flex-col gap-1 text-sm text-muted">
                {order.removed_lines.map((line) => (
                  <li key={line.id} className="flex flex-wrap items-center gap-2">
                    <s>
                      {line.product_name} · {sizeText(line)} × {line.quantity}
                    </s>
                    · removed {auDateTime(line.removed_at)}
                    {line.late_removal && <Badge tone="warning">Late removal</Badge>}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <Totals order={order} />
        </Card>

        <div className="flex flex-col gap-6">
          <Card className="p-6">
            <dl className="flex flex-col gap-3 text-[15px]">
              <Info label="Customer">
                <Link to={`/admin/cafes/${order.customer}`} className="font-bold text-primary hover:underline">
                  {order.customer_name}
                </Link>
              </Info>
              <Info label="Placed">
                {auDateTime(order.created_at)}
                {order.placed_by_name && ` by ${order.placed_by_name}`} {order.placed_by_staff && <Badge>Your team</Badge>}
              </Info>
              {order.reference && <Info label="Their reference">{order.reference}</Info>}
              {order.note && <Info label="Note">{order.note}</Info>}
              <Info label="Payment">
                On account, {order.payment_terms_days} {plural('day', 'days')(order.payment_terms_days)}
              </Info>
              {open && <Info label="Locks">{auDateTime(order.locks_at)} (the first product’s cutoff)</Info>}
              {order.status === 'cancelled' && (
                <Info label="Cancelled">
                  {auDateTime(order.cancelled_at)}
                  {order.cancelled_by && ` by ${order.cancelled_by}`}
                  {order.cancel_reason && <span className="block text-body">“{order.cancel_reason}”</span>}
                </Info>
              )}
              {order.status === 'delivered' && (
                <Info label="Delivered">
                  {auDateTime(order.delivered_at)}
                  {order.delivered_by && ` by ${order.delivered_by}`}
                </Info>
              )}
            </dl>
          </Card>
          {order.same_delivery.length > 0 && (
            <Card className="p-6">
              <h2 className="text-lg">Same delivery</h2>
              <p className="mt-1 text-sm text-muted">This customer’s other orders for {longDay(order.delivery_date)}. They go out together.</p>
              <ul className="mt-3 flex flex-col gap-1">
                {order.same_delivery.map((o) => (
                  <li key={o.number}>
                    <Link to={`/admin/orders/${o.number}`} className="inline-flex min-h-11 items-center gap-2 font-bold text-primary hover:underline">
                      #{o.number} · {money(o.total)} <Badge tone={ORDER_STATUS[o.status].tone}>{ORDER_STATUS[o.status].label}</Badge>
                    </Link>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      </div>

      <AddProductDialog open={dialog === 'add'} order={order} onClose={close} onAdded={onChange} />
      <CancelDialog open={dialog === 'cancel'} order={order} onClose={close} onCancelled={onChange} />
      <ConfirmDialog
        open={dialog === 'delivered'}
        onClose={close}
        title={`Mark order #${order.number} delivered?`}
        confirmLabel="Mark delivered"
        onConfirm={async () => {
          onChange(await apiPost(`orders/admin/${order.number}/delivered`))
          close()
        }}
      >
        It moves to the customer’s past orders and can’t be changed after this.
      </ConfirmDialog>
    </>
  )
}

function Info({ label, children }) {
  return (
    <div>
      <dt className="text-sm font-bold text-muted">{label}</dt>
      <dd className="break-words text-ink">{children}</dd>
    </div>
  )
}

function Totals({ order }) {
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
  const [editing, setEditing] = useState(false)
  const [removing, setRemoving] = useState(false)
  const open = isOpen(order)
  const [openedAt] = useState(() => Date.now()) // when the page was opened
  const pastCutoff = new Date(line.lock_at).getTime() <= openedAt
  const url = `orders/admin/${order.number}/lines/${line.id}`

  return (
    <li className="flex flex-col gap-3 px-6 py-4 sm:flex-row sm:items-center">
      <div className="min-w-0 flex-1">
        <p className="font-bold text-ink">{line.product_name}</p>
        <p className="text-sm text-muted">
          {sizeText(line)} · {packText(line)} · {line.sku} · {money(line.unit_price)} each{line.gst_applicable ? ' + GST' : ', GST-free'}
        </p>
        <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted">
          {open && (pastCutoff ? `Past cutoff (${auDateTime(line.lock_at)})` : `Cutoff ${auDateTime(line.lock_at)}`)}
          {line.changed_after_cutoff && <Badge tone="warning">Changed after cutoff</Badge>}
        </p>
      </div>
      <div className="flex items-center justify-between gap-4 sm:justify-end">
        <p className="text-[15px] tabular-nums text-ink">× {line.quantity}</p>
        <p className="w-24 text-right font-extrabold tabular-nums text-ink">{money(line.line_total)}</p>
        {open && (
          <div className="flex gap-1">
            <Button variant="ghost" onClick={() => setEditing(true)} aria-label={`Change quantity of ${line.product_name} ${sizeText(line)}`}>
              Change
            </Button>
            <Button variant="ghost" onClick={() => setRemoving(true)} aria-label={`Remove ${line.product_name} ${sizeText(line)}`}>
              Remove
            </Button>
          </div>
        )}
      </div>
      <QuantityDialog open={editing} line={line} url={url} pastCutoff={pastCutoff} onClose={() => setEditing(false)} onSaved={onChange} />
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
        {pastCutoff && ' It’s past the cutoff, so this shows as a late removal on the production list.'}
      </ConfirmDialog>
    </li>
  )
}

function QuantityDialog({ open, line, url, pastCutoff, onClose, onSaved }) {
  return (
    <Dialog open={open} onClose={onClose} title={`Change ${line.product_name}`}>
      <QuantityForm line={line} url={url} pastCutoff={pastCutoff} onClose={onClose} onSaved={onSaved} />
    </Dialog>
  )
}

function QuantityForm({ line, url, pastCutoff, onClose, onSaved }) {
  const [qty, setQty] = useState(String(line.quantity))
  const [state, setState] = useState({ busy: false, error: null })
  const valid = /^\d{1,4}$/.test(qty) && Number(qty) >= 1

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null })
    try {
      onSaved(await apiPatch(url, { quantity: Number(qty) }))
      onClose()
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <p className="text-[15px] text-body">
        {sizeText(line)} · {line.sku}. The price is worked out again for the new quantity (quantity breaks).
      </p>
      {pastCutoff && <Alert tone="warning">This product is past its cutoff. The change is flagged on the production list.</Alert>}
      <Field label="Quantity" inputMode="numeric" value={qty} onChange={(e) => setQty(e.target.value.trim())} error={qty && !valid ? 'A whole number from 1 to 9,999.' : undefined} autoFocus />
      {state.error && <ErrorAlert error={state.error} />}
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" busy={state.busy} disabled={!valid || Number(qty) === line.quantity}>
          Save
        </Button>
      </div>
    </form>
  )
}

function AddProductDialog({ open, order, onClose, onAdded }) {
  return (
    <Dialog open={open} onClose={onClose} title="Add a product" wide>
      <AddProductForm order={order} onClose={onClose} onAdded={onAdded} />
    </Dialog>
  )
}

function AddProductForm({ order, onClose, onAdded }) {
  const catalog = useVariants()
  const [variant, setVariant] = useState(null)
  const [qty, setQty] = useState('1')
  const [chosen, setChosen] = useState({})
  const [state, setState] = useState({ busy: false, error: null })
  const options = variant?.product_options || []
  const valid = /^\d{1,4}$/.test(qty) && Number(qty) >= 1 && options.every((o) => chosen[o.name])

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null })
    try {
      onAdded(await apiPost(`orders/admin/${order.number}/lines`, { variant: variant.id, quantity: Number(qty), options: chosen }))
      onClose()
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  if (catalog.status === 'loading') return <Loading>Loading products…</Loading>
  if (catalog.status === 'error') return <ErrorAlert error={catalog.error} />
  if (!variant) {
    return (
      <>
        <p className="mb-3 text-[15px] text-muted">At {order.customer_name}’s own price. If it’s already on the order, the quantities are added together.</p>
        <VariantPicker
          variants={catalog.variants}
          onPick={(v) => {
            setChosen({})
            setVariant(v)
          }}
        />
      </>
    )
  }
  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <p className="text-[15px] text-body">
        <span className="font-bold text-ink">
          {variant.product_name} · {variant.name}
        </span>{' '}
        ({variant.sku}){' '}
        <button type="button" onClick={() => setVariant(null)} className="inline-flex min-h-11 items-center font-bold text-primary hover:underline">
          Pick another
        </button>
      </p>
      {options.map((o) => (
        <SelectField
          key={o.name}
          label={o.name}
          value={chosen[o.name] || ''}
          onChange={(e) => setChosen((c) => ({ ...c, [o.name]: e.target.value || undefined }))}
          options={[{ value: '', label: 'Choose…' }, ...o.choices.map((c) => ({ value: c, label: c }))]}
        />
      ))}
      <Field
        label="Quantity"
        inputMode="numeric"
        value={qty}
        onChange={(e) => setQty(e.target.value.trim())}
        error={qty && !/^\d{1,4}$/.test(qty) ? 'A whole number from 1 to 9,999.' : undefined}
        autoFocus
      />
      {state.error && <ErrorAlert error={state.error} />}
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" busy={state.busy} disabled={!valid}>
          {options.some((o) => !chosen[o.name]) ? 'Choose the options' : 'Add to order'}
        </Button>
      </div>
    </form>
  )
}

function CancelDialog({ open, order, onClose, onCancelled }) {
  return (
    <Dialog open={open} onClose={onClose} title={`Cancel order #${order.number}?`}>
      <CancelForm order={order} onClose={onClose} onCancelled={onCancelled} />
    </Dialog>
  )
}

function CancelForm({ order, onClose, onCancelled }) {
  const [reason, setReason] = useState('')
  const [state, setState] = useState({ busy: false, error: null })

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null })
    try {
      onCancelled(await apiPost(`orders/admin/${order.number}/cancel`, { reason: reason.trim() }))
      onClose()
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <p className="text-[15px] text-body">
        {order.customer_name}’s order for {longDay(order.delivery_date)} ({money(order.total)}) is cancelled and no longer counts for that day. We email them with your reason.
      </p>
      <TextAreaField label="Reason" hint="The customer sees this, e.g. “Cancelled at your request by phone.”" maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />
      {state.error && <ErrorAlert error={state.error} />}
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          Keep order
        </Button>
        <button
          type="submit"
          disabled={!reason.trim() || state.busy}
          className="min-h-11 rounded-[10px] bg-danger px-5 font-bold text-white hover:bg-danger/90 disabled:opacity-60"
        >
          {state.busy ? 'Cancelling…' : 'Cancel order'}
        </button>
      </div>
    </form>
  )
}
