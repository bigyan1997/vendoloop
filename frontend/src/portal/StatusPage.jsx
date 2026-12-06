import { useAuth } from '../shared/auth'
import Button from '../shared/components/Button'
import { useTenant } from '../shared/tenant'
import AuthLayout from './AuthLayout'

// What someone signed in sees when they can't order (yet).
export default function StatusPage({ kind }) {
  const { me, signOut } = useAuth()
  const { tenant } = useTenant()
  const business = me?.membership?.customer?.business_name

  const content = {
    pending: {
      title: 'Your account is waiting for approval',
      intro: `Thanks for applying${business ? ` for ${business}` : ''}. ${tenant.name} checks every new trade account. We’ll email you as soon as it’s approved, and then you can see products and place orders.`,
    },
    rejected: {
      title: 'Your application wasn’t approved',
      intro: `${tenant.name} hasn’t approved a trade account for ${business || 'this business'}. If you think this is a mistake, please contact them directly.`,
    },
    noAccount: {
      title: 'No account here yet',
      intro: `You’re signed in as ${me?.user?.email}, but you don’t have a trade account with ${tenant.name}.`,
    },
    admin: {
      title: `Welcome, ${me?.user?.full_name || 'team member'}`,
      intro: me?.two_factor?.enabled
        ? 'The wholesaler admin (orders, customers, products) is being built and will live here soon.'
        : 'Turn on two-factor sign-in to use the wholesaler admin. You can do this from the admin once it’s ready.',
    },
  }[kind]

  return (
    <AuthLayout title={content.title} intro={content.intro}>
      <p className="mb-5 text-sm text-muted">Signed in as {me?.user?.email}</p>
      <Button variant="outline" className="w-full" onClick={signOut}>
        Sign out
      </Button>
    </AuthLayout>
  )
}
