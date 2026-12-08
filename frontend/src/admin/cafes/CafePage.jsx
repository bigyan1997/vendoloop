import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { apiPatch, apiPost, apiPut } from '../../shared/api'
import Alert from '../../shared/components/Alert'
import Button from '../../shared/components/Button'
import Field from '../../shared/components/Field'
import { Badge, CheckboxField, ConfirmDialog, Dialog, Loading, PageHeader, Section, TextAreaField } from '../../shared/components/ui'
import { auDate, auDateTime } from '../../shared/format'
import useApi from '../../shared/useApi'
import { ErrorAlert } from '../pricing/shared'
import BusinessFields from './BusinessFields'
import { OrderingTerms, RecentOrders, RegularOrders } from './CafeOrdering'
import ViewAsButton from './ViewAsButton'
import { CAFE_STATUS, DETAIL_KEYS } from './helpers'

// One customer: approve or decline an application, edit its business details, see who orders.
export default function CafePage() {
  const { id } = useParams()
  const cafe = useApi(`accounts/customers/${id}`)

  if (cafe.status === 'loading') return <Loading />
  if (cafe.status === 'error') {
    return (
      <>
        <BackLink />
        <div className="mt-4">
          <ErrorAlert error={cafe.error} />
        </div>
      </>
    )
  }
  return <Cafe cafe={cafe.data} onChange={cafe.setData} />
}

function BackLink() {
  return (
    <Link to="/admin/cafes" className="inline-flex min-h-11 items-center text-sm font-bold text-primary hover:underline">
      ← All customers
    </Link>
  )
}

