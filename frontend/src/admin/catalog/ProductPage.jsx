import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { apiPatch, apiPost } from '../../shared/api'
import Alert from '../../shared/components/Alert'
import Button from '../../shared/components/Button'
import Field from '../../shared/components/Field'
import { Badge, Card, CheckboxField, ConfirmDialog, Dialog, Loading, PageHeader, Section, SelectField } from '../../shared/components/ui'
import { categoryOptions as treeOptions, inTreeOrder } from '../../shared/categories'
import { cutoffText, money, packText } from '../../shared/format'
import ImageUpload from '../../shared/components/ImageUpload'
import useApi from '../../shared/useApi'
import { ErrorAlert } from '../pricing/shared'
import RichTextField from '../richtext/RichTextField'
import { CUTOFF_SOURCE, nestedErrors, variantForm, variantPayload } from './helpers'
import VariantFields from './VariantFields'

// /admin/products/new and /admin/products/:id share the lookups: categories, suppliers and
// the default cutoff (to explain what a size falls back to).
export default function ProductPage() {
  const { id } = useParams()
  const categories = useApi('catalog/categories')
  const suppliers = useApi('catalog/suppliers')
  const ordering = useApi('tenant-settings/ordering')
  const privacy = useApi('catalog/privacy-groups')
  const lookups = [categories, suppliers, ordering, privacy]
  const failed = lookups.find((r) => r.status === 'error')

  if (failed) return <ErrorAlert error={failed.error} />
  if (!lookups.every((r) => r.status === 'ready')) return <Loading />
  const refs = { categories: categories.data, suppliers: suppliers.data, ordering: ordering.data, privacyGroups: privacy.data }
  return id ? <ExistingProduct key={id} id={id} refs={refs} /> : <NewProduct refs={refs} />
}

function BackLink() {
  return (
    <Link to="/admin/products" className="inline-flex min-h-11 items-center text-sm font-bold text-primary hover:underline">
      ← All products
    </Link>
  )
}

// "the Bread category (1 day before at 2:00 pm)" or "your default (...)". A category without
// its own cutoff uses its parent's.
function fallbackFor(refs, categoryId) {
  const byId = new Map(refs.categories.map((c) => [String(c.id), c]))
  for (let c = byId.get(String(categoryId)); c; c = c.parent ? byId.get(String(c.parent)) : null) {
    if (c.cutoff_days_before !== null) {
      return `the ${c.name} category’s cutoff (${cutoffText(c.cutoff_days_before, c.cutoff_time)})`
    }
  }
  const o = refs.ordering
  return `your default cutoff (${cutoffText(o.default_cutoff_days_before, o.default_cutoff_time)})`
}

function productForm(p, refs) {
  return {
    name: p?.name || '',
    description_rich: p?.description_rich || { type: 'doc', content: [] },
    category: p ? String(p.category) : String(refs.categories.find((c) => c.is_active)?.id ?? ''),
    supplier: p?.supplier ? String(p.supplier) : '',
    is_active: p?.is_active ?? true,
    privacy_groups: [...(p?.privacy_groups || [])].sort((a, b) => a - b),
    extra_categories: [...(p?.extra_categories || [])].sort((a, b) => a - b),
  }
}

function productPayload(form) {
  return { ...form, name: form.name.trim(), category: form.category ? Number(form.category) : null, supplier: form.supplier ? Number(form.supplier) : null }
}

