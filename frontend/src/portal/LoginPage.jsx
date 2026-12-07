import { useCallback, useRef, useState } from 'react'
import { Link, Navigate } from 'react-router'
import { ApiError } from '../shared/api'
import { useAuth } from '../shared/auth'
import Alert from '../shared/components/Alert'
import Button from '../shared/components/Button'
import Field from '../shared/components/Field'
import Turnstile from '../shared/components/Turnstile'
import AuthLayout from './AuthLayout'

export default function LoginPage() {
  const { status } = useAuth()
  const [challenge, setChallenge] = useState(null)

  if (status === 'signedIn') return <Navigate to="/" replace />
  if (challenge) {
    return <CodeStep challenge={challenge} onRestart={() => setChallenge(null)} />
  }
  return <PasswordStep onChallenge={setChallenge} />
}

function PasswordStep({ onChallenge }) {
  const { signIn } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [token, setToken] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [fieldErrors, setFieldErrors] = useState({})
  const resetTurnstile = useRef(null)
  const onToken = useCallback((value) => setToken(value), [])

  async function submit(event) {
    event.preventDefault()
    setError(null)
    setFieldErrors({})
    if (!token) {
      setError('Just a moment: we’re still checking you’re a person. Try again in a second.')
      return
    }
    setBusy(true)
    try {
      const result = await signIn({ email, password, turnstileToken: token })
      if (result.twoFactor) onChallenge(result.challenge)
    } catch (err) {
      if (err instanceof ApiError) {
        setFieldErrors(err.fieldErrors())
        setError(err.status === 400 && Object.keys(err.fieldErrors()).length ? null : err.message)
      } else {
        setError('We couldn’t reach the server. Check your connection and try again.')
      }
      // Each bot-check token works once: get a fresh one for the next try.
      setToken(null)
      resetTurnstile.current?.()
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout title="Sign in" intro="Sign in to see products and place your orders.">
      <form onSubmit={submit} noValidate className="space-y-5">
        {error && <Alert>{error}</Alert>}
        <Field
          label="Email"
          type="email"
          name="email"
          autoComplete="email"
          inputMode="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={fieldErrors.email}
        />
        <Field
          label="Password"
          type="password"
          name="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={fieldErrors.password}
        />
        <Turnstile onToken={onToken} resetRef={resetTurnstile} />
        <Button type="submit" busy={busy} className="w-full">
          Sign in
        </Button>
      </form>
      <p className="mt-5 text-center text-sm">
        <Link to="/forgot-password" className="inline-flex min-h-11 items-center font-bold text-primary hover:underline">
          Forgot your password?
        </Link>
      </p>
      <p className="border-t border-line pt-4 text-center text-sm text-muted">
        New customer?{' '}
        <Link to="/welcome#apply" className="inline-flex min-h-11 items-center font-bold text-primary hover:underline">
          Apply for a trade account
        </Link>
      </p>
    </AuthLayout>
  )
}

// Also used after accepting an invitation, when the person already has two-factor on.
export function CodeStep({ challenge, onRestart }) {
  const { verifyCode } = useAuth()
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  async function submit(event) {
    event.preventDefault()
    setError(null)
    setBusy(true)
    try {
      await verifyCode({ challenge, code: code.trim() })
    } catch (err) {
      if (err instanceof ApiError && err.code === 'two_factor_challenge_invalid') {
        onRestart() // expired or too many tries: start again from the password
        return
      }
      setError(err instanceof ApiError ? err.message : 'We couldn’t reach the server. Try again.')
      setCode('')
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout
      title="Enter your code"
      intro="Open your authenticator app and enter the 6-digit code for this account."
    >
      <form onSubmit={submit} noValidate className="space-y-5">
        {error && <Alert>{error}</Alert>}
        <Field
          label="Authenticator code"
          name="code"
          autoComplete="one-time-code"
          inputMode="numeric"
          autoFocus
          required
          maxLength={20}
          value={code}
          onChange={(e) => setCode(e.target.value)}
          hint="Lost your phone? Enter one of your backup codes instead."
        />
        <Button type="submit" busy={busy} className="w-full">
          Continue
        </Button>
        <Button variant="ghost" className="w-full" onClick={onRestart}>
          Back to sign in
        </Button>
      </form>
    </AuthLayout>
  )
}
