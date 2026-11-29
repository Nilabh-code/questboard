import { act, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, expect, test, vi } from 'vitest'
import Gigs from '../pages/Gigs'
import GigDetail from '../pages/GigDetail'
import Leaderboard from '../pages/Leaderboard'
import Showcase from '../pages/Showcase'
import { ROUTES } from '../lib/tokens'

const { apiMock } = vi.hoisted(() => ({ apiMock: vi.fn() }))

vi.mock('../api/client', () => ({ api: apiMock }))
vi.mock('../state/TeamContext', () => ({
  useTeam: () => ({
    team: { team_id: 't1', name: 'Test Team' },
    roles: [],
    canManage: true,
    myRole: { name: 'Lead', colour: '#101415' },
    setTeam: vi.fn(),
    refresh: vi.fn(),
  }),
}))

const gig = {
  gig_id: 'g1',
  team_id: 't1',
  title: 'Build the site',
  brief: 'Ship a working demo.',
  category_id: 'tech',
  category_name: 'Tech & Coding',
  deadline: '2027-03-01T00:00:00Z',
  points: 100,
  status: 'in_progress',
  max_groups: 1,
  open_gig: false,
  groups: [
    {
      group_id: 'grp1',
      status: 'in_progress',
      members: ['u1'],
      versions: [
        { version_id: 'v1', number: 1, note: 'First prototype', links: ['https://example.org/demo'] },
      ],
    },
  ],
}

beforeEach(() => {
  apiMock.mockReset()
  apiMock.mockImplementation((path: string, options?: RequestInit) => {
    if (path.startsWith('/api/gigs?')) return Promise.resolve([])
    if (path === '/api/gigs/g1') return Promise.resolve(gig)
    if (path.startsWith('/api/leaderboard?')) {
      return Promise.resolve([
        { user_id: 'u1', name: 'Aarav', points: 120, rank: 1 },
        { user_id: 'u2', name: 'Bina', points: 90, rank: 2 },
        { user_id: 'u3', name: 'Cara', points: 60, rank: 3 },
        { user_id: 'u4', name: 'Dev', points: 30, rank: 4 },
      ])
    }
    if (path.startsWith('/api/showcase?')) {
      return Promise.resolve([
        {
          gig_id: 'g2',
          title: 'Approved poster',
          brief: 'A finished gallery poster.',
          category_name: 'Graphic Design',
          contributors: ['u1'],
          approved_at: '2027-02-01T00:00:00Z',
          links: ['https://example.org/poster'],
        },
      ])
    }
    if (path.startsWith('/api/certificates?')) {
      return Promise.resolve({
        user_id: 'u1',
        name: 'Aarav',
        points: 120,
        rank: 1,
        issued_at: '2027-03-10',
      })
    }
    if (path.startsWith('/api/teams/t1/categories')) {
      return Promise.resolve([{ id: 'tech', name: 'Tech & Coding' }])
    }
    if (options?.method === 'POST') return Promise.resolve({ ...gig, gig_id: 'g9' })
    return Promise.resolve([])
  })
})

test('phase 2 route constants are stable', () => {
  expect(ROUTES.gigs).toBe('/gigs')
  expect(ROUTES.gigDetail).toBe('/gigs/:gigId')
  expect(ROUTES.leaderboard).toBe('/leaderboard')
  expect(ROUTES.showcase).toBe('/showcase')
})

test('gigs page shows an empty state and a create form', async () => {
  render(<MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><Gigs /></MemoryRouter>)
  expect(await screen.findByText(/no gigs on the board yet/i)).toBeTruthy()
  expect(screen.getByLabelText('Title')).toBeTruthy()
  expect(screen.getByLabelText('Brief')).toBeTruthy()
  expect(screen.getByLabelText('Category')).toBeTruthy()
  expect(screen.getByLabelText('Deadline')).toBeTruthy()
  expect(screen.getByRole('button', { name: /post a gig/i })).toBeTruthy()
  expect(screen.queryByText(/drive/i)).toBeNull()
})

test('gigs page posts the create payload through the api client', async () => {
  render(<MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><Gigs /></MemoryRouter>)
  await screen.findByText(/no gigs on the board yet/i)
  fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'New gig' } })
  fireEvent.change(screen.getByLabelText('Brief'), { target: { value: 'Do the work' } })
  fireEvent.change(screen.getByLabelText('Category'), { target: { value: 'tech' } })
  fireEvent.change(screen.getByLabelText('Deadline'), { target: { value: '2027-03-01' } })
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: /post a gig/i }))
  })
  const post = apiMock.mock.calls.find((call) => call[0] === '/api/gigs')
  expect(post?.[1]).toEqual(expect.objectContaining({ method: 'POST' }))
  expect(JSON.parse(String(post?.[1]?.body))).toEqual(expect.objectContaining({
    title: 'New gig',
    brief: 'Do the work',
    category_id: 'tech',
  }))
})

test('leaderboard crowns the top three only', async () => {
  render(<MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><Leaderboard /></MemoryRouter>)
  expect(await screen.findByText('Aarav')).toBeTruthy()
  expect(screen.getByText('Bina')).toBeTruthy()
  expect(screen.getByText('Cara')).toBeTruthy()
  expect(screen.getByRole('img', { name: 'Gold crown' })).toBeTruthy()
  expect(screen.getByRole('img', { name: 'Silver crown' })).toBeTruthy()
  expect(screen.getByRole('img', { name: 'Bronze crown' })).toBeTruthy()
  expect(screen.queryByRole('img', { name: 'Gold crown' })?.textContent).toBe('♛')
  expect(screen.getByText('120')).toBeTruthy()
})

test('showcase renders approved cards without drive copy', async () => {
  render(<MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><Showcase /></MemoryRouter>)
  expect(await screen.findByText('Approved poster')).toBeTruthy()
  expect(screen.getByText('A finished gallery poster.')).toBeTruthy()
  expect(screen.getByText('Graphic Design')).toBeTruthy()
  expect(screen.queryByText(/drive/i)).toBeNull()
})

test('showcase opens a printable certificate for a recipient', async () => {
  const print = vi.fn()
  Object.defineProperty(window, 'print', { value: print, configurable: true })
  render(<MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><Showcase /></MemoryRouter>)
  expect(await screen.findByText('Approved poster')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: /certificate/i }))
  expect(await screen.findByText(/certificate of achievement/i)).toBeTruthy()
  expect(apiMock).toHaveBeenCalledWith('/api/certificates?team_id=t1&user_id=u1')
  fireEvent.click(screen.getByRole('button', { name: /print certificate/i }))
  expect(print).toHaveBeenCalled()
})

test('gig detail renders versions and a submit button', async () => {
  render(
    <MemoryRouter initialEntries={['/gigs/g1']} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Routes>
        <Route path="/gigs/:gigId" element={<GigDetail />} />
      </Routes>
    </MemoryRouter>,
  )
  expect(await screen.findByText('Build the site')).toBeTruthy()
  expect(screen.getByText('First prototype')).toBeTruthy()
  expect(screen.getByRole('button', { name: /submit work/i })).toBeTruthy()
})

test('gig detail submits the group through the api client', async () => {
  render(
    <MemoryRouter initialEntries={['/gigs/g1']} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Routes>
        <Route path="/gigs/:gigId" element={<GigDetail />} />
      </Routes>
    </MemoryRouter>,
  )
  expect(await screen.findByText('First prototype')).toBeTruthy()
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: /submit work/i }))
  })
  expect(apiMock).toHaveBeenCalledWith('/api/gigs/g1/groups/grp1/submit', expect.objectContaining({ method: 'POST' }))
})
