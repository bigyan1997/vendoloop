import { useEffect, useRef } from 'react'

// Cloudflare Turnstile: the "are you human?" check the sign-in API requires.
// Usually invisible; it only asks for a click when something looks like a bot.
// Loaded straight from Cloudflare (allowed in the CSP, frontend/vercel.json). No npm package.
//
// Site key: VITE_TURNSTILE_SITE_KEY. In development, Cloudflare's public test key always passes.
const TEST_SITE_KEY = '1x00000000000000000000AA'
const SITE_KEY = import.meta.env.VITE_TURNSTILE_SITE_KEY || (import.meta.env.DEV ? TEST_SITE_KEY : '')
const SCRIPT_URL = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'

let scriptPromise = null
function loadScript() {
  scriptPromise ??= new Promise((resolve, reject) => {
    const script = document.createElement('script')
    script.src = SCRIPT_URL
    script.async = true
    script.onload = resolve
    script.onerror = () => {
      scriptPromise = null
      reject(new Error('Turnstile failed to load'))
    }
    document.head.appendChild(script)
  })
  return scriptPromise
}

// onToken(token or null). Tokens work once: after each attempt call resetRef.current() for a new one.
export default function Turnstile({ onToken, resetRef }) {
  const box = useRef(null)

  useEffect(() => {
    let widgetId = null
    let cancelled = false
    loadScript()
      .then(() => {
        if (cancelled || !box.current) return
        widgetId = window.turnstile.render(box.current, {
          sitekey: SITE_KEY,
          action: 'login',
          callback: (token) => onToken(token),
          'expired-callback': () => onToken(null),
          'error-callback': () => onToken(null),
        })
        if (resetRef) resetRef.current = () => window.turnstile.reset(widgetId)
      })
      .catch(() => onToken(null))
    return () => {
      cancelled = true
      if (widgetId !== null) window.turnstile?.remove(widgetId)
    }
  }, [onToken, resetRef])

  return <div ref={box} className="min-h-[65px]" />
}
