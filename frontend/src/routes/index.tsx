import { Navigate, Outlet, createBrowserRouter, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Shell } from '../app/Shell'
import { LoginPage } from '../features/auth/LoginPage'
import { RegisterPage } from '../features/auth/RegisterPage'
import { FarmsPage } from '../features/farmers/FarmsPage'
import { ProfilePage } from '../features/farmers/ProfilePage'
import { FpoPage } from '../features/fpo/FpoPage'
import { MembershipsPage } from '../features/fpo/MembershipsPage'
import { ListingsPage } from '../features/market/ListingsPage'
import { OrderDetailPage } from '../features/market/OrderDetailPage'
import { OrdersPage } from '../features/market/OrdersPage'
import { useAuth } from '../lib/auth'
import { canAccess, homeFor } from '../lib/roles'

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
  return <Shell />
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
      <h2 className="text-xl font-semibold">{t('welcome.title', { name: user?.name ?? '' })}</h2>
      <p className="text-muted">{t('welcome.body')}</p>
    </section>
  )
}

export const router = createBrowserRouter([
  {
    element: <PublicOnly />,
    children: [
      { path: '/login', element: <LoginPage /> },
      { path: '/register', element: <RegisterPage /> },
    ],
  },
  {
    element: <Protected />,
    children: [
      { path: '/', element: <Home /> },
      { path: '/welcome', element: <Welcome /> },
      { path: '/profile', element: <RoleGate><ProfilePage /></RoleGate> },
      { path: '/farms', element: <RoleGate><FarmsPage /></RoleGate> },
      { path: '/memberships', element: <RoleGate><MembershipsPage /></RoleGate> },
      { path: '/fpo', element: <RoleGate><FpoPage /></RoleGate> },
      { path: '/listings', element: <RoleGate><ListingsPage /></RoleGate> },
      { path: '/orders', element: <RoleGate><OrdersPage /></RoleGate> },
      { path: '/orders/:id', element: <RoleGate><OrderDetailPage /></RoleGate> },
    ],
  },
  { path: '*', element: <Navigate to="/" replace /> },
])
