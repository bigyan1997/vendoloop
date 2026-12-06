import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { apiGet, apiPost, refreshSession, setAccessToken } from './api'

// Who is signed in on this wholesaler's site.
// status: 'loading' (checking the refresh cookie), 'signedOut', or 'signedIn' (with `me`).
const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [state, setState] = useState({ status: 'loading', me: null })

  const loadMe = useCallback(async () => {
    const me = await apiGet('accounts/me')
    setState({ status: 'signedIn', me })
    return me
  }, [])

  // On page load: if the browser still has a valid refresh cookie, carry on signed in.
  useEffect(() => {
    let cancelled = false
    refreshSession().then(async (ok) => {
      if (cancelled) return
      if (!ok) return setState({ status: 'signedOut', me: null })
      try {
        await loadMe()
      } catch {
        setState({ status: 'signedOut', me: null })
      }
    })
    return () => {
      cancelled = true
    }
  }, [loadMe])

  // Step 1. Returns {twoFactor: true, challenge} if a code is needed, otherwise signs in.
  const signIn = useCallback(async ({ email, password, turnstileToken }) => {
    const data = await apiPost('accounts/login', {
      email,
      password,
      turnstile_token: turnstileToken,
    })
    if (data.two_factor_required) return { twoFactor: true, challenge: data.challenge }
    finish(data)
    return { twoFactor: false }
  }, [])

  // Step 2 (only with two-factor on): the 6-digit app code or a backup code.
  const verifyCode = useCallback(async ({ challenge, code }) => {
    finish(await apiPost('accounts/login/2fa', { challenge, code }))
  }, [])

  function finish({ access, ...me }) {
    setAccessToken(access)
    setState({ status: 'signedIn', me })
  }

  const signOut = useCallback(async () => {
    try {
      await apiPost('accounts/logout')
    } finally {
      setAccessToken(null)
      setState({ status: 'signedOut', me: null })
    }
  }, [])

  const value = useMemo(
    () => ({ ...state, signIn, verifyCode, signOut, reload: loadMe }),
    [state, signIn, verifyCode, signOut, loadMe],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

// eslint-disable-next-line react/only-export-components
export function useAuth() {
  return useContext(AuthContext)
}

// What the signed-in person may see on this site.
// eslint-disable-next-line react/only-export-components
export function accessFor(me) {
  const membership = me?.membership
  if (!membership) return 'noAccount'
  if (membership.role === 'tenant_owner' || membership.role === 'tenant_staff') return 'admin'
  const status = membership.customer?.status
  if (status === 'approved') return 'cafe'
  if (status === 'rejected') return 'rejected'
  return 'pending'
}
