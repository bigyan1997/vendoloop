import { useState } from 'react'
import { NavLink } from 'react-router'
import { useAuth } from '../shared/auth'
import PoweredBy from '../shared/components/PoweredBy'
import TenantMark from '../shared/components/TenantMark'
import { useTenant } from '../shared/tenant'

// Only screens that exist are listed. Standing orders join when they're built.
const NAV = [
  {
    heading: null,
    links: [
      { to: '/admin', label: 'Dashboard', end: true },
      { to: '/admin/orders', label: 'Orders' },
    ],
  },
  {
    heading: 'Customers & pricing',
    links: [
      { to: '/admin/cafes', label: 'Customers' },
      { to: '/admin/pricing/cafes', label: 'Customer prices' },
      { to: '/admin/pricing/lists', label: 'Price lists' },
      { to: '/admin/pricing/groups', label: 'Customer groups' },
      { to: '/admin/cafe-types', label: 'Customer types' },
    ],
  },
  {
    heading: 'Catalogue',
    links: [
      { to: '/admin/products', label: 'Products' },
      { to: '/admin/categories', label: 'Categories' },
      { to: '/admin/suppliers', label: 'Suppliers' },
      { to: '/admin/privacy-groups', label: 'Privacy groups' },
    ],
  },
  {
    heading: 'Website',
    links: [
      { to: '/admin/landing', label: 'Landing page' },
      { to: '/admin/pages', label: 'Pages' },
    ],
  },
  {
    heading: 'Settings',
    links: [
      { to: '/admin/team', label: 'Team' },
      { to: '/admin/settings', label: 'Ordering & branding' },
      { to: '/admin/account', label: 'My account' },
    ],
  },
]

// The wholesaler admin: charcoal sidebar (their logo, not ours) + the page on canvas.
// On phones the sidebar folds into a top bar with a menu button.
export default function AdminLayout({ children }) {
  const [menuOpen, setMenuOpen] = useState(false)

  return (
    <div className="min-h-dvh bg-canvas lg:flex">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-white focus:px-4 focus:py-2 focus:font-bold focus:text-ink"
      >
        Skip to content
      </a>
      <MobileBar menuOpen={menuOpen} onToggle={() => setMenuOpen((o) => !o)} />
      <aside
        id="admin-nav"
        className={`${menuOpen ? 'block' : 'hidden'} bg-ink text-on-dark lg:sticky lg:top-0 lg:flex lg:h-dvh lg:w-64 lg:shrink-0 lg:flex-col lg:overflow-y-auto`}
      >
        <Sidebar onNavigate={() => setMenuOpen(false)} />
      </aside>
      <main id="main" className="min-w-0 flex-1 px-4 py-6 sm:px-8 sm:py-8 lg:px-10">
        <div className="mx-auto max-w-6xl">{children}</div>
      </main>
    </div>
  )
}

function Brand() {
  const { tenant } = useTenant()
  return (
    <div className="flex min-w-0 items-center gap-3">
      <TenantMark tenant={tenant} size="sm" />
      <div className="min-w-0">
        <p className="truncate text-[15px] font-extrabold tracking-[-0.02em] text-white">
          {tenant.name}
        </p>
        <p className="text-xs text-on-dark">Admin</p>
      </div>
    </div>
  )
}

// Opens the wholesaler's public site in a new tab, so the admin stays open. /welcome is the
// landing page for everyone (the front page sends signed-in staff back to the admin).
function VisitSite() {
  return (
    <a
      href="/welcome"
      target="_blank"
      rel="noopener noreferrer"
      className="mb-6 flex min-h-11 items-center justify-between gap-2 rounded-[10px] border border-white/20 px-3 text-sm font-bold text-white transition-colors hover:bg-ink-2 focus-visible:outline-2 focus-visible:outline-flame"
    >
      <span className="min-w-0">
        Visit site
        <span className="block truncate text-xs font-normal text-on-dark">{window.location.host}</span>
      </span>
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">
        <path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" />
      </svg>
      <span className="sr-only">(opens in a new tab)</span>
    </a>
  )
}

function MobileBar({ menuOpen, onToggle }) {
  return (
    <div className="flex items-center justify-between gap-3 bg-ink px-4 py-3 lg:hidden">
      <Brand />
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={menuOpen}
        aria-controls="admin-nav"
        className="inline-flex min-h-11 items-center gap-2 rounded-[10px] px-3 font-bold text-white hover:bg-ink-2 focus-visible:outline-2 focus-visible:outline-flame"
      >
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
          {menuOpen ? <path d="M6 6l12 12M18 6L6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}
        </svg>
        Menu
      </button>
    </div>
  )
}

function Sidebar({ onNavigate }) {
  const { me, signOut } = useAuth()
  return (
    <div className="flex h-full flex-col px-4 pb-6 pt-2 lg:pt-6">
      <div className="hidden px-3 pb-4 lg:block">
        <Brand />
      </div>
      <VisitSite />
      <nav aria-label="Admin" className="flex flex-col gap-5">
        {NAV.map((section) => (
          <div key={section.heading || 'home'}>
            {section.heading && (
              <p className="px-3 pb-2 text-[11px] font-bold uppercase tracking-[0.16em] text-flame">
                {section.heading}
              </p>
            )}
            <ul className="flex flex-col gap-1">
              {section.links.map((link) => (
                <li key={link.to}>
                  <NavLink
                    to={link.to}
                    end={link.end}
                    onClick={onNavigate}
                    className={({ isActive }) =>
                      `flex min-h-11 items-center rounded-[10px] px-3 text-[15px] transition-colors focus-visible:outline-2 focus-visible:outline-flame ${isActive ? 'bg-ink-2 font-bold text-white' : 'text-on-dark hover:bg-ink-2/60 hover:text-white'}`
                    }
                  >
                    {link.label}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>
      <div className="mt-8 border-t border-white/10 px-3 pt-5 lg:mt-auto">
        <p className="truncate text-sm font-bold text-white">{me.user.full_name || me.user.email}</p>
        <p className="truncate text-xs text-on-dark">{me.user.email}</p>
        <button
          type="button"
          onClick={signOut}
          className="mt-3 min-h-11 rounded-[10px] border border-white/20 px-4 text-sm font-bold text-white hover:bg-ink-2 focus-visible:outline-2 focus-visible:outline-flame"
        >
          Sign out
        </button>
        <div className="mt-5">
          <PoweredBy dark />
        </div>
      </div>
    </div>
  )
}
