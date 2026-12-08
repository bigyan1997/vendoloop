import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router'
import { apiPatch, apiPost } from '../../shared/api'
import { branchIds, categoryOptions } from '../../shared/categories'
import CsvImportDialog from '../../shared/components/CsvImportDialog'
import Alert from '../../shared/components/Alert'
import Button from '../../shared/components/Button'
import Field from '../../shared/components/Field'
import {
  Badge,
  Card,
  Dialog,
  EmptyState,
  Loading,
  PageHeader,
  SearchInput,
  SelectField,
  Toggle,
} from '../../shared/components/ui'
import { countLine, money, packText, parsePrice, plural } from '../../shared/format'
import useApi from '../../shared/useApi'
import { matchesSearch, useVariants, versusBase } from './helpers'
import { ErrorAlert } from './shared'

const PAGE_SIZE = 150

// API items [{variant, min_qty, price}] -> {variantId: {base: "4.50" | "", extra: [{min_qty, price}]}}
// `base` is the 1+ price typed in the table; `extra` are the bigger-order breaks (2+).
function toRows(items) {
  const rows = {}
  for (const item of items) {
    const row = (rows[item.variant] ??= { base: '', extra: [] })
    if (item.min_qty === 1) row.base = item.price
    else row.extra.push({ min_qty: item.min_qty, price: item.price })
  }
  return rows
}

const EMPTY_ROW = { base: '', extra: [] }

function rowBreaks(row) {
  const breaks = row.extra.map((b) => ({ min_qty: Number(b.min_qty), price: parsePrice(b.price) }))
  if (row.base.trim()) breaks.unshift({ min_qty: 1, price: parsePrice(row.base) })
  return breaks.sort((a, b) => a.min_qty - b.min_qty)
}

const sameBreaks = (a, b) => JSON.stringify(rowBreaks(a)) === JSON.stringify(rowBreaks(b))

export default function PriceListPage() {
  const { id } = useParams()
  const list = useApi(`pricing/price-lists/${id}`)
  const items = useApi(`pricing/price-lists/${id}/items`)
  const catalog = useVariants()

  if ([list.status, items.status, catalog.status].includes('error')) {
    return <ErrorAlert error={list.error || items.error || catalog.error} />
  }
  if (list.status !== 'ready' || items.status !== 'ready' || catalog.status !== 'ready') {
    return <Loading>Loading price list…</Loading>
  }
  return <Editor list={list} items={items} catalog={catalog} />
}

