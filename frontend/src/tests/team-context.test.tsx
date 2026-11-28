import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { setDemoToken } from '../lib/demo'
import { TeamProvider, useTeam } from '../state/TeamContext'

const { apiMock } = vi.hoisted(() => ({ apiMock: vi.fn() }))
vi.mock('../api/client', () => ({ api: apiMock }))

function Probe() {
  const { team, canManage } = useTeam()
  return (
    <div>
      <span data-testid="name">{team?.name ?? 'No team yet'}</span>
      <span data-testid="code">{canManage && team?.code ? team.code : 'hidden'}</span>
    </div>
  )
}

test('writing the demo token reloads the team without a page refresh', async () => {
  vi.stubEnv('VITE_DEMO_MODE', 'true')
  localStorage.clear()
  apiMock.mockImplementation((path: string) =>
    path === '/api/teams/mine'
      ? Promise.resolve([{ team_id: 't1', name: 'Riverbend Debate', code: 'ABC-1234' }])
      : Promise.reject(new Error('restricted')),
  )

  try {
    render(<TeamProvider><Probe /></TeamProvider>)
    expect(screen.getByTestId('name').textContent).toBe('No team yet')

    setDemoToken('issued-after-mount')

    expect((await screen.findByTestId('name')).textContent).toBe('Riverbend Debate')
    expect(screen.getByTestId('code').textContent).toBe('hidden')
  } finally {
    vi.unstubAllEnvs()
    localStorage.clear()
  }
})
