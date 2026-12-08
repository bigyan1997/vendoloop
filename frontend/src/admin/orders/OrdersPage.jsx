import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import Button from '../../shared/components/Button'
import { Badge, Card, EmptyState, Loading, PageHeader, SearchInput, SelectField, Toggle } from '../../shared/components/ui'
import { datedName, downloadCsv } from '../../shared/csv'
import { auDateTime, auDay, longDay, money, plural, sydneyToday } from '../../shared/format'
import { groupByDate, isOpen, ORDER_STATUS, sumMoney } from '../../shared/orders'
import useApi from '../../shared/useApi'
import { ErrorAlert } from '../pricing/shared'

const VIEWS = [
  { value: 'upcoming', label: 'Upcoming' },
  { value: 'today', label: 'Today' },
  { value: 'tomorrow', label: 'Tomorrow' },
  { value: 'past', label: 'Past' },
  { value: 'all', label: 'All' },
]

const STATUSES = [
  { value: '', label: 'Any status' },
  { value: 'open', label: 'Not delivered or cancelled' },
  { value: 'submitted', label: 'Submitted (can still change)' },
  { value: 'locked', label: 'Locked (past cutoff)' },
  { value: 'delivered', label: 'Delivered' },
  { value: 'cancelled', label: 'Cancelled' },
]

// The query for a view: which delivery dates, and in which order.
function query(view, status, search, customer) {
  const p = new URLSearchParams()
  if (view === 'upcoming') p.set('from', sydneyToday())
  if (view === 'today') {
    p.set('from', sydneyToday())
    p.set('to', sydneyToday())
  }
  if (view === 'tomorrow') {
    p.set('from', sydneyToday(1))
    p.set('to', sydneyToday(1))
  }
  if (view === 'past') p.set('to', sydneyToday(-1))
  if (view !== 'past' && view !== 'all') p.set('sort', 'upcoming')
  if (status) p.set('status', status)
  if (search) p.set('search', search)
  if (customer) p.set('customer', customer)
  return `orders/admin?${p}`
}

// All orders, grouped by delivery day. Filters live in the address so links (e.g. from the
// dashboard or a customer's page) open the right view.
export default function OrdersPage() {
  const [params, setParams] = useSearchParams()
  const view = VIEWS.some((v) => v.value === params.get('view')) ? params.get('view') : params.get('customer') ? 'all' : 'upcoming'
  const status = params.get('status') || ''
  const customer = /^\d+$/.test(params.get('customer') || '') ? params.get('customer') : ''
  const [search, setSearch] = useState(params.get('search') || '')
  const term = useDebounced(search.trim(), 300)
  const orders = useApi(query(view, status, term, customer))

  function set(key, value) {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    setParams(next, { replace: true })
  }

  const results = orders.data?.results || []
  const customerName = customer && results[0]?.customer === Number(customer) ? results[0].customer_name : null

  return (
    <>
      <PageHeader
        eyebrow="Orders"
        title="Orders"
        intro="Every order by delivery day. Totals are ex GST unless they say otherwise."
        actions={
          <Button variant="outline" disabled={!results.length} onClick={() => exportCsv(results)}>
            Export CSV
          </Button>
        }
      />

      <div className="mt-6 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <Toggle label="Delivery days" value={view} onChange={(v) => set('view', v)} options={VIEWS} />
        <div className="flex flex-col gap-3 sm:flex-row">
          <SelectField label="Status" hideLabel options={STATUSES} value={status} onChange={(e) => set('status', e.target.value)} className="sm:w-64" />
          <SearchInput label="Search order #, customer or reference" value={search} onChange={(e) => setSearch(e.target.value)} className="sm:w-72" />
        </div>
      </div>
      {customer && (
        <p className="mt-3 flex flex-wrap items-center gap-2 text-sm text-body">
          Showing one customer{customerName ? `: ${customerName}` : ''}.
          <button type="button" onClick={() => set('customer', '')} className="inline-flex min-h-11 items-center font-bold text-primary hover:underline">
            Show all customers
          </button>
        </p>
      )}

      <div className="mt-6">
        {orders.status === 'loading' && <Loading>Loading orders…</Loading>}
        {orders.status === 'error' && <ErrorAlert error={orders.error} />}
        {orders.status === 'ready' && results.length === 0 && (
          <EmptyState title="No orders here">
            {term || status ? 'Nothing matches these filters.' : 'Orders your customers place show up here, grouped by delivery day.'}
          </EmptyState>
        )}
        {orders.status === 'ready' && results.length > 0 && (
          <div className="flex flex-col gap-6">
            {orders.data.truncated && <p className="text-sm font-semibold text-warning">Showing the first 500 orders. Narrow the filters to see the rest.</p>}
            {groupByDate(results).map(([date, list]) => (
              <DayTable key={date} date={date} orders={list} />
            ))}
          </div>
        )}
      </div>
    </>
  )
}

