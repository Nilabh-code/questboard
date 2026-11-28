import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, test, vi } from 'vitest'
import Dashboard from '../pages/Dashboard'
import Login from '../pages/Login'

const { signInWithOAuthMock } = vi.hoisted(() => ({ signInWithOAuthMock: vi.fn() }))
vi.mock('../lib/supabase', () => ({
  supabase: {
    auth: {
      signInWithOAuth: signInWithOAuthMock,
      onAuthStateChange: vi.fn(),
      getSession: vi.fn().mockResolvedValue({ data: { session: null } }),
    },
  },
}))

test('dashboard offers exactly create and join', () => {
  render(
    <MemoryRouter>
      <Dashboard />
    </MemoryRouter>,
  )
  expect(screen.getByText('Create a team')).toBeTruthy()
  expect(screen.getByText('Join with code')).toBeTruthy()
  expect(screen.queryByText(/drive/i)).toBeNull()
})

test('google login button calls signInWithOAuth with google', () => {
  render(
    <MemoryRouter>
      <Login />
    </MemoryRouter>,
  )
  fireEvent.click(screen.getByRole('button', { name: /continue with google/i }))
  expect(signInWithOAuthMock).toHaveBeenCalledWith(expect.objectContaining({ provider: 'google' }))
})
