import { useState } from 'react'
import { apiPost } from '../shared/api'
import { useAuth } from '../shared/auth'
import Alert from '../shared/components/Alert'
import Button from '../shared/components/Button'
import Field from '../shared/components/Field'
import AuthLayout from '../portal/AuthLayout'

// Turning on two-factor sign-in, required before the admin opens. Three steps:
// start (get a secret) -> type the app's first code -> save the backup codes (shown once).
export default function TwoFactorSetupPage() {
  const { reload, signOut, me } = useAuth()
  const [step, setStep] = useState({ name: 'intro' })
  const [code, setCode] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function start() {
    setBusy(true)
    setError('')
    try {
      setStep({ name: 'scan', ...(await apiPost('accounts/2fa/setup')) })
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function confirm(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const { backup_codes: codes } = await apiPost('accounts/2fa/confirm', { code: code.trim() })
      setStep({ name: 'codes', codes })
    } catch (e) {
      setError(e.fieldErrors().code || e.message)
    } finally {
      setBusy(false)
    }
  }

  if (step.name === 'codes') {
    return (
      <AuthLayout
        title="Save your backup codes"
        intro="If you lose your phone, each of these codes signs you in once. They won't be shown again, so print them or keep them in a password manager."
      >
        <ul className="grid grid-cols-2 gap-2 rounded-xl border border-line bg-canvas p-4 font-mono text-[15px] font-semibold text-ink">
          {step.codes.map((c) => (
            <li key={c}>{c}</li>
          ))}
        </ul>
        <div className="mt-5 flex flex-col gap-2">
          <Button variant="outline" onClick={() => navigator.clipboard?.writeText(step.codes.join('\n'))}>
            Copy codes
          </Button>
          <Button onClick={reload}>I’ve saved them. Open the admin</Button>
        </div>
      </AuthLayout>
    )
  }

  if (step.name === 'scan') {
    return (
      <AuthLayout
        title="Add this account to your app"
        intro="Open your authenticator app (Google Authenticator, 1Password, Microsoft Authenticator…), add an account and scan this code."
      >
        {step.qr_code && (
          <div className="mb-5 flex justify-center">
            <img
              src={step.qr_code}
              width={200}
              height={200}
              alt="QR code to add this account to your authenticator app. Can't scan it? Use the setup key below."
              className="rounded-xl border border-line bg-white p-2"
            />
          </div>
        )}
        <p className="text-sm font-bold text-ink">Can’t scan it? Enter this setup key</p>
        <p className="mt-1.5 break-words rounded-xl border border-line bg-canvas px-4 py-3 font-mono text-[15px] font-semibold tracking-wider text-ink">
          {step.secret.match(/.{1,4}/g).join(' ')}
        </p>
        <p className="mt-2 text-sm text-muted">
          On this phone?{' '}
          <a href={step.otpauth_uri} className="font-bold text-primary underline-offset-2 hover:underline">
            Open it in your authenticator app
          </a>
          .
        </p>
        <form onSubmit={confirm} className="mt-6 flex flex-col gap-4" noValidate>
          <Field
            label="6-digit code from the app"
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={6}
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
            error={error}
            autoFocus
          />
          <Button type="submit" busy={busy} disabled={code.length !== 6}>
            Turn on two-factor sign-in
          </Button>
        </form>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout
      title="Protect the admin with two-factor sign-in"
      intro="The admin holds every customer’s prices and orders, so each team member signs in with a password plus a code from an app on their phone. It takes about a minute."
    >
      {error && (
        <div className="mb-4">
          <Alert>{error}</Alert>
        </div>
      )}
      <div className="flex flex-col gap-2">
        <Button onClick={start} busy={busy}>
          Set it up now
        </Button>
        <Button variant="outline" onClick={signOut}>
          Sign out
        </Button>
      </div>
      <p className="mt-5 text-sm text-muted">Signed in as {me.user.email}</p>
    </AuthLayout>
  )
}