function useDebounced(value, ms) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), ms)
    return () => clearTimeout(timer)
  }, [value, ms])
  return debounced
}

function DayTable({ date, orders }) {
  const live = orders.filter(isOpen)
  const customers = new Set(live.map((o) => o.customer)).size
  return (
    <Card>
      <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-line px-5 py-4">
        <h2 className="text-lg">{longDay(date)}</h2>
        <p className="text-sm text-muted">
          {live.length} {plural('order', 'orders')(live.length)} · {customers} {plural('customer', 'customers')(customers)} · {money(sumMoney(live.map((o) => o.subtotal)))} ex GST
          {orders.length > live.length && ` · ${orders.length - live.length} delivered or cancelled`}
        </p>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[760px] text-left text-[15px]">
          <thead>
            <tr className="border-b border-line text-xs font-bold uppercase tracking-[0.08em] text-muted">
              <th scope="col" className="px-5 py-3">Order</th>
              <th scope="col" className="px-3 py-3">Customer</th>
              <th scope="col" className="px-3 py-3">Status</th>
              <th scope="col" className="px-3 py-3">Products</th>
              <th scope="col" className="px-3 py-3">Placed</th>
              <th scope="col" className="px-3 py-3 text-right">Ex GST</th>
              <th scope="col" className="px-5 py-3 text-right">Total</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {orders.map((order) => (
              <OrderRow key={order.number} order={order} />
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function OrderRow({ order }) {
  const status = ORDER_STATUS[order.status]
  const muted = !isOpen(order)
  return (
    <tr className={`hover:bg-canvas ${muted ? 'text-muted' : ''}`}>
      <td className="px-5 py-3">
        <Link to={`/admin/orders/${order.number}`} className="inline-flex min-h-11 items-center font-extrabold text-primary hover:underline">
          #{order.number}
        </Link>
      </td>
      <td className="px-3 py-3">
        <span className={`font-bold ${muted ? '' : 'text-ink'}`}>{order.customer_name}</span>
        {order.reference && <span className="block text-sm text-muted">Ref {order.reference}</span>}
      </td>
      <td className="px-3 py-3">
        <span className="flex flex-wrap gap-1">
          <Badge tone={status.tone}>{status.label}</Badge>
          {order.standing_order && <Badge tone="brand">Regular</Badge>}
          {order.below_minimum && order.status !== 'cancelled' && <Badge tone="warning">Under minimum</Badge>}
        </span>
      </td>
      <td className="px-3 py-3 tabular-nums">{order.line_count}</td>
      <td className="px-3 py-3 text-sm">
        {auDateTime(order.created_at)}
        <span className="block text-muted">
          {order.placed_by_name}
          {order.placed_by_staff && ' (your team)'}
        </span>
      </td>
      <td className="px-3 py-3 text-right tabular-nums">{money(order.subtotal)}</td>
      <td className={`px-5 py-3 text-right font-bold tabular-nums ${muted ? '' : 'text-ink'}`}>{money(order.total)}</td>
    </tr>
  )
}

function exportCsv(orders) {
  downloadCsv(datedName('orders'), [
    { label: 'Order', value: (o) => o.number },
    { label: 'Delivery date', value: (o) => auDay(o.delivery_date) },
    { label: 'Customer', value: (o) => o.customer_name },
    { label: 'Status', value: (o) => ORDER_STATUS[o.status].label },
    { label: 'Products', value: (o) => o.line_count },
    { label: 'Reference', value: (o) => o.reference },
    { label: 'Placed by', value: (o) => `${o.placed_by_name}${o.placed_by_staff ? ' (staff)' : ''}` },
    { label: 'Placed at', value: (o) => auDateTime(o.created_at) },
    { label: 'Subtotal ex GST', value: (o) => o.subtotal },
    { label: 'GST', value: (o) => o.gst },
    { label: 'Total', value: (o) => o.total },
  ], orders)
}
