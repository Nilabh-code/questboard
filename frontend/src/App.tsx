import type { ReactNode } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import AuthCallback from './pages/AuthCallback'
import Dashboard from './pages/Dashboard'
import Login from './pages/Login'
import { AuthProvider, useAuth } from './state/AuthContext'
import { getDemoToken, isDemoMode } from './lib/demo'
import { ROUTES } from './lib/tokens'

function RequireSession({ children }: { children: ReactNode }) {
  const { session, loading } = useAuth()
  if (isDemoMode()) {
    return getDemoToken() ? <>{children}</> : <Navigate to={ROUTES.login} replace />
  }
  if (loading) return <main className="bg-paper p-12 text-ink">Checking your session…</main>
  return session ? <>{children}</> : <Navigate to={ROUTES.login} replace />
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <Routes>
          <Route path={ROUTES.login} element={<Login />} />
          <Route path={ROUTES.callback} element={<AuthCallback />} />
          <Route path={ROUTES.dashboard} element={<RequireSession><Dashboard /></RequireSession>} />
          <Route path="*" element={<Navigate to={ROUTES.dashboard} replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
