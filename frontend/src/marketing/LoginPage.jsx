import { useState } from 'react'
import { Link } from 'react-router'
import Button from '../shared/components/Button'
import SiteLayout, { Eyebrow } from './SiteLayout'
import usePageTitle from './usePageTitle'

// Every wholesaler has their own site (northside.vendoloop.com.au), and people sign in there.
// This page only sends them to it: nothing is looked up, so it can't be used to find out
// which wholesalers exist. A wrong address shows "No wholesaler at this address" there.

// Same rule as tenants/validators.py SLUG_PATTERN.
const SLUG = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/

// This site's own address without "www.", e.g. vendoloop.com.au (or localhost:5174 in dev).
function platformHost() {
  return window.location.host.replace(/^www\./, '')
}

function siteAddress(value) {
  // Accept "northside", "northside.vendoloop.com.au" or a pasted link.
  const cleaned = value
    .trim()
    .toLowerCase()
    .replace(/^https?:\/\//, '')
    .split('/')[0]
  const slug = cleaned.split('.')[0]
  return SLUG.test(slug) ? slug : null
}

export default function LoginPage() {
  usePageTitle('Log in')
  const [value, setValue] = useState('')
  const [error, setError] = useState('')
  const host = platformHost()

  function submit(event) {
    event.preventDefault()
    const slug = siteAddress(value)
    if (!slug) {
      setError('Type the first part of your ordering address, e.g. northside.')
      return
    }
    window.location.assign(`${window.location.protocol}//${slug}.${host}/login`)
  }

  return (
    <SiteLayout>
      <section className="bg-ink px-5 pb-28 pt-14 text-white sm:px-8">
        <div className="mx-auto max-w-[720px]">
          <Eyebrow onDark>Log in</Eyebrow>
          <h1 className="mt-4 text-[38px] leading-[1.03] tracking-[-0.045em] text-white sm:text-[52px]">
            Find your <span className="text-flame">ordering</span> site.
          </h1>
          <p className="mt-4 text-lg leading-relaxed text-on-dark">Each wholesaler has their own address. You sign in there, whether you run the business or order from it.</p>
        </div>
      </section>
      <div className="mx-auto -mt-16 max-w-[720px] px-5 pb-20 sm:px-8">
        <form onSubmit={submit} noValidate className="rounded-2xl border border-line bg-white p-6 sm:p-8">
          <label htmlFor="site" className="block text-sm font-bold text-ink">
            Your ordering address
          </label>
          <div
            className={`mt-1.5 flex min-h-12 items-center overflow-hidden rounded-[10px] border bg-white focus-within:border-primary focus-within:ring-2 focus-within:ring-primary/20 ${error ? 'border-danger' : 'border-line'}`}
          >
            <input
              id="site"
              value={value}
              onChange={(e) => {
                setValue(e.target.value)
                setError('')
              }}
              autoComplete="off"
              autoCapitalize="none"
              spellCheck={false}
              maxLength={200}
              placeholder="northside"
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? 'site-error' : 'site-hint'}
              className="min-w-0 flex-1 px-3.5 text-[15px] text-ink outline-none placeholder:text-muted/70"
            />
            <span className="whitespace-nowrap border-l border-line bg-canvas px-3.5 py-3 text-[15px] text-muted">.{host}</span>
          </div>
          {error ? (
            <p id="site-error" className="mt-1.5 text-sm font-semibold text-danger">
              {error}
            </p>
          ) : (
            <p id="site-hint" className="mt-1.5 text-sm text-muted">
              It’s in your invite email, or ask the wholesaler you order from.
            </p>
          )}
          <Button type="submit" className="mt-5 min-h-[52px] w-full text-base">
            Go to sign in
          </Button>
        </form>
        <p className="mt-6 text-center text-muted">
          New to Vendoloop?{' '}
          <Link to="/start" className="inline-flex min-h-11 items-center font-bold text-primary hover:underline">
            Start a free trial
          </Link>
        </p>
      </div>
    </SiteLayout>
  )
}
