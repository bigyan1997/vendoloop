import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { ApiError, apiGet } from './api'

// Which wholesaler's site this is, from GET /api/v1/tenant-config (looked up by the address).
// status: 'loading', 'ready' (with `tenant`), 'none' (Vendoloop's own site),
// 'unknown' (a wholesaler address that doesn't exist), 'error'.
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
        const notFound = error instanceof ApiError && error.status === 404
        const status = !notFound ? 'error' : error.code === 'platform_site' ? 'none' : 'unknown'
        setState({ status, tenant: null })
      })
  }, [])

  // After the wholesaler changes their logo or landing page, show it without a reload.
  const update = useCallback((patch) => setState((s) => ({ ...s, tenant: { ...s.tenant, ...patch } })), [])
  const value = useMemo(() => ({ ...state, update }), [state, update])
  return <TenantContext.Provider value={value}>{children}</TenantContext.Provider>
}

// eslint-disable-next-line react/only-export-components
export function useTenant() {
  return useContext(TenantContext)
}

// Their colour lightened so a highlighted word stays readable on the charcoal hero.
// eslint-disable-next-line react/only-export-components
export function brandOnDark(hex) {
  return `color-mix(in srgb, ${hex} 55%, white)`
}

// The wholesaler's colour replaces Vendoloop orange (--brand feeds `primary` in index.css),
// and the tab shows their name. Only a plain #RRGGBB value is ever written into the CSS.
function applyBranding(tenant) {
  if (/^#[0-9a-fA-F]{6}$/.test(tenant.brand_color || '')) {
    document.documentElement.style.setProperty('--brand', tenant.brand_color)
    document.documentElement.style.setProperty('--brand-on-dark', brandOnDark(tenant.brand_color))
  }
  document.title = `${tenant.name} | Wholesale ordering`
}
