import { useState } from 'react'
import { Link } from 'react-router'
import { apiPatch } from '../../shared/api'
import Button from '../../shared/components/Button'
import Field from '../../shared/components/Field'
import { Badge, Loading, Section } from '../../shared/components/ui'
import { longDay, money, parsePrice, plural } from '../../shared/format'
import { ORDER_STATUS } from '../../shared/orders'
import useApi from '../../shared/useApi'
import { ErrorAlert } from '../pricing/shared'

// A customer's own minimum order and payment terms. Empty = your defaults (Settings).
export function OrderingTerms({ cafe, onChange }) {
  const defaults = useApi('tenant-settings/ordering')
  const [editing, setEditing] = useState(false)
  const d = defaults.data
  const minimum = cafe.minimum_order_override
  const terms = cafe.payment_terms_days_override

  return (
    <Section
      title="Minimum order and payment terms"
      intro="For this customer only. Without their own, your defaults from Settings apply."
      actions={!editing && defaults.status === 'ready' && <Button variant="outline" onClick={() => setEditing(true)}>Edit</Button>}
    >
      {defaults.status === 'loading' && <Loading />}
      {defaults.status === 'error' && <ErrorAlert error={defaults.error} />}
      {defaults.status === 'ready' && !editing && (
        <dl className="grid gap-x-8 gap-y-4 text-[15px] sm:grid-cols-2">
          <div>
            <dt className="text-sm font-bold text-muted">Minimum order per delivery day</dt>
            <dd className="text-ink">
              {minimum === null
                ? `Your default: ${Number(d.minimum_order) > 0 ? `${money(d.minimum_order)} ex GST` : 'no minimum'}`
                : Number(minimum) > 0
                  ? `${money(minimum)} ex GST (their own)`
                  : 'No minimum (their own)'}
            </dd>
          </div>
          <div>
            <dt className="text-sm font-bold text-muted">Payment terms</dt>
            <dd className="text-ink">
              {terms === null ? `Your default: ${d.payment_terms_days} days` : `${terms} ${plural('day', 'days')(terms)} (their own)`}
            </dd>
          </div>
        </dl>
      )}
      {defaults.status === 'ready' && editing && (
        <TermsForm
          cafe={cafe}
          defaults={d}
          onCancel={() => setEditing(false)}
          onSaved={(saved) => {
            onChange(saved)
            setEditing(false)
          }}
        />
      )}
    </Section>
  )
}

function TermsForm({ cafe, defaults, onCancel, onSaved }) {
  const [minimum, setMinimum] = useState(cafe.minimum_order_override ?? '')
  const [terms, setTerms] = useState(cafe.payment_terms_days_override === null ? '' : String(cafe.payment_terms_days_override))
  const [state, setState] = useState({ busy: false, error: null })
  const minimumValue = minimum.trim() === '' ? null : parsePrice(minimum)
  const minimumBad = minimum.trim() !== '' && minimumValue === null
  const termsBad = terms !== '' && !(/^\d{1,2}$/.test(terms) && Number(terms) <= 90)

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null })
    try {
      onSaved(
        await apiPatch(`accounts/customers/${cafe.id}`, {
          minimum_order_override: minimumValue,
          payment_terms_days_override: terms === '' ? null : Number(terms),
        }),
      )
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  const fields = state.error?.fieldErrors?.() || {}
  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      {state.error && !Object.keys(fields).length && <ErrorAlert error={state.error} />}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label="Minimum order (ex GST)"
          hint={`Empty = your default (${Number(defaults.minimum_order) > 0 ? money(defaults.minimum_order) : 'none'}). 0 = no minimum for them.`}
          inputMode="decimal"
          value={minimum}
          onChange={(e) => setMinimum(e.target.value)}
          error={(minimumBad && 'Enter an amount like 50 or 50.00.') || fields.minimum_order_override}
        />
        <Field
          label="Payment terms (days)"
          hint={`Empty = your default (${defaults.payment_terms_days} days). 0 to 90.`}
          inputMode="numeric"
          value={terms}
          onChange={(e) => setTerms(e.target.value.trim())}
          error={(termsBad && 'A whole number from 0 to 90.') || fields.payment_terms_days_override}
        />
      </div>
      <p className="text-sm text-muted">Changes apply to new orders. Orders already placed keep their terms.</p>
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" busy={state.busy} disabled={minimumBad || termsBad}>
          Save
        </Button>
      </div>
    </form>
  )
}

// Their latest orders, with a link to all of them in Orders.
export function RecentOrders({ cafe }) {
  const orders = useApi(`orders/admin?customer=${cafe.id}`)
  const list = orders.data?.results || []
  return (
    <Section
      title="Orders"
      intro="Their latest orders, newest delivery day first."
      actions={
        list.length > 0 && (
          <Link to={`/admin/orders?customer=${cafe.id}`} className="inline-flex min-h-11 items-center rounded-[10px] border border-line bg-white px-5 font-bold text-ink hover:border-ink/40">
            All their orders
          </Link>
        )
      }
    >
      {orders.status === 'loading' && <Loading />}
      {orders.status === 'error' && <ErrorAlert error={orders.error} />}
      {orders.status === 'ready' && list.length === 0 && <p className="text-[15px] text-muted">No orders yet.</p>}
      {list.length > 0 && (
        <ul className="divide-y divide-line rounded-xl border border-line">
          {list.slice(0, 8).map((o) => (
            <li key={o.number}>
              <Link to={`/admin/orders/${o.number}`} className="flex min-h-12 flex-wrap items-center justify-between gap-3 px-4 py-2.5 hover:bg-canvas">
                <span className="flex flex-wrap items-center gap-2">
                  <span className="font-extrabold text-primary">#{o.number}</span>
                  <span className="text-ink">{longDay(o.delivery_date)}</span>
                  <Badge tone={ORDER_STATUS[o.status].tone}>{ORDER_STATUS[o.status].label}</Badge>
                </span>
                <span className="font-bold tabular-nums text-ink">{money(o.total)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Section>
  )
}
