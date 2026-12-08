import { Link } from 'react-router'
import { useAuth } from '../shared/auth'
import { Card, Loading, PageHeader } from '../shared/components/ui'
import { longDay, money, plural } from '../shared/format'
import useApi from '../shared/useApi'
import { ErrorAlert } from './pricing/shared'

const USAGE = [
  { key: 'customers', label: 'Approved customers', to: '/admin/cafes' },
  { key: 'products', label: 'Products', to: '/admin/products' },
  { key: 'price_lists', label: 'Price lists', to: '/admin/pricing/lists' },
  { key: 'admin_users', label: 'Admin users', to: '/admin/team' },
]

const SHORTCUTS = [
  { to: '/admin/orders', title: 'Orders', text: 'Every order by delivery day: change, cancel, mark delivered, export.' },
  { to: '/admin/cafes', title: 'Customers', text: 'Approve applications, add customers and invite their staff.' },
  { to: '/admin/products', title: 'Products', text: 'Your catalogue: sizes, prices, GST and cutoffs. Import from a CSV.' },
  { to: '/admin/pricing/cafes', title: 'Customer prices', text: 'Price lists, group discounts and prices for one customer.' },
  { to: '/admin/settings', title: 'Ordering & branding', text: 'Delivery days, cutoff, minimum order, payment terms and your colour.' },
]

// The admin home: what needs doing now, then how much of the plan is in use.
export default function DashboardPage() {
  const { me } = useAuth()
  const overview = useApi('tenant-settings/overview')
  const firstName = (me.user.full_name || '').split(' ')[0]

  return (
    <>
      <PageHeader eyebrow="Dashboard" title={firstName ? `G’day, ${firstName}` : 'Dashboard'} intro="What needs your attention, and how your account is set up." />
      <OrdersToday />
      <div className="mt-8">
        {overview.status === 'loading' && <Loading />}
        {overview.status === 'error' && <ErrorAlert error={overview.error} />}
        {overview.status === 'ready' && <Overview data={overview.data} />}
      </div>
    </>
  )
}

function Overview({ data }) {
  const { pending_customers: pending, open_invitations: invites } = data.attention
  const c = data.customers
  const p = data.products
  return (
    <div className="flex flex-col gap-8">
      <div className="grid gap-4 md:grid-cols-2">
        <CountCard
          label="Customers"
          total={c.approved + c.pending + c.rejected}
          parts={[
            [c.approved, 'approved'],
            [c.pending, 'waiting'],
          ]}
          note={c.paused ? `${c.paused} with ordering paused` : ''}
          add={{ to: '/admin/cafes?add=1', label: 'Add customer' }}
        />
        <CountCard
          label="Products"
          total={p.showing + p.hidden}
          parts={[
            [p.showing, 'shown'],
            [p.hidden, 'hidden'],
            [p.archived, 'archived'],
          ]}
          add={{ to: '/admin/products/new', label: 'Add product' }}
        />
      </div>

      <section aria-labelledby="attention">
        <h2 id="attention" className="text-xl">Needs attention</h2>
        <div className="mt-3 grid gap-4 md:grid-cols-2">
          <AttentionCard
            count={pending}
            to="/admin/cafes?status=pending"
            title={pending === 1 ? 'customer waiting for approval' : 'customers waiting for approval'}
            none="No customers waiting for approval."
            action="Review applications"
          />
          <AttentionCard
            count={invites}
            to="/admin/team"
            title={invites === 1 ? 'invitation not accepted yet' : 'invitations not accepted yet'}
            none="Every invitation has been accepted."
            action="See invitations"
            quiet
          />
        </div>
      </section>

      <section aria-labelledby="plan">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="plan" className="text-xl">Your plan</h2>
          <p className="text-sm text-muted">
            <span className="font-bold text-ink">{data.plan.name}</span> · orders are never limited
          </p>
        </div>
        <Card className="mt-3 grid divide-y divide-line sm:grid-cols-2 sm:divide-y-0 lg:grid-cols-4 lg:divide-x">
          {USAGE.map((u) => (
            <UsageMeter key={u.key} label={u.label} to={u.to} {...data.usage[u.key]} />
          ))}
        </Card>
      </section>

      <section aria-labelledby="shortcuts">
        <h2 id="shortcuts" className="text-xl">Set up and manage</h2>
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          {SHORTCUTS.map((s) => (
            <Link key={s.to} to={s.to} className="group rounded-2xl border border-line bg-white p-5 transition-colors hover:border-ink/30 focus-visible:outline-2 focus-visible:outline-primary">
              <h3 className="text-lg group-hover:text-primary">{s.title}</h3>
              <p className="mt-1 text-[15px] text-muted">{s.text}</p>
            </Link>
          ))}
        </div>
      </section>
    </div>
  )
}

