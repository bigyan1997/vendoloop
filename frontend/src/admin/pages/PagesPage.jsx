import { useState } from 'react'
import { Link } from 'react-router'
import { apiPut } from '../../shared/api'
import { isOwner, useAuth } from '../../shared/auth'
import Alert from '../../shared/components/Alert'
import { Badge, Card, EmptyState, Loading, PageHeader } from '../../shared/components/ui'
import useApi from '../../shared/useApi'
import { ErrorAlert } from '../pricing/shared'
import { useRefreshMenu } from './helpers'

// /admin/pages: the wholesaler's own pages, in menu order, with the plan's page allowance.
export default function PagesPage() {
  const { me } = useAuth()
  const owner = isOwner(me)
  const pages = useApi('pages/')
  const overview = useApi('tenant-settings/overview')
  const refreshMenu = useRefreshMenu()
  const [error, setError] = useState(null)

  const usage = overview.data?.usage?.pages
  const atLimit = usage && usage.limit !== null && usage.used >= usage.limit

  async function move(index, step) {
    const ids = pages.data.map((p) => p.id)
    ;[ids[index], ids[index + step]] = [ids[index + step], ids[index]]
    setError(null)
    try {
      pages.setData(await apiPut('pages/order', { ids }))
      refreshMenu()
    } catch (err) {
      setError(err)
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Website"
        title="Pages"
        intro="Your own pages, such as About us, Delivery information or FAQs. Published pages appear in your site’s menu or footer."
        actions={
          owner &&
          !atLimit && (
            <Link to="/admin/pages/new" className="inline-flex min-h-11 items-center rounded-[10px] bg-primary px-5 font-bold text-white hover:bg-primary-hover">
              New page
            </Link>
          )
        }
      />
      <div className="mt-8 flex flex-col gap-4">
        {!owner && <Alert tone="warning">Only the owner can add or change pages. You can see them here.</Alert>}
        {usage && (
          <p className="text-sm text-muted">
            {usage.limit === null ? `${usage.used} ${usage.used === 1 ? 'page' : 'pages'} · unlimited on your plan` : `${usage.used} of ${usage.limit} pages on your plan`}
          </p>
        )}
        {atLimit && owner && (
          <Alert tone="warning">You’ve used all the pages on your plan. Delete one to add another, or upgrade (plan changes are coming with billing).</Alert>
        )}
        <ErrorAlert error={error} />
        {pages.status === 'loading' && <Loading />}
        {pages.status === 'error' && <ErrorAlert error={pages.error} />}
        {pages.status === 'ready' && pages.data.length === 0 && (
          <EmptyState title="No pages yet">Add an About us page, delivery details or answers to common questions.</EmptyState>
        )}
        {pages.status === 'ready' && pages.data.length > 0 && (
          <Card className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-left">
              <thead>
                <tr className="border-b border-line text-xs font-semibold text-muted">
                  <th scope="col" className="px-5 py-3 font-semibold">Page</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Status</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Shown in</th>
                  <th scope="col" className="px-5 py-3 text-right font-semibold">
                    <span className="sr-only">View and </span>Menu order
                  </th>
                </tr>
              </thead>
              <tbody>
                {pages.data.map((page, i) => (
                  <tr key={page.id} className="border-b border-line/70 last:border-0 hover:bg-canvas/60">
                    <td className="px-5 py-3">
                      <Link to={`/admin/pages/${page.id}`} className="font-bold text-ink hover:text-primary hover:underline">
                        {page.title}
                      </Link>
                      <span className="block text-sm text-muted">/pages/{page.slug}</span>
                    </td>
                    <td className="px-3 py-3">
                      <Badge tone={page.status === 'published' ? 'success' : 'neutral'}>{page.status === 'published' ? 'Published' : 'Draft'}</Badge>
                    </td>
                    <td className="px-3 py-3 text-sm">{placement(page)}</td>
                    <td className="px-5 py-3 text-right">
                      {page.status === 'published' && (
                        <a
                          href={`/pages/${page.slug}`}
                          target="_blank"
                          rel="noopener"
                          aria-label={`View ${page.title} on your site (opens in a new tab)`}
                          className="mr-3 inline-flex min-h-11 items-center text-sm font-bold text-primary hover:underline"
                        >
                          View
                        </a>
                      )}
                      {owner && (
                        <span className="inline-flex gap-1">
                          <OrderButton label={`Move ${page.title} up`} disabled={i === 0} onClick={() => move(i, -1)} up />
                          <OrderButton label={`Move ${page.title} down`} disabled={i === pages.data.length - 1} onClick={() => move(i, 1)} />
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )}
      </div>
    </>
  )
}

function placement(page) {
  const where = [page.in_header && 'Top menu', page.in_footer && 'Footer'].filter(Boolean)
  return where.length ? where.join(' and ') : <span className="text-muted">Link only</span>
}

function OrderButton({ label, onClick, disabled, up = false }) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      disabled={disabled}
      className="inline-flex size-11 items-center justify-center rounded-lg border border-line bg-white text-ink hover:border-ink/40 disabled:opacity-35"
    >
      <svg aria-hidden="true" viewBox="0 0 20 20" className={`size-4 ${up ? 'rotate-180' : ''}`} fill="none" stroke="currentColor" strokeWidth="2">
        <path d="M5 8l5 5 5-5" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </button>
  )
}
