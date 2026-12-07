import { Link } from 'react-router'
import PoweredBy from '../shared/components/PoweredBy'
import TenantMark from '../shared/components/TenantMark'
import { useTenant } from '../shared/tenant'

// A centred card with the wholesaler's name on top: sign-in and account status pages.
export default function AuthLayout({ title, intro, children }) {
  const { tenant } = useTenant()
  return (
    <div className="flex min-h-dvh flex-col bg-canvas">
      <main className="flex flex-1 items-center justify-center px-4 py-12">
        <div className="w-full max-w-[420px]">
          <Link to="/welcome" className="mb-8 flex items-center gap-3 rounded-lg">
            <TenantMark tenant={tenant} />
            <div>
              <p className="text-lg font-extrabold leading-tight tracking-[-0.02em] text-ink">
                {tenant.name}
              </p>
              <p className="text-sm text-muted">Wholesale ordering</p>
            </div>
          </Link>
          <div className="rounded-2xl border border-line bg-white p-6 sm:p-8">
            <h1 className="text-2xl">{title}</h1>
            {intro && <p className="mt-2 text-[15px] leading-relaxed text-body">{intro}</p>}
            <div className="mt-6">{children}</div>
          </div>
        </div>
      </main>
      <footer className="flex justify-center pb-8">
        <PoweredBy />
      </footer>
    </div>
  )
}
