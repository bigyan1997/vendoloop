import { useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { apiPost } from '../../shared/api'
import Button from '../../shared/components/Button'
import Field from '../../shared/components/Field'
import { Badge, Card, CheckboxField, Dialog, EmptyState, Loading, PageHeader, SearchInput, SelectField, Toggle } from '../../shared/components/ui'
import { downloadCsv, datedName } from '../../shared/csv'
import { auDate, auDateTime } from '../../shared/format'
import useApi from '../../shared/useApi'
import { ErrorAlert } from '../pricing/shared'
import BusinessFields from './BusinessFields'
import ViewAsButton from './ViewAsButton'
import { CAFE_STATUS, STATES } from './helpers'

const TABS = [
  { value: 'approved', label: 'Approved' },
  { value: 'pending', label: 'Waiting' },
  { value: 'rejected', label: 'Not approved' },
  { value: 'all', label: 'All' },
]

const NO_FILTERS = { state: '', activity: '', priceList: '', group: '', privacy: '', ordering: '', signedIn: '' }
const DAY = 24 * 60 * 60 * 1000

// Everything a quick search looks through.
function searchText(c) {
  const people = c.contacts.map((p) => `${p.full_name} ${p.email} ${p.phone}`).join(' ')
  return `${c.business_name} ${c.reference_code} ${c.suburb} ${c.postcode} ${c.abn} ${c.phone} ${people}`.toLowerCase()
}

function matches(c, { term, filters, pricing, privacy }) {
  if (term && !searchText(c).includes(term)) return false
  const f = filters
  const p = pricing[c.id]
  if (f.state && c.state !== f.state) return false
  if (f.activity && String(c.activity ?? 'none') !== f.activity) return false
  if (f.priceList && String(p?.price_list?.id ?? 'none') !== f.priceList) return false
  if (f.group && String(p?.group?.id ?? 'none') !== f.group) return false
  if (f.privacy && !(privacy[f.privacy] || []).includes(c.id)) return false
  if (f.ordering === 'paused' && !c.ordering_paused) return false
  if (f.ordering === 'open' && c.ordering_paused) return false
  if (f.signedIn === 'never' && c.last_signed_in_at) return false
  if (f.signedIn === '30' && (!c.last_signed_in_at || Date.now() - new Date(c.last_signed_in_at) > 30 * DAY)) return false
  if (f.signedIn === 'not30' && c.last_signed_in_at && Date.now() - new Date(c.last_signed_in_at) <= 30 * DAY) return false
  return true
}

export default function CafesListPage() {
  const [params, setParams] = useSearchParams()
  const status = TABS.some((t) => t.value === params.get('status')) ? params.get('status') : 'approved'
  const cafes = useApi('accounts/customers')
  const pricingRows = useApi('pricing/customers')
  const activities = useApi('accounts/activities')
  const privacyGroups = useApi('catalog/privacy-groups')
  const lists = useApi('pricing/price-lists')
  const groups = useApi('pricing/groups')
  const [search, setSearch] = useState('')
  const [filters, setFilters] = useState(NO_FILTERS)
  const [showFilters, setShowFilters] = useState(false)
  const [adding, setAdding] = useState(params.get('add') === '1')

  const pricing = useMemo(() => Object.fromEntries((pricingRows.data || []).map((r) => [r.id, r])), [pricingRows.data])
  const privacy = useMemo(
    () => Object.fromEntries((privacyGroups.data || []).map((g) => [String(g.id), g.customer_ids])),
    [privacyGroups.data],
  )

  const all = useMemo(() => cafes.data || [], [cafes.data])
  const counts = useMemo(() => {
    const c = { approved: 0, pending: 0, rejected: 0, all: all.length }
    for (const cafe of all) c[cafe.status] += 1
    return c
  }, [all])

  const shown = useMemo(() => {
    const term = search.trim().toLowerCase()
    return all.filter((c) => (status === 'all' || c.status === status) && matches(c, { term, filters, pricing, privacy }))
  }, [all, status, search, filters, pricing, privacy])

  const activeFilters = Object.values(filters).filter(Boolean).length
  const tabs = TABS.map((t) => ({ ...t, label: counts[t.value] ? `${t.label} (${counts[t.value]})` : t.label }))

  function closeAdd() {
    setAdding(false)
    if (params.get('add')) {
      const next = new URLSearchParams(params)
      next.delete('add')
      setParams(next, { replace: true })
    }
  }

  function exportShown() {
    downloadCsv(datedName('customers'), [
      { label: 'Business name', value: (c) => c.business_name },
      { label: 'Reference code', value: (c) => c.reference_code },
      { label: 'Type', value: (c) => c.activity_name },
      { label: 'Status', value: (c) => CAFE_STATUS[c.status].label },
      { label: 'Ordering paused', value: (c) => (c.ordering_paused ? 'yes' : 'no') },
      { label: 'ABN', value: (c) => c.abn },
      { label: 'Phone', value: (c) => c.phone },
      { label: 'Street', value: (c) => c.street },
      { label: 'Suburb', value: (c) => c.suburb },
      { label: 'State', value: (c) => c.state },
      { label: 'Postcode', value: (c) => c.postcode },
      { label: 'Contact name', value: (c) => c.contacts[0]?.full_name },
      { label: 'Contact email', value: (c) => c.contacts[0]?.email },
      { label: 'Other contacts', value: (c) => c.contacts.slice(1).map((p) => p.email).join('; ') },
      { label: 'Price list', value: (c) => pricing[c.id]?.price_list?.name },
      { label: 'Customer group', value: (c) => pricing[c.id]?.group?.name },
      { label: 'Created', value: (c) => auDate(c.created_at) },
      { label: 'Last signed in', value: (c) => auDateTime(c.last_signed_in_at) },
    ], shown)
  }

  const option = (data, none) => [
    { value: '', label: 'Any' },
    ...(none ? [{ value: 'none', label: none }] : []),
    ...(data || []).map((x) => ({ value: String(x.id), label: x.name })),
  ]
  const setFilter = (key) => (e) => setFilters({ ...filters, [key]: e.target.value })

  return (
    <>
      <PageHeader
        eyebrow="Customers & pricing"
        title="Customers"
        intro="Customers that apply on your site wait here for you to approve them. You can also add a customer yourself: it’s approved straight away and its contact gets an invitation by email."
        actions={
          <>
            <Button variant="outline" onClick={exportShown} disabled={!shown.length}>
              Export CSV
            </Button>
            <Button onClick={() => setAdding(true)}>Add a customer</Button>
          </>
        }
      />

      <div className="mt-8 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <Toggle label="Show customers" options={tabs} value={status} onChange={(value) => setParams(value === 'approved' ? {} : { status: value })} />
        <div className="flex flex-col gap-2 sm:flex-row">
          <SearchInput className="sm:w-80" label="Search name, contact, email, phone, suburb, ABN, code" value={search} onChange={(e) => setSearch(e.target.value)} />
          <Button variant="outline" aria-expanded={showFilters} aria-controls="cafe-filters" onClick={() => setShowFilters(!showFilters)}>
            Filters{activeFilters ? ` (${activeFilters})` : ''}
          </Button>
        </div>
      </div>

      {showFilters && (
        <Card id="cafe-filters" className="mt-3 p-5">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <SelectField label="State" value={filters.state} onChange={setFilter('state')} options={[{ value: '', label: 'Any' }, ...STATES]} />
            <SelectField label="Customer type" value={filters.activity} onChange={setFilter('activity')} options={option(activities.data, 'No type')} />
            <SelectField label="Price list" value={filters.priceList} onChange={setFilter('priceList')} options={option(lists.data, 'No price list')} />
            <SelectField label="Customer group" value={filters.group} onChange={setFilter('group')} options={option(groups.data, 'No group')} />
            <SelectField label="Privacy group" value={filters.privacy} onChange={setFilter('privacy')} options={option(privacyGroups.data)} />
            <SelectField
              label="Ordering"
              value={filters.ordering}
              onChange={setFilter('ordering')}
              options={[
                { value: '', label: 'Any' },
                { value: 'open', label: 'Can order' },
                { value: 'paused', label: 'Paused' },
              ]}
            />
            <SelectField
              label="Last signed in"
              value={filters.signedIn}
              onChange={setFilter('signedIn')}
              options={[
                { value: '', label: 'Any time' },
                { value: '30', label: 'In the last 30 days' },
                { value: 'not30', label: 'Not in 30 days' },
                { value: 'never', label: 'Never' },
              ]}
            />
            <div className="flex items-end">
              <Button variant="ghost" disabled={!activeFilters} onClick={() => setFilters(NO_FILTERS)}>
                Clear filters
              </Button>
            </div>
          </div>
        </Card>
      )}

      <div className="mt-4">
        {cafes.status === 'loading' && <Loading>Loading customers…</Loading>}
        {cafes.status === 'error' && <ErrorAlert error={cafes.error} />}
        {cafes.status === 'ready' && all.length === 0 && (
          <EmptyState title="No customers yet" action={<Button onClick={() => setAdding(true)}>Add a customer</Button>}>
            New trade applications from your site show up here, or add a customer yourself.
          </EmptyState>
        )}
        {cafes.status === 'ready' && all.length > 0 && (
          <>
            <p className="mb-2 text-sm text-muted" role="status">
              {shown.length} {shown.length === 1 ? 'customer' : 'customers'}
            </p>
            <Card className="overflow-x-auto">
              <table className="w-full min-w-[960px] text-left text-[15px]">
                <caption className="sr-only">Customers</caption>
                <thead>
                  <tr className="border-b border-line text-xs font-semibold text-muted">
                    <th scope="col" className="px-5 py-3 font-semibold">Customer</th>
                    <th scope="col" className="px-3 py-3 font-semibold">Contact</th>
                    <th scope="col" className="px-3 py-3 font-semibold">Type</th>
                    <th scope="col" className="px-3 py-3 font-semibold">Pricing</th>
                    <th scope="col" className="px-3 py-3 font-semibold">Created · Last signed in</th>
                    <th scope="col" className="px-3 py-3 font-semibold">Status</th>
                    <th scope="col" className="px-5 py-3 font-semibold"><span className="sr-only">Actions</span></th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((cafe) => {
                    const contact = cafe.contacts[0]
                    const p = pricing[cafe.id]
                    return (
                      <tr key={cafe.id} className="border-b border-line/70 last:border-0 hover:bg-canvas/60">
                        <td className="px-5 py-3">
                          <Link to={`/admin/cafes/${cafe.id}`} className="font-bold text-ink hover:text-primary hover:underline">
                            {cafe.business_name}
                          </Link>
                          <span className="block text-sm text-muted">
                            {cafe.reference_code && <span className="font-semibold text-body">{cafe.reference_code} · </span>}
                            {cafe.suburb} {cafe.state} {cafe.postcode}
                          </span>
                        </td>
                        <td className="px-3 py-3 text-sm">
                          {contact ? (
                            <>
                              <span className="block text-ink">{contact.full_name || contact.email}</span>
                              <span className="block text-muted">{contact.email}</span>
                              <span className="block text-muted">{contact.phone || cafe.phone}</span>
                            </>
                          ) : (
                            <>
                              <span className="block text-muted">No login yet</span>
                              <span className="block text-muted">{cafe.phone}</span>
                            </>
                          )}
                        </td>
                        <td className="px-3 py-3 text-sm">{cafe.activity_name || <span className="text-muted">None</span>}</td>
                        <td className="px-3 py-3 text-sm">
                          <span className="block">{p?.price_list?.name || <span className="text-muted">Base prices</span>}</span>
                          {p?.group && <span className="block text-muted">{p.group.name}</span>}
                        </td>
                        <td className="px-3 py-3 text-sm tabular-nums">
                          <span className="block">{auDate(cafe.created_at)}</span>
                          <span className="block text-muted">{cafe.last_signed_in_at ? auDateTime(cafe.last_signed_in_at) : 'Never signed in'}</span>
                        </td>
                        <td className="px-3 py-3">
                          <div className="flex flex-col items-start gap-1">
                            <Badge tone={CAFE_STATUS[cafe.status].tone}>{CAFE_STATUS[cafe.status].label}</Badge>
                            {cafe.ordering_paused && <Badge tone="dark">Ordering paused</Badge>}
                          </div>
                        </td>
                        <td className="px-5 py-3 text-right text-sm">{cafe.status === 'approved' && <ViewAsButton cafe={cafe} compact />}</td>
                      </tr>
                    )
                  })}
                  {shown.length === 0 && (
                    <tr>
                      <td colSpan={7} className="px-5 py-8 text-center text-muted">
                        No customers match.{' '}
                        {(search || activeFilters > 0) && (
                          <button
                            type="button"
                            className="min-h-11 font-bold text-primary hover:underline"
                            onClick={() => {
                              setSearch('')
                              setFilters(NO_FILTERS)
                            }}
                          >
                            Clear search and filters
                          </button>
                        )}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </Card>
          </>
        )}
      </div>

      <Dialog open={adding} onClose={closeAdd} title="Add a customer" wide>
        <AddCafeForm
          activities={activities.data || []}
          onClose={closeAdd}
          onAdded={() => {
            closeAdd()
            cafes.reload()
            pricingRows.reload()
          }}
        />
      </Dialog>
    </>
  )
}

const EMPTY = { business_name: '', abn: '', phone: '', street: '', suburb: '', state: 'NSW', postcode: '', reference_code: '', activity: '', contact_name: '', contact_email: '', send_invite: true }

function AddCafeForm({ activities, onClose, onAdded }) {
  const [form, setForm] = useState(EMPTY)
  const [state, setState] = useState({ busy: false, error: null })

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null })
    try {
      await apiPost('accounts/customers', { ...form, activity: form.activity ? Number(form.activity) : null })
      onAdded()
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  const fields = state.error?.fieldErrors?.() || {}
  const general = state.error && !Object.keys(fields).length
  return (
    <form onSubmit={submit} noValidate className="flex max-h-[70vh] flex-col gap-4 overflow-y-auto pr-1">
      {general && <ErrorAlert error={state.error} />}
      <BusinessFields form={form} setForm={setForm} errors={fields} activities={activities} />
      <div className="border-t border-line pt-4">
        <CheckboxField
          label="Email them an invitation now"
          hint="They get a link to choose their own password (it lasts 7 days). Untick to add the customer now and invite someone later from its page."
          checked={form.send_invite}
          onChange={(e) => setForm({ ...form, send_invite: e.target.checked })}
        />
      </div>
      {form.send_invite && (
        <>
          <Field label="Contact name" autoComplete="off" maxLength={150} value={form.contact_name} onChange={(e) => setForm({ ...form, contact_name: e.target.value })} error={fields.contact_name} />
          <Field label="Contact email" type="email" autoComplete="off" maxLength={254} value={form.contact_email} onChange={(e) => setForm({ ...form, contact_email: e.target.value })} error={fields.contact_email} />
        </>
      )}
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" busy={state.busy}>
          {form.send_invite ? 'Add and send invite' : 'Add customer'}
        </Button>
      </div>
    </form>
  )
}
