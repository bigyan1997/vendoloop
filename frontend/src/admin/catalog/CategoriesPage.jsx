import { useState } from 'react'
import { apiDelete, apiPatch, apiPost } from '../../shared/api'
import Button from '../../shared/components/Button'
import Field from '../../shared/components/Field'
import { branchIds, inTreeOrder } from '../../shared/categories'
import { Badge, Card, CheckboxField, ConfirmDialog, Dialog, EmptyState, Loading, PageHeader, SelectField } from '../../shared/components/ui'
import { cutoffText } from '../../shared/format'
import useApi from '../../shared/useApi'
import { ErrorAlert } from '../pricing/shared'
import CutoffFields from './CutoffFields'
import { cutoffForm, cutoffPayload } from './helpers'

export default function CategoriesPage() {
  const categories = useApi('catalog/categories')
  const ordering = useApi('tenant-settings/ordering')
  const [editing, setEditing] = useState(null) // null | 'new' | category
  const [deleting, setDeleting] = useState(null) // null | 'empty' | category
  const [tidied, setTidied] = useState(null) // how many empty ones were deleted
  const rows = inTreeOrder(categories.data)
  const fallback = ordering.data
    ? `your default (${cutoffText(ordering.data.default_cutoff_days_before, ordering.data.default_cutoff_time)})`
    : 'your default'

  return (
    <>
      <PageHeader
        eyebrow="Catalogue"
        title="Categories"
        intro="Categories group your products in the customer catalogue, up to three levels, e.g. Breads › Loaves › Sourdough. A category can have its own order cutoff, used by its products (and its subcategories) unless they set their own."
        actions={
          <>
            <Button variant="outline" onClick={() => setDeleting('empty')} disabled={!rows.length}>
              Delete empty categories
            </Button>
            <Button onClick={() => setEditing('new')}>New category</Button>
          </>
        }
      />
      {tidied !== null && (
        <p role="status" className="mt-6 rounded-xl bg-success-bg px-4 py-3 text-sm font-semibold text-success">
          {tidied === 0 ? 'No empty categories to delete.' : `Deleted ${tidied} empty ${tidied === 1 ? 'category' : 'categories'}.`}
        </p>
      )}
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
                {rows.map((c) => (
                  <tr key={c.id} className="border-b border-line/70 last:border-0">
                    <td className="px-5 py-3">
                      <div style={{ paddingLeft: `${c.depth * 1.5}rem` }} className="flex items-center gap-2">
                        {c.depth > 0 && (
                          <span aria-hidden="true" className="text-muted">
                            └
                          </span>
                        )}
                        <span className={c.depth ? 'font-semibold text-ink' : 'font-bold text-ink'}>{c.name}</span>
                        <span className="sr-only">{c.depth > 0 && `(in ${c.path.split(' / ').slice(0, -1).join(' / ')})`}</span>
                        {!c.is_active && <Badge>Hidden from customers</Badge>}
                      </div>
                    </td>
                    <td className="px-3 py-3 text-sm">
                      {c.cutoff_days_before !== null ? (
                        <span className="text-ink">{cutoffText(c.cutoff_days_before, c.cutoff_time)}</span>
                      ) : (
                        <span className="text-muted">Default</span>
                      )}
                    </td>
                    <td className="px-3 py-3 text-right tabular-nums">{c.sort_order}</td>
                    <td className="whitespace-nowrap px-5 py-2 text-right">
                      <Button variant="ghost" onClick={() => setEditing(c)} aria-label={`Edit ${c.path}`}>
                        Edit
                      </Button>
                      <Button variant="ghost" onClick={() => setDeleting(c)} aria-label={`Delete ${c.path}`}>
                        Delete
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
          categories={rows}
          fallback={fallback}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null)
            categories.reload()
          }}
        />
      </Dialog>

      <ConfirmDialog
        open={Boolean(deleting)}
        onClose={() => setDeleting(null)}
        title={deleting === 'empty' ? 'Delete empty categories?' : `Delete ${deleting?.path}?`}
        confirmLabel="Delete"
        tone="danger"
        onConfirm={async () => {
          if (deleting === 'empty') setTidied((await apiPost('catalog/categories/delete-empty')).deleted)
          else await apiDelete(`catalog/categories/${deleting.id}`)
          setDeleting(null)
          categories.reload()
        }}
      >
        {deleting === 'empty'
          ? 'Deletes every category with no products (archived ones count) and no subcategories, e.g. old ones left after re-importing. Categories in use are kept.'
          : 'Only an empty category can be deleted. To hide one that has products, edit it and untick Show to customers.'}
      </ConfirmDialog>
    </>
  )
}

function CategoryForm({ category, categories, fallback, onClose, onSaved }) {
  // A parent can be a top-level or second-level category, never this one or one under it.
  const below = category ? branchIds(categories, category.id) : new Set()
  const parents = categories.filter((c) => c.depth < 2 && !below.has(c.id))
  const [form, setForm] = useState({
    name: category?.name || '',
    parent: category?.parent ? String(category.parent) : '',
    sort_order: String(category?.sort_order ?? 0),
    is_active: category?.is_active ?? true,
  })
  const [cutoff, setCutoff] = useState(() => cutoffForm(category))
  const [state, setState] = useState({ busy: false, error: null })

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null })
    const body = { ...form, parent: form.parent ? Number(form.parent) : null, sort_order: Number(form.sort_order) || 0, ...cutoffPayload(cutoff) }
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
      <SelectField
        label="Inside (e.g. Loaves goes inside Breads)"
        value={form.parent}
        onChange={(e) => setForm({ ...form, parent: e.target.value })}
        options={[{ value: '', label: 'Top level' }, ...parents.map((c) => ({ value: String(c.id), label: c.path }))]}
        error={fields.parent}
      />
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
