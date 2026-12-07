import { useState } from 'react'
import { apiDelete, apiPatch, apiPost } from '../../shared/api'
import Button from '../../shared/components/Button'
import Field from '../../shared/components/Field'
import { Card, Dialog, EmptyState, Loading, PageHeader } from '../../shared/components/ui'
import { percent } from '../../shared/format'
import useApi from '../../shared/useApi'
import { ErrorAlert } from './shared'

export default function GroupsPage() {
  const groups = useApi('pricing/groups')
  const [editing, setEditing] = useState(null) // null | 'new' | group
  const [removing, setRemoving] = useState(null)

  return (
    <>
      <PageHeader
        eyebrow="Customers & pricing"
        title="Customer groups"
        intro="A group gives its customers a % off your base prices, e.g. Hotels 8% off. It’s used for any product the customer has no list price or own price for. Discounts don’t stack with price lists."
        actions={<Button onClick={() => setEditing('new')}>New group</Button>}
      />

      <div className="mt-8">
        {groups.status === 'loading' && <Loading>Loading groups…</Loading>}
        {groups.status === 'error' && <ErrorAlert error={groups.error} />}
        {groups.status === 'ready' && groups.data.length === 0 && (
          <EmptyState title="No groups yet" action={<Button onClick={() => setEditing('new')}>Create a group</Button>}>
            Groups are the quickest way to give a whole type of customer a discount, without
            setting prices product by product.
          </EmptyState>
        )}
        {groups.status === 'ready' && groups.data.length > 0 && (
          <Card className="overflow-x-auto">
            <table className="w-full min-w-[560px] text-left text-[15px]">
              <caption className="sr-only">Customer groups</caption>
              <thead>
                <tr className="border-b border-line text-xs font-semibold text-muted">
                  <th scope="col" className="px-5 py-3 font-semibold">Group</th>
                  <th scope="col" className="px-3 py-3 text-right font-semibold">Discount</th>
                  <th scope="col" className="px-3 py-3 text-right font-semibold">Customers</th>
                  <th scope="col" className="px-5 py-3 text-right font-semibold">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {groups.data.map((group) => (
                  <tr key={group.id} className="border-b border-line/70 last:border-0">
                    <td className="px-5 py-3 font-bold text-ink">{group.name}</td>
                    <td className="px-3 py-3 text-right">
                      <span className="text-lg font-extrabold tracking-[-0.02em] text-primary">
                        {percent(group.discount_percent)}
                      </span>{' '}
                      <span className="text-sm text-muted">off</span>
                    </td>
                    <td className="px-3 py-3 text-right tabular-nums">{group.customer_count}</td>
                    <td className="px-5 py-2 text-right">
                      <div className="flex justify-end gap-1">
                        <Button variant="ghost" onClick={() => setEditing(group)} aria-label={`Edit ${group.name}`}>
                          Edit
                        </Button>
                        <Button variant="ghost" onClick={() => setRemoving(group)} aria-label={`Delete ${group.name}`}>
                          Delete
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )}
      </div>

      <GroupDialog
        group={editing}
        onClose={() => setEditing(null)}
        onSaved={() => {
          setEditing(null)
          groups.reload()
        }}
      />
      <DeleteDialog
        group={removing}
        onClose={() => setRemoving(null)}
        onDeleted={() => {
          setRemoving(null)
          groups.reload()
        }}
      />
    </>
  )
}

function GroupDialog({ group, onClose, onSaved }) {
  const isNew = group === 'new'
  return (
    <Dialog open={Boolean(group)} onClose={onClose} title={isNew ? 'New customer group' : 'Edit group'}>
      <GroupForm group={isNew ? null : group} onClose={onClose} onSaved={onSaved} />
    </Dialog>
  )
}

// Rendered only while the dialog is open, so it starts fresh each time.
function GroupForm({ group, onClose, onSaved }) {
  const [form, setForm] = useState(
    group ? { name: group.name, discount_percent: String(Number(group.discount_percent)) } : { name: '', discount_percent: '' },
  )
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      if (group) await apiPatch(`pricing/groups/${group.id}`, form)
      else await apiPost('pricing/groups', form)
      onSaved()
    } catch (e) {
      setError(e)
      setBusy(false)
    }
  }

  const fields = error?.fieldErrors() || {}
  return (
    <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
      {error && !fields.name && !fields.discount_percent && <ErrorAlert error={error} />}
      <Field label="Name" hint="e.g. Hotels, Coffee carts" value={form.name} maxLength={80} onChange={(e) => setForm({ ...form, name: e.target.value })} error={fields.name} autoFocus />
      <Field
        label="Discount off base price (%)"
        hint="0 to 100. Decimals are fine, e.g. 7.5"
        inputMode="decimal"
        value={form.discount_percent}
        onChange={(e) => setForm({ ...form, discount_percent: e.target.value })}
        error={fields.discount_percent}
      />
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" busy={busy} disabled={!form.name.trim() || form.discount_percent === ''}>
          {group ? 'Save changes' : 'Create group'}
        </Button>
      </div>
    </form>
  )
}

function DeleteDialog({ group, onClose, onDeleted }) {
  return (
    <Dialog open={Boolean(group)} onClose={onClose} title={group ? `Delete ${group.name}?` : ''}>
      {group && <DeleteConfirm group={group} onClose={onClose} onDeleted={onDeleted} />}
    </Dialog>
  )
}

function DeleteConfirm({ group, onClose, onDeleted }) {
  const [state, setState] = useState({ busy: false, error: null })
  const inUse = group.customer_count > 0

  async function remove() {
    setState({ busy: true, error: null })
    try {
      await apiDelete(`pricing/groups/${group.id}`)
      onDeleted()
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  return (
    <>
      <p className="text-[15px] text-body">
        {inUse
          ? `${group.customer_count} ${group.customer_count === 1 ? 'customer is' : 'customers are'} in this group. Move them to another group (or none) on Customer prices first.`
          : 'No customers are in this group, so nobody’s prices change.'}
      </p>
      {state.error && (
        <div className="mt-4">
          <ErrorAlert error={state.error} />
        </div>
      )}
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          {inUse ? 'Close' : 'Cancel'}
        </Button>
        {!inUse && (
          <Button variant="dark" busy={state.busy} onClick={remove}>
            Delete group
          </Button>
        )}
      </div>
    </>
  )
}
