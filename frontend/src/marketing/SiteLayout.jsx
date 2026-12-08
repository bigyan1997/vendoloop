import { useEffect, useState } from 'react'
import { Link, NavLink, useLocation } from 'react-router'
import { CONTACT_EMAIL } from './content'

const YEAR = new Date().getFullYear()

// Header and footer for Vendoloop's own website (root domain).

const NAV = [
  { to: '/#tour', label: 'Features' },
  { to: '/#how', label: 'How it works' },
  { to: '/#integrations', label: 'Integrations' },
  { to: '/pricing', label: 'Pricing' },
]

// A new page starts at the top; a link like /#features scrolls to that section.
function useScrollOnNavigate() {
  const { pathname, hash } = useLocation()
  useEffect(() => {
    if (hash) {
      document.getElementById(hash.slice(1))?.scrollIntoView()
    } else {
      window.scrollTo(0, 0)
    }
  }, [pathname, hash])
}

export default function SiteLayout({ children }) {
  useScrollOnNavigate()
  return (
    <div className="flex min-h-dvh flex-col bg-canvas text-[15px]">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-white focus:px-4 focus:py-3 focus:font-bold focus:text-ink">
        Skip to content
      </a>
      <SiteHeader />
      <main id="main" className="flex-1">
        {children}
      </main>
      <SiteFooter />
    </div>
  )
}

function SiteHeader() {
  const [open, setOpen] = useState(false)
  const location = useLocation()
  const [lastLocation, setLastLocation] = useState(location)
  // Close the mobile menu after moving to another page or section.
  if (location !== lastLocation) {
    setLastLocation(location)
    setOpen(false)
  }

  const navLink = 'inline-flex min-h-11 items-center font-semibold text-[#E5E7EB] hover:text-white'
  return (
    <header className="border-b border-ink-2 bg-ink">
      <div className="mx-auto flex max-w-[1240px] items-center justify-between gap-4 px-5 py-3 sm:px-8 sm:py-4">
        <Link to="/" className="inline-flex min-h-11 items-center" aria-label="Vendoloop home">
          <img src="/brand/svg/vendoloop-logo-horizontal-on-dark.svg" alt="" className="h-9 w-auto" />
        </Link>
        <nav aria-label="Site" className="hidden items-center gap-6 text-sm lg:flex">
          {NAV.map((item) => (
            <NavLink key={item.to} to={item.to} className={navLink}>
              {item.label}
            </NavLink>
          ))}
          <Link to="/login" className={navLink}>
            Log in
          </Link>
          <Link to="/start" className="inline-flex min-h-11 items-center rounded-lg bg-primary px-[18px] font-bold text-white hover:bg-primary-hover">
            Start free trial
          </Link>
        </nav>
        <button
          type="button"
          className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-[#5F6672] px-4 font-bold text-white lg:hidden"
          aria-expanded={open}
          aria-controls="site-menu"
          onClick={() => setOpen(!open)}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" aria-hidden="true">
            {open ? <path d="M6 6l12 12M18 6L6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}
          </svg>
          Menu
        </button>
      </div>
      {open && (
        <nav id="site-menu" aria-label="Site" className="border-t border-ink-2 px-5 pb-5 pt-2 lg:hidden">
          <ul className="flex flex-col">
            {[...NAV, { to: '/login', label: 'Log in' }].map((item) => (
              <li key={item.to}>
                <Link to={item.to} className="flex min-h-12 items-center border-b border-ink-2 text-base font-semibold text-white">
                  {item.label}
                </Link>
              </li>
            ))}
          </ul>
          <Link to="/start" className="mt-4 flex min-h-12 items-center justify-center rounded-[10px] bg-primary font-bold text-white hover:bg-primary-hover">
            Start free trial
          </Link>
        </nav>
      )}
    </header>
  )
}

const FOOTER = [
  {
    title: 'Product',
    links: [
      { to: '/#features', label: 'Features' },
      { to: '/#how', label: 'How it works' },
      { to: '/#integrations', label: 'Integrations' },
      { to: '/pricing', label: 'Pricing' },
    ],
  },
  {
    title: 'Get started',
    links: [
      { to: '/start', label: 'Start free trial' },
      { to: '/start?demo=1', label: 'Book a demo' },
      { to: '/login', label: 'Log in' },
      { href: `mailto:${CONTACT_EMAIL}`, label: 'Contact us' },
    ],
  },
  {
    title: 'Legal',
    links: [
      { to: '/privacy', label: 'Privacy' },
      { to: '/terms', label: 'Terms' },
    ],
  },
]

function SiteFooter() {
  const link = 'inline-flex min-h-11 items-center text-[#A3AAB6] hover:text-white'
  return (
    <footer className="bg-ink-footer px-5 pb-8 pt-12 text-[#A3AAB6] sm:px-8">
      <div className="mx-auto flex max-w-[1240px] flex-wrap justify-between gap-10">
        <div className="flex max-w-xs flex-col gap-3">
          <img src="/brand/svg/vendoloop-logo-horizontal-on-dark.svg" alt="Vendoloop" className="h-8 w-auto self-start" />
          <p className="text-sm leading-relaxed">Wholesale ordering platform for Australian food wholesalers and the cafés, restaurants, hotels and caterers they supply. Made in Sydney.</p>
        </div>
        <div className="grid grid-cols-2 gap-x-12 gap-y-8 sm:grid-cols-3">
          {FOOTER.map((col) => (
            <div key={col.title} className="text-sm">
              <h2 className="text-sm font-bold tracking-normal text-white">{col.title}</h2>
              <ul className="mt-2">
                {col.links.map((l) => (
                  <li key={l.label}>
                    {l.href ? (
                      <a href={l.href} className={link}>
                        {l.label}
                      </a>
                    ) : (
                      <Link to={l.to} className={link}>
                        {l.label}
                      </Link>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </div>
      <p className="mx-auto mt-8 max-w-[1240px] border-t border-ink-2 pt-5 text-[13px]">© {YEAR} Vendoloop</p>
    </footer>
  )
}

// Buttons used across the site (links that look like buttons).
const BUTTONS = {
  primary: 'bg-primary text-white hover:bg-primary-hover',
  outlineDark: 'border border-[#5F6672] text-white hover:border-white',
  dark: 'bg-ink text-white hover:bg-ink-2',
  outline: 'border border-ink bg-white text-ink hover:bg-canvas',
}

export function ButtonLink({ to, variant = 'primary', size = 'lg', className = '', children }) {
  const height = size === 'lg' ? 'min-h-14 px-[26px] text-base' : 'min-h-[50px] px-5'
  return (
    <Link to={to} className={`inline-flex items-center justify-center rounded-[10px] font-bold ${height} ${BUTTONS[variant]} ${className}`}>
      {children}
    </Link>
  )
}

export function Eyebrow({ onDark, className = '', children }) {
  return <p className={`text-[13px] font-bold uppercase tracking-[0.15em] ${onDark ? 'text-flame' : 'text-primary'} ${className}`}>{children}</p>
}

export function SoonTag({ onDark }) {
  return (
    <span className={`inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-bold ${onDark ? 'bg-ink-2 text-sun' : 'bg-tint text-primary'}`}>
      On the way
    </span>
  )
}
