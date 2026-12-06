import { useEffect, useState } from 'react'
import { apiGet } from './shared/api'

// Temporary page that proves the frontend, Tailwind theme and API are wired up.
// TODO(phase1): replace with react-router + portal/admin/marketing apps.
export default function App() {
  const [apiStatus, setApiStatus] = useState('checking…')

  useEffect(() => {
    apiGet('health')
      .then((data) => setApiStatus(data.status))
      .catch(() => setApiStatus('not reachable'))
  }, [])

  return (
    <main className="min-h-screen bg-ink px-6 py-24 text-on-dark">
      <div className="mx-auto max-w-3xl">
        <img
          src="/brand/svg/vendoloop-logo-horizontal-on-dark.svg"
          alt="Vendoloop"
          className="mb-12 h-10 w-auto"
        />
        <p className="text-xs font-bold uppercase tracking-[0.15em] text-flame">
          Wholesale ordering platform
        </p>
        <h1 className="mt-4 text-5xl text-white sm:text-6xl">
          Wholesale ordering, on a <span className="text-flame">loop</span>.
        </h1>
        <p className="mt-6 text-lg">
          API status:{' '}
          <span className={apiStatus === 'ok' ? 'font-bold text-sun' : 'font-bold text-flame'}>
            {apiStatus}
          </span>
        </p>
      </div>
    </main>
  )
}
