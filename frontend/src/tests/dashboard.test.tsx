import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, test, vi } from 'vitest'
import Dashboard from '../pages/Dashboard'
import Login from '../pages/Login'

const { directSignInMock, context } = vi.hoisted(() => ({
  directSignInMock: vi.fn(),
  context: {
    current: {
      team: { team_id: 't1', name: 'Test Team' },
      canManageMembers: true,
      canManage: true,
      canReview: false,
    },
  },
}))
vi.mock('../lib/google', () => ({
  isGoogleEnabled: () => true,
  signInWithGoogleNow: directSignInMock,
  googleRedirectUri: () => 'https://example.test/auth/google',
  consumeGoogleNonce: () => 'nonce',
}))
vi.mock('../state/TeamContext', () => ({
  useTeam: () => ({
    ...context.current,
    roles: [],
    canPostGig: false,
    canPublishGuide: false,
    isAdmin: false,
    isOwner: false,
    myRole: { name: 'Lead', colour: '#101415' },
    setTeam: vi.fn(),
    refresh: vi.fn(),
  }),
}))

test('manager dashboard keeps creation, join and admin cards', () => {
  context.current.canManageMembers = true
  render(
    <MemoryRouter>
      <Dashboard />
    </MemoryRouter>,
  )
  expect(screen.getByText('Create a team')).toBeTruthy()
  expect(screen.getByText('Join with code')).toBeTruthy()
  expect(screen.getByText('Team admin')).toBeTruthy()
  expect(screen.queryByText(/drive/i)).toBeNull()
  expect(screen.queryByText('Your tasks')).toBeNull()
})

test('google login button starts the direct Google ID-token flow', () => {
  render(
    <MemoryRouter>
      <Login />
    </MemoryRouter>,
  )
  fireEvent.click(screen.getByRole('button', { name: /continue with google/i }))
  expect(directSignInMock).toHaveBeenCalledTimes(1)
})
