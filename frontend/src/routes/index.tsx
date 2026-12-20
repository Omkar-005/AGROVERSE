import { lazy } from 'react'
import { Navigate, Outlet, createBrowserRouter, useLocation, type RouteObject } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Shell } from '../app/Shell'
import { RouteError } from '../components/RouteError'
import { LoginPage } from '../features/auth/LoginPage'
import { ChangePinPage } from '../features/auth/ChangePinPage'
import { RegisterPage } from '../features/auth/RegisterPage'
import { useAuth } from '../lib/auth'
import { canAccess, homeFor } from '../lib/roles'
const DocumentsPage = lazy(() => import('../features/farmers/DocumentsPage').then((m) => ({ default: m.DocumentsPage })))
const FarmsPage = lazy(() => import('../features/farmers/FarmsPage').then((m) => ({ default: m.FarmsPage })))
const ProfilePage = lazy(() => import('../features/farmers/ProfilePage').then((m) => ({ default: m.ProfilePage })))
const FpoPage = lazy(() => import('../features/fpo/FpoPage').then((m) => ({ default: m.FpoPage })))
const MembershipsPage = lazy(() => import('../features/fpo/MembershipsPage').then((m) => ({ default: m.MembershipsPage })))
const ListingsPage = lazy(() => import('../features/market/ListingsPage').then((m) => ({ default: m.ListingsPage })))
const OrderDetailPage = lazy(() => import('../features/market/OrderDetailPage').then((m) => ({ default: m.OrderDetailPage })))
const NotificationsPage = lazy(() => import('../features/notifications/NotificationsPage').then((m) => ({ default: m.NotificationsPage })))
const OrdersPage = lazy(() => import('../features/market/OrdersPage').then((m) => ({ default: m.OrdersPage })))
const OffersPage = lazy(() => import('../features/market/OffersPage').then((m) => ({ default: m.OffersPage })))
const RequirementsPage = lazy(() => import('../features/market/RequirementsPage').then((m) => ({ default: m.RequirementsPage })))
const LotsPage = lazy(() => import('../features/market/LotsPage').then((m) => ({ default: m.LotsPage })))
const EquipmentPage = lazy(() => import('../features/equipment/EquipmentPage').then((m) => ({ default: m.EquipmentPage })))
const BookingsPage = lazy(() => import('../features/equipment/BookingsPage').then((m) => ({ default: m.BookingsPage })))
const MyResourcesPage = lazy(() => import('../features/equipment/MyResourcesPage').then((m) => ({ default: m.MyResourcesPage })))
const PlansPage = lazy(() => import('../features/plans/PlansPage').then((m) => ({ default: m.PlansPage })))
const PlanDetailPage = lazy(() => import('../features/plans/PlanDetailPage').then((m) => ({ default: m.PlanDetailPage })))
const ResiduePage = lazy(() => import('../features/residue/ResiduePage').then((m) => ({ default: m.ResiduePage })))
const ResidueDetailPage = lazy(() => import('../features/residue/ResidueDetailPage').then((m) => ({ default: m.ResidueDetailPage })))
const SchemesPage = lazy(() => import('../features/schemes/SchemesPage').then((m) => ({ default: m.SchemesPage })))
const SchemeDetailPage = lazy(() => import('../features/schemes/SchemeDetailPage').then((m) => ({ default: m.SchemeDetailPage })))
const PinResetPage = lazy(() => import('../features/admin/PinResetPage').then((m) => ({ default: m.PinResetPage })))
const HomePage = lazy(() => import('../features/home/HomePage').then((m) => ({ default: m.HomePage })))

function PublicOnly() {
  const { user, loading } = useAuth()
  if (loading) return null
  return user ? <Navigate to="/" replace /> : <Outlet />
}

function Protected() {
  const { user, loading } = useAuth()
  const { t } = useTranslation()
  if (loading) return <p className="p-4">{t('common.loading')}</p>
  if (!user) return <Navigate to="/login" replace />
  // After an admin reset, the temporary PIN must be replaced before anything else.
  if (user.must_change_pin) return <Navigate to="/change-pin" replace />
  return <Shell />
}

