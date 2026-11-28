import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import Admin from '../pages/Admin'

vi.mock('../api/client', () => ({
  api: vi.fn().mockImplementation((path: string) =>
    path.endsWith('/members')
      ? Promise.resolve([{ user_id: 'u2', email: 'b@gmail.com', name: 'B', status: 'pending', role_id: null }])
      : Promise.resolve([]))
}))

test('admin members queue shows pending and approve button', async () => {
  render(<Admin />)
  expect(await screen.findByText('Pending')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Approve' })).toBeTruthy()
  expect(screen.queryByText(/google drive/i)).toBeNull()
})
