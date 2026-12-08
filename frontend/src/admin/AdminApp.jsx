import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router'
import { useAuth } from '../shared/auth'
import AdminLayout from './AdminLayout'
import DashboardPage from './DashboardPage'
import TwoFactorSetupPage from './TwoFactorSetupPage'
import CafePage from './cafes/CafePage'
import CafesListPage from './cafes/CafesListPage'
import CafeTypesPage from './cafes/CafeTypesPage'
import CategoriesPage from './catalog/CategoriesPage'
import PrivacyGroupsPage from './catalog/PrivacyGroupsPage'
import ProductPage from './catalog/ProductPage'
import ProductsPage from './catalog/ProductsPage'
import SuppliersPage from './catalog/SuppliersPage'
import OrderPage from './orders/OrderPage'
import OrdersPage from './orders/OrdersPage'
import CafePricingPage from './pricing/CafePricingPage'
import CafesPage from './pricing/CafesPage'
import GroupsPage from './pricing/GroupsPage'
import PriceListPage from './pricing/PriceListPage'
import PriceListsPage from './pricing/PriceListsPage'
import PagesPage from './pages/PagesPage'
import AccountPage from './settings/AccountPage'
import LandingSettingsPage from './settings/LandingSettingsPage'
import SettingsPage from './settings/SettingsPage'
import TeamPage from './settings/TeamPage'
import { Loading } from '../shared/components/ui'

// The page editor brings the rich-text editor library with it, so it's only downloaded
// when someone opens a page here (customers never load it).
const PageEditorPage = lazy(() => import('./pages/PageEditorPage'))

function PageEditor() {
  return (
    <Suspense fallback={<Loading />}>
      <PageEditorPage />
    </Suspense>
  )
}

// /admin/* for the wholesaler's owners and staff. The API refuses admin calls until
// two-factor sign-in is on, so that's the first stop for anyone who hasn't set it up.
export default function AdminApp() {
  const { me } = useAuth()
  if (!me.two_factor?.enabled) return <TwoFactorSetupPage />

  return (
    <AdminLayout>
      <Routes>
        <Route index element={<DashboardPage />} />
        <Route path="orders" element={<OrdersPage />} />
        <Route path="orders/:number" element={<OrderPage />} />
        <Route path="cafes" element={<CafesListPage />} />
        <Route path="cafes/:id" element={<CafePage />} />
        <Route path="cafe-types" element={<CafeTypesPage />} />
        <Route path="privacy-groups" element={<PrivacyGroupsPage />} />
        <Route path="products" element={<ProductsPage />} />
        <Route path="products/new" element={<ProductPage />} />
        <Route path="products/:id" element={<ProductPage />} />
        <Route path="categories" element={<CategoriesPage />} />
        <Route path="suppliers" element={<SuppliersPage />} />
        <Route path="pricing/cafes" element={<CafesPage />} />
        <Route path="pricing/cafes/:id" element={<CafePricingPage />} />
        <Route path="pricing/lists" element={<PriceListsPage />} />
        <Route path="pricing/lists/:id" element={<PriceListPage />} />
        <Route path="pricing/groups" element={<GroupsPage />} />
        <Route path="team" element={<TeamPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="landing" element={<LandingSettingsPage />} />
        <Route path="pages" element={<PagesPage />} />
        <Route path="pages/new" element={<PageEditor />} />
        <Route path="pages/:id" element={<PageEditor />} />
        <Route path="account" element={<AccountPage />} />
        <Route path="*" element={<Navigate to="/admin" replace />} />
      </Routes>
    </AdminLayout>
  )
}