function ProductFields({ form, setForm, refs, errors }) {
  const bind = (key) => ({ value: form[key], onChange: (e) => setForm({ ...form, [key]: e.target.value }), error: errors[key] })
  const categoryOptions = treeOptions(refs.categories, { hiddenNote: true })
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <Field label="Product name" className="sm:col-span-2" maxLength={150} {...bind('name')} />
      <RichTextField
        label="Description"
        hint="Optional. Customers see this in the catalogue. Use bold, lists and links for things like ingredients, allergens and storage."
        className="sm:col-span-2"
        placeholder="e.g. Naturally leavened, baked fresh every morning."
        content={form.description_rich}
        error={errors.description_rich}
        onChange={(doc) => setForm((f) => ({ ...f, description_rich: doc }))}
      />
      {categoryOptions.length ? (
        <SelectField label="Category" options={categoryOptions} {...bind('category')} />
      ) : (
        <div>
          <p className="mb-1.5 text-sm font-bold text-ink">Category</p>
          <p className="text-sm text-muted">
            You need a category first.{' '}
            <Link to="/admin/categories" className="font-bold text-primary hover:underline">
              Create one
            </Link>
          </p>
        </div>
      )}
      <SelectField label="Supplier" options={[{ value: '', label: 'None' }, ...refs.suppliers.map((s) => ({ value: String(s.id), label: s.name }))]} {...bind('supplier')} />
      <ExtraCategories
        categories={refs.categories}
        main={Number(form.category)}
        value={form.extra_categories}
        onChange={(ids) => setForm({ ...form, extra_categories: ids })}
        error={errors.extra_categories}
      />
      <CheckboxField
        label="Show to customers"
        hint="Turn off to hide it for now without archiving it."
        className="sm:col-span-2"
        checked={form.is_active}
        onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
      />
      <PrivacyChoice groups={refs.privacyGroups} value={form.privacy_groups} onChange={(ids) => setForm({ ...form, privacy_groups: ids })} />
    </div>
  )
}

