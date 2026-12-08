import { lazy, Suspense } from 'react'
import { BrowserRouter } from 'react-router'
import { AuthProvider } from './shared/auth'
import { TenantProvider, useTenant } from './shared/tenant'

// One app, two kinds of site, decided by the address:
// - a wholesaler's site (bakehouse.vendoloop.com.au) -> their ordering portal
// - Vendoloop's own address (vendoloop.com.au)        -> the marketing site
// Each is loaded only when needed, so neither downloads the other's code.
const MarketingApp = lazy(() => import('./marketing/MarketingApp'))
const PortalApp = lazy(() => import('./portal/PortalApp'))

export default function App() {
  return (
    <TenantProvider>
      <Suspense fallback={<FullPageMessage>Loading…</FullPageMessage>}>
        <Site />
      </Suspense>
    </TenantProvider>
  )
}

function Site() {
  const { status } = useTenant()
  if (status === 'loading') return <FullPageMessage>Loading…</FullPageMessage>
  if (status === 'none') return <MarketingApp />
  if (status === 'unknown') return <NoWholesaler />
  if (status === 'error') {
    return <FullPageMessage>We can’t reach the server right now. Please try again shortly.</FullPageMessage>
  }
  return (
    <BrowserRouter>
      <AuthProvider>
        <PortalApp />
      </AuthProvider>
    </BrowserRouter>
  )
}

function FullPageMessage({ children }) {
  return (
    <div className="flex min-h-dvh items-center justify-center bg-canvas p-6 text-muted" role="status">
      {children}
    </div>
  )
}

// A mistyped or closed wholesaler address, e.g. nosuch.vendoloop.com.au.
function NoWholesaler() {
  const home = `${window.location.protocol}//${window.location.host.split('.').slice(1).join('.')}`
  return (
    <main className="flex min-h-dvh items-center justify-center bg-canvas p-6">
      <div className="max-w-md text-center">
        <h1 className="text-3xl">No wholesaler at this address</h1>
        <p className="mt-3 text-body">Check the address in your invite email, or ask the wholesaler you order from for their link.</p>
        <a href={`${home}/login`} className="mt-6 inline-flex min-h-11 items-center rounded-[10px] bg-ink px-5 font-bold text-white hover:bg-ink-2">
          Find your ordering site
        </a>
      </div>
    </main>
  )
}