function Editor({ list, items, catalog }) {
  const info = list.data
  const readOnly = Boolean(info.archived_at)
  const saved = useMemo(() => toRows(items.data), [items.data])
  const [edits, setEdits] = useState({})
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('all')
  const [show, setShow] = useState('all')
  const [limit, setLimit] = useState(PAGE_SIZE)
  const [breaksFor, setBreaksFor] = useState(null)
  const [dialog, setDialog] = useState(null) // 'rename' | 'archive' | 'import'
  const [saveState, setSaveState] = useState({ busy: false, error: null, message: '' })

  const rowOf = (variantId) => edits[variantId] ?? saved[variantId] ?? EMPTY_ROW
  const changedIds = Object.keys(edits).filter((vid) => !sameBreaks(edits[vid], saved[vid] ?? EMPTY_ROW))
  const invalid = changedIds.some((vid) => edits[vid].base.trim() && !parsePrice(edits[vid].base))
  const dirty = changedIds.length > 0

  // Don't lose typed prices by closing the tab.
  useEffect(() => {
    if (!dirty) return
    const warn = (e) => e.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  const visible = useMemo(() => {
    const term = search.trim()
    const branch = category === 'all' ? null : branchIds(catalog.categories, category) // with subcategories
    return catalog.variants.filter((v) => {
      if (branch && !branch.has(v.category)) return false
      if (!matchesSearch(v, term)) return false
      const priced = rowBreaks(edits[v.id] ?? saved[v.id] ?? EMPTY_ROW).length > 0
      if (show === 'priced' && !priced) return false
      if (show === 'unpriced' && priced) return false
      return true
    })
  }, [catalog.variants, catalog.categories, search, category, show, edits, saved])

  function setRow(variantId, update) {
    setSaveState((s) => ({ ...s, message: '' }))
    setEdits((all) => ({ ...all, [variantId]: { ...rowOf(variantId), ...update } }))
  }

  async function save() {
    setSaveState({ busy: true, error: null, message: '' })
    try {
      const variants = changedIds.map((vid) => ({ variant: Number(vid), breaks: rowBreaks(edits[vid]) }))
      const result = await apiPost(`pricing/price-lists/${info.id}/items`, { variants })
      items.reload()
      list.reload()
      setEdits({})
      const n = result.variants_changed
      setSaveState({ busy: false, error: null, message: `Saved. ${n} ${n === 1 ? 'product' : 'products'} updated.` })
    } catch (error) {
      setSaveState({ busy: false, error, message: '' })
    }
  }

  return (
    <div className={dirty ? 'pb-28' : ''}>
      <Link to="/admin/pricing/lists" className="inline-flex min-h-11 items-center text-sm font-bold text-muted hover:text-ink">
        ← All price lists
      </Link>
      <PageHeader
        eyebrow="Price list"
        title={info.name}
        intro={`${info.customer_count} ${info.customer_count === 1 ? 'customer' : 'customers'} on this list · ${info.variant_count} products priced. Prices are ex GST. Leave a price empty to use the customer’s group discount or your base price.`}
        actions={
          readOnly ? (
            <RestoreButton list={list} />
          ) : (
            <>
              <Button variant="outline" onClick={() => setDialog('import')}>
                Import prices
              </Button>
              <Button variant="outline" onClick={() => setDialog('rename')}>
                Rename
              </Button>
              <Button variant="outline" onClick={() => setDialog('archive')}>
                Archive
              </Button>
            </>
          )
        }
      />

      {readOnly && (
        <div className="mt-6">
          <Alert tone="warning">
            This list is archived. Customers still linked to it pay their group discount or your base
            price. Restore it to use or change these prices.
          </Alert>
        </div>
      )}

      <div className="mt-8 flex flex-col gap-3 lg:flex-row lg:items-center">
        <SearchInput
          label="Search products or SKUs"
          className="lg:w-72"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value)
            setLimit(PAGE_SIZE)
          }}
        />
        <SelectField
          label="Category"
          hideLabel
          className="lg:w-56"
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          options={[{ value: 'all', label: 'All categories' }, ...categoryOptions(catalog.categories)]}
        />
        <Toggle
          label="Show"
          value={show}
          onChange={setShow}
          options={[
            { value: 'all', label: 'All' },
            { value: 'priced', label: 'On this list' },
            { value: 'unpriced', label: 'Not on it' },
          ]}
        />
      </div>

      {saveState.message && (
        <div className="mt-4">
          <Alert tone="success">{saveState.message}</Alert>
        </div>
      )}

      <div className="mt-4">
        {catalog.variants.length === 0 ? (
          <EmptyState title="No products to price yet">
            Add products to your catalogue first. Their base prices show up here, ready for this list.
          </EmptyState>
        ) : (
          <Card className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <caption className="sr-only">Prices on {info.name}</caption>
              <thead>
                <tr className="border-b border-line text-xs font-semibold text-muted">
                  <th scope="col" className="px-5 py-3 font-semibold">Product</th>
                  <th scope="col" className="w-28 px-3 py-3 text-right font-semibold">Base price</th>
                  <th scope="col" className="w-52 px-3 py-3 font-semibold">List price</th>
                  <th scope="col" className="w-[30%] px-3 py-3 font-semibold">Bigger orders</th>
                </tr>
              </thead>
              <tbody>
                {visible.slice(0, limit).map((variant) => (
                  <PriceRow
                    key={variant.id}
                    variant={variant}
                    row={rowOf(variant.id)}
                    changed={changedIds.includes(String(variant.id))}
                    readOnly={readOnly}
                    onBase={(base) => setRow(variant.id, { base })}
                    onBreaks={() => setBreaksFor(variant)}
                  />
                ))}
                {visible.length === 0 && (
                  <tr>
                    <td colSpan={4} className="px-5 py-10 text-center text-muted">
                      No products match these filters.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
            {visible.length > limit && (
              <div className="border-t border-line p-4 text-center">
                <Button variant="outline" onClick={() => setLimit((l) => l + PAGE_SIZE)}>
                  Show more ({visible.length - limit} left)
                </Button>
              </div>
            )}
          </Card>
        )}
      </div>

      {dirty && (
        <SaveBar
          count={changedIds.length}
          invalid={invalid}
          state={saveState}
          onDiscard={() => setEdits({})}
          onSave={save}
        />
      )}

      <BreaksDialog
        variant={breaksFor}
        row={breaksFor ? rowOf(breaksFor.id) : EMPTY_ROW}
        onClose={() => setBreaksFor(null)}
        onApply={(extra) => {
          setRow(breaksFor.id, { extra })
          setBreaksFor(null)
        }}
      />
      <RenameDialog open={dialog === 'rename'} list={list} onClose={() => setDialog(null)} />
      <ArchiveDialog open={dialog === 'archive'} list={list} onClose={() => setDialog(null)} />
      <CsvImportDialog
        open={dialog === 'import'}
        onClose={() => setDialog(null)}
        title="Import prices from Excel or CSV"
        intro={
          <p>
            One row per price: <code className="rounded bg-canvas px-1 font-semibold">sku</code>,{' '}
            <code className="rounded bg-canvas px-1 font-semibold">price_ex_gst</code> and, for bigger-order prices,{' '}
            <code className="rounded bg-canvas px-1 font-semibold">min_qty</code>. SKUs in the file get exactly the
            prices in the file; others stay as they are. A blank price takes that SKU off the list.
          </p>
        }
        paths={{
          preview: `pricing/price-lists/${info.id}/import/preview`,
          commit: `pricing/price-lists/${info.id}/import/commit`,
          template: 'pricing/import/template',
        }}
        templateName="vendoloop-price-list-template"
        summarise={(r) =>
          countLine(plural('product', 'products'), [
            [r.variants_added, 'added'],
            [r.variants_updated, 'updated'],
            [r.variants_removed, 'removed'],
            [r.variants_unchanged, 'unchanged'],
          ])
        }
        onImported={() => {
          setEdits({})
          items.reload()
          list.reload()
        }}
      />
    </div>
  )
}

function PriceRow({ variant, row, changed, readOnly, onBase, onBreaks }) {
  const bad = row.base.trim() !== '' && !parsePrice(row.base)
  const diff = bad ? '' : versusBase(parsePrice(row.base), variant.base_price)
  const label = `List price for ${variant.product_name}, ${variant.name}`
  return (
    <tr className={`border-b border-line/70 last:border-0 ${changed ? 'bg-tint/40' : ''}`}>
      <td className="px-5 py-3">
        <p className="font-bold text-ink">
          {variant.product_name} <span className="font-semibold text-body">· {variant.name}</span>
        </p>
        <p className="text-xs text-muted">
          {variant.sku} · {packText(variant)} · {variant.category_name}
        </p>
      </td>
      <td className="px-3 py-3 text-right tabular-nums text-body">{money(variant.base_price)}</td>
      <td className="px-3 py-2">
        <div className="flex items-center gap-2">
          <div className="relative w-32">
            <span aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted">
              $
            </span>
            <input
              type="text"
              inputMode="decimal"
              aria-label={label}
              aria-invalid={bad || undefined}
              placeholder="–"
              value={row.base}
              disabled={readOnly}
              onChange={(e) => onBase(e.target.value)}
              onBlur={() => !bad && row.base.trim() && onBase(parsePrice(row.base))}
              className={`block min-h-11 w-full rounded-[10px] border bg-white pl-7 pr-3 text-right tabular-nums text-[15px] font-semibold text-ink outline-none focus:border-primary focus:ring-2 focus:ring-primary/20 disabled:bg-canvas ${bad ? 'border-danger' : 'border-line'}`}
            />
          </div>
          <span className="w-14 text-xs font-bold text-muted tabular-nums">{diff}</span>
        </div>
        {bad && <p className="mt-1 text-xs font-semibold text-danger">Enter a price like 4.50</p>}
      </td>
      <td className="px-3 py-2">
        <div className="flex flex-wrap items-center gap-1.5">
          {row.extra
            .slice()
            .sort((a, b) => a.min_qty - b.min_qty)
            .map((b) => (
              <Badge key={b.min_qty} tone="brand">
                {b.min_qty}+ {money(b.price)}
              </Badge>
            ))}
          {!readOnly && (
            <button
              type="button"
              onClick={onBreaks}
              aria-label={`Bigger-order prices for ${variant.product_name}, ${variant.name}`}
              className="min-h-11 rounded-[10px] px-2.5 text-sm font-bold text-primary hover:bg-tint focus-visible:outline-2 focus-visible:outline-primary"
            >
              {row.extra.length ? 'Edit' : '+ Add'}
            </button>
          )}
        </div>
      </td>
    </tr>
  )
}

function SaveBar({ count, invalid, state, onDiscard, onSave }) {
  return (
    <div className="fixed inset-x-0 bottom-0 z-20 px-4 pb-4 lg:left-64 lg:px-10">
      <div className="mx-auto flex max-w-6xl flex-col gap-3 rounded-2xl bg-ink px-5 py-4 text-white sm:flex-row sm:items-center sm:justify-between" role="region" aria-label="Unsaved changes">
        <div>
          <p className="font-bold">
            {count} unsaved {count === 1 ? 'change' : 'changes'}
          </p>
          <p className="text-sm text-on-dark" aria-live="polite">
            {invalid ? 'Fix the prices marked in red to save.' : state.error ? state.error.message : 'Customers see new prices as soon as you save.'}
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={onDiscard}
            className="min-h-11 rounded-[10px] px-4 text-[15px] font-bold text-white hover:bg-ink-2 focus-visible:outline-2 focus-visible:outline-flame"
          >
            Discard
          </button>
          <Button onClick={onSave} busy={state.busy} disabled={invalid}>
            Save prices
          </Button>
        </div>
      </div>
    </div>
  )
}

// Bigger-order prices (2+) for one variant. The 1+ price stays in the table.
function BreaksDialog({ variant, row, onClose, onApply }) {
  return (
    <Dialog open={Boolean(variant)} onClose={onClose} title="Bigger-order prices">
      {variant && <BreaksForm variant={variant} row={row} onClose={onClose} onApply={onApply} />}
    </Dialog>
  )
}

function BreaksForm({ variant, row, onClose, onApply }) {
  const [rows, setRows] = useState(
    row.extra.length ? row.extra.map((b) => ({ ...b, min_qty: String(b.min_qty) })) : [{ min_qty: '', price: '' }],
  )

  const problems = rows.map((r, i) => {
    if (!r.min_qty && !r.price) return ''
    const qty = Number(r.min_qty)
    if (!Number.isInteger(qty) || qty < 2) return 'Quantity must be a whole number, 2 or more.'
    if (rows.findIndex((o) => Number(o.min_qty) === qty) !== i) return 'Each quantity once.'
    if (!parsePrice(r.price)) return 'Enter a price like 4.10.'
    return ''
  })
  const ok = problems.every((p) => !p)
  const update = (i, change) => setRows(rows.map((o, j) => (j === i ? { ...o, ...change } : o)))

  function apply(event) {
    event.preventDefault()
    onApply(
      rows
        .filter((r) => r.min_qty && r.price)
        .map((r) => ({ min_qty: Number(r.min_qty), price: parsePrice(r.price) }))
        .sort((a, b) => a.min_qty - b.min_qty),
    )
  }

  return (
    <form onSubmit={apply} noValidate>
      <p className="text-sm text-body">
        <span className="font-bold text-ink">
          {variant.product_name} · {variant.name}
        </span>
        . A customer ordering at least this many pays this price for every unit. Base price{' '}
        {money(variant.base_price)}
        {row.base && parsePrice(row.base) ? `, list price ${money(parsePrice(row.base))}` : ''}.
      </p>
      <div className="mt-4 flex flex-col gap-3">
        {rows.map((r, i) => (
          <div key={i}>
            <div className="flex items-end gap-2">
              <Field
                label="From qty"
                inputMode="numeric"
                className="w-28"
                value={r.min_qty}
                onChange={(e) => update(i, { min_qty: e.target.value.replace(/\D/g, '') })}
              />
              <Field label="Price each ($)" inputMode="decimal" className="flex-1" value={r.price} onChange={(e) => update(i, { price: e.target.value })} />
              <Button variant="ghost" aria-label={`Remove break ${i + 1}`} onClick={() => setRows(rows.filter((_, j) => j !== i))}>
                Remove
              </Button>
            </div>
            {problems[i] && <p className="mt-1 text-sm font-semibold text-danger">{problems[i]}</p>}
          </div>
        ))}
      </div>
      <button
        type="button"
        onClick={() => setRows([...rows, { min_qty: '', price: '' }])}
        className="mt-3 min-h-11 text-sm font-bold text-primary hover:underline"
      >
        + Add another break
      </button>
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" disabled={!ok}>
          Done
        </Button>
      </div>
    </form>
  )
}

function RenameDialog({ open, list, onClose }) {
  return (
    <Dialog open={open} onClose={onClose} title="Rename price list">
      <RenameForm list={list} onClose={onClose} />
    </Dialog>
  )
}

function RenameForm({ list, onClose }) {
  const [name, setName] = useState(list.data.name)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      list.setData(await apiPatch(`pricing/price-lists/${list.data.id}`, { name }))
      onClose()
    } catch (e) {
      setError(e)
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
      {error && !error.fieldErrors().name && <ErrorAlert error={error} />}
      <Field label="Name" value={name} maxLength={80} onChange={(e) => setName(e.target.value)} error={error?.fieldErrors().name} autoFocus />
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" busy={busy} disabled={!name.trim()}>
          Save name
        </Button>
      </div>
    </form>
  )
}

