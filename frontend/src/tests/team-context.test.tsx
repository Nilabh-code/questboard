import { render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import { setAccessToken, clearAccessToken } from '../lib/session'
import { TeamProvider, useTeam } from '../state/TeamContext'

const { apiMock, granted } = vi.hoisted(() => ({
  apiMock: vi.fn(),
  granted: { current: null as null | Record<string, unknown> },
}))
vi.mock('../api/client', () => ({ api: apiMock }))

function Probe() {
  const {
    team, canManage, canManageMembers, canPostGig, canReview, canPublishGuide, myRole,
  } = useTeam()
  return (
    <div>
      <span data-testid="name">{team?.name ?? 'No team yet'}</span>
      <span data-testid="code">{canManage && team?.code ? team.code : 'hidden'}</span>
      <span data-testid="flags">
        {[canManageMembers, canPostGig, canReview, canPublishGuide].join(',')}
      </span>
      <span data-testid="role">{myRole.name}</span>
    </div>
  )
}

beforeEach(() => {
  localStorage.clear()
  granted.current = null
  apiMock.mockImplementation((path: string) => {
    if (path === '/api/teams/mine') {
      return Promise.resolve([{ team_id: 't1', name: 'Riverbend Debate', code: 'ABC-1234', colour: '#101415' }])
    }
    if (path === '/api/me/permissions' && granted.current) return Promise.resolve(granted.current)
    if (path === '/api/teams/t1/roles') {
      return Promise.resolve([{
        role_id: 'r1', team_id: 't1', name: 'Owner', colour: '#101415', icon: 'crown',
        powers: ['manage_members', 'post_gig', 'review_submissions', 'manage_content'],
        category_ids: [], is_owner: true,
      }])
    }
    return Promise.reject(new Error('restricted'))
  })
})

test('writing the backend token reloads the team without a page refresh', async () => {
  try {
    render(<TeamProvider><Probe /></TeamProvider>)
    expect(screen.getByTestId('name').textContent).toBe('No team yet')

    setAccessToken('issued-after-mount')

    expect((await screen.findByTestId('name')).textContent).toBe('Riverbend Debate')
    expect(screen.getByTestId('code').textContent).toBe('hidden')
    expect(screen.getByTestId('flags').textContent).toBe('false,false,false,false')
    // Denied admin probes are never attempted; permissions are the only source.
    expect(apiMock.mock.calls.some(([path]) => String(path).endsWith('/members'))).toBe(false)
  } finally {
    clearAccessToken()
    localStorage.clear()
  }
})

test('permissions endpoint grants capability flags and the role chip', async () => {
  granted.current = {
    team_id: 't1',
    status: 'active',
    powers: ['manage_members', 'post_gig', 'review_submissions', 'manage_content'],
    category_ids: [],
    is_admin: false,
    is_owner: true,
    can_manage_members: true,
    can_manage_roles: true,
    can_post_gig: true,
    can_review: true,
  }
  try {
    setAccessToken('issued-before-mount')
    render(<TeamProvider><Probe /></TeamProvider>)
    expect(await screen.findByText('Riverbend Debate')).toBeTruthy()
    expect(screen.getByTestId('flags').textContent).toBe('true,true,true,true')
    await waitFor(() => expect(screen.getByTestId('role').textContent).toBe('Owner'))
    expect(screen.getByTestId('code').textContent).toBe('ABC-1234')
    expect(apiMock).toHaveBeenCalledWith('/api/me/permissions')
    expect(apiMock.mock.calls.some(([path]) => String(path).endsWith('/members'))).toBe(false)
  } finally {
    clearAccessToken()
    localStorage.clear()
  }
})
