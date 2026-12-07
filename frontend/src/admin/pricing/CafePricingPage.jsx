import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router'
import { apiDelete, apiGet, apiPatch, apiPost } from '../../shared/api'
import Button from '../../shared/components/Button'
import Field from '../../shared/components/Field'
import { Card, Dialog, Loading, PageHeader, SelectField } from '../../shared/components/ui'
import { money, packText, parsePrice } from '../../shared/format'
import useApi from '../../shared/useApi'
import { SOURCES, groupOptions, listOptions, useVariants, versusBase } from './helpers'
import { ErrorAlert, VariantPicker } from './shared'

export default function CafePricingPage() {
  const { id } = useParams()
  const cafe = useApi(`pricing/customers/${id}`)
  const lists = useApi('pricing/price-lists')
  const groups = useApi('pricing/groups')
  const overrides = useApi(`pricing/customers/${id}/overrides`)
  const catalog = useVariants()

  const all = [cafe, lists, groups, overrides, catalog]
  const failed = all.find((r) => r.status === 'error')
  if (failed) return <ErrorAlert error={failed.error} />
  if (!all.every((r) => r.status === 'ready')) return <Loading>Loading customer…</Loading>

  return (
    <>
      <Link to="/admin/pricing/cafes" className="inline-flex min-h-11 items-center text-sm font-bold text-muted hover:text-ink">
        ← All customers
      </Link>
      <PageHeader eyebrow="Customer prices" title={cafe.data.business_name} intro={`${cafe.data.suburb}. All prices are ex GST.`} />

      <div className="mt-8 grid gap-6 xl:grid-cols-[minmax(0,1fr)_400px]">
        <div className="flex min-w-0 flex-col gap-6">
          <Assignment cafe={cafe} lists={lists.data} groups={groups.data} />
          <Overrides cafeId={id} overrides={overrides} variants={catalog.variants} onChange={cafe.reload} />
        </div>
        <PriceCheck cafeId={id} variants={catalog.variants} setupKey={JSON.stringify([cafe.data, overrides.data])} />
      </div>
    </>
  )
}

function Assignment({ cafe, lists, groups }) {
  const [form, setForm] = useState(null)
  const [state, setState] = useState({ busy: false, error: null, saved: false })
  const current = {
    price_list: cafe.data.price_list ? String(cafe.data.price_list.id) : '',
    group: cafe.data.group ? String(cafe.data.group.id) : '',
  }
  const values = form ?? current
  const changed = values.price_list !== current.price_list || values.group !== current.group

  async function save(event) {
    event.preventDefault()
    setState({ busy: true, error: null, saved: false })
    try {
      cafe.setData(
        await apiPatch(`pricing/customers/${cafe.data.id}`, {
          price_list: values.price_list ? Number(values.price_list) : null,
          group: values.group ? Number(values.group) : null,
        }),
      )
      setForm(null)
      setState({ busy: false, error: null, saved: true })
    } catch (error) {
      setState({ busy: false, error, saved: false })
    }
  }

  return (
    <Card className="p-6">
      <h2 className="text-xl">Price list and group</h2>
      <p className="mt-1 text-[15px] text-muted">
        The list price wins when the customer has one for a product. The group discount covers everything else.
      </p>
      <form onSubmit={save} className="mt-5 grid gap-4 sm:grid-cols-2">
        <SelectField
          label="Price list"
          value={values.price_list}
          options={listOptions(lists, cafe.data.price_list)}
          onChange={(e) => setForm({ ...values, price_list: e.target.value })}
        />
        <SelectField
          label="Customer group"
          value={values.group}
          options={groupOptions(groups)}
          onChange={(e) => setForm({ ...values, group: e.target.value })}
        />
        {cafe.data.price_list?.archived && (
          <p className="text-sm font-semibold text-warning sm:col-span-2">
            {cafe.data.price_list.name} is archived, so it isn’t being used. Choose a live list.
          </p>
        )}
        <div className="flex items-center gap-3 sm:col-span-2">
          <Button type="submit" busy={state.busy} disabled={!changed}>
            Save
          </Button>
          <span className="text-sm font-semibold text-success" aria-live="polite">
            {state.saved && !changed ? 'Saved' : ''}
          </span>
        </div>
        {state.error && (
          <div className="sm:col-span-2">
            <ErrorAlert error={state.error} />
          </div>
        )}
      </form>
    </Card>
  )
}

