import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router'
import { accessFor, useAuth } from '../shared/auth'
import AcceptInvitePage from './AcceptInvitePage'
import { CartProvider } from './cart'
import CartPage from './CartPage'
import CataloguePage from './CataloguePage'
import CustomPage from './CustomPage'
import LandingPage from './LandingPage'
import LoginPage from './LoginPage'
import OrderPage from './OrderPage'
import OrdersPage from './OrdersPage'
import RegularOrdersPage from './RegularOrdersPage'
import { ForgotPasswordPage, ResetPasswordPage, VerifyEmailPage } from './PasswordPages'
import StatusPage from './StatusPage'

// The admin is only downloaded by the wholesaler's team, never by customers.
const AdminApp = lazy(() => import('../admin/AdminApp'))

// A wholesaler's site (e.g. bakehouse.localhost:5174). The server enforces every rule;
// these checks only decide which page to show.
export default function PortalApp() {
  const { status } = useAuth()
  if (status === 'loading') return <FullPageMessage>Loading…</FullPageMessage>

  return (
    <CartProvider>
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/accept-invite" element={<AcceptInvitePage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/verify-email" element={<VerifyEmailPage />} />
      <Route path="/welcome" element={<LandingPage />} />
      <Route path="/pages/:slug" element={<CustomPage />} />
      <Route path="/" element={<SignedIn />} />
      <Route path="/cart" element={<CustomerOnly page={<CartPage />} />} />
      <Route path="/orders" element={<CustomerOnly page={<OrdersPage />} />} />
      <Route path="/orders/:number" element={<CustomerOnly page={<OrderPage />} />} />
      <Route path="/regular-orders" element={<CustomerOnly page={<RegularOrdersPage />} />} />
      <Route path="/preview" element={<StaffPreview />} />
      <Route path="/admin/*" element={<AdminOnly />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
    </CartProvider>
  )
}

// The front page: the landing page for visitors, the right home page for everyone signed in.
function SignedIn() {
  const { status, me } = useAuth()
  if (status !== 'signedIn') return <LandingPage />
  const access = accessFor(me)
  if (access === 'cafe' || access === 'viewAs') return <CataloguePage />
  if (access === 'admin') return <Navigate to="/admin" replace />
  return <StatusPage kind={access} />
}

// Ordering pages: approved customers, or staff viewing as one. Everyone else goes home.
function CustomerOnly({ page }) {
  const { status, me } = useAuth()
  if (status !== 'signedIn') return <Navigate to="/login" replace />
  const access = accessFor(me)
  if (access !== 'cafe' && access !== 'viewAs') return <Navigate to="/" replace />
  return page
}

// "Visit site" from the admin: the team sees the catalogue as customers do, read-only.
function StaffPreview() {
  const { status, me } = useAuth()
  if (status !== 'signedIn') return <Navigate to="/login" replace />
  if (accessFor(me) !== 'admin') return <Navigate to="/" replace />
  return <CataloguePage preview />
}

// The wholesaler's team only. Everyone else goes back to their own home page.
// While viewing as a customer, the admin is closed: Exit (in the banner) goes back to it.
function AdminOnly() {
  const { status, me } = useAuth()
  if (status !== 'signedIn') return <Navigate to="/login" replace />
  if (accessFor(me) !== 'admin') return <Navigate to="/" replace />
  return (
    <Suspense fallback={<FullPageMessage>Loading…</FullPageMessage>}>
      <AdminApp />
    </Suspense>
  )
}

export function FullPageMessage({ children }) {
  return (
    <div className="flex min-h-dvh items-center justify-center bg-canvas p-6 text-muted" role="status">
      {children}
    </div>
  )
}
