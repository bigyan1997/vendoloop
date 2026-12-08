import { useEffect, useState } from 'react'
import { Link, Navigate } from 'react-router'
import { ApiError, apiPost } from '../shared/api'
import { useAuth } from '../shared/auth'
import Alert from '../shared/components/Alert'
import Button from '../shared/components/Button'
import Field from '../shared/components/Field'
import NewPasswordField from '../shared/components/NewPasswordField'
import AuthLayout from './AuthLayout'
import { CodeStep } from './LoginPage'

// The link in an invitation email: /accept-invite#token=...
// The token is in the # part, so it never reaches a server log. We look the invitation up to
// show the right form, then accept it, which also signs the person in.
const ROLE_TEXT = {
  tenant_owner: 'as an owner of',
  tenant_staff: 'to the team at',
  customer_user: 'to order from',
}

function tokenFromHash() {
  return new URLSearchParams(window.location.hash.slice(1)).get('token') || ''
}

export default function AcceptInvitePage() {
  const { status, applySignIn } = useAuth()
  const [token] = useState(tokenFromHash)
  const [invite, setInvite] = useState({ status: token ? 'loading' : 'invalid' })
  const [challenge, setChallenge] = useState(null)
  const [done, setDone] = useState(false)

  useEffect(() => {
    if (!token) return
    apiPost('accounts/invitations/lookup', { token })
      .then((data) => setInvite({ status: 'ready', data }))
      .catch((error) => setInvite({ status: 'invalid', error }))
  }, [token])

  if (done && status === 'signedIn') return <Navigate to="/" replace />
  if (challenge) return <CodeStep challenge={challenge} onRestart={() => setChallenge(null)} />
  if (invite.status === 'loading') {
    return <AuthLayout title="Checking your invitation…" />
  }
  if (invite.status === 'invalid') {
    return (
      <AuthLayout
        title="This invitation can’t be used"
        intro={invite.error?.message || 'The link is incomplete. Open it straight from the email.'}
      >
        <p className="text-[15px] text-body">
          Invitations last 7 days and work once. Ask whoever invited you to send a new one.
        </p>
        <Link to="/login" className="mt-5 inline-flex min-h-11 items-center font-bold text-primary hover:underline">
          Go to sign in
        </Link>
      </AuthLayout>
    )
  }
  return (
    <AcceptForm
      token={token}
      invite={invite.data}
      onSignedIn={(data) => {
        const result = applySignIn(data)
        if (result.twoFactor) setChallenge(result.challenge)
        else setDone(true)
      }}
    />
  )
}

function AcceptForm({ token, invite, onSignedIn }) {
  const [fullName, setFullName] = useState(invite.full_name || '')
  const [password, setPassword] = useState('')
  const [state, setState] = useState({ busy: false, error: null, fields: {} })
  const existing = invite.has_login
  const where = invite.business_name ? `${invite.business_name} at ${invite.wholesaler}` : invite.wholesaler

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null, fields: {} })
    try {
      onSignedIn(await apiPost('accounts/invitations/accept', { token, password, full_name: fullName }))
    } catch (error) {
      const fields = error instanceof ApiError ? error.fieldErrors() : {}
      setState({ busy: false, error: Object.keys(fields).length ? null : error, fields })
    }
  }

  return (
    <AuthLayout
      title="You’re invited"
      intro={`${invite.email} has been invited ${ROLE_TEXT[invite.role] || 'to'} ${where}.`}
    >
      <form onSubmit={submit} noValidate className="space-y-5">
        {state.error && <Alert>{state.error.message}</Alert>}
        {!existing && (
          <Field label="Your name" autoComplete="name" value={fullName} maxLength={150} onChange={(e) => setFullName(e.target.value)} error={state.fields.full_name} />
        )}
        {existing ? (
          <Field
            label="Your Vendoloop password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            error={state.fields.password}
            hint="You already have a Vendoloop login with this email (perhaps with another supplier). Enter its password."
          />
        ) : (
          <NewPasswordField
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            error={state.fields.password}
            personal={[fullName, invite.email]}
          />
        )}
        <Button type="submit" busy={state.busy} className="w-full" disabled={!password}>
          Accept and sign in
        </Button>
      </form>
      {existing && (
        <p className="mt-5 text-center text-sm">
          <Link to="/forgot-password" className="inline-flex min-h-11 items-center font-bold text-primary hover:underline">
            Forgot that password?
          </Link>
        </p>
      )}
    </AuthLayout>
  )
}