function ChangePinGate() {
  const { user, loading } = useAuth()
  if (loading) return null
  return user ? <ChangePinPage /> : <Navigate to="/login" replace />
}

/** Route-level role guard (layer 1 on the client; the API enforces it again). */
function RoleGate({ children }: { children: React.ReactNode }) {
  const { user } = useAuth()
  const { pathname } = useLocation()
  if (user && !canAccess(user.role, pathname)) return <Navigate to={homeFor(user.role)} replace />
  return <>{children}</>
}

function Home() {
  const { user } = useAuth()
  return <Navigate to={user ? homeFor(user.role) : '/login'} replace />
}

function Welcome() {
  const { t } = useTranslation()
  const { user } = useAuth()
  return (
    <section className="card max-w-xl space-y-2">
      <h1 className="page-title">{t('welcome.title', { name: user?.name ?? '' })}</h1>
      <p className="text-muted">{t('welcome.body')}</p>
    </section>
  )
}

/** Every route gets the friendly error screen, so no error reaches the library's raw default. */
function guarded(rs: RouteObject[]): RouteObject[] {
  return rs.map((r) => ({ ...r, errorElement: <RouteError />, ...(r.children ? { children: guarded(r.children) } : {}) }) as RouteObject)
}

const table: RouteObject[] = [
  {
    element: <PublicOnly />,
    children: [
      { path: '/login', element: <LoginPage /> },
      { path: '/register', element: <RegisterPage /> },
    ],
  },
  { path: '/change-pin', element: <ChangePinGate /> },
  {
    element: <Protected />,
    children: [
      { path: '/', element: <Home /> },
      { path: '/welcome', element: <Welcome /> },
      { path: '/home', element: <RoleGate><HomePage /></RoleGate> },
      { path: '/offers', element: <RoleGate><OffersPage /></RoleGate> },
      { path: '/requirements', element: <RoleGate><RequirementsPage /></RoleGate> },
      { path: '/lots', element: <RoleGate><LotsPage /></RoleGate> },
      { path: '/profile', element: <RoleGate><ProfilePage /></RoleGate> },
      { path: '/farms', element: <RoleGate><FarmsPage /></RoleGate> },
      { path: '/documents', element: <RoleGate><DocumentsPage /></RoleGate> },
      { path: '/memberships', element: <RoleGate><MembershipsPage /></RoleGate> },
      { path: '/fpo', element: <RoleGate><FpoPage /></RoleGate> },
      { path: '/listings', element: <RoleGate><ListingsPage /></RoleGate> },
      { path: '/equipment', element: <RoleGate><EquipmentPage /></RoleGate> },
      { path: '/equipment/bookings', element: <RoleGate><BookingsPage /></RoleGate> },
      { path: '/equipment/mine', element: <RoleGate><MyResourcesPage /></RoleGate> },
      { path: '/plans', element: <RoleGate><PlansPage /></RoleGate> },
      { path: '/plans/:id', element: <RoleGate><PlanDetailPage /></RoleGate> },
      { path: '/residue', element: <RoleGate><ResiduePage /></RoleGate> },
      { path: '/residue/:id', element: <RoleGate><ResidueDetailPage /></RoleGate> },
      { path: '/schemes', element: <RoleGate><SchemesPage /></RoleGate> },
      { path: '/schemes/:code', element: <RoleGate><SchemeDetailPage /></RoleGate> },
      { path: '/admin/pin-reset', element: <RoleGate><PinResetPage /></RoleGate> },
      { path: '/notifications', element: <RoleGate><NotificationsPage /></RoleGate> },
      { path: '/orders', element: <RoleGate><OrdersPage /></RoleGate> },
      { path: '/orders/:id', element: <RoleGate><OrderDetailPage /></RoleGate> },
    ],
  },
  { path: '*', element: <Navigate to="/" replace /> },
]

/** Exported so tests can mount the very same table in a memory router. */
export const routes: RouteObject[] = guarded(table)

export const router = createBrowserRouter(routes)
