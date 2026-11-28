import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { expect, test, vi } from 'vitest'
import Login from '../pages/Login'

vi.mock('../lib/supabase', () => ({
  supabase: {
    auth: {
      signInWithOAuth: vi.fn(),
      onAuthStateChange: vi.fn(() => ({ data: { subscription: { unsubscribe: vi.fn() } } })),
      getSession: vi.fn().mockResolvedValue({ data: { session: null } }),
      signOut: vi.fn(),
      exchangeCodeForSession: vi.fn(),
    },
  },
}))

function LocationProbe() {
  return <span data-testid="path">{useLocation().pathname}</span>
}

test('demo login posts credentials, stores token and opens dashboard', async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({ access_token: 'demo-token-123' }),
  })
  vi.stubGlobal('fetch', fetchMock)
  vi.stubEnv('VITE_DEMO_MODE', 'true')
  localStorage.clear()

  try {
    render(
      <MemoryRouter
        initialEntries={['/']}
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <Login />
        <LocationProbe />
      </MemoryRouter>,
    )

    expect(screen.queryByRole('button', { name: /continue with google/i })).toBeNull()
    fireEvent.change(screen.getByLabelText('User ID'), { target: { value: 'demo-user' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'demo-pass' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    await waitFor(() => expect(screen.getByTestId('path').textContent).toBe('/dashboard'))
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/auth/login',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ user_id: 'demo-user', password: 'demo-pass' }),
      }),
    )
    expect(localStorage.getItem('questboard.demo.access_token')).toBe('demo-token-123')
  } finally {
    vi.unstubAllEnvs()
    vi.unstubAllGlobals()
    localStorage.clear()
  }
})
