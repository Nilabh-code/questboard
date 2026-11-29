import { render, screen, fireEvent } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, test, vi, beforeEach } from 'vitest'
import Login from '../pages/Login'
import { signInWithGoogle, signOut } from '../state/AuthContext'
import { getAccessToken, getUserId, setAccessToken, setUserId } from '../lib/session'

const mocks = vi.hoisted(() => ({
  googleSignIn: vi.fn(),
  fetch: vi.fn(),
}))

vi.mock('../lib/google', () => ({
  isGoogleEnabled: () => true,
  signInWithGoogleNow: mocks.googleSignIn,
  googleRedirectUri: () => 'https://example.test/auth/google',
  consumeGoogleNonce: () => 'nonce',
}))

// No Supabase SDK or auth state is present in the production app.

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
})

test('production sign-in uses direct Google ID-token flow and sign-out clears the app token', () => {
  expect(signInWithGoogle()).toBeUndefined()
  expect(mocks.googleSignIn).toHaveBeenCalledTimes(1)

  setAccessToken('backend-issued-token')
  setUserId('google-sub-123')
  expect(getAccessToken()).toBe('backend-issued-token')
  expect(getUserId()).toBe('google-sub-123')

  signOut()
  expect(getAccessToken()).toBeNull()
  expect(getUserId()).toBeNull()
  expect(mocks.fetch).not.toHaveBeenCalled()
})
