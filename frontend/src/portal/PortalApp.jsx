import { Navigate, Route, Routes } from 'react-router'
import { accessFor, useAuth } from '../shared/auth'
import CataloguePage from './CataloguePage'
import LoginPage from './LoginPage'
import StatusPage from './StatusPage'

// A wholesaler's site (e.g. bakehouse.localhost:5174). The server enforces every rule;
// these checks only decide which page to show.
export default function PortalApp() {
  const { status } = useAuth()
  if (status === 'loading') return <FullPageMessage>Loading…</FullPageMessage>

  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/" element={<SignedIn />} />
      {/* TODO(phase1): /admin for the wholesaler's team. */}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

function SignedIn() {
  const { status, me } = useAuth()
  if (status !== 'signedIn') return <Navigate to="/login" replace />
  const access = accessFor(me)
  if (access === 'cafe') return <CataloguePage />
  return <StatusPage kind={access} />
}

export function FullPageMessage({ children }) {
  return (
    <div className="flex min-h-dvh items-center justify-center bg-canvas p-6 text-muted" role="status">
      {children}
    </div>
  )
}
