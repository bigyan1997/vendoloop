import { useAuth } from '../shared/auth'
import Button from '../shared/components/Button'
import TenantMark from '../shared/components/TenantMark'
import { useTenant } from '../shared/tenant'

export default function PortalHeader() {
  const { tenant } = useTenant()
  const { me, signOut } = useAuth()
  return (
    <header className="border-b border-line bg-white">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
        <div className="flex min-w-0 items-center gap-3">
          <TenantMark tenant={tenant} />
          <p className="truncate text-base font-extrabold tracking-[-0.02em] text-ink">
            {tenant.name}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <p className="hidden text-right text-sm sm:block">
            <span className="block font-bold text-ink">{me.membership.customer.business_name}</span>
            <span className="block text-muted">{me.user.email}</span>
          </p>
          <Button variant="outline" onClick={signOut}>
            Sign out
          </Button>
        </div>
      </div>
    </header>
  )
}
