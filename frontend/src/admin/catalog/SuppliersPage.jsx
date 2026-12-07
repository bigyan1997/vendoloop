import { useState } from 'react'
import { apiPatch, apiPost } from '../../shared/api'
import Button from '../../shared/components/Button'
import Field from '../../shared/components/Field'
import { Badge, Card, CheckboxField, Dialog, EmptyState, Loading, PageHeader } from '../../shared/components/ui'
import useApi from '../../shared/useApi'
import { ErrorAlert } from '../pricing/shared'

export default function SuppliersPage() {
  const suppliers = useApi('catalog/suppliers')
  const [editing, setEditing] = useState(null)

  return (
    <>
      <PageHeader
        eyebrow="Catalogue"
        title="Suppliers"
        intro="Who makes or supplies each product, e.g. the bakery that bakes your sourdough. A product can have one supplier. Production lists for suppliers come in a later update."
        actions={<Button onClick={() => setEditing('new')}>New supplier</Button>}
      />
      <div className="mt-8">
        {suppliers.status === 'loading' && <Loading>Loading suppliers…</Loading>}
        {suppliers.status === 'error' && <ErrorAlert error={suppliers.error} />}
        {suppliers.status === 'ready' && suppliers.data.length === 0 && (
          <EmptyState title="No suppliers yet" action={<Button onClick={() => setEditing('new')}>Add a supplier</Button>}>
            Optional. Add them if you resell other people’s products and want to know who to order from.
          </EmptyState>
        )}
        {suppliers.status === 'ready' && suppliers.data.length > 0 && (
          <Card className="overflow-x-auto">
            <table className="w-full min-w-[600px] text-left text-[15px]">
              <caption className="sr-only">Suppliers</caption>
              <thead>
                <tr className="border-b border-line text-xs font-semibold text-muted">
                  <th scope="col" className="px-5 py-3 font-semibold">Supplier</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Email</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Phone</th>
                  <th scope="col" className="px-5 py-3"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {suppliers.data.map((s) => (
                  <tr key={s.id} className="border-b border-line/70 last:border-0">
                    <td className="px-5 py-3">
                      <span className="font-bold text-ink">{s.name}</span> {!s.is_active && <Badge>Not in use</Badge>}
                    </td>
                    <td className="px-3 py-3 text-sm">{s.email || <span className="text-muted">None</span>}</td>
                    <td className="px-3 py-3 text-sm">{s.phone || <span className="text-muted">None</span>}</td>
                    <td className="px-5 py-2 text-right">
                      <Button variant="ghost" onClick={() => setEditing(s)} aria-label={`Edit ${s.name}`}>
                        Edit
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )}
      </div>

      <Dialog open={Boolean(editing)} onClose={() => setEditing(null)} title={editing === 'new' ? 'New supplier' : 'Edit supplier'}>
        <SupplierForm
          supplier={editing === 'new' ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null)
            suppliers.reload()
          }}
        />
      </Dialog>
    </>
  )
}

function SupplierForm({ supplier, onClose, onSaved }) {
  const [form, setForm] = useState({
    name: supplier?.name || '',
    email: supplier?.email || '',
    phone: supplier?.phone || '',
    is_active: supplier?.is_active ?? true,
  })
  const [state, setState] = useState({ busy: false, error: null })

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null })
    try {
      if (supplier) await apiPatch(`catalog/suppliers/${supplier.id}`, form)
      else await apiPost('catalog/suppliers', form)
      onSaved()
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  const fields = state.error?.fieldErrors?.() || {}
  const bind = (key) => ({ value: form[key], onChange: (e) => setForm({ ...form, [key]: e.target.value }), error: fields[key] })
  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      {state.error && !Object.keys(fields).length && <ErrorAlert error={state.error} />}
      <Field label="Name" maxLength={120} autoFocus {...bind('name')} />
      <Field label="Email" type="email" hint="Optional. Where production lists will go." maxLength={254} {...bind('email')} />
      <Field label="Phone" type="tel" hint="Optional." maxLength={20} {...bind('phone')} />
      <CheckboxField
        label="In use"
        hint="Turn off for a supplier you no longer use. Its products keep it until you change them."
        checked={form.is_active}
        onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
      />
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" busy={state.busy} disabled={!form.name.trim()}>
          {supplier ? 'Save changes' : 'Add supplier'}
        </Button>
      </div>
    </form>
  )
}
