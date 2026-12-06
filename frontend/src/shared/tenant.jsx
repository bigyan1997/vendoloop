import { createContext, useContext, useEffect, useState } from 'react'
import { ApiError, apiGet } from './api'

// Which wholesaler's site this is, from GET /api/v1/tenant-config (looked up by the address).
// status: 'loading', 'ready' (with `tenant`), 'none' (root domain / no such wholesaler), 'error'.
const TenantContext = createContext(null)

export function TenantProvider({ children }) {
  const [state, setState] = useState({ status: 'loading', tenant: null })

  useEffect(() => {
    apiGet('tenant-config')
      .then((tenant) => {
        applyBranding(tenant)
        setState({ status: 'ready', tenant })
      })
      .catch((error) => {
        const none = error instanceof ApiError && error.status === 404
        setState({ status: none ? 'none' : 'error', tenant: null })
      })
  }, [])

  return <TenantContext.Provider value={state}>{children}</TenantContext.Provider>
}

// eslint-disable-next-line react/only-export-components
export function useTenant() {
  return useContext(TenantContext)
}

// The wholesaler's colour replaces Vendoloop orange (--brand feeds `primary` in index.css),
// and the tab shows their name. Only a plain #RRGGBB value is ever written into the CSS.
function applyBranding(tenant) {
  if (/^#[0-9a-fA-F]{6}$/.test(tenant.brand_color || '')) {
    document.documentElement.style.setProperty('--brand', tenant.brand_color)
  }
  document.title = `${tenant.name} | Wholesale ordering`
}