function ArchiveDialog({ open, list, onClose }) {
  const [state, setState] = useState({ busy: false, error: null })
  const count = list.data.customer_count

  async function archive() {
    setState({ busy: true, error: null })
    try {
      list.setData(await apiPost(`pricing/price-lists/${list.data.id}/archive`))
      onClose()
      setState({ busy: false, error: null })
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  return (
    <Dialog open={open} onClose={onClose} title={`Archive ${list.data.name}?`}>
      <p className="text-[15px] text-body">
        {count > 0
          ? `${count} ${count === 1 ? 'customer is' : 'customers are'} on this list. They’ll pay their group discount or your base price until you restore it or move them to another list.`
          : 'No customers are on this list.'}{' '}
        Nothing is deleted, and archived lists don’t count toward your plan.
      </p>
      {state.error && (
        <div className="mt-4">
          <ErrorAlert error={state.error} />
        </div>
      )}
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button variant="dark" busy={state.busy} onClick={archive}>
          Archive list
        </Button>
      </div>
    </Dialog>
  )
}

function RestoreButton({ list }) {
  const [state, setState] = useState({ busy: false, error: null })
  async function restore() {
    setState({ busy: true, error: null })
    try {
      list.setData(await apiPost(`pricing/price-lists/${list.data.id}/restore`))
      setState({ busy: false, error: null })
    } catch (error) {
      setState({ busy: false, error })
    }
  }
  return (
    <div className="flex flex-col items-end gap-2">
      <Button onClick={restore} busy={state.busy}>
        Restore list
      </Button>
      {state.error && <ErrorAlert error={state.error} />}
    </div>
  )
}
