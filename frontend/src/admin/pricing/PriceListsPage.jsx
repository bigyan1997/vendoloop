import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { apiPost } from '../../shared/api'
import Button from '../../shared/components/Button'
import Field from '../../shared/components/Field'
import { Badge, Dialog, EmptyState, Loading, PageHeader, Toggle } from '../../shared/components/ui'
import useApi from '../../shared/useApi'
import { ErrorAlert } from './shared'

export default function PriceListsPage() {
  const [view, setView] = useState('live')
  const lists = useApi(view === 'live' ? 'pricing/price-lists' : 'pricing/price-lists?archived=1')
  const [creating, setCreating] = useState(false)

  return (
    <>
      <PageHeader
        eyebrow="Customers & pricing"
        title="Price lists"
        intro="A price list sets prices for a set of customers, with cheaper prices for bigger orders if you want them. A customer pays its list price when it has one; otherwise its group discount or your base price."
        actions={<Button onClick={() => setCreating(true)}>New price list</Button>}
      />

      <div className="mt-8">
        <Toggle
          label="Which price lists"
          value={view}
          onChange={setView}
          options={[
            { value: 'live', label: 'In use' },
            { value: 'archived', label: 'Archived' },
          ]}
        />
      </div>

      <div className="mt-5">
        {lists.status === 'loading' && <Loading>Loading price lists…</Loading>}
        {lists.status === 'error' && <ErrorAlert error={lists.error} />}
        {lists.status === 'ready' && lists.data.length === 0 && (
          view === 'live' ? (
            <EmptyState
              title="No price lists yet"
              action={<Button onClick={() => setCreating(true)}>Create your first price list</Button>}
            >
              Every customer pays your base prices for now. Create a list such as “Wholesale A” or
              “Hotels”, set its prices, then put customers on it.
            </EmptyState>
          ) : (
            <EmptyState title="Nothing archived">Archived price lists show up here, ready to restore.</EmptyState>
          )
        )}
        {lists.status === 'ready' && lists.data.length > 0 && (
          <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {lists.data.map((list) => (
              <li key={list.id}>
                <ListCard list={list} />
              </li>
            ))}
          </ul>
        )}
      </div>

      <NewListDialog open={creating} onClose={() => setCreating(false)} />
    </>
  )
}

function ListCard({ list }) {
  return (
    <Link
      to={`/admin/pricing/lists/${list.id}`}
      className="group flex h-full flex-col rounded-2xl border border-line bg-white p-5 transition-colors hover:border-ink/30 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
    >
      <div className="flex items-start justify-between gap-3">
        <h2 className="text-lg leading-snug group-hover:text-primary">{list.name}</h2>
        {list.archived_at && <Badge>Archived</Badge>}
      </div>
      <dl className="mt-5 grid grid-cols-2 gap-3 border-t border-line pt-4">
        <div>
          <dt className="text-xs font-semibold text-muted">Products priced</dt>
          <dd className="text-2xl font-extrabold tracking-[-0.03em] text-ink">{list.variant_count}</dd>
        </div>
        <div>
          <dt className="text-xs font-semibold text-muted">Customers on it</dt>
          <dd className="text-2xl font-extrabold tracking-[-0.03em] text-ink">{list.customer_count}</dd>
        </div>
      </dl>
    </Link>
  )
}

function NewListDialog({ open, onClose }) {
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const list = await apiPost('pricing/price-lists', { name })
      navigate(`/admin/pricing/lists/${list.id}`)
    } catch (e) {
      setError(e)
      setBusy(false)
    }
  }

  return (
    <Dialog open={open} onClose={onClose} title="New price list">
      <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
        {error && !error.fieldErrors().name && <ErrorAlert error={error} />}
        <Field
          label="Name"
          hint="Customers don’t see this. e.g. Wholesale A, Hotels, Customers over $500 a week"
          value={name}
          maxLength={80}
          onChange={(e) => setName(e.target.value)}
          error={error?.fieldErrors().name}
          autoFocus
        />
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" busy={busy} disabled={!name.trim()}>
            Create and add prices
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
