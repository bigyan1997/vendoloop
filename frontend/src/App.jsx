import { BrowserRouter } from 'react-router'
import HomePage from './marketing/HomePage'
import PortalApp, { FullPageMessage } from './portal/PortalApp'
import { AuthProvider } from './shared/auth'
import { TenantProvider, useTenant } from './shared/tenant'

// One app, two kinds of site, decided by the address:
// - a wholesaler's site (bakehouse.vendoloop.com.au) -> their ordering portal
// - Vendoloop's own address (vendoloop.com.au)        -> the marketing site
export default function App() {
  return (
    <TenantProvider>
      <Site />
    </TenantProvider>
  )
}

function Site() {
  const { status } = useTenant()
  if (status === 'loading') return <FullPageMessage>Loading…</FullPageMessage>
  if (status === 'none') return <HomePage />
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
