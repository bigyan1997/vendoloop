import { useState } from 'react'
import { Link } from 'react-router'
import { apiPost } from '../../shared/api'
import { useAuth } from '../../shared/auth'
import Alert from '../../shared/components/Alert'
import Button from '../../shared/components/Button'
import Field from '../../shared/components/Field'
import { Badge, ConfirmDialog, Dialog, Loading, PageHeader, Section } from '../../shared/components/ui'
import { auDateTime } from '../../shared/format'
import useApi from '../../shared/useApi'
import { ErrorAlert } from '../pricing/shared'

// Your own login: password, two-factor backup codes and where you're signed in.
export default function AccountPage() {
  const { me } = useAuth()
  return (
    <>
      <PageHeader eyebrow="Settings" title="My account" intro={`Signed in as ${me.user.email}.`} />
      <div className="mt-8 flex flex-col gap-6">
        <PasswordSection hasPassword={me.user.has_password} />
        <TwoFactorSection />
        <SessionsSection />
      </div>
    </>
  )
}

function PasswordSection({ hasPassword }) {
  const [open, setOpen] = useState(false)
  const [done, setDone] = useState(false)
  if (!hasPassword) {
    return (
      <Section title="Password" intro="You sign in with Google, so there’s no Vendoloop password yet.">
        <Link to="/forgot-password" className="inline-flex min-h-11 items-center font-bold text-primary hover:underline">
          Set a password by email
        </Link>
      </Section>
    )
  }
  return (
    <Section
      title="Password"
      intro="Changing it signs you out everywhere else. We email you whenever it changes."
      actions={<Button variant="outline" onClick={() => setOpen(true)}>Change password</Button>}
    >
      {done && <Alert tone="success">Password changed. Your other devices have been signed out.</Alert>}
      <Dialog open={open} onClose={() => setOpen(false)} title="Change your password">
        <PasswordForm
          onClose={() => setOpen(false)}
          onChanged={() => {
            setOpen(false)
            setDone(true)
          }}
        />
      </Dialog>
    </Section>
  )
}

function PasswordForm({ onClose, onChanged }) {
  const { applySignIn } = useAuth()
  const [form, setForm] = useState({ current_password: '', new_password: '' })
  const [state, setState] = useState({ busy: false, error: null })

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null })
    try {
      applySignIn(await apiPost('accounts/password-change', form))
      onChanged()
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  const fields = state.error?.fieldErrors?.() || {}
  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      {state.error && !Object.keys(fields).length && <ErrorAlert error={state.error} />}
      <Field
        label="Current password"
        type="password"
        autoComplete="current-password"
        value={form.current_password}
        onChange={(e) => setForm({ ...form, current_password: e.target.value })}
        error={fields.current_password}
        autoFocus
      />
      <Field
        label="New password"
        type="password"
        autoComplete="new-password"
        hint="At least 10 characters. A short sentence is easy to remember and hard to guess."
        value={form.new_password}
        onChange={(e) => setForm({ ...form, new_password: e.target.value })}
        error={fields.new_password}
      />
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" busy={state.busy} disabled={!form.current_password || !form.new_password}>
          Change password
        </Button>
      </div>
    </form>
  )
}

function TwoFactorSection() {
  const status = useApi('accounts/2fa')
  const [open, setOpen] = useState(false)
  const left = status.data?.backup_codes_left

  return (
    <Section
      title="Two-factor sign-in"
      intro="Required for the admin. Backup codes let you sign in if you lose your phone; each works once."
      actions={<Button variant="outline" onClick={() => setOpen(true)}>New backup codes</Button>}
    >
      {status.status === 'loading' && <Loading />}
      {status.status === 'error' && <ErrorAlert error={status.error} />}
      {status.status === 'ready' && (
        <div className="flex flex-wrap items-center gap-3 text-[15px]">
          <Badge tone="success">On</Badge>
          <span className={left <= 2 ? 'font-semibold text-warning' : 'text-body'}>
            {left} backup {left === 1 ? 'code' : 'codes'} left{left <= 2 && '. Make new ones soon.'}
          </span>
        </div>
      )}
      <Dialog open={open} onClose={() => setOpen(false)} title="New backup codes">
        <BackupCodes
          onClose={() => {
            setOpen(false)
            status.reload()
          }}
        />
      </Dialog>
    </Section>
  )
}

