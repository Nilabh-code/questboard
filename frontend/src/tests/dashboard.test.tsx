import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, test, vi } from 'vitest'
import Dashboard from '../pages/Dashboard'
import Login from '../pages/Login'

const { signInWithOAuthMock, directSignInMock } = vi.hoisted(() => ({
  signInWithOAuthMock: vi.fn(),
  directSignInMock: vi.fn(),
}))
vi.mock('../lib/supabase', () => ({
  supabase: {
    auth: {
      signInWithOAuth: signInWithOAuthMock,
      onAuthStateChange: vi.fn(),
      getSession: vi.fn().mockResolvedValue({ data: { session: null } }),
    },
  },
}))
vi.mock('../lib/google', () => ({
  isGoogleEnabled: () => true,
  signInWithGoogleNow: directSignInMock,
  googleRedirectUri: () => 'https://example.test/auth/google',
  consumeGoogleNonce: () => 'nonce',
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

test('google login button starts the direct Google ID-token flow', () => {
  render(
    <MemoryRouter>
      <Login />
    </MemoryRouter>,
  )
  fireEvent.click(screen.getByRole('button', { name: /continue with google/i }))
  expect(directSignInMock).toHaveBeenCalledTimes(1)
  expect(signInWithOAuthMock).not.toHaveBeenCalled()
})
