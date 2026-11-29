/** Shared names: the router and the dashboard must never drift apart. */
export const productName = 'Questboard'

export const colours = {
  ink: '#101415',
  paper: '#F3EFE6',
  vermilion: '#E4572E',
  mint: '#2A9D8F',
} as const

export const ROUTES = {
  login: '/',
  callback: '/auth/callback',
  dashboard: '/dashboard',
  createTeam: '/create-team',
  joinTeam: '/join-team',
  admin: '/admin',
  gigs: '/gigs',
  gigDetail: '/gigs/:gigId',
  leaderboard: '/leaderboard',
  showcase: '/showcase',
} as const

/** Deep link to one gig; ids are encoded once, here. */
export function gigHref(gigId: string): string {
  return `${ROUTES.gigs}/${encodeURIComponent(gigId)}`
}
