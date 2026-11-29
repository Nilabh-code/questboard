import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import Admin from '../pages/Admin'

const { apiMock, context } = vi.hoisted(() => ({
  apiMock: vi.fn(),
  context: { current: { canManageMembers: true, canManage: true } },
}))

vi.mock('../api/client', () => ({ api: apiMock }))
vi.mock('../state/TeamContext', () => ({
  useTeam: () => ({
    team: { team_id: 't1', name: 'Test Team', code: 'ABC-1234' },
    roles: [],
    myRole: { name: 'Owner', colour: '#101415' },
    setTeam: vi.fn(),
    refresh: vi.fn(),
    ...context.current,
  }),
}))

apiMock.mockImplementation((path: string) =>
  path.endsWith('/members')
    ? Promise.resolve([{ user_id: 'u2', email: 'b@gmail.com', name: 'B', status: 'pending', role_id: null }])
    : Promise.resolve([]),
)

test('admin members queue shows pending and approve button for a manager', async () => {
  context.current.canManageMembers = true
  render(<Admin />)
  expect(await screen.findByText('Pending')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Approve' })).toBeTruthy()
  expect(screen.queryByText(/google drive/i)).toBeNull()
})
