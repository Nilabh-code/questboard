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

/** Backend row fixtures: every row's primary key is `id`. */
const gig = {
  id: 'g1',
  team_id: 't1',
  title: 'Build the site',
  brief: 'Ship a working example.',
  category_id: 'tech',
  deadline: '2027-03-01T00:00:00Z',
  points: 100,
  status: 'in_progress',
  max_groups: 1,
  open_gig: false,
}
const group = { id: 'grp1', gig_id: 'g1', team_id: 't1', name: 'Group 1', status: 'in_progress' }
const version = {
  id: 'v1',
  group_id: 'grp1',
  gig_id: 'g1',
  version: 1,
  note: 'First prototype',
  links: ['https://example.org/example'],
}
const comment = {
  id: 'c1',
  gig_id: 'g1',
  group_id: 'grp1',
  user_id: 'u1',
  body: 'Nice work',
  created_at: '2027-02-20T00:00:00Z',
}

let listedGigs: typeof gig[] = []
let listedGroups: typeof group[] = [group]
let listedVersions: typeof version[] = [version]
let listedComments: typeof comment[] = [comment]

beforeEach(() => {
  apiMock.mockReset()
  listedGigs = []
  listedGroups = [group]
  listedVersions = [version]
  listedComments = [comment]
  apiMock.mockImplementation((path: string, options?: RequestInit) => {
    if (path === '/api/gigs' && options?.method === 'POST') {
      return Promise.resolve({ ...gig, id: 'g9' })
    }
    if (path.startsWith('/api/gigs?')) return Promise.resolve(listedGigs)
    // Detail is the raw gig row only; groups and versions have their own lists.
    if (path === '/api/gigs/g1') return Promise.resolve(gig)
    if (path === '/api/gigs/g1/claim') return Promise.resolve(group)
    if (path === '/api/gigs/g1/groups') return Promise.resolve(listedGroups)
    if (path === '/api/gigs/g1/groups/grp1/versions') return Promise.resolve(listedVersions)
    if (path === '/api/gigs/g1/groups/grp1/comments') {
      return Promise.resolve(options?.method === 'POST' ? comment : listedComments)
    }
    if (path === '/api/gigs/g1/groups/grp1/submit') return Promise.resolve(group)
    if (path === '/api/gigs/g1/groups/grp1/approve') return Promise.resolve({ id: 'r1' })
    if (path === '/api/gigs/g1/groups/grp1/request-changes') return Promise.resolve({ id: 'r2' })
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
          id: 's1',
          gig_id: 'g2',
          group_id: 'grp2',
          title: 'Approved poster',
          brief: 'A finished gallery poster.',
          category_id: 'design',
          contributors: ['u1'],
          approved_at: '2027-02-01T00:00:00Z',
          links: ['https://example.org/poster'],
          versions: [
            {
              id: 'v9',
              links: ['/api/attachments/poster-art'],
              attachments: [
                {
                  token: 'poster-art',
                  name: 'poster.png',
                  mime_type: 'image/png',
                  url: '/api/attachments/poster-art',
                },
              ],
            },
          ],
        },
      ])
    }
    if (path.startsWith('/api/certificates?')) {
      return Promise.resolve({
        name: 'Aarav',
        points: 120,
        rank: 1,
        issued_at: '2027-03-10',
      })
    }
    if (path.startsWith('/api/teams/t1/categories')) {
      return Promise.resolve([{ id: 'tech', name: 'Tech & Coding' }])
    }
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
  expect(apiMock.mock.calls.some(([path]) => String(path).startsWith('/api/teams//'))).toBe(false)
})

test('gigs page links with the backend id, never a prefixed alias', async () => {
  listedGigs = [gig]
  render(<MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><Gigs /></MemoryRouter>)
  expect(await screen.findByRole('link', { name: /open gig/i })).toBeTruthy()
  expect(screen.getByRole('link', { name: /open gig/i }).getAttribute('href')).toBe('/gigs/g1')
  expect(document.querySelector('a[href*="undefined"]')).toBeNull()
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
  // The created row is prepended using result.id, not an invented gig_id.
  expect(await screen.findByRole('link', { name: /open gig/i })).toBeTruthy()
  expect(screen.getByRole('link', { name: /open gig/i }).getAttribute('href')).toBe('/gigs/g9')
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
  expect(screen.queryByText('Graphic Design')).toBeNull()
  expect(screen.getByText('design')).toBeTruthy()
  expect(screen.queryByText(/drive/i)).toBeNull()
  const image = document.querySelector('img[src="/api/attachments/poster-art"]')
  expect(image).toBeTruthy()
  expect(document.body.innerHTML).not.toContain('drive.google.com')
  expect(screen.getByRole('link', { name: /view work/i }).getAttribute('href')).toBe(
    'https://example.org/poster',
  )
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

test('gig detail renders versions and comments from the list endpoints', async () => {
  render(
    <MemoryRouter initialEntries={['/gigs/g1']} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Routes>
        <Route path="/gigs/:gigId" element={<GigDetail />} />
      </Routes>
    </MemoryRouter>,
  )
  expect(await screen.findByText('Build the site')).toBeTruthy()
  // Detail is a raw row: groups and versions come from dedicated list endpoints.
  expect(apiMock).toHaveBeenCalledWith('/api/gigs/g1/groups')
  expect(apiMock).toHaveBeenCalledWith('/api/gigs/g1/groups/grp1/versions')
  expect(screen.getByText('First prototype')).toBeTruthy()
  expect(await screen.findByText('Nice work')).toBeTruthy()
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

test('gig detail refetches the group list after claiming', async () => {
  listedGroups = []
  render(
    <MemoryRouter initialEntries={['/gigs/g1']} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Routes>
        <Route path="/gigs/:gigId" element={<GigDetail />} />
      </Routes>
    </MemoryRouter>,
  )
  const claim = await screen.findByRole('button', { name: /claim this gig/i })
  listedGroups = [group]
  await act(async () => {
    fireEvent.click(claim)
  })
  expect(await screen.findByRole('button', { name: /submit work/i })).toBeTruthy()
  expect(apiMock.mock.calls.filter(([path]) => path === '/api/gigs/g1/groups').length).toBeGreaterThan(1)
})
