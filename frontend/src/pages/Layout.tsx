/** Persistent shell: team identity, role chip and admin-only join code. */
import type { ReactNode } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import { RoleChip } from '../components/ui'
import { ROUTES } from '../lib/tokens'
import ThemeToggle from '../components/ThemeToggle'
import { signOut } from '../state/AuthContext'
import { useTeam } from '../state/TeamContext'

const nav = [
  { to: ROUTES.dashboard, label: 'Overview', number: '01' },
  { to: ROUTES.createTeam, label: 'Create a team', number: '02' },
  { to: ROUTES.joinTeam, label: 'Join with code', number: '03' },
  { to: ROUTES.admin, label: 'Team admin', number: '04' },
  { to: ROUTES.gigs, label: 'Gigs', number: '05' },
  { to: ROUTES.leaderboard, label: 'Leaderboard', number: '06' },
  { to: ROUTES.showcase, label: 'Showcase', number: '07' },
]

export default function Layout({ children }: { children: ReactNode }) {
  const navigate = useNavigate()
  const { team, myRole, canManage, setTeam } = useTeam()

  async function handleSignOut() {
    await signOut().catch(() => {})
    setTeam(null)
    navigate(ROUTES.login)
  }

  return (
    <div className="qb-shell qb-reveal bg-paper text-ink">
      <aside className="qb-sidebar">
        <div>
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <span aria-hidden="true" className="h-3 w-3 bg-vermilion" />
              <NavLink to={ROUTES.dashboard} className="font-display text-xl font-semibold tracking-[-0.04em]">
                Questboard
              </NavLink>
            </div>
            <ThemeToggle />
          </div>
          <p className="mt-3 text-sm opacity-60">Teams, made legible.</p>
        </div>

        <nav aria-label="Main navigation" className="qb-nav mt-12">
          {nav.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === ROUTES.dashboard}
              className="qb-navlink"
            >
              <span className="qb-navnum" aria-hidden="true">{item.number}</span>
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="mt-auto pt-12">
          <div className="qb-rule pt-6">
            <span className="qb-label">Your team</span>
            <p className="mt-2 font-display text-2xl leading-tight tracking-[-0.03em]">
              {team?.name ?? 'No team yet'}
            </p>
            <div className="mt-4">
              <RoleChip name={myRole.name} colour={myRole.colour} />
            </div>
            {canManage && team?.code && (
              <div className="mt-6">
                <span className="qb-label">Team code</span>
                <div className="qb-code mt-2">{team.code}</div>
                <p className="mt-2 text-xs opacity-60">Visible to owners and admins only.</p>
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={() => { void handleSignOut() }}
            className="mt-8 font-display text-sm underline underline-offset-4 opacity-70 hover:text-vermilion"
          >
            Sign out
          </button>
        </div>
      </aside>

      <main className="qb-main">{children}</main>
    </div>
  )
}