function Overrides({ cafeId, overrides, variants, onChange }) {
  const [adding, setAdding] = useState(false)
  const [editing, setEditing] = useState(null)
  const taken = useMemo(() => new Set(overrides.data.map((o) => o.variant)), [overrides.data])

  function changed() {
    overrides.reload()
    onChange()
  }

  return (
    <Card>
      <div className="flex flex-col gap-3 p-6 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h2 className="text-xl">Prices just for this customer</h2>
          <p className="mt-1 text-[15px] text-muted">
            A flat price for one product. It beats the price list and group, at any quantity.
          </p>
        </div>
        <Button variant="outline" className="shrink-0 whitespace-nowrap" onClick={() => setAdding(true)}>
          Add a price
        </Button>
      </div>
      {overrides.data.length === 0 ? (
        <p className="border-t border-line px-6 py-8 text-center text-muted">None yet. Most customers don’t need any.</p>
      ) : (
        <div className="overflow-x-auto border-t border-line">
          <table className="w-full min-w-[560px] text-left text-[15px]">
            <caption className="sr-only">Prices just for this customer</caption>
            <thead>
              <tr className="border-b border-line text-xs font-semibold text-muted">
                <th scope="col" className="px-6 py-3 font-semibold">Product</th>
                <th scope="col" className="px-3 py-3 text-right font-semibold">Base</th>
                <th scope="col" className="px-3 py-3 text-right font-semibold">Their price</th>
                <th scope="col" className="px-6 py-3">
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {overrides.data.map((o) => (
                <tr key={o.id} className="border-b border-line/70 last:border-0">
                  <td className="px-6 py-3">
                    <p className="font-bold text-ink">
                      {o.product_name} <span className="font-semibold text-body">· {o.variant_name}</span>
                    </p>
                    <p className="text-xs text-muted">{o.sku}</p>
                  </td>
                  <td className="px-3 py-3 text-right tabular-nums text-muted">{money(o.base_price)}</td>
                  <td className="px-3 py-3 text-right">
                    <span className="font-extrabold tabular-nums text-ink">{money(o.price)}</span>
                    <span className="ml-2 text-xs font-bold text-muted">{versusBase(o.price, o.base_price)}</span>
                  </td>
                  <td className="px-6 py-2 text-right">
                    <Button variant="ghost" onClick={() => setEditing(o)} aria-label={`Change price for ${o.product_name}, ${o.variant_name}`}>
                      Change
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <OverrideDialog
        open={adding || Boolean(editing)}
        cafeId={cafeId}
        existing={editing}
        variants={variants}
        taken={taken}
        onClose={() => {
          setAdding(false)
          setEditing(null)
        }}
        onSaved={() => {
          setAdding(false)
          setEditing(null)
          changed()
        }}
      />
    </Card>
  )
}

function OverrideDialog({ open, cafeId, existing, variants, taken, onClose, onSaved }) {
  return (
    <Dialog open={open} onClose={onClose} title={existing ? 'Change their price' : 'Add a price for this customer'}>
      <OverrideForm cafeId={cafeId} existing={existing} variants={variants} taken={taken} onClose={onClose} onSaved={onSaved} />
    </Dialog>
  )
}

// Rendered only while the dialog is open, so it starts fresh each time.
function OverrideForm({ cafeId, existing, variants, taken, onClose, onSaved }) {
  const [variant, setVariant] = useState(
    existing
      ? { id: existing.variant, product_name: existing.product_name, name: existing.variant_name, sku: existing.sku, base_price: existing.base_price }
      : null,
  )
  const [price, setPrice] = useState(existing ? existing.price : '')
  const [state, setState] = useState({ busy: false, error: null })
  const parsed = parsePrice(price)

  async function run(action) {
    setState({ busy: true, error: null })
    try {
      await action()
      onSaved()
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  const save = (event) => {
    event.preventDefault()
    run(() =>
      existing
        ? apiPatch(`pricing/overrides/${existing.id}`, { price: parsed })
        : apiPost(`pricing/customers/${cafeId}/overrides`, { variant: variant.id, price: parsed }),
    )
  }

  if (!variant) return <VariantPicker variants={variants} exclude={taken} onPick={setVariant} />
  return (
    <form onSubmit={save} className="flex flex-col gap-4" noValidate>
      <div className="rounded-xl border border-line bg-canvas px-4 py-3">
        <p className="font-bold text-ink">
          {variant.product_name} · {variant.name}
        </p>
        <p className="text-sm text-muted">
          {variant.sku}
          {variant.unit ? ` · ${packText(variant)}` : ''} · base {money(variant.base_price)}
        </p>
        {!existing && (
          <button type="button" onClick={() => setVariant(null)} className="mt-1 min-h-11 text-sm font-bold text-primary hover:underline">
            Choose a different product
          </button>
        )}
      </div>
      {state.error && <ErrorAlert error={state.error} />}
      <Field
        label="Their price, ex GST ($)"
        inputMode="decimal"
        value={price}
        onChange={(e) => setPrice(e.target.value)}
        error={price && !parsed ? 'Enter a price like 4.20' : ''}
        hint={parsed ? `${versusBase(parsed, variant.base_price) || 'Same as'} base price` : ''}
        autoFocus
      />
      <div className="flex flex-wrap justify-between gap-2">
        {existing ? (
          <Button variant="ghost" className="text-danger" onClick={() => run(() => apiDelete(`pricing/overrides/${existing.id}`))}>
            Remove this price
          </Button>
        ) : (
          <span />
        )}
        <div className="flex gap-2">
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" busy={state.busy} disabled={!parsed}>
            Save price
          </Button>
        </div>
      </div>
    </form>
  )
}

// "What does this customer pay for X?": the server works it out with the same get_price() orders
// will use, and we show which of the four rules gave the answer.
function PriceCheck({ cafeId, variants, setupKey }) {
  const [variant, setVariant] = useState(null)
  const [picking, setPicking] = useState(false)
  const [qty, setQty] = useState('1')
  const [state, setState] = useState({ key: null, quote: null, error: null })
  const n = Number(qty)
  const key = variant && Number.isInteger(n) && n >= 1 ? `${variant.id}|${n}|${setupKey}` : null

  useEffect(() => {
    if (!key) return
    let cancelled = false
    apiGet(`pricing/customers/${cafeId}/quote?variant=${variant.id}&qty=${n}`)
      .then((quote) => !cancelled && setState({ key, quote, error: null }))
      .catch((error) => !cancelled && setState({ key, quote: null, error }))
    return () => {
      cancelled = true
    }
  }, [cafeId, key]) // eslint-disable-line react-hooks/exhaustive-deps

  const quote = state.quote
  return (
    <Card className="self-start p-6 xl:sticky xl:top-6">
      <p className="text-xs font-bold uppercase tracking-[0.14em] text-primary">Price check</p>
      <h2 className="mt-1 text-xl">What would they pay?</h2>
      <div className="mt-4 flex flex-col gap-3">
        <div>
          <p className="mb-1.5 text-sm font-bold text-ink">Product</p>
          <button
            type="button"
            onClick={() => setPicking(true)}
            className="flex min-h-11 w-full items-center justify-between gap-2 rounded-[10px] border border-line bg-white px-3.5 text-left text-[15px] hover:border-ink/40 focus-visible:outline-2 focus-visible:outline-primary"
          >
            <span className={`truncate ${variant ? 'font-semibold text-ink' : 'text-muted'}`}>
              {variant ? `${variant.product_name} · ${variant.name}` : 'Choose a product'}
            </span>
            <span aria-hidden="true" className="text-muted">
              ▾
            </span>
          </button>
        </div>
        <Field label="Quantity" inputMode="numeric" value={qty} onChange={(e) => setQty(e.target.value.replace(/\D/g, ''))} className="w-32" />
      </div>

      {state.error && state.key === key && (
        <div className="mt-4">
          <ErrorAlert error={state.error} />
        </div>
      )}
      {quote && variant && (
        <div className={`mt-5 border-t border-line pt-5 transition-opacity ${state.key === key ? '' : 'opacity-60'}`} aria-live="polite" aria-busy={state.key !== key}>
          <p className="text-sm text-muted">Unit price, ex GST</p>
          <p className="text-4xl font-extrabold tracking-[-0.04em] text-ink tabular-nums">{money(quote.unit_price)}</p>
          <p className="mt-1 text-sm text-body">
            {quote.qty} × {money(quote.unit_price)} = <span className="font-bold">{money(lineTotal(quote.unit_price, quote.qty))}</span>{' '}
            <span className="text-muted">({quote.label})</span>
          </p>
          <ol className="mt-5 flex flex-col gap-2">
            {SOURCES.map((source, i) => {
              const hit = source.key === quote.source
              const notReached = SOURCES.findIndex((s) => s.key === quote.source) < i
              return (
                <li
                  key={source.key}
                  className={`flex gap-3 rounded-xl border px-3.5 py-2.5 ${hit ? 'border-primary bg-tint' : 'border-line'} ${notReached ? 'opacity-50' : ''}`}
                >
                  <span
                    aria-hidden="true"
                    className={`mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-extrabold ${hit ? 'bg-primary text-white' : 'bg-canvas text-body'}`}
                  >
                    {i + 1}
                  </span>
                  <span>
                    <span className={`block text-sm font-bold ${hit ? 'text-primary' : 'text-ink'}`}>
                      {source.title}
                      {hit && <span className="sr-only"> (used)</span>}
                    </span>
                    <span className="block text-xs text-muted">{source.text}</span>
                  </span>
                </li>
              )
            })}
          </ol>
          {quote.breaks.length > 1 && (
            <p className="mt-4 text-sm text-body">
              List breaks: {quote.breaks.map((b) => `${b.min_qty}+ ${money(b.price)}`).join(' · ')}
            </p>
          )}
        </div>
      )}
      {!variant && <p className="mt-5 text-sm text-muted">Pick a product to see the price and which rule set it.</p>}

      <Dialog open={picking} onClose={() => setPicking(false)} title="Choose a product">
        <VariantPicker
          variants={variants}
          onPick={(v) => {
            setVariant(v)
            setPicking(false)
          }}
        />
      </Dialog>
    </Card>
  )
}

// Unit price × qty, in whole cents so the total can't pick up a floating-point error.
function lineTotal(unitPrice, qty) {
  return ((Math.round(Number(unitPrice) * 100) * qty) / 100).toFixed(2)
}
