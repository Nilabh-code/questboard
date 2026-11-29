import { render, screen, fireEvent } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, test, vi, beforeEach } from 'vitest'
import Login from '../pages/Login'
import { signInWithGoogle, signOut } from '../state/AuthContext'

const mocks = vi.hoisted(() => ({
  googleSignIn: vi.fn(),
  oauthSignIn: vi.fn(),
  signOut: vi.fn().mockResolvedValue({ error: null }),
  getSession: vi.fn().mockResolvedValue({ data: { session: null } }),
  fetch: vi.fn(),
}))

vi.mock('../lib/google', () => ({
  isGoogleEnabled: () => true,
  signInWithGoogleNow: mocks.googleSignIn,
  googleRedirectUri: () => 'https://example.test/auth/google',
  consumeGoogleNonce: () => 'nonce',
}))

vi.mock('../lib/supabase', () => ({
  supabase: {
    auth: {
      signInWithOAuth: mocks.oauthSignIn,
      onAuthStateChange: vi.fn(() => ({ data: { subscription: { unsubscribe: vi.fn() } } })),
      getSession: mocks.getSession,
      signOut: mocks.signOut,
      exchangeCodeForSession: vi.fn(),
    },
  },
}))

beforeEach(() => {
  vi.clearAllMocks()
  vi.stubGlobal('fetch', mocks.fetch)
  localStorage.clear()
})

test('production login renders Google sign-in only', () => {
  render(
    <MemoryRouter
      future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
    >
      <Login />
    </MemoryRouter>,
  )

  expect(screen.getByRole('button', { name: /continue with google/i })).toBeTruthy()
  expect(screen.queryByLabelText(/user id/i)).toBeNull()
  expect(screen.queryByLabelText(/password/i)).toBeNull()
  expect(screen.queryByText(/demo/i)).toBeNull()
  expect(mocks.fetch).not.toHaveBeenCalled()

  fireEvent.click(screen.getByRole('button', { name: /continue with google/i }))
  expect(mocks.googleSignIn).toHaveBeenCalledTimes(1)
  expect(mocks.oauthSignIn).not.toHaveBeenCalled()
})

test('production sign-in uses direct Google ID-token flow and sign-out is clean', async () => {
  expect(signInWithGoogle()).toBeUndefined()
  expect(mocks.googleSignIn).toHaveBeenCalledTimes(1)
  expect(mocks.oauthSignIn).not.toHaveBeenCalled()

  await signOut()
  expect(mocks.signOut).toHaveBeenCalledTimes(1)
  expect(mocks.fetch).not.toHaveBeenCalled()
})
