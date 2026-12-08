import { BrowserRouter, Link, Route, Routes } from 'react-router'
import HomePage from './HomePage'
import { PrivacyPage, TermsPage } from './LegalPage'
import LoginPage from './LoginPage'
import PricingPage from './PricingPage'
import SiteLayout from './SiteLayout'
import usePageTitle from './usePageTitle'
import StartPage from './StartPage'

// Vendoloop's own website (vendoloop.com.au). Loaded only on the root domain: wholesaler
// sites never download it, and this site never downloads the portal or admin.
export default function MarketingApp() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/pricing" element={<PricingPage />} />
        <Route path="/start" element={<StartPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/privacy" element={<PrivacyPage />} />
        <Route path="/terms" element={<TermsPage />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </BrowserRouter>
  )
}

function NotFound() {
  usePageTitle('Page not found')
  return (
    <SiteLayout>
      <div className="mx-auto max-w-[760px] px-5 py-24 sm:px-8">
        <h1 className="text-4xl sm:text-5xl">Page not found</h1>
        <p className="mt-4 text-lg text-body">That page doesn’t exist. It may have moved.</p>
        <Link to="/" className="mt-6 inline-flex min-h-11 items-center font-bold text-primary hover:underline">
          ← Go to the homepage
        </Link>
      </div>
    </SiteLayout>
  )
}
