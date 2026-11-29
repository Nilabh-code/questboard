import type { ReactNode } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import Admin from './pages/Admin'
import AuthCallback from './pages/AuthCallback'
import CreateTeam from './pages/CreateTeam'
import Dashboard from './pages/Dashboard'
import GigDetail from './pages/GigDetail'
import Gigs from './pages/Gigs'
import JoinTeam from './pages/JoinTeam'
import GoogleCallback from './pages/GoogleCallback'
import Layout from './pages/Layout'
import Leaderboard from './pages/Leaderboard'
import Login from './pages/Login'
import Showcase from './pages/Showcase'
import { AuthProvider, useAuth } from './state/AuthContext'
import { TeamProvider } from './state/TeamContext'
import { getDemoToken, isDemoMode } from './lib/demo'
import { ROUTES } from './lib/tokens'
import { getBasePath } from './lib/basePath'

function RequireSession({ children }: { children: ReactNode }) {
  const { session, loading } = useAuth()
  if (isDemoMode()) {
    return getDemoToken() ? <>{children}</> : <Navigate to={ROUTES.login} replace />
  }
  if (loading) return <main className="bg-paper p-12 text-ink">Checking your session…</main>
  return session ? <>{children}</> : <Navigate to={ROUTES.login} replace />
}

function withLayout(page: ReactNode) {
  return <RequireSession><Layout>{page}</Layout></RequireSession>
}

export default function App() {
  return (
    <AuthProvider>
      <TeamProvider>
        <BrowserRouter basename={getBasePath() || undefined} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
          <Routes>
            <Route path={ROUTES.login} element={<Login />} />
            <Route path={ROUTES.callback} element={<AuthCallback />} />
            <Route path="/auth/google" element={<GoogleCallback />} />
            <Route path={ROUTES.dashboard} element={withLayout(<Dashboard />)} />
            <Route path={ROUTES.createTeam} element={withLayout(<CreateTeam />)} />
            <Route path={ROUTES.joinTeam} element={withLayout(<JoinTeam />)} />
            <Route path={ROUTES.admin} element={withLayout(<Admin />)} />
            <Route path={ROUTES.gigs} element={withLayout(<Gigs />)} />
            <Route path={ROUTES.gigDetail} element={withLayout(<GigDetail />)} />
            <Route path={ROUTES.leaderboard} element={withLayout(<Leaderboard />)} />
            <Route path={ROUTES.showcase} element={withLayout(<Showcase />)} />
            <Route path="*" element={<Navigate to={ROUTES.dashboard} replace />} />
          </Routes>
        </BrowserRouter>
      </TeamProvider>
    </AuthProvider>
  )
}
