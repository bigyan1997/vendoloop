import { useState } from 'react'
import { apiDelete, apiPatch, apiPost } from '../shared/api'
import Button from '../shared/components/Button'
import Field from '../shared/components/Field'
import { Card, ConfirmDialog, Dialog, EmptyState, Loading, PageHeader } from '../shared/components/ui'
import useApi from '../shared/useApi'
import { ErrorAlert } from './pricing/shared'

// A simple list of named things (customer types, privacy groups): add, rename, delete.
// `usage(item)` -> how it's used, e.g. "3 customers"; `inUse(item)` -> deleting is refused.
export default function NamedItemsPage({ eyebrow, title, intro, path, noun, example, emptyText, usage, inUse, inUseText }) {
  const items = useApi(path)
  const [editing, setEditing] = useState(null) // null | 'new' | item
  const [removing, setRemoving] = useState(null)

  return (
    <>
      <PageHeader eyebrow={eyebrow} title={title} intro={intro} actions={<Button onClick={() => setEditing('new')}>New {noun}</Button>} />
      <div className="mt-8">
        {items.status === 'loading' && <Loading />}
        {items.status === 'error' && <ErrorAlert error={items.error} />}
        {items.status === 'ready' && items.data.length === 0 && (
          <EmptyState title={`No ${noun}s yet`} action={<Button onClick={() => setEditing('new')}>Create a {noun}</Button>}>
            {emptyText}
          </EmptyState>
        )}
        {items.status === 'ready' && items.data.length > 0 && (
          <Card>
            <ul className="divide-y divide-line">
              {items.data.map((item) => (
                <li key={item.id} className="flex flex-col gap-2 px-5 py-3 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <p className="font-bold text-ink">{item.name}</p>
                    <p className="text-sm text-muted">{usage(item)}</p>
                  </div>
                  <div className="flex shrink-0 gap-1">
                    <Button variant="ghost" onClick={() => setEditing(item)} aria-label={`Rename ${item.name}`}>
                      Rename
                    </Button>
                    <Button variant="ghost" onClick={() => setRemoving(item)} aria-label={`Delete ${item.name}`}>
                      Delete
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          </Card>
        )}
      </div>

      <Dialog open={Boolean(editing)} onClose={() => setEditing(null)} title={editing === 'new' ? `New ${noun}` : `Rename ${noun}`}>
        <NameForm
          item={editing === 'new' ? null : editing}
          path={path}
          example={example}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null)
            items.reload()
          }}
        />
      </Dialog>

      {removing && inUse(removing) ? (
        <Dialog open onClose={() => setRemoving(null)} title={`${removing.name} is in use`}>
          <p className="text-[15px] text-body">{inUseText(removing)}</p>
          <div className="mt-5 flex justify-end">
            <Button variant="outline" onClick={() => setRemoving(null)}>
              Close
            </Button>
          </div>
        </Dialog>
      ) : (
        <ConfirmDialog
          open={Boolean(removing)}
          onClose={() => setRemoving(null)}
          title={removing ? `Delete ${removing.name}?` : ''}
          confirmLabel="Delete"
          tone="danger"
          onConfirm={async () => {
            await apiDelete(`${path}/${removing.id}`)
            setRemoving(null)
            items.reload()
          }}
        >
          Nothing uses it, so nothing else changes.
        </ConfirmDialog>
      )}
    </>
  )
}

function NameForm({ item, path, example, onClose, onSaved }) {
  const [name, setName] = useState(item?.name || '')
  const [state, setState] = useState({ busy: false, error: null })

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null })
    try {
      if (item) await apiPatch(`${path}/${item.id}`, { name })
      else await apiPost(path, { name })
      onSaved()
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  const fields = state.error?.fieldErrors?.() || {}
  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      {state.error && !fields.name && <ErrorAlert error={state.error} />}
      <Field label="Name" hint={example} maxLength={60} value={name} onChange={(e) => setName(e.target.value)} error={fields.name} autoFocus />
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" busy={state.busy} disabled={!name.trim()}>
          {item ? 'Save' : 'Create'}
        </Button>
      </div>
    </form>
  )
}
