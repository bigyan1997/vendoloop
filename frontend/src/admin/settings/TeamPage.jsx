import { useState } from 'react'
import { apiPost } from '../../shared/api'
import { isOwner, useAuth } from '../../shared/auth'
import Alert from '../../shared/components/Alert'
import Button from '../../shared/components/Button'
import Field from '../../shared/components/Field'
import { Badge, ConfirmDialog, Dialog, Loading, PageHeader, Section } from '../../shared/components/ui'
import { auDate } from '../../shared/format'
import useApi from '../../shared/useApi'
import { ErrorAlert } from '../pricing/shared'

const ROLE = { tenant_owner: 'Owner', tenant_staff: 'Staff', customer_user: 'Customer' }

export default function TeamPage() {
  const { me } = useAuth()
  const owner = isOwner(me)
  const team = useApi('accounts/team')
  const invites = useApi('accounts/invitations')
  const [inviting, setInviting] = useState(false)
  const [removing, setRemoving] = useState(null)
  const [revoking, setRevoking] = useState(null)
  const [notice, setNotice] = useState(null) // {tone, text}

  async function resend(invite) {
    setNotice(null)
    try {
      await apiPost(`accounts/invitations/${invite.id}/resend`)
      setNotice({ tone: 'success', text: `Sent a new invitation to ${invite.email}. The old link no longer works.` })
      invites.reload()
    } catch (error) {
      setNotice({ tone: 'danger', text: error.message })
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Settings"
        title="Team"
        intro="People who can use this admin. Staff can do everything here except manage the team and change settings. Everyone signs in with two-factor."
        actions={owner && <Button onClick={() => setInviting(true)}>Invite staff</Button>}
      />

      <div className="mt-8 flex flex-col gap-6">
        {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}

        <Section title="Members">
          {team.status === 'loading' && <Loading />}
          {team.status === 'error' && <ErrorAlert error={team.error} />}
          {team.status === 'ready' && (
            <ul className="divide-y divide-line rounded-xl border border-line">
              {team.data.map((m) => (
                <li key={m.id} className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <p className="font-bold text-ink">
                      {m.full_name || m.email} {m.is_you && <span className="font-semibold text-muted">(you)</span>}
                    </p>
                    <p className="truncate text-sm text-muted">
                      {m.email} · since {auDate(m.since)}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <Badge tone={m.role === 'tenant_owner' ? 'dark' : 'neutral'}>{ROLE[m.role]}</Badge>
                    {m.two_factor ? <Badge tone="success">Two-factor on</Badge> : <Badge tone="warning">Setting up</Badge>}
                    {owner && !m.is_you && (
                      <Button variant="ghost" onClick={() => setRemoving(m)} aria-label={`Remove ${m.full_name || m.email}`}>
                        Remove
                      </Button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Section>

        <Section title="Invitations not accepted yet" intro="Invitation links last 7 days. Sending again makes a new link and cancels the old one. Only the owner can resend or cancel staff invitations.">
          {invites.status === 'loading' && <Loading />}
          {invites.status === 'error' && <ErrorAlert error={invites.error} />}
          {invites.status === 'ready' && invites.data.length === 0 && <p className="text-[15px] text-muted">None. Everyone you invited has joined.</p>}
          {invites.status === 'ready' && invites.data.length > 0 && (
            <ul className="divide-y divide-line rounded-xl border border-line">
              {invites.data.map((inv) => (
                <li key={inv.id} className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <p className="truncate font-bold text-ink">{inv.full_name || inv.email}</p>
                    <p className="text-sm text-muted">
                      {inv.email} · {inv.business_name ? `for ${inv.business_name}` : ROLE[inv.role]} · expires {auDate(inv.expires_at)}
                    </p>
                  </div>
                  {(owner || inv.role === 'customer_user') && (
                    <div className="flex shrink-0 gap-1">
                      <Button variant="ghost" onClick={() => resend(inv)}>
                        Send again
                      </Button>
                      <Button variant="ghost" onClick={() => setRevoking(inv)}>
                        Cancel
                      </Button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>

      <Dialog open={inviting} onClose={() => setInviting(false)} title="Invite a staff member">
        <InviteForm
          onClose={() => setInviting(false)}
          onSent={(invite) => {
            setInviting(false)
            setNotice({ tone: 'success', text: `Invitation sent to ${invite.email}.` })
            invites.reload()
          }}
        />
      </Dialog>

      <ConfirmDialog
        open={Boolean(removing)}
        onClose={() => setRemoving(null)}
        title={removing ? `Remove ${removing.full_name || removing.email}?` : ''}
        confirmLabel="Remove"
        tone="danger"
        onConfirm={async () => {
          await apiPost(`accounts/team/${removing.id}/remove`)
          setRemoving(null)
          team.reload()
        }}
      >
        They’re signed out straight away and can’t use this admin any more. Their past changes stay in the history. You can invite them again later.
      </ConfirmDialog>

      <ConfirmDialog
        open={Boolean(revoking)}
        onClose={() => setRevoking(null)}
        title={revoking ? `Cancel the invitation to ${revoking.email}?` : ''}
        confirmLabel="Cancel invitation"
        tone="danger"
        onConfirm={async () => {
          await apiPost(`accounts/invitations/${revoking.id}/revoke`)
          setRevoking(null)
          invites.reload()
        }}
      >
        The link in their email stops working.
      </ConfirmDialog>
    </>
  )
}

function InviteForm({ onClose, onSent }) {
  const [form, setForm] = useState({ full_name: '', email: '' })
  const [state, setState] = useState({ busy: false, error: null })

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null })
    try {
      onSent(await apiPost('accounts/staff', form))
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  const fields = state.error?.fieldErrors?.() || {}
  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <p className="text-[15px] text-body">They’ll get an email to set a password, then set up two-factor sign-in the first time they open the admin.</p>
      {state.error && !Object.keys(fields).length && <ErrorAlert error={state.error} />}
      <Field label="Name" autoComplete="off" maxLength={150} value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} error={fields.full_name} autoFocus />
      <Field label="Email" type="email" autoComplete="off" maxLength={254} value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} error={fields.email} />
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" busy={state.busy} disabled={!form.email}>
          Send invitation
        </Button>
      </div>
    </form>
  )
}