// "Customers 12 · 9 approved, 3 waiting" with a quick add button.
function CountCard({ label, total, parts, add, note }) {
  const shown = parts.filter(([n]) => n > 0)
  return (
    <Card className="flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <p className="text-sm font-bold text-muted">{label}</p>
        <p className="mt-0.5 text-[15px] text-body">
          <span className="mr-2 text-4xl font-extrabold tracking-[-0.03em] text-ink tabular-nums">{total}</span>
          {shown.length > 0 && shown.map(([n, word], i) => (
            <span key={word}>
              {i > 0 && ', '}
              {n} {word}
            </span>
          ))}
        </p>
        {note && <p className="mt-1 text-sm font-semibold text-warning">{note}</p>}
      </div>
      <Link to={add.to} className="inline-flex min-h-11 shrink-0 items-center justify-center rounded-[10px] border border-line bg-white px-4 font-bold text-ink hover:border-ink/40">
        + {add.label}
      </Link>
    </Card>
  )
}

function AttentionCard({ count, to, title, none, action, quiet }) {
  if (!count) {
    return (
      <Card className="flex min-h-28 items-center px-5 py-4">
        <p className="text-[15px] text-muted">{none}</p>
      </Card>
    )
  }
  return (
    <Card className={`flex flex-col justify-between gap-3 px-5 py-4 ${quiet ? '' : 'border-primary/40'}`}>
      <p className="text-[15px] text-body">
        <span className="mr-2 text-4xl font-extrabold tracking-[-0.03em] text-ink">{count}</span>
        {title}
      </p>
      <Link to={to} className="inline-flex min-h-11 items-center self-start font-bold text-primary hover:underline">
        {action}
      </Link>
    </Card>
  )
}

function UsageMeter({ label, to, used, limit }) {
  const unlimited = limit === null || limit === undefined
  const share = unlimited || limit === 0 ? 0 : Math.min(used / limit, 1)
  const full = !unlimited && used >= limit
  return (
    <Link to={to} className="block p-5 hover:bg-canvas/60 focus-visible:outline-2 focus-visible:outline-primary">
      <p className="text-sm font-bold text-muted">{label}</p>
      <p className="mt-1 text-2xl font-extrabold tracking-[-0.02em] text-ink tabular-nums">
        {used}
        <span className="text-base font-bold text-muted"> / {unlimited ? 'Unlimited' : limit}</span>
      </p>
      {!unlimited && (
        <div
          className="mt-3 h-2 overflow-hidden rounded-full bg-canvas"
          role="meter"
          aria-label={`${label} used`}
          aria-valuemin={0}
          aria-valuemax={limit}
          aria-valuenow={used}
        >
          <div className={`h-full rounded-full ${full ? 'bg-danger' : 'bg-primary'}`} style={{ width: `${share * 100}%` }} />
        </div>
      )}
      {full && <p className="mt-2 text-sm font-semibold text-danger">At your plan limit</p>}
    </Link>
  )
}

// Open orders for today and tomorrow (not delivered or cancelled), and everything upcoming.
function OrdersToday() {
  const summary = useApi('orders/admin/summary')
  if (summary.status !== 'ready') return null
  const { today, tomorrow, upcoming } = summary.data
  return (
    <section aria-labelledby="orders-today" className="mt-8">
      <div className="flex items-baseline justify-between gap-3">
        <h2 id="orders-today" className="text-xl">
          Orders
        </h2>
        <Link to="/admin/orders" className="inline-flex min-h-11 items-center text-sm font-bold text-primary hover:underline">
          All upcoming orders ({upcoming})
        </Link>
      </div>
      <div className="mt-3 grid gap-4 md:grid-cols-2">
        <DayCard label="Today" view="today" day={today} />
        <DayCard label="Tomorrow" view="tomorrow" day={tomorrow} />
      </div>
    </section>
  )
}

function DayCard({ label, view, day }) {
  return (
    <Card className="p-5">
      <Link to={`/admin/orders?view=${view}`} className="group block">
        <p className="text-xs font-bold uppercase tracking-[0.14em] text-primary">
          {label} · {longDay(day.date)}
        </p>
        <p className="mt-2 text-3xl font-extrabold tracking-[-0.03em] text-ink">
          {day.orders} {plural('order', 'orders')(day.orders)}
        </p>
        <p className="mt-1 text-[15px] text-muted">
          {day.customers} {plural('customer', 'customers')(day.customers)} · {money(day.total)} ex GST
        </p>
        <p className="mt-3 text-sm font-bold text-primary group-hover:underline">See the orders</p>
      </Link>
    </Card>
  )
}
