import { useState } from 'react'
import { Link, NavLink } from 'react-router'
import { apiPost, setViewAs } from '../shared/api'
import { useAuth } from '../shared/auth'
import Button from '../shared/components/Button'
import TenantMark from '../shared/components/TenantMark'
import { useTenant } from '../shared/tenant'
import { useCart } from './cart'

// `wide` lines the header up with wide pages (the catalogue). `preview`: the wholesaler's
// team looking at the catalogue (no customer, nothing to order).
export default function PortalHeader({ wide = false, preview = false }) {
  const width = wide ? 'max-w-[1360px]' : 'max-w-6xl'
  const { tenant } = useTenant()
  const { me, signOut } = useAuth()
  const viewing = me.viewing_as
  const customer = viewing ? viewing.customer : me.membership.customer
  if (preview) return <PreviewHeader width={width} tenant={tenant} />
  return (
    <>
    {viewing && <ViewAsBanner viewing={viewing} width={width} />}
    <header className="border-b border-line bg-white">
      <div className={`mx-auto flex ${width} items-center justify-between gap-4 px-4 py-3 sm:px-6`}>
        <div className="flex min-w-0 items-center gap-3">
          <TenantMark tenant={tenant} />
          <p className="truncate text-base font-extrabold tracking-[-0.02em] text-ink">
            {tenant.name}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <p className="hidden text-right text-sm sm:block">
            <span className="block font-bold text-ink">{customer.business_name}</span>
            {!viewing && <span className="block text-muted">{me.user.email}</span>}
          </p>
          {!viewing && (
            <Button variant="outline" onClick={signOut}>
              Sign out
            </Button>
          )}
        </div>
      </div>
      <CustomerNav width={width} />
    </header>
    </>
  )
}

const navLink = ({ isActive }) =>
  `inline-flex min-h-11 items-center gap-2 whitespace-nowrap border-b-2 px-1 text-[15px] font-bold ${isActive ? 'border-primary text-ink' : 'border-transparent text-muted hover:text-ink'}`

// The wholesaler's public home page (the landing page), first in every top menu.
function HomepageLink() {
  return (
    <li>
      <NavLink to="/welcome" className={navLink}>
        Homepage
      </NavLink>
    </li>
  )
}

function PreviewHeader({ width, tenant }) {
  return (
    <header className="border-b border-line bg-white">
      <div className={`mx-auto flex ${width} items-center justify-between gap-4 px-4 py-3 sm:px-6`}>
        <div className="flex min-w-0 items-center gap-3">
          <TenantMark tenant={tenant} />
          <p className="truncate text-base font-extrabold tracking-[-0.02em] text-ink">{tenant.name}</p>
        </div>
        <Link to="/admin" className="inline-flex min-h-11 shrink-0 items-center rounded-[10px] border border-line px-4 font-bold text-ink hover:border-ink/40">
          Back to admin
        </Link>
      </div>
      <nav aria-label="Site" className={`mx-auto ${width} px-4 sm:px-6`}>
        <ul className="-mb-px flex gap-6 overflow-x-auto">
          <HomepageLink />
          <li>
            <NavLink to="/preview" className={navLink}>
              Products
            </NavLink>
          </li>
        </ul>
      </nav>
    </header>
  )
}

function CustomerNav({ width }) {
  const cart = useCart()
  return (
    <nav aria-label="Ordering" className={`mx-auto ${width} px-4 sm:px-6`}>
      <ul className="-mb-px flex gap-6 overflow-x-auto">
        <HomepageLink />
        <li>
          <NavLink to="/" end className={navLink}>
            Products
          </NavLink>
        </li>
        <li>
          <NavLink to="/orders" className={navLink}>
            My orders
          </NavLink>
        </li>
        <li>
          <NavLink to="/regular-orders" className={navLink}>
            Regular orders
          </NavLink>
        </li>
        <li>
          <NavLink to="/cart" className={navLink} aria-label={`Cart, ${cart?.count || 0} ${cart?.count === 1 ? 'product' : 'products'}`}>
            Cart
            {cart?.count > 0 && (
              <span className="inline-flex min-w-6 items-center justify-center rounded-full bg-primary px-1.5 text-xs font-extrabold text-white">
                {cart.count}
              </span>
            )}
          </NavLink>
        </li>
      </ul>
    </nav>
  )
}

// Always on screen while staff view the site as a customer, so it can't be mistaken for
// the customer's own session.
function ViewAsBanner({ viewing, width }) {
  const { me } = useAuth()
  const [busy, setBusy] = useState(false)

  // A full page load back to the admin (not an in-app move): it can't race the sign-in state
  // and it drops anything kept in memory from the customer's view.
  async function exit() {
    setBusy(true)
    try {
      await apiPost('accounts/view-as/end')
    } finally {
      setViewAs(null)
      window.location.replace(`/admin/cafes/${viewing.customer.id}`)
    }
  }

  return (
    <div className="bg-ink text-white" role="region" aria-label="Viewing as a customer">
      <div className={`mx-auto flex ${width} flex-col gap-3 px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-6`}>
        <p className="text-[15px]">
          <span className="text-xs font-bold uppercase tracking-[0.14em] text-flame">Viewing as</span>{' '}
          <span className="font-extrabold">{viewing.customer.business_name}</span>
          <span className="block text-sm text-on-dark sm:inline">
            <span className="hidden sm:inline"> · </span>
            You’re {me.user.full_name || me.user.email}. Prices and products are exactly what they see. Ends at {sydneyTime(viewing.expires_at)}.
          </span>
        </p>
        <button
          type="button"
          onClick={exit}
          disabled={busy}
          className="min-h-11 shrink-0 rounded-[10px] bg-white px-5 font-bold text-ink hover:bg-canvas disabled:opacity-60"
        >
          {busy ? 'Exiting…' : 'Exit to admin'}
        </button>
      </div>
    </div>
  )
}

function sydneyTime(iso) {
  return new Intl.DateTimeFormat('en-AU', { timeZone: 'Australia/Sydney', hour: 'numeric', minute: '2-digit' }).format(new Date(iso))
}