// Other categories the product also shows in, e.g. Dietary › Vegan. Its main category (above)
// is what cutoffs and the admin list use.
function ExtraCategories({ categories, main, value, onChange, error }) {
  const tree = inTreeOrder(categories)
  const byId = new Map(tree.map((c) => [c.id, c]))
  const chosen = value.filter((id) => id !== main && byId.has(id))
  const options = tree.filter((c) => c.id !== main && !chosen.includes(c.id))
  return (
    <div className="sm:col-span-2">
      <p className="text-sm font-bold text-ink">Also show in</p>
      <p className="text-sm text-muted">Optional. Other categories customers can find it in, e.g. Gluten free or Best sellers.</p>
      {chosen.length > 0 && (
        <ul className="mt-2 flex flex-wrap gap-2">
          {chosen.map((id) => (
            <li key={id} className="inline-flex items-center gap-1 rounded-full bg-tint py-1 pl-3 pr-1 text-sm font-bold text-primary">
              {byId.get(id).path}
              <button
                type="button"
                onClick={() => onChange(chosen.filter((x) => x !== id))}
                aria-label={`Remove ${byId.get(id).path}`}
                className="inline-flex size-8 items-center justify-center rounded-full hover:bg-primary/10"
              >
                <span aria-hidden="true">×</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {options.length > 0 && (
        <SelectField
          label="Add a category"
          hideLabel
          className="mt-2 sm:max-w-md"
          value=""
          onChange={(e) => e.target.value && onChange([...chosen, Number(e.target.value)].sort((a, b) => a - b))}
          options={[{ value: '', label: 'Add a category…' }, ...options.map((c) => ({ value: String(c.id), label: c.path }))]}
        />
      )}
      {error && <p className="mt-1.5 text-sm font-semibold text-danger">{error}</p>}
    </div>
  )
}

// None ticked = every customer. Ticked = only customers in at least one of the ticked groups.
function PrivacyChoice({ groups, value, onChange }) {
  const restricted = value.length > 0
  return (
    <fieldset className="rounded-xl border border-line p-4 sm:col-span-2">
      <legend className="px-1 text-sm font-bold text-ink">Who can see it</legend>
      <p className={`text-sm ${restricted ? 'font-semibold text-warning' : 'text-muted'}`}>
        {restricted ? 'Only customers in one of the ticked privacy groups.' : 'Every customer. Tick privacy groups to show it only to customers in them.'}
      </p>
      {groups.length === 0 ? (
        <p className="mt-2 text-sm text-muted">
          No privacy groups yet.{' '}
          <Link to="/admin/privacy-groups" className="font-bold text-primary hover:underline">
            Create one
          </Link>{' '}
          if some products are only for certain customers.
        </p>
      ) : (
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {groups.map((g) => (
            <CheckboxField
              key={g.id}
              label={g.name}
              hint={`${g.customer_ids.length} ${g.customer_ids.length === 1 ? 'customer' : 'customers'}`}
              checked={value.includes(g.id)}
              onChange={(e) => onChange((e.target.checked ? [...value, g.id] : value.filter((id) => id !== g.id)).sort((a, b) => a - b))}
            />
          ))}
        </div>
      )}
    </fieldset>
  )
}

// --- New product: details and at least one size, saved together --------------------------------

function NewProduct({ refs }) {
  const navigate = useNavigate()
  const [form, setForm] = useState(() => productForm(null, refs))
  const [variants, setVariants] = useState(() => [variantForm(null)])
  const [state, setState] = useState({ busy: false, error: null })
  const fallback = fallbackFor(refs, form.category)

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null })
    try {
      const product = await apiPost('catalog/products', { ...productPayload(form), variants: variants.map(variantPayload) })
      navigate(`/admin/products/${product.id}`, { replace: true })
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  const fields = state.error?.fieldErrors?.() || {}
  const variantErrors = nestedErrors(state.error, 'variants')
  const hasFieldErrors = Object.keys(fields).length > 0 || variantErrors.some((e) => Object.keys(e).length)
  const gstMissing = variants.some((v) => v.gst_applicable === null)

  return (
    <>
      <BackLink />
      <PageHeader eyebrow="Catalogue" title="New product" intro="Add the product and its sizes. Each size has its own SKU and price, e.g. a sourdough as an 800g loaf and a 1.2kg loaf." />
      <form onSubmit={submit} noValidate className="mt-8 flex flex-col gap-6">
        {state.error && !hasFieldErrors && <ErrorAlert error={state.error} />}
        {hasFieldErrors && <Alert>Check the highlighted fields.</Alert>}
        <Section title="Product">
          <ProductFields form={form} setForm={setForm} refs={refs} errors={fields} />
        </Section>
        {variants.map((v, i) => (
          <Section
            key={i}
            title={variants.length > 1 ? `Size ${i + 1}` : 'Size'}
            actions={
              variants.length > 1 && (
                <Button variant="ghost" onClick={() => setVariants(variants.filter((_, j) => j !== i))}>
                  Remove size
                </Button>
              )
            }
          >
            <VariantFields
              value={v}
              onChange={(next) => setVariants(variants.map((old, j) => (j === i ? next : old)))}
              errors={variantErrors[i]}
              fallbackText={fallback}
            />
          </Section>
        ))}
        {typeof fields.variants === 'string' && <Alert>{fields.variants}</Alert>}
        <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-between">
          <Button variant="outline" onClick={() => setVariants([...variants, variantForm(null)])}>
            Add another size
          </Button>
          <div className="flex flex-col items-stretch gap-2 sm:items-end">
            <Button type="submit" busy={state.busy} disabled={!form.name.trim() || !form.category || gstMissing}>
              Create product
            </Button>
            {gstMissing && <p className="text-sm text-muted">Choose GST for every size first.</p>}
          </div>
        </div>
      </form>
    </>
  )
}

// --- Existing product -----------------------------------------------------------------------------

function ExistingProduct({ id, refs }) {
  const product = useApi(`catalog/products/${id}`)
  if (product.status === 'loading') return <Loading />
  if (product.status === 'error') {
    return (
      <>
        <BackLink />
        <div className="mt-4">
          <ErrorAlert error={product.error} />
        </div>
      </>
    )
  }
  return <ProductEditor product={product.data} setProduct={product.setData} reload={product.reload} refs={refs} />
}

function ProductEditor({ product, setProduct, reload, refs }) {
  const [editingVariant, setEditingVariant] = useState(null) // null | 'new' | variant
  const [confirm, setConfirm] = useState(null) // {kind, variant?}
  const archived = Boolean(product.archived_at)
  const fallback = fallbackFor(refs, product.category)
  const sizes = [...product.variants].sort((a, b) => Boolean(a.archived_at) - Boolean(b.archived_at) || a.sort_order - b.sort_order)

  async function runConfirm() {
    const { kind, variant } = confirm
    if (kind === 'archive' || kind === 'restore') {
      setProduct(await apiPost(`catalog/products/${product.id}/${kind}`))
    } else {
      await apiPost(`catalog/variants/${variant.id}/${kind === 'archiveVariant' ? 'archive' : 'restore'}`)
      reload()
    }
    setConfirm(null)
  }

  return (
    <>
      <BackLink />
      <PageHeader
        eyebrow="Product"
        title={product.name}
        intro={
          archived ? (
            <Badge tone="dark">Archived</Badge>
          ) : product.is_active ? (
            product.privacy_groups.length ? <Badge tone="brand">Only some customers see this</Badge> : 'In the customer catalogue.'
          ) : (
            <Badge>Hidden from customers</Badge>
          )
        }
      />

      <div className="mt-8 flex flex-col gap-6">
        {archived && (
          <Alert tone="warning">
            This product is archived: customers can’t see or order it. Restore it to sell it again.
          </Alert>
        )}

        <Section title="Product details">
          <DetailsForm key={product.archived_at || 'live'} product={product} refs={refs} onSaved={setProduct} />
        </Section>

        <Section title="Photo" intro="Shown to customers in the catalogue.">
          <ImageUpload
            path={`catalog/products/${product.id}/image`}
            url={product.photo_url}
            label={`Photo of ${product.name}`}
            maxMb={5}
            hint="JPG, PNG or WebP, up to 5 MB. A clear photo on a plain background works best."
            onChange={setProduct}
          />
        </Section>

        <Section
          title="Sizes"
          intro="Each size has its own SKU, base price, GST and (optionally) its own order cutoff."
          actions={!archived && <Button variant="outline" onClick={() => setEditingVariant('new')}>Add a size</Button>}
        >
          <Card className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-[15px]">
              <caption className="sr-only">Sizes of {product.name}</caption>
              <thead>
                <tr className="border-b border-line text-xs font-semibold text-muted">
                  <th scope="col" className="px-4 py-3 font-semibold">Size</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Pack</th>
                  <th scope="col" className="px-3 py-3 text-right font-semibold">Base price</th>
                  <th scope="col" className="px-3 py-3 font-semibold">GST</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Cutoff</th>
                  <th scope="col" className="px-4 py-3"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {sizes.map((v) => (
                  <tr key={v.id} className={`border-b border-line/70 last:border-0 ${v.archived_at ? 'text-muted' : ''}`}>
                    <td className="px-4 py-3">
                      <span className={`font-bold ${v.archived_at ? '' : 'text-ink'}`}>{v.name}</span>{' '}
                      {v.archived_at ? <Badge>Archived</Badge> : !v.is_active && <Badge>Hidden</Badge>}
                      <span className="block text-sm text-muted">{v.sku}</span>
                    </td>
                    <td className="px-3 py-3 text-sm">{packText(v)}</td>
                    <td className="px-3 py-3 text-right tabular-nums">{money(v.base_price)}</td>
                    <td className="px-3 py-3 text-sm">{v.gst_applicable ? 'Yes' : 'GST-free'}</td>
                    <td className="px-3 py-3 text-sm">
                      {cutoffText(v.cutoff.days_before, v.cutoff.time)}
                      <span className="block text-xs text-muted">{CUTOFF_SOURCE[v.cutoff.source]}</span>
                    </td>
                    <td className="px-4 py-2 text-right">
                      <div className="flex justify-end gap-1">
                        {!v.archived_at && !archived && (
                          <Button variant="ghost" onClick={() => setEditingVariant(v)} aria-label={`Edit ${v.name}`}>
                            Edit
                          </Button>
                        )}
                        {!archived &&
                          (v.archived_at ? (
                            <Button variant="ghost" onClick={() => setConfirm({ kind: 'restoreVariant', variant: v })} aria-label={`Restore ${v.name}`}>
                              Restore
                            </Button>
                          ) : (
                            <Button variant="ghost" onClick={() => setConfirm({ kind: 'archiveVariant', variant: v })} aria-label={`Archive ${v.name}`}>
                              Archive
                            </Button>
                          ))}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </Section>

        <Section
          title="Options"
          intro="Choices the customer makes when ordering, e.g. Cut: Uncut, Thin, Thick. The price is the same whatever they choose; a size with its own price should be a size above."
        >
          <OptionsForm key={JSON.stringify(product.options)} product={product} disabled={archived} onSaved={setProduct} />
        </Section>

        <Section
          title={archived ? 'Restore product' : 'Archive product'}
          intro={
            archived
              ? 'Puts it back in your catalogue. Counts towards your plan’s product limit.'
              : 'Removes it from the customer catalogue. Past orders keep it, and you can restore it later.'
          }
          actions={
            <Button variant={archived ? 'primary' : 'outline'} onClick={() => setConfirm({ kind: archived ? 'restore' : 'archive' })}>
              {archived ? 'Restore product' : 'Archive product'}
            </Button>
          }
        />
      </div>

      <Dialog open={Boolean(editingVariant)} onClose={() => setEditingVariant(null)} title={editingVariant === 'new' ? 'Add a size' : 'Edit size'} wide>
        <VariantForm
          productId={product.id}
          variant={editingVariant === 'new' ? null : editingVariant}
          fallback={fallback}
          onClose={() => setEditingVariant(null)}
          onSaved={() => {
            setEditingVariant(null)
            reload()
          }}
        />
      </Dialog>

      <ConfirmDialog
        open={Boolean(confirm)}
        onClose={() => setConfirm(null)}
        title={confirmTitle(confirm, product)}
        confirmLabel={confirm?.kind.startsWith('restore') ? 'Restore' : 'Archive'}
        tone={confirm?.kind.startsWith('restore') ? 'dark' : 'danger'}
        onConfirm={runConfirm}
      >
        {confirm?.kind === 'archive' && 'Customers won’t see it any more. Orders already placed aren’t changed.'}
        {confirm?.kind === 'restore' && 'It goes back into the customer catalogue, with the sizes it had.'}
        {confirm?.kind === 'archiveVariant' && 'Customers won’t be able to order this size. Its SKU stays reserved so it can be restored.'}
        {confirm?.kind === 'restoreVariant' && 'Customers can order this size again.'}
      </ConfirmDialog>
    </>
  )
}

function confirmTitle(confirm, product) {
  if (!confirm) return ''
  if (confirm.kind === 'archive') return `Archive ${product.name}?`
  if (confirm.kind === 'restore') return `Restore ${product.name}?`
  return `${confirm.kind === 'archiveVariant' ? 'Archive' : 'Restore'} ${confirm.variant.name}?`
}

const MAX_OPTIONS = 3

// Each option is typed as a name and its choices separated by commas ("Uncut, Thin 14mm").
function OptionsForm({ product, disabled, onSaved }) {
  const initial = (product.options || []).map((o) => ({ name: o.name, choices: o.choices.join(', ') }))
  const [rows, setRows] = useState(initial)
  const [state, setState] = useState({ busy: false, error: null, saved: false })
  const dirty = JSON.stringify(rows) !== JSON.stringify(initial)
  const payload = rows.map((r) => ({ name: r.name.trim(), choices: r.choices.split(',').map((c) => c.trim()).filter(Boolean) }))
  const rowProblem = (p) => (!p.name ? 'Give the option a name.' : p.choices.length < 2 ? 'List at least 2 choices, separated by commas.' : null)
  const valid = payload.every((p) => !rowProblem(p))

  function change(i, field, value) {
    setRows((current) => current.map((r, j) => (j === i ? { ...r, [field]: value } : r)))
  }

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null, saved: false })
    try {
      onSaved(await apiPatch(`catalog/products/${product.id}`, { options: payload }))
    } catch (error) {
      setState({ busy: false, error, saved: false })
    }
  }

  const serverError = state.error?.fieldErrors?.().options
  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      {state.error && !serverError && <ErrorAlert error={state.error} />}
      {serverError && <Alert tone="danger">{[].concat(serverError).join(' ')}</Alert>}
      {rows.length === 0 && <p className="text-[15px] text-muted">No options: customers just pick a size and a quantity.</p>}
      {rows.map((row, i) => (
        <div key={i} className="grid gap-3 rounded-xl border border-line p-4 sm:grid-cols-[200px_minmax(0,1fr)_auto] sm:items-start">
          <Field label="Option" placeholder="Cut" maxLength={40} disabled={disabled} value={row.name} onChange={(e) => change(i, 'name', e.target.value)} />
          <Field
            label="Choices"
            hint="Separate with commas."
            placeholder="Uncut, Thin 14mm, Thick 20mm"
            disabled={disabled}
            value={row.choices}
            onChange={(e) => change(i, 'choices', e.target.value)}
            error={(row.name || row.choices) && rowProblem(payload[i]) ? rowProblem(payload[i]) : undefined}
          />
          {!disabled && (
            <Button variant="ghost" className="sm:mt-7" onClick={() => setRows((current) => current.filter((_, j) => j !== i))} aria-label={`Remove option ${row.name || i + 1}`}>
              Remove
            </Button>
          )}
        </div>
      ))}
      {product.options?.length > 0 && dirty && (
        <Alert tone="info">Orders already placed keep their choice. A regular order using a choice you remove will leave this product out, and the customer is emailed.</Alert>
      )}
      {!disabled && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Button variant="outline" disabled={rows.length >= MAX_OPTIONS} onClick={() => setRows((current) => [...current, { name: '', choices: '' }])}>
            Add an option
          </Button>
          <Button type="submit" busy={state.busy} disabled={!dirty || !valid}>
            Save options
          </Button>
        </div>
      )}
    </form>
  )
}

function DetailsForm({ product, refs, onSaved }) {
  const [form, setForm] = useState(() => productForm(product, refs))
  const [state, setState] = useState({ busy: false, error: null, saved: false })
  const dirty = JSON.stringify(form) !== JSON.stringify(productForm(product, refs))

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null, saved: false })
    try {
      const saved = await apiPatch(`catalog/products/${product.id}`, productPayload(form))
      onSaved(saved)
      setForm(productForm(saved, refs))
      setState({ busy: false, error: null, saved: true })
    } catch (error) {
      setState({ busy: false, error, saved: false })
    }
  }

  const fields = state.error?.fieldErrors?.() || {}
  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      {state.error && !Object.keys(fields).length && <ErrorAlert error={state.error} />}
      <ProductFields form={form} setForm={setForm} refs={refs} errors={fields} />
      <div className="flex items-center justify-end gap-3">
        {state.saved && !dirty && (
          <p className="text-sm font-semibold text-success" role="status">
            Saved
          </p>
        )}
        <Button type="submit" busy={state.busy} disabled={!dirty || !form.name.trim()}>
          Save details
        </Button>
      </div>
    </form>
  )
}

function VariantForm({ productId, variant, fallback, onClose, onSaved }) {
  const [form, setForm] = useState(() => variantForm(variant))
  const [state, setState] = useState({ busy: false, error: null })

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null })
    try {
      if (variant) await apiPatch(`catalog/variants/${variant.id}`, variantPayload(form))
      else await apiPost(`catalog/products/${productId}/variants`, variantPayload(form))
      onSaved()
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  const fields = state.error?.fieldErrors?.() || {}
  return (
    <form onSubmit={submit} noValidate className="flex max-h-[70vh] flex-col gap-4 overflow-y-auto pr-1">
      {state.error && !Object.keys(fields).length && <ErrorAlert error={state.error} />}
      <VariantFields value={form} onChange={setForm} errors={fields} fallbackText={fallback} showActive={Boolean(variant)} />
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" busy={state.busy} disabled={form.gst_applicable === null}>
          {variant ? 'Save size' : 'Add size'}
        </Button>
      </div>
    </form>
  )
}
