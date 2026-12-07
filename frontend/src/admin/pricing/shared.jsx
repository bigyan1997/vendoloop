import { useMemo, useState } from 'react'
import Alert from '../../shared/components/Alert'
import { SearchInput } from '../../shared/components/ui'
import { money, packText } from '../../shared/format'
import { matchesSearch } from './helpers'

// An API error as an alert. Plan limits get the upgrade wording (features are shown locked,
// never hidden: see plans and entitlements in docs/modules/tenants.md).
export function ErrorAlert({ error }) {
  if (!error) return null
  return (
    <Alert tone={error.code === 'plan_limit_reached' ? 'warning' : 'danger'}>
      {error.message}
      {error.code === 'plan_limit_reached' && ' Plan changes are coming with billing.'}
    </Alert>
  )
}

// Search the catalogue and pick one variant. Used to add a customer's own price and in the
// price check. `exclude` hides variants already chosen.
export function VariantPicker({ variants, onPick, exclude = new Set() }) {
  const [term, setTerm] = useState('')
  const results = useMemo(
    () => variants.filter((v) => !exclude.has(v.id) && matchesSearch(v, term.trim())).slice(0, 40),
    [variants, term, exclude],
  )
  return (
    <div>
      <SearchInput
        label="Search products or SKUs"
        value={term}
        onChange={(e) => setTerm(e.target.value)}
        autoFocus
      />
      <ul className="mt-3 max-h-72 divide-y divide-line overflow-y-auto rounded-xl border border-line">
        {results.map((v) => (
          <li key={v.id}>
            <button
              type="button"
              onClick={() => onPick(v)}
              className="flex min-h-12 w-full items-center justify-between gap-3 px-3.5 py-2 text-left hover:bg-canvas focus-visible:bg-tint focus-visible:outline-none"
            >
              <span className="min-w-0">
                <span className="block truncate text-sm font-bold text-ink">
                  {v.product_name} · {v.name}
                </span>
                <span className="block text-xs text-muted">
                  {v.sku} · {packText(v)}
                </span>
              </span>
              <span className="shrink-0 text-sm text-body">{money(v.base_price)}</span>
            </button>
          </li>
        ))}
        {results.length === 0 && <li className="px-3.5 py-6 text-center text-sm text-muted">Nothing matches.</li>}
      </ul>
    </div>
  )
}
