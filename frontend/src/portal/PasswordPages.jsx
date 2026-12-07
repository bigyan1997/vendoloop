import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, apiPost } from '../shared/api'
import Alert from '../shared/components/Alert'
import Button from '../shared/components/Button'
import Field from '../shared/components/Field'
import Turnstile from '../shared/components/Turnstile'
import AuthLayout from './AuthLayout'

function hashParams() {
  return new URLSearchParams(window.location.hash.slice(1))
}

function BackToSignIn() {
  return (
    <p className="mt-5 text-center text-sm">
      <Link to="/login" className="inline-flex min-h-11 items-center font-bold text-primary hover:underline">
        Back to sign in
      </Link>
    </p>
  )
}

// /forgot-password: ask for a reset link. The answer is the same whether or not the email
// has a login, so this page can't be used to find out who has an account.
export function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [token, setToken] = useState(null)
  const [state, setState] = useState({ busy: false, error: null, sent: '' })
  const resetTurnstile = useRef(null)
  const onToken = useCallback((value) => setToken(value), [])

  async function submit(event) {
    event.preventDefault()
    if (!token) {
      setState({ busy: false, error: 'Just a moment: we’re still checking you’re a person.', sent: '' })
      return
    }
    setState({ busy: true, error: null, sent: '' })
    try {
      const data = await apiPost('accounts/password-reset', { email, turnstile_token: token })
      setState({ busy: false, error: null, sent: data.detail })
    } catch (error) {
      setState({ busy: false, error: error.fieldErrors?.().email || error.message, sent: '' })
      setToken(null)
      resetTurnstile.current?.()
    }
  }

  if (state.sent) {
    return (
      <AuthLayout title="Check your email" intro={state.sent}>
        <p className="text-[15px] text-body">The link works once and expires soon. Check your spam folder if it doesn’t arrive.</p>
        <BackToSignIn />
      </AuthLayout>
    )
  }
  return (
    <AuthLayout title="Reset your password" intro="Enter your email and we’ll send you a link to choose a new password.">
      <form onSubmit={submit} noValidate className="space-y-5">
        {state.error && <Alert>{state.error}</Alert>}
        <Field label="Email" type="email" autoComplete="email" inputMode="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        <Turnstile onToken={onToken} resetRef={resetTurnstile} />
        <Button type="submit" busy={state.busy} className="w-full" disabled={!email}>
          Send reset link
        </Button>
      </form>
      <BackToSignIn />
    </AuthLayout>
  )
}

// /reset-password#uid=...&token=... from the email.
export function ResetPasswordPage() {
  const [link] = useState(() => {
    const params = hashParams()
    return { uid: params.get('uid') || '', token: params.get('token') || '' }
  })
  const [password, setPassword] = useState('')
  const [state, setState] = useState({ busy: false, error: null, field: '', done: '' })

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null, field: '', done: '' })
    try {
      const data = await apiPost('accounts/password-reset/confirm', { ...link, new_password: password })
      setState({ busy: false, error: null, field: '', done: data.detail })
    } catch (error) {
      const field = error instanceof ApiError ? error.fieldErrors().new_password : ''
      setState({ busy: false, error: field ? null : error, field, done: '' })
    }
  }

  if (!link.uid || !link.token) {
    return (
      <AuthLayout title="This link is incomplete" intro="Open the link straight from the email, or ask for a new one.">
        <Link to="/forgot-password" className="inline-flex min-h-11 items-center font-bold text-primary hover:underline">
          Send a new link
        </Link>
      </AuthLayout>
    )
  }
  if (state.done) {
    return (
      <AuthLayout title="Password changed" intro={`${state.done} You’ve been signed out on every other device.`}>
        <Link to="/login" className="inline-flex min-h-11 w-full items-center justify-center rounded-[10px] bg-primary px-5 font-bold text-white hover:bg-primary-hover">
          Sign in
        </Link>
      </AuthLayout>
    )
  }
  return (
    <AuthLayout title="Choose a new password">
      <form onSubmit={submit} noValidate className="space-y-5">
        {state.error && (
          <Alert>
            {state.error.message}{' '}
            <Link to="/forgot-password" className="underline">
              Send a new link
            </Link>
          </Alert>
        )}
        <Field
          label="New password"
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={state.field}
          hint="At least 10 characters. A short sentence is easy to remember and hard to guess."
        />
        <Button type="submit" busy={state.busy} className="w-full" disabled={!password}>
          Save new password
        </Button>
      </form>
    </AuthLayout>
  )
}

// /verify-email#token=... from the "confirm your email" message after a customer signs up.
export function VerifyEmailPage() {
  const [token] = useState(() => hashParams().get('token') || '')
  const [state, setState] = useState({ status: token ? 'working' : 'error', message: '' })

  useEffect(() => {
    if (!token) return
    apiPost('accounts/verify-email', { token })
      .then((data) => setState({ status: 'done', message: data.detail }))
      .catch((error) => setState({ status: 'error', message: error.message }))
  }, [token])

  if (state.status === 'working') return <AuthLayout title="Confirming your email…" />
  return (
    <AuthLayout
      title={state.status === 'done' ? 'Email confirmed' : 'We couldn’t confirm your email'}
      intro={state.message || 'The link is incomplete. Open it straight from the email.'}
    >
      {state.status === 'done' && (
        <p className="mb-5 text-[15px] text-body">The wholesaler will check your application. We’ll email you when it’s approved.</p>
      )}
      <Link to="/login" className="inline-flex min-h-11 w-full items-center justify-center rounded-[10px] bg-primary px-5 font-bold text-white hover:bg-primary-hover">
        Go to sign in
      </Link>
    </AuthLayout>
  )
}
