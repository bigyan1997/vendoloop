import { useState } from 'react'
import { Link } from 'react-router'
import Alert from '../shared/components/Alert'
import { Badge, Card, EmptyState, Loading, Toggle } from '../shared/components/ui'
import { auDateTime, longDay, money, plural } from '../shared/format'
import { groupByDate, ORDER_STATUS, sumMoney } from '../shared/orders'
import useApi from '../shared/useApi'
import CustomerLayout from './CustomerLayout'

// The customer's orders by delivery day. Several orders for one day go out as one delivery.
export default function OrdersPage() {
  const [show, setShow] = useState('upcoming')
  const orders = useApi(`orders/?show=${show}`)

  return (
    <CustomerLayout>
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.15em] text-primary">Orders</p>
          <h1 className="mt-1 text-3xl sm:text-4xl">My orders</h1>
        </div>
        <Toggle
          label="Which orders"
          value={show}
          onChange={setShow}
          options={[
            { value: 'upcoming', label: 'Upcoming' },
            { value: 'past', label: 'Past' },
          ]}
        />
      </div>

      <div className="mt-8">
        {orders.status === 'loading' && <Loading>Loading orders…</Loading>}
        {orders.status === 'error' && <Alert>{orders.error.message}</Alert>}
        {orders.status === 'ready' && orders.data.length === 0 && (
          <EmptyState
            title={show === 'upcoming' ? 'No upcoming orders' : 'No past orders yet'}
            action={
              show === 'upcoming' && (
                <Link to="/" className="inline-flex min-h-11 items-center rounded-[10px] bg-primary px-5 font-bold text-white hover:bg-primary-hover">
                  Start an order
                </Link>
              )
            }
          >
            {show === 'upcoming' ? 'Orders you place show here until they’re delivered.' : 'Delivered orders, and orders for days that have passed, show here.'}
          </EmptyState>
        )}
        {orders.status === 'ready' && orders.data.length > 0 && (
          <div className="flex flex-col gap-8">
            {groupByDate(orders.data).map(([date, list]) => (
              <DayGroup key={date} date={date} orders={list} />
            ))}
          </div>
        )}
      </div>
    </CustomerLayout>
  )
}

function DayGroup({ date, orders }) {
  const live = orders.filter((o) => o.status !== 'cancelled')
  return (
    <section aria-labelledby={`day-${date}`}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id={`day-${date}`} className="text-xl">
          {longDay(date)}
        </h2>
        {live.length > 1 && (
          <p className="text-sm text-muted">
            {live.length} orders, one delivery · {money(sumMoney(live.map((o) => o.total)))} in total
          </p>
        )}
      </div>
      <ul className="mt-3 flex flex-col gap-3">
        {orders.map((order) => (
          <li key={order.number}>
            <OrderRow order={order} />
          </li>
        ))}
      </ul>
    </section>
  )
}

function OrderRow({ order }) {
  const status = ORDER_STATUS[order.status]
  return (
    <Card className="transition-colors hover:border-ink/30">
      <Link to={`/orders/${order.number}`} className="flex flex-col gap-2 p-5 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <p className="flex flex-wrap items-center gap-2">
            <span className="text-lg font-extrabold text-ink">Order #{order.number}</span>
            <Badge tone={status.tone}>{status.label}</Badge>
            {order.standing_order && <Badge tone="brand">Regular order</Badge>}
          </p>
          <p className="mt-1 text-sm text-muted">
            {order.line_count} {plural('product', 'products')(order.line_count)}
            {order.reference && ` · Ref ${order.reference}`} · Placed {auDateTime(order.created_at)}
            {order.placed_by_name && ` by ${order.placed_by_name}`}
          </p>
        </div>
        <p className="shrink-0 text-lg font-extrabold tabular-nums text-ink">{money(order.total)}</p>
      </Link>
    </Card>
  )
}
