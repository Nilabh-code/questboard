import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, expect, test, vi } from 'vitest'
import Admin from '../pages/Admin'

const { apiMock, context, assignMock } = vi.hoisted(() => ({
  apiMock: vi.fn(),
  context: { current: { canManageMembers: true, canManage: true } },
  assignMock: vi.fn(),
}))

vi.mock('../api/client', () => ({ api: apiMock }))
vi.mock('../lib/navigation', () => ({ navigateToExternal: assignMock }))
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

const connectUrl = 'https://consent.example.test/reconnect'

beforeEach(() => {
  cleanup()
  apiMock.mockReset()
  assignMock.mockReset()
  context.current.canManageMembers = true
  context.current.canManage = true
  apiMock.mockImplementation((path: string) =>
    path.endsWith('/members')
      ? Promise.resolve([{ user_id: 'u2', email: 'b@gmail.com', name: 'B', status: 'pending', role_id: null }])
      : path === '/api/drive/status'
        ? Promise.resolve({ connected: true, status: 'ok' })
        : Promise.resolve([]),
  )
})

test('admin members queue shows pending and approve button for a manager', async () => {
  render(<Admin />)
  expect(await screen.findByText('Pending')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Approve' })).toBeTruthy()
})

test('admin Drive panel shows only coarse connected status', async () => {
  apiMock.mockImplementation((path: string) =>
    path === '/api/drive/status'
      ? Promise.resolve({ connected: true, status: 'ok', hidden: 'hidden-value' })
      : Promise.resolve([]),
  )
  render(<Admin />)
  expect(await screen.findByText(/connected — team files use your drive/i)).toBeTruthy()
  expect(screen.queryByRole('button', { name: /reconnect drive/i })).toBeNull()
  expect(document.body.innerHTML).not.toContain('hidden-value')
  expect(document.body.innerHTML).not.toContain('drive.google.com')
  expect(document.body.innerHTML).not.toContain('folder_id')
})

test('admin Drive panel reconnects with the new team-scoped connect call', async () => {
  apiMock.mockImplementation((path: string, options?: RequestInit) => {
    if (path === '/api/drive/status') return Promise.resolve({ connected: false, status: 'reconnect' })
    if (path === '/api/teams/t1/drive/connect' && options?.method === 'POST') {
      return Promise.resolve({ authorize_url: connectUrl })
    }
    return Promise.resolve([])
  })
  render(<Admin />)
  const reconnect = await screen.findByRole('button', { name: /reconnect drive/i })
  await act(async () => {
    fireEvent.click(reconnect)
  })
  const connect = apiMock.mock.calls.find(([path, options]) =>
    path === '/api/teams/t1/drive/connect' && options?.method === 'POST',
  )
  expect(connect?.[1]).toEqual({ method: 'POST' })
  expect(connect?.[1]?.body).toBeUndefined()
  expect(apiMock.mock.calls.some(([path]) => path === '/api/drive/connect')).toBe(false)
  expect(assignMock).toHaveBeenCalledWith(connectUrl)
})

test('non-managers are redirected before any admin status is read', async () => {
  context.current.canManageMembers = false
  context.current.canManage = false
  apiMock.mockImplementation(() => Promise.resolve([]))
  render(
    <MemoryRouter initialEntries={['/admin']}>
      <Routes>
        <Route path="/admin" element={<Admin />} />
        <Route path="/dashboard" element={<p>Overview landing</p>} />
      </Routes>
    </MemoryRouter>,
  )
  await act(async () => {})
  expect(await screen.findByText('Overview landing')).toBeTruthy()
  expect(apiMock.mock.calls.some(([path]) => path === '/api/drive/status')).toBe(false)
  expect(document.body.innerHTML).not.toContain('Google Drive')
})
