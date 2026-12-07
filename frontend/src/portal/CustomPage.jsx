import { Link, useParams } from 'react-router'
import useApi from '../shared/useApi'
import RichText from './RichText'
import SiteLayout from './SiteLayout'

// /pages/<address>: one of the wholesaler's own published pages.
export default function CustomPage() {
  const { slug } = useParams()
  const page = useApi(`pages/public/${encodeURIComponent(slug)}`)

  return (
    <SiteLayout>
      {page.status === 'loading' && <p className="mx-auto max-w-3xl px-4 py-16 text-muted sm:px-6" role="status">Loading…</p>}
      {page.status === 'error' && (
        <div className="mx-auto max-w-3xl px-4 py-20 sm:px-6">
          <h1 className="text-3xl">{page.error?.status === 404 ? 'Page not found' : 'This page didn’t load'}</h1>
          <p className="mt-3 text-[17px] text-body">
            {page.error?.status === 404 ? 'It may have moved or been taken down.' : 'Check your connection and try again.'}
          </p>
          <Link to="/welcome" className="mt-6 inline-flex min-h-11 items-center font-bold text-primary hover:underline">
            Go to the home page
          </Link>
        </div>
      )}
      {page.status === 'ready' && (
        <>
          <div className="bg-ink">
            <div className="mx-auto max-w-3xl px-4 pb-12 pt-10 sm:px-6 sm:pb-16 sm:pt-14">
              <h1 className="text-4xl leading-tight tracking-[-0.04em] text-white sm:text-5xl">{page.data.title}</h1>
            </div>
          </div>
          <article className="mx-auto max-w-3xl px-4 py-12 sm:px-6 sm:py-16">
            <RichText doc={page.data.content} />
          </article>
        </>
      )}
    </SiteLayout>
  )
}
