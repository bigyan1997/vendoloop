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
import CafePricingPage from './pricing/CafePricingPage'
import CafesPage from './pricing/CafesPage'
import GroupsPage from './pricing/GroupsPage'
import PriceListPage from './pricing/PriceListPage'
import PriceListsPage from './pricing/PriceListsPage'
import AccountPage from './settings/AccountPage'
import SettingsPage from './settings/SettingsPage'
import TeamPage from './settings/TeamPage'

// /admin/* for the wholesaler's owners and staff. The API refuses admin calls until
// two-factor sign-in is on, so that's the first stop for anyone who hasn't set it up.
export default function AdminApp() {
  const { me } = useAuth()
  if (!me.two_factor?.enabled) return <TwoFactorSetupPage />

  return (
    <AdminLayout>
      <Routes>
        <Route index element={<DashboardPage />} />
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
        <Route path="account" element={<AccountPage />} />
        <Route path="*" element={<Navigate to="/admin" replace />} />
      </Routes>
    </AdminLayout>
  )
}