function BackupCodes({ onClose }) {
  const [code, setCode] = useState('')
  const [state, setState] = useState({ busy: false, error: null, codes: null })

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null, codes: null })
    try {
      const data = await apiPost('accounts/2fa/backup-codes', { code: code.replace(/\s/g, '') })
      setState({ busy: false, error: null, codes: data.backup_codes })
    } catch (error) {
      setState({ busy: false, error, codes: null })
    }
  }

  if (state.codes) {
    const text = state.codes.join('\n')
    return (
      <div className="flex flex-col gap-4">
        <Alert tone="warning">Save these now: they won’t be shown again. Your old backup codes no longer work.</Alert>
        <ul className="grid grid-cols-2 gap-2 rounded-xl border border-line bg-canvas p-4 font-mono text-[15px] text-ink">
          {state.codes.map((c) => (
            <li key={c}>{c}</li>
          ))}
        </ul>
        <div className="flex flex-wrap justify-end gap-2">
          <Button variant="outline" onClick={() => navigator.clipboard?.writeText(text)}>
            Copy
          </Button>
          <Button variant="outline" onClick={() => download(text)}>
            Download
          </Button>
          <Button onClick={onClose}>I’ve saved them</Button>
        </div>
      </div>
    )
  }
  const fields = state.error?.fieldErrors?.() || {}
  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <p className="text-[15px] text-body">Enter the 6-digit code from your authenticator app. Your old backup codes will stop working.</p>
      {state.error && !fields.code && <ErrorAlert error={state.error} />}
      <Field
        label="Code from your app"
        inputMode="numeric"
        autoComplete="one-time-code"
        maxLength={7}
        value={code}
        onChange={(e) => setCode(e.target.value)}
        error={fields.code}
        autoFocus
      />
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" busy={state.busy} disabled={code.replace(/\s/g, '').length < 6}>
          Make new codes
        </Button>
      </div>
    </form>
  )
}

function download(text) {
  const url = URL.createObjectURL(new Blob([`Vendoloop backup codes\n\n${text}\n`], { type: 'text/plain' }))
  const a = document.createElement('a')
  a.href = url
  a.download = 'vendoloop-backup-codes.txt'
  a.click()
  URL.revokeObjectURL(url)
}

function SessionsSection() {
  const sessions = useApi('accounts/sessions')
  const [confirm, setConfirm] = useState(null) // session | 'others'
  const others = (sessions.data || []).filter((s) => !s.this_device)

  return (
    <Section
      title="Where you’re signed in"
      intro="If you see a device you don’t recognise, sign it out and change your password."
      actions={others.length > 0 && <Button variant="outline" onClick={() => setConfirm('others')}>Sign out all others</Button>}
    >
      {sessions.status === 'loading' && <Loading />}
      {sessions.status === 'error' && <ErrorAlert error={sessions.error} />}
      {sessions.status === 'ready' && (
        <ul className="divide-y divide-line rounded-xl border border-line">
          {sessions.data.map((s) => (
            <li key={s.id} className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <p className="font-bold text-ink">
                  {deviceName(s.device)} {s.this_device && <Badge tone="brand">This device</Badge>}
                </p>
                <p className="text-sm text-muted">
                  {s.site} · {s.ip_address || 'Unknown IP'} · last active {auDateTime(s.last_active_at || s.signed_in_at)}
                </p>
              </div>
              {!s.this_device && (
                <Button variant="ghost" onClick={() => setConfirm(s)}>
                  Sign out
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      <ConfirmDialog
        open={Boolean(confirm)}
        onClose={() => setConfirm(null)}
        title={confirm === 'others' ? 'Sign out every other device?' : 'Sign out this device?'}
        confirmLabel="Sign out"
        tone="danger"
        onConfirm={async () => {
          await apiPost(confirm === 'others' ? 'accounts/sessions/revoke-others' : `accounts/sessions/${confirm.id}/revoke`)
          setConfirm(null)
          sessions.reload()
        }}
      >
        {confirm === 'others' ? 'You stay signed in here. Everywhere else needs to sign in again.' : 'It will need to sign in again.'}
      </ConfirmDialog>
    </Section>
  )
}

// "Chrome on Windows" from a user agent. Good enough to recognise your own devices.
function deviceName(ua) {
  const browser = /Edg\//.test(ua) ? 'Edge' : /Firefox\//.test(ua) ? 'Firefox' : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : null
  const os = /iPhone|iPad/.test(ua) ? 'iPhone or iPad' : /Android/.test(ua) ? 'Android' : /Windows/.test(ua) ? 'Windows' : /Mac OS X/.test(ua) ? 'Mac' : /Linux/.test(ua) ? 'Linux' : null
  if (browser && os) return `${browser} on ${os}`
  return browser || os || 'Unknown device'
}
