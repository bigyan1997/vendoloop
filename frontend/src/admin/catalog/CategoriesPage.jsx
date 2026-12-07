import { useState } from 'react'
import { apiPatch, apiPost } from '../../shared/api'
import Button from '../../shared/components/Button'
import Field from '../../shared/components/Field'
import { Badge, Card, CheckboxField, Dialog, EmptyState, Loading, PageHeader } from '../../shared/components/ui'
import { cutoffText } from '../../shared/format'
import useApi from '../../shared/useApi'
import { ErrorAlert } from '../pricing/shared'
import CutoffFields from './CutoffFields'
import { cutoffForm, cutoffPayload } from './helpers'

export default function CategoriesPage() {
  const categories = useApi('catalog/categories')
  const ordering = useApi('tenant-settings/ordering')
  const [editing, setEditing] = useState(null) // null | 'new' | category
  const fallback = ordering.data
    ? `your default (${cutoffText(ordering.data.default_cutoff_days_before, ordering.data.default_cutoff_time)})`
    : 'your default'

  return (
    <>
      <PageHeader
        eyebrow="Catalogue"
        title="Categories"
        intro="Categories group your products in the customer catalogue, e.g. Bread, Pastries, Dairy. A category can have its own order cutoff, used by its products unless a product sets its own."
        actions={<Button onClick={() => setEditing('new')}>New category</Button>}
      />
      <div className="mt-8">
        {categories.status === 'loading' && <Loading>Loading categories…</Loading>}
        {categories.status === 'error' && <ErrorAlert error={categories.error} />}
        {categories.status === 'ready' && categories.data.length === 0 && (
          <EmptyState title="No categories yet" action={<Button onClick={() => setEditing('new')}>Create a category</Button>}>
            Every product sits in one category. Importing a CSV creates any categories it names.
          </EmptyState>
        )}
        {categories.status === 'ready' && categories.data.length > 0 && (
          <Card className="overflow-x-auto">
            <table className="w-full min-w-[600px] text-left text-[15px]">
              <caption className="sr-only">Categories</caption>
              <thead>
                <tr className="border-b border-line text-xs font-semibold text-muted">
                  <th scope="col" className="px-5 py-3 font-semibold">Category</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Order cutoff</th>
                  <th scope="col" className="px-3 py-3 text-right font-semibold">Order</th>
                  <th scope="col" className="px-5 py-3"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {categories.data.map((c) => (
                  <tr key={c.id} className="border-b border-line/70 last:border-0">
                    <td className="px-5 py-3">
                      <span className="font-bold text-ink">{c.name}</span>{' '}
                      {!c.is_active && <Badge>Hidden from customers</Badge>}
                    </td>
                    <td className="px-3 py-3 text-sm">
                      {c.cutoff_days_before !== null ? (
                        <span className="text-ink">{cutoffText(c.cutoff_days_before, c.cutoff_time)}</span>
                      ) : (
                        <span className="text-muted">Default</span>
                      )}
                    </td>
                    <td className="px-3 py-3 text-right tabular-nums">{c.sort_order}</td>
                    <td className="px-5 py-2 text-right">
                      <Button variant="ghost" onClick={() => setEditing(c)} aria-label={`Edit ${c.name}`}>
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

      <Dialog open={Boolean(editing)} onClose={() => setEditing(null)} title={editing === 'new' ? 'New category' : 'Edit category'}>
        <CategoryForm
          category={editing === 'new' ? null : editing}
          fallback={fallback}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null)
            categories.reload()
          }}
        />
      </Dialog>
    </>
  )
}

function CategoryForm({ category, fallback, onClose, onSaved }) {
  const [form, setForm] = useState({
    name: category?.name || '',
    sort_order: String(category?.sort_order ?? 0),
    is_active: category?.is_active ?? true,
  })
  const [cutoff, setCutoff] = useState(() => cutoffForm(category))
  const [state, setState] = useState({ busy: false, error: null })

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null })
    const body = { ...form, sort_order: Number(form.sort_order) || 0, ...cutoffPayload(cutoff) }
    try {
      if (category) await apiPatch(`catalog/categories/${category.id}`, body)
      else await apiPost('catalog/categories', body)
      onSaved()
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  const fields = state.error?.fieldErrors?.() || {}
  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      {state.error && !Object.keys(fields).length && <ErrorAlert error={state.error} />}
      <Field label="Name" maxLength={80} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} error={fields.name} autoFocus />
      <Field
        label="Position in the catalogue"
        hint="Lower numbers show first."
        type="number"
        min={0}
        inputMode="numeric"
        value={form.sort_order}
        onChange={(e) => setForm({ ...form, sort_order: e.target.value })}
        error={fields.sort_order}
      />
      <CheckboxField
        label="Show to customers"
        hint="Turn off to hide every product in it, e.g. out of season."
        checked={form.is_active}
        onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
      />
      <CutoffFields value={cutoff} onChange={setCutoff} fallbackText={fallback} errors={fields} />
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" busy={state.busy} disabled={!form.name.trim()}>
          {category ? 'Save changes' : 'Create category'}
        </Button>
      </div>
    </form>
  )
}
