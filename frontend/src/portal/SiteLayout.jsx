import { useEffect, useId, useRef, useState } from 'react'
import { Link, NavLink } from 'react-router'
import { accessFor, useAuth } from '../shared/auth'
import PoweredBy from '../shared/components/PoweredBy'
import TenantMark from '../shared/components/TenantMark'
import { useTenant } from '../shared/tenant'

const INLINE_PAGES = 3 // more than this and the rest go under "More"
const YEAR = new Date().getFullYear()

// The public face of a wholesaler's site: header with their menu, the page, the footer.
// Used by the landing page and their own pages (/pages/<address>).
export default function SiteLayout({ children }) {
  const { tenant } = useTenant()
  const { status, me } = useAuth()
  const signedIn = status === 'signedIn'
  const staff = signedIn && accessFor(me) === 'admin'
  const menu = tenant.menu || []
  const landing = tenant.landing || {}

  return (
    <div className="flex min-h-dvh flex-col bg-canvas">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-white focus:px-4 focus:py-2 focus:font-bold focus:text-ink">
        Skip to content
      </a>
      <Header tenant={tenant} signedIn={signedIn} staff={staff} pages={menu.filter((p) => p.in_header)} hasAreas={(landing.delivery_areas || []).length > 0} />
      <main id="main" className="flex-1">
        {children}
      </main>
      <Footer tenant={tenant} phone={landing.phone} pages={menu.filter((p) => p.in_footer)} />
    </div>
  )
}

function Header({ tenant, signedIn, staff, pages, hasAreas }) {
  // With no pages of their own, link to the landing page's sections instead.
  const links = pages.length
    ? pages.map((p) => ({ to: `/pages/${p.slug}`, label: p.title }))
    : [{ to: '/welcome#how', label: 'How it works' }, ...(hasAreas ? [{ to: '/welcome#areas', label: 'Delivery areas' }] : [])]
  const inline = links.slice(0, INLINE_PAGES)
  const more = links.slice(INLINE_PAGES)
  // Products: the team's preview, a customer's ordering page; visitors sign in first
  // (products and prices are for trade customers only).
  const products = staff ? '/preview' : signedIn ? '/' : '/login'

  return (
    <header className="relative z-20 bg-ink">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-4 sm:px-6">
        <Link to="/welcome" className="flex min-w-0 items-center gap-3 rounded-lg text-white">
          <TenantMark tenant={tenant} />
          <span className="truncate text-lg font-extrabold tracking-[-0.02em]">{tenant.name}</span>
        </Link>
        <nav aria-label="Main" className="flex shrink-0 items-center gap-1 sm:gap-2">
          <div className="hidden items-center gap-1 lg:flex">
            <MenuLink to={products}>Products</MenuLink>
            {inline.map((l) => (
              <MenuLink key={l.to} to={l.to}>
                {l.label}
              </MenuLink>
            ))}
            {more.length > 0 && <MoreMenu links={more} />}
            <MenuLink to="/welcome#apply">Apply</MenuLink>
          </div>
          <MobileMenu links={[{ to: products, label: 'Products' }, ...links, { to: '/welcome#apply', label: 'Apply for a trade account' }]} />
          <Link
            to={staff ? '/admin' : signedIn ? '/' : '/login'}
            className="ml-1 inline-flex min-h-11 shrink-0 items-center whitespace-nowrap rounded-[10px] bg-primary px-4 text-[15px] font-bold text-white hover:bg-primary-hover sm:px-5"
          >
            <span className="sm:hidden">{staff ? 'Admin' : signedIn ? 'Ordering' : 'Log in'}</span>
            <span className="hidden sm:inline">{staff ? 'Back to admin' : signedIn ? 'Go to ordering' : 'Customer login'}</span>
          </Link>
        </nav>
      </div>
    </header>
  )
}

function MenuLink({ to, children }) {
  return (
    <NavLink
      to={to}
      className={({ isActive }) =>
        `inline-flex min-h-11 items-center rounded-lg px-3 text-[15px] font-semibold hover:text-white ${isActive && to.startsWith('/pages/') ? 'text-white' : 'text-on-dark'}`
      }
    >
      {children}
    </NavLink>
  )
}

// Closes on Escape, on a click elsewhere, and after choosing a link.
function useDisclosure() {
  const [open, setOpen] = useState(false)
  const box = useRef(null)
  useEffect(() => {
    if (!open) return
    const onKey = (e) => e.key === 'Escape' && setOpen(false)
    const onClick = (e) => box.current && !box.current.contains(e.target) && setOpen(false)
    document.addEventListener('keydown', onKey)
    document.addEventListener('mousedown', onClick)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('mousedown', onClick)
    }
  }, [open])
  return { open, setOpen, box }
}

function MoreMenu({ links }) {
  const { open, setOpen, box } = useDisclosure()
  const id = useId()
  return (
    <div ref={box} className="relative">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
        className="inline-flex min-h-11 items-center gap-1.5 rounded-lg px-3 text-[15px] font-semibold text-on-dark hover:text-white"
      >
        More <Chevron open={open} />
      </button>
      {open && (
        <ul id={id} className="absolute right-0 top-full mt-2 w-60 rounded-xl border border-line bg-white p-1.5 shadow-lg">
          {links.map((l) => (
            <li key={l.to}>
              <Link to={l.to} onClick={() => setOpen(false)} className="flex min-h-11 items-center rounded-lg px-3 font-semibold text-ink hover:bg-canvas">
                {l.label}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function MobileMenu({ links }) {
  const { open, setOpen, box } = useDisclosure()
  const id = useId()
  return (
    <div ref={box} className="lg:hidden">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
        className="inline-flex min-h-11 items-center gap-1.5 rounded-lg px-3 text-[15px] font-semibold text-white"
      >
        Menu <Chevron open={open} />
      </button>
      {open && (
        <ul id={id} className="absolute inset-x-0 top-full border-t border-white/10 bg-ink px-4 pb-4 pt-2 sm:px-6">
          {links.map((l) => (
            <li key={l.to}>
              <Link to={l.to} onClick={() => setOpen(false)} className="flex min-h-12 items-center border-b border-white/10 font-semibold text-white">
                {l.label}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function Chevron({ open }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 20" className={`size-4 transition-transform ${open ? 'rotate-180' : ''}`} fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M5 8l5 5 5-5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function Footer({ tenant, phone, pages }) {
  return (
    <footer className="bg-ink-footer">
      <div className="mx-auto flex max-w-6xl flex-col gap-5 px-4 py-8 text-sm text-on-dark sm:px-6">
        {pages.length > 0 && (
          <nav aria-label="Footer">
            <ul className="flex flex-wrap gap-x-6 gap-y-1">
              {pages.map((p) => (
                <li key={p.slug}>
                  <Link to={`/pages/${p.slug}`} className="inline-flex min-h-11 items-center font-semibold text-white hover:underline">
                    {p.title}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        )}
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <p>
            © {YEAR} {tenant.name}
            {phone && <span> · {phone}</span>}
          </p>
          <PoweredBy dark />
        </div>
      </div>
    </footer>
  )
}
