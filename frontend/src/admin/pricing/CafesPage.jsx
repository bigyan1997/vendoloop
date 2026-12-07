import { useMemo, useState } from 'react'
import { Link } from 'react-router'
import { apiPatch } from '../../shared/api'
import { Badge, Card, EmptyState, Loading, PageHeader, SearchInput, SelectField } from '../../shared/components/ui'
import useApi from '../../shared/useApi'
import { groupOptions, listOptions } from './helpers'
import { ErrorAlert } from './shared'

const STATUS = {
  approved: { tone: 'success', label: 'Approved' },
  pending: { tone: 'warning', label: 'Waiting for approval' },
  rejected: { tone: 'neutral', label: 'Not approved' },
}

export default function CafesPage() {
  const cafes = useApi('pricing/customers')
  const lists = useApi('pricing/price-lists')
  const groups = useApi('pricing/groups')
  const [search, setSearch] = useState('')

  const shown = useMemo(() => {
    const term = search.trim().toLowerCase()
    const all = cafes.data || []
    return term ? all.filter((c) => `${c.business_name} ${c.suburb}`.toLowerCase().includes(term)) : all
  }, [cafes.data, search])

  const failed = [cafes, lists, groups].find((r) => r.status === 'error')
  const ready = [cafes, lists, groups].every((r) => r.status === 'ready')

  return (
    <>
      <PageHeader
        eyebrow="Customers & pricing"
        title="Customer prices"
        intro="Choose which price list and group each customer is on. Open a customer to set prices just for them, or to check exactly what they pay."
      />

      <div className="mt-8 sm:w-80">
        <SearchInput label="Search customers or suburbs" value={search} onChange={(e) => setSearch(e.target.value)} />
      </div>

      <div className="mt-4">
        {failed && <ErrorAlert error={failed.error} />}
        {!failed && !ready && <Loading>Loading customers…</Loading>}
        {ready && cafes.data.length === 0 && (
          <EmptyState title="No customers yet">
            When customers apply for a trade account or you add them, they’ll show up here.
          </EmptyState>
        )}
        {ready && cafes.data.length > 0 && (
          <Card className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-[15px]">
              <caption className="sr-only">Customers and their pricing</caption>
              <thead>
                <tr className="border-b border-line text-xs font-semibold text-muted">
                  <th scope="col" className="px-5 py-3 font-semibold">Customer</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Price list</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Group</th>
                  <th scope="col" className="px-3 py-3 text-right font-semibold">Own prices</th>
                  <th scope="col" className="px-5 py-3">
                    <span className="sr-only">Open</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {shown.map((cafe) => (
                  <CafeRow
                    key={cafe.id}
                    cafe={cafe}
                    lists={lists.data}
                    groups={groups.data}
                    onSaved={(row) => cafes.setData((all) => all.map((c) => (c.id === row.id ? row : c)))}
                  />
                ))}
                {shown.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-5 py-10 text-center text-muted">
                      No customers match “{search}”.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </Card>
        )}
      </div>
    </>
  )
}

function CafeRow({ cafe, lists, groups, onSaved }) {
  const [state, setState] = useState({ busy: false, error: '', saved: false })
  const status = STATUS[cafe.status] || STATUS.approved

  async function change(field, value) {
    setState({ busy: true, error: '', saved: false })
    try {
      const row = await apiPatch(`pricing/customers/${cafe.id}`, { [field]: value ? Number(value) : null })
      onSaved(row)
      setState({ busy: false, error: '', saved: true })
    } catch (error) {
      setState({ busy: false, error: error.fieldErrors()[field] || error.message, saved: false })
    }
  }

  return (
    <tr className="border-b border-line/70 last:border-0">
      <td className="px-5 py-3">
        <p className="font-bold text-ink">{cafe.business_name}</p>
        <div className="mt-0.5 flex flex-wrap items-center gap-2 text-sm text-muted">
          {cafe.suburb}
          {cafe.status !== 'approved' && <Badge tone={status.tone}>{status.label}</Badge>}
        </div>
        <p className="mt-0.5 min-h-4 text-xs font-semibold" aria-live="polite">
          {state.error && <span className="text-danger">{state.error}</span>}
          {state.saved && <span className="text-success">Saved</span>}
        </p>
      </td>
      <td className="px-3 py-2">
        <SelectField
          label={`Price list for ${cafe.business_name}`}
          hideLabel
          className="w-60"
          disabled={state.busy}
          value={cafe.price_list ? String(cafe.price_list.id) : ''}
          options={listOptions(lists, cafe.price_list)}
          onChange={(e) => change('price_list', e.target.value)}
        />
      </td>
      <td className="px-3 py-2">
        <SelectField
          label={`Group for ${cafe.business_name}`}
          hideLabel
          className="w-60"
          disabled={state.busy}
          value={cafe.group ? String(cafe.group.id) : ''}
          options={groupOptions(groups)}
          onChange={(e) => change('group', e.target.value)}
        />
      </td>
      <td className="px-3 py-3 text-right tabular-nums">{cafe.override_count || '–'}</td>
      <td className="px-5 py-3 text-right">
        <Link
          to={`/admin/pricing/cafes/${cafe.id}`}
          className="inline-flex min-h-11 items-center rounded-[10px] px-3 text-sm font-bold text-primary hover:bg-tint focus-visible:outline-2 focus-visible:outline-primary"
          aria-label={`Open prices for ${cafe.business_name}`}
        >
          Open
        </Link>
      </td>
    </tr>
  )
}