function Cafe({ cafe, onChange }) {
  const [deciding, setDeciding] = useState(null) // 'approve' | 'reject'
  const [editing, setEditing] = useState(false)
  const [inviting, setInviting] = useState(false)
  const [invited, setInvited] = useState('')
  const [resetFor, setResetFor] = useState(null)
  const [notice, setNotice] = useState('')
  const activities = useApi('accounts/activities')
  const status = CAFE_STATUS[cafe.status]

  async function decide() {
    onChange(await apiPost(`accounts/customers/${cafe.id}/${deciding}`))
    setDeciding(null)
  }

  return (
    <>
      <BackLink />
      <PageHeader
        eyebrow="Customer"
        title={cafe.business_name}
        intro={
          <>
            <Badge tone={status.tone}>{status.label}</Badge> {cafe.ordering_paused && <Badge tone="dark">Ordering paused</Badge>}{' '}
            <span className="ml-1">
              {cafe.status === 'pending'
                ? `Applied ${auDate(cafe.created_at)}`
                : `${cafe.status === 'approved' ? 'Approved' : 'Declined'} ${auDate(cafe.decided_at || cafe.created_at)}${cafe.decided_by ? ` by ${cafe.decided_by}` : ''}`}
            </span>
          </>
        }
        actions={
          cafe.status === 'approved' && (
            <>
              <ViewAsButton cafe={cafe} />
              <Link to={`/admin/pricing/cafes/${cafe.id}`} className="inline-flex min-h-11 items-center rounded-[10px] border border-line bg-white px-5 font-bold text-ink hover:border-ink/40">
                Prices for this customer
              </Link>
            </>
          )
        }
      />

      <div className="mt-8 flex flex-col gap-6">
        {cafe.status === 'pending' && (
          <Section
            title="Trade application"
            intro="Check the ABN and details. Approving lets them sign in and order straight away; we email them either way."
            actions={
              <>
                <Button variant="outline" onClick={() => setDeciding('reject')}>
                  Decline
                </Button>
                <Button onClick={() => setDeciding('approve')}>Approve</Button>
              </>
            }
          />
        )}

        <Section
          title="Business details"
          actions={!editing && <Button variant="outline" onClick={() => setEditing(true)}>Edit</Button>}
        >
          {editing ? (
            <EditDetails
              cafe={cafe}
              activities={activities.data || []}
              onCancel={() => setEditing(false)}
              onSaved={(saved) => {
                onChange(saved)
                setEditing(false)
              }}
            />
          ) : (
            <dl className="grid gap-x-8 gap-y-4 text-[15px] sm:grid-cols-2">
              <Detail label="ABN" value={formatAbn(cafe.abn)} />
              <Detail label="Phone" value={cafe.phone} />
              <Detail label="Address" value={`${cafe.street}, ${cafe.suburb} ${cafe.state} ${cafe.postcode}`} wide />
              <Detail label="Reference code" value={cafe.reference_code || 'None'} />
              <Detail label="Customer type" value={cafe.activity_name || 'None'} />
              <Detail label="Added" value={auDate(cafe.created_at)} />
              <Detail label="Last signed in" value={cafe.last_signed_in_at ? auDateTime(cafe.last_signed_in_at) : 'Never'} />
            </dl>
          )}
        </Section>

        {cafe.status === 'approved' && <RecentOrders cafe={cafe} />}
        {cafe.status === 'approved' && <RegularOrders cafe={cafe} />}

        {cafe.status === 'approved' && <OrderingHold cafe={cafe} onChange={onChange} />}

        {cafe.status === 'approved' && <OrderingTerms cafe={cafe} onChange={onChange} />}

        {cafe.status === 'approved' && <PrivacyGroups cafeId={cafe.id} />}

        <Section
          title="People who order"
          intro="Logins linked to this customer. Each person signs in with their own email."
          actions={cafe.status !== 'rejected' && <Button variant="outline" onClick={() => setInviting(true)}>Invite someone</Button>}
        >
          {notice && (
            <div className="mb-4">
              <Alert tone="success">{notice}</Alert>
            </div>
          )}
          {invited && (
            <div className="mb-4">
              <Alert tone="success">Invitation sent to {invited}. It’s listed under Team until they accept.</Alert>
            </div>
          )}
          {cafe.contacts.length === 0 ? (
            <p className="text-[15px] text-muted">No one has accepted an invitation yet. Open invitations are listed under Team.</p>
          ) : (
            <ul className="divide-y divide-line rounded-xl border border-line">
              {cafe.contacts.map((c) => (
                <li key={c.email} className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <p className="font-bold text-ink">{c.full_name || c.email}</p>
                    <p className="truncate text-sm text-muted">
                      {c.email}
                      {c.phone && ` · ${c.phone}`}
                    </p>
                  </div>
                  <Button variant="ghost" className="shrink-0" onClick={() => setResetFor(c)}>
                    Send password reset link
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>

      <Dialog open={inviting} onClose={() => setInviting(false)} title={`Invite someone to ${cafe.business_name}`}>
        <InviteForm
          cafeId={cafe.id}
          onClose={() => setInviting(false)}
          onSent={(email) => {
            setInviting(false)
            setInvited(email)
          }}
        />
      </Dialog>

      <ConfirmDialog
        open={Boolean(resetFor)}
        onClose={() => setResetFor(null)}
        title="Send a password reset link?"
        confirmLabel="Send link"
        onConfirm={async () => {
          await apiPost(`accounts/customers/${cafe.id}/send-password-reset`, { email: resetFor.email })
          setInvited('')
          setResetFor(null)
          setNotice(`Reset link sent to ${resetFor.email}.`)
        }}
      >
        We’ll email {resetFor?.email} a link to choose a new password. It works once and expires in 1 hour. Nobody on your team sees the password.
      </ConfirmDialog>

      <ConfirmDialog
        open={deciding !== null}
        onClose={() => setDeciding(null)}
        title={deciding === 'approve' ? `Approve ${cafe.business_name}?` : `Decline ${cafe.business_name}?`}
        confirmLabel={deciding === 'approve' ? 'Approve' : 'Decline'}
        onConfirm={decide}
        tone={deciding === 'approve' ? 'dark' : 'danger'}
      >
        {deciding === 'approve'
          ? 'They can sign in and order straight away, at your base prices until you put them on a price list or group.'
          : 'They won’t be able to order. We’ll email them to say the application wasn’t approved.'}
      </ConfirmDialog>
    </>
  )
}

function Detail({ label, value, wide }) {
  return (
    <div className={wide ? 'sm:col-span-2' : ''}>
      <dt className="text-sm font-bold text-muted">{label}</dt>
      <dd className="mt-0.5 text-ink">{value}</dd>
    </div>
  )
}

// "51824753556" -> "51 824 753 556"
function formatAbn(abn) {
  return /^\d{11}$/.test(abn) ? abn.replace(/^(\d{2})(\d{3})(\d{3})(\d{3})$/, '$1 $2 $3 $4') : abn
}

function EditDetails({ cafe, activities, onCancel, onSaved }) {
  const [form, setForm] = useState(() => ({
    ...Object.fromEntries(DETAIL_KEYS.map((k) => [k, cafe[k] ?? ''])),
    activity: cafe.activity ? String(cafe.activity) : '',
  }))
  const [state, setState] = useState({ busy: false, error: null })

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null })
    try {
      onSaved(await apiPatch(`accounts/customers/${cafe.id}`, { ...form, activity: form.activity ? Number(form.activity) : null }))
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  const fields = state.error?.fieldErrors?.() || {}
  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      {state.error && !Object.keys(fields).length && <ErrorAlert error={state.error} />}
      {Object.keys(fields).length > 0 && <Alert>Check the highlighted fields.</Alert>}
      <BusinessFields form={form} setForm={setForm} errors={fields} activities={activities} />
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" busy={state.busy}>
          Save details
        </Button>
      </div>
    </form>
  )
}

// Pause ordering: the customer can still sign in and see prices, but can't order.
function OrderingHold({ cafe, onChange }) {
  const [open, setOpen] = useState(false)
  return (
    <Section
      title="Ordering"
      intro={
        cafe.ordering_paused
          ? 'Paused. The customer can sign in and see products and prices, but can’t place orders. They see a message asking them to contact you.'
          : 'This customer can order. Pause it to stop new orders without declining the customer, e.g. while an invoice is overdue.'
      }
      actions={
        cafe.ordering_paused ? (
          <Button onClick={() => setOpen(true)}>Resume ordering</Button>
        ) : (
          <Button variant="outline" onClick={() => setOpen(true)}>
            Pause ordering
          </Button>
        )
      }
    >
      {cafe.ordering_paused && cafe.ordering_paused_note && (
        <p className="text-[15px] text-body">
          <span className="font-bold text-ink">
            {cafe.ordering_paused_by ? `Note from ${cafe.ordering_paused_by}` : 'Note'}
            {cafe.ordering_paused_at && <span className="font-normal text-muted"> · {auDateTime(cafe.ordering_paused_at)}</span>}:
          </span>{' '}
          {cafe.ordering_paused_note}
        </p>
      )}
      <Dialog open={open} onClose={() => setOpen(false)} title={cafe.ordering_paused ? 'Resume ordering?' : `Pause ordering for ${cafe.business_name}?`}>
        <HoldForm cafe={cafe} onClose={() => setOpen(false)} onSaved={(saved) => { onChange(saved); setOpen(false) }} />
      </Dialog>
    </Section>
  )
}

function HoldForm({ cafe, onClose, onSaved }) {
  const pausing = !cafe.ordering_paused
  const [note, setNote] = useState('')
  const [state, setState] = useState({ busy: false, error: null })

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null })
    try {
      onSaved(await apiPost(`accounts/customers/${cafe.id}/ordering-hold`, { paused: pausing, note }))
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <p className="text-[15px] text-body">
        {pausing
          ? 'They can still sign in and browse. Orders already placed aren’t changed.'
          : 'They can place orders again straight away.'}
      </p>
      {state.error && <ErrorAlert error={state.error} />}
      {pausing && (
        <TextAreaField
          label="Note for your team"
          hint="Optional. The customer doesn’t see this."
          maxLength={300}
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
      )}
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" variant={pausing ? 'dark' : 'primary'} busy={state.busy}>
          {pausing ? 'Pause ordering' : 'Resume ordering'}
        </Button>
      </div>
    </form>
  )
}

// Which privacy groups the customer is in (they decide which restricted products it sees).
function PrivacyGroups({ cafeId }) {
  const groups = useApi('catalog/privacy-groups')
  const mine = useApi(`catalog/customers/${cafeId}/privacy-groups`)
  return (
    <Section
      title="Privacy groups"
      intro="Products restricted to privacy groups are only shown to customers in one of those groups. Everything else is shown to every customer."
      actions={
        <Link to="/admin/privacy-groups" className="inline-flex min-h-11 items-center text-sm font-bold text-primary hover:underline">
          Manage groups
        </Link>
      }
    >
      {(groups.status === 'loading' || mine.status === 'loading') && <Loading />}
      {groups.status === 'error' && <ErrorAlert error={groups.error} />}
      {mine.status === 'error' && <ErrorAlert error={mine.error} />}
      {groups.status === 'ready' && mine.status === 'ready' &&
        (groups.data.length === 0 ? (
          <p className="text-[15px] text-muted">You haven’t made any privacy groups, so this customer sees every product.</p>
        ) : (
          <PrivacyForm key={mine.data.privacy_groups.join(',')} cafeId={cafeId} groups={groups.data} selected={mine.data.privacy_groups} onSaved={mine.setData} />
        ))}
    </Section>
  )
}

function PrivacyForm({ cafeId, groups, selected, onSaved }) {
  const [chosen, setChosen] = useState(() => new Set(selected))
  const [state, setState] = useState({ busy: false, error: null })
  const dirty = chosen.size !== selected.length || selected.some((id) => !chosen.has(id))

  function toggle(id) {
    const next = new Set(chosen)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    setChosen(next)
  }

  async function save() {
    setState({ busy: true, error: null })
    try {
      onSaved(await apiPut(`catalog/customers/${cafeId}/privacy-groups`, { privacy_groups: [...chosen] }))
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  return (
    <div className="flex flex-col gap-4">
      {state.error && <ErrorAlert error={state.error} />}
      <div className="grid gap-3 sm:grid-cols-2">
        {groups.map((g) => (
          <CheckboxField
            key={g.id}
            label={g.name}
            hint={`${g.product_count} restricted ${g.product_count === 1 ? 'product' : 'products'}`}
            checked={chosen.has(g.id)}
            onChange={() => toggle(g.id)}
          />
        ))}
      </div>
      <div className="flex justify-end">
        <Button onClick={save} busy={state.busy} disabled={!dirty}>
          Save privacy groups
        </Button>
      </div>
    </div>
  )
}

function InviteForm({ cafeId, onClose, onSent }) {
  const [form, setForm] = useState({ full_name: '', email: '' })
  const [state, setState] = useState({ busy: false, error: null })

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null })
    try {
      const invitation = await apiPost(`accounts/customers/${cafeId}/invite`, form)
      onSent(invitation.email)
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  const fields = state.error?.fieldErrors?.() || {}
  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <p className="text-[15px] text-body">For example a manager or a second chef. They get an email to set a password and can order for this customer.</p>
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
