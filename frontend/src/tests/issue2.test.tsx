/** Role-aware UI, guide gating and per-team Drive creation fields. */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, expect, test, vi } from 'vitest'
import Admin from '../pages/Admin'
import CreateTeam from '../pages/CreateTeam'
import GigDetail from '../pages/GigDetail'
import Gigs from '../pages/Gigs'
import Guide from '../pages/Guide'
import Dashboard from '../pages/Dashboard'
import Layout from '../pages/Layout'
import { clearUserId, setUserId } from '../lib/session'

const { apiMock, context, assignMock } = vi.hoisted(() => ({
  apiMock: vi.fn(),
  context: {
    current: {
      team: { team_id: 't1', name: 'Test Team', code: 'ABC-1234', colour: '#101415' },
      canManageMembers: false,
      canManage: false,
      canPostGig: false,
      canReview: false,
      canPublishGuide: false,
    },
  },
  assignMock: vi.fn(),
}))

vi.mock('../api/client', () => ({ api: apiMock }))
vi.mock('../lib/navigation', () => ({ navigateToExternal: assignMock }))
vi.mock('../state/TeamContext', () => ({
  useTeam: () => ({
    roles: [],
    isAdmin: false,
    isOwner: false,
    myRole: { name: 'Member', colour: '#101415' },
    setTeam: vi.fn(),
    refresh: vi.fn(),
    ...context.current,
  }),
}))

const gig = {
  id: 'g1',
  team_id: 't1',
  title: 'Build the site',
  brief: 'Ship a working example.',
  category_id: 'tech',
  deadline: '2027-03-01T00:00:00Z',
  points: 100,
  status: 'submitted',
  max_groups: 1,
  open_gig: false,
}

const group = {
  id: 'grp1',
  gig_id: 'g1',
  team_id: 't1',
  name: 'Group 1',
  lead_id: 'u1',
  status: 'submitted',
  submitted_at: '2027-02-25T00:00:00Z',
  approved_at: null,
}

function volunteer() {
  context.current = {
    team: { team_id: 't1', name: 'Test Team', code: 'ABC-1234', colour: '#101415' },
    canManageMembers: false,
    canManage: false,
    canPostGig: false,
    canReview: false,
    canPublishGuide: false,
  }
}

function manager() {
  volunteer()
  context.current = { ...context.current, canManageMembers: true, canManage: true }
}

beforeEach(() => {
  apiMock.mockReset()
  apiMock.mockImplementation(() => Promise.resolve([]))
  volunteer()
  clearUserId()
  assignMock.mockReset()
})

test('navigation always shows the five volunteer links and hides manager links', () => {
  render(<MemoryRouter><Layout><p>page</p></Layout></MemoryRouter>)
  const nav = screen.getByRole('navigation', { name: 'Main navigation' })
  for (const label of ['Overview', 'Gigs', 'Guide', 'Leaderboard', 'Showcase']) {
    expect(within(nav).getByRole('link', { name: label })).toBeTruthy()
  }
  for (const label of ['Create a team', 'Join with code', 'Team admin']) {
    expect(within(nav).queryByRole('link', { name: label })).toBeNull()
  }
  expect(screen.getByRole('button', { name: 'Sign out' })).toBeTruthy()
})

test('navigation adds creation and admin links only for managers', () => {
  manager()
  render(<MemoryRouter><Layout><p>page</p></Layout></MemoryRouter>)
  const nav = screen.getByRole('navigation', { name: 'Main navigation' })
  for (const label of ['Create a team', 'Join with code', 'Team admin']) {
    expect(within(nav).getByRole('link', { name: label })).toBeTruthy()
  }
  expect(screen.getByText('ABC-1234')).toBeTruthy()
})

test('dashboard gives volunteers task, deadline and guide cards', () => {
  render(<MemoryRouter><Dashboard /></MemoryRouter>)
  expect(screen.getByText('Your tasks')).toBeTruthy()
  expect(screen.getByText('Due this week')).toBeTruthy()
  const guide = screen.getByText('Open the volunteer guide').closest('a')
  expect(guide?.getAttribute('href')).toBe('/guide')
  expect(screen.queryByText('Needs your reply')).toBeNull()
  expect(screen.queryByText('Create a team')).toBeNull()
})

test('dashboard adds Needs your reply for reviewers', () => {
  context.current.canReview = true
  render(<MemoryRouter><Dashboard /></MemoryRouter>)
  expect(screen.getByText('Needs your reply').closest('a')?.getAttribute('href'))
    .toBe('/gigs?view=needs-reply')
})

test('gigs hide the post form and default to My work for non-managers', async () => {
  setUserId('u1')
  apiMock.mockImplementation((path: string) => {
    if (String(path).startsWith('/api/gigs?')) return Promise.resolve([gig])
    if (String(path).endsWith('/groups')) return Promise.resolve([group])
    return Promise.resolve([])
  })
  render(<MemoryRouter><Gigs /></MemoryRouter>)
  expect(screen.getByRole('button', { name: 'My work' }).getAttribute('aria-pressed')).toBe('true')
  expect(screen.queryByRole('button', { name: 'Needs your reply' })).toBeNull()
  expect(screen.queryByText('Post a gig')).toBeNull()
  expect(screen.queryByLabelText('Title')).toBeNull()
  expect(await screen.findByText('Build the site')).toBeTruthy()
  expect(apiMock.mock.calls.some(([path]) => path === '/api/gigs/g1/groups')).toBe(true)
  expect(document.body.innerHTML).not.toContain('drive.google.com')
})

test('My work includes non-lead members and leads but fails closed without member_ids', async () => {
  setUserId('u1')
  const gigs = [
    gig,
    { ...gig, id: 'g2', title: 'Member gig' },
    { ...gig, id: 'g3', title: 'Other people gig' },
    { ...gig, id: 'g4', title: 'Legacy gig' },
  ]
  apiMock.mockImplementation((path: string) => {
    if (String(path).startsWith('/api/gigs?')) return Promise.resolve(gigs)
    if (path === '/api/gigs/g1/groups') {
      return Promise.resolve([{ ...group, member_ids: undefined }])
    }
    if (path === '/api/gigs/g2/groups') {
      return Promise.resolve([{ ...group, id: 'grp2', gig_id: 'g2', lead_id: 'u2', member_ids: ['u2', 'u1'] }])
    }
    if (path === '/api/gigs/g3/groups') {
      return Promise.resolve([{ ...group, id: 'grp3', gig_id: 'g3', lead_id: 'u2', member_ids: ['u2'] }])
    }
    if (path === '/api/gigs/g4/groups') {
      return Promise.resolve([{ ...group, id: 'grp4', gig_id: 'g4', lead_id: 'u3' }])
    }
    return Promise.resolve([])
  })
  render(<MemoryRouter><Gigs /></MemoryRouter>)
  expect(await screen.findByText('Member gig')).toBeTruthy()
  expect(screen.getByText('Build the site')).toBeTruthy()
  expect(screen.queryByText('Other people gig')).toBeNull()
  expect(screen.queryByText('Legacy gig')).toBeNull()
})

test('reviewers get a Needs your reply filter and can switch to the open board', async () => {
  context.current.canReview = true
  apiMock.mockImplementation((path: string) => {
    if (String(path).startsWith('/api/gigs?')) return Promise.resolve([gig])
    if (String(path).endsWith('/groups')) return Promise.resolve([group])
    return Promise.resolve([])
  })
  render(<MemoryRouter><Gigs /></MemoryRouter>)
  const reply = screen.getByRole('button', { name: 'Needs your reply' })
  fireEvent.click(reply)
  expect(reply.getAttribute('aria-pressed')).toBe('true')
  expect(await screen.findByText('Build the site')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Open board' }))
  expect(screen.getByRole('heading', { name: 'Open board' })).toBeTruthy()
})

test('gig detail hides approval for non-reviewers but keeps version and comment controls', async () => {
  apiMock.mockImplementation((path: string) => {
    if (path === '/api/gigs/g1') return Promise.resolve(gig)
    if (path === '/api/gigs/g1/groups') return Promise.resolve([group])
    if (path.endsWith('/versions') || path.endsWith('/comments')) return Promise.resolve([])
    return Promise.resolve([])
  })
  render(
    <MemoryRouter initialEntries={['/gigs/g1']}>
      <Routes><Route path="/gigs/:gigId" element={<GigDetail />} /></Routes>
    </MemoryRouter>,
  )
  expect(await screen.findByText('Build the site')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Request changes' })).toBeNull()
  expect(screen.getByLabelText('Change note')).toBeTruthy()
  expect(screen.getByLabelText('Add a comment')).toBeTruthy()

  context.current.canReview = true
  cleanup()
  render(
    <MemoryRouter initialEntries={['/gigs/g1']}>
      <Routes><Route path="/gigs/:gigId" element={<GigDetail />} /></Routes>
    </MemoryRouter>,
  )
  expect(await screen.findByRole('button', { name: 'Approve' })).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Request changes' })).toBeTruthy()
})

test('admin redirects non-managers without reading or rendering members', async () => {
  apiMock.mockImplementation((path: string) => {
    if (path.endsWith('/members')) return Promise.resolve([{
      user_id: 'u2', email: 'private@example.test', name: 'Private Person', status: 'pending', role_id: null,
    }])
    return Promise.resolve([])
  })
  render(
    <MemoryRouter initialEntries={['/admin']}>
      <Routes>
        <Route path="/admin" element={<Admin />} />
        <Route path="/dashboard" element={<p>Overview landing</p>} />
      </Routes>
    </MemoryRouter>,
  )
  expect(await screen.findByText('Overview landing')).toBeTruthy()
  expect(screen.queryByText('Pending')).toBeNull()
  expect(document.body.innerHTML).not.toContain('private@example.test')
  expect(apiMock.mock.calls.some(([path]) => String(path).endsWith('/members'))).toBe(false)
})

test('guide exposes only the opaque proxy path and hides publish from volunteers', async () => {
  apiMock.mockImplementation((path: string) => {
    if (path === '/api/guide/status') return Promise.resolve({ published: true, can_publish: false })
    if (path === '/api/guide') return Promise.resolve({
      token: 'guide-token',
      name: 'volunteer.pdf',
      mime_type: 'application/pdf',
      url: '/api/attachments/guide-token',
    })
    return Promise.resolve([])
  })
  render(<MemoryRouter><Guide /></MemoryRouter>)
  const link = await screen.findByRole('link', { name: /open the volunteer guide/i })
  expect(link.getAttribute('href')).toBe('/api/attachments/guide-token')
  expect(screen.queryByRole('button', { name: /publish guide/i })).toBeNull()
  expect(screen.queryByLabelText('Guide file')).toBeNull()
  expect(document.body.innerHTML).not.toContain('drive.google.com')
  expect(document.body.innerHTML).not.toContain('folder_id')
})

test('a volunteer with post_gig power cannot see the publish form when the server says no', async () => {
  context.current.canPostGig = true
  context.current.canPublishGuide = true
  apiMock.mockImplementation((path: string) => {
    if (path === '/api/guide/status') return Promise.resolve({ published: false, can_publish: false })
    return Promise.resolve([])
  })
  render(<MemoryRouter><Guide /></MemoryRouter>)
  expect(await screen.findByText('The volunteer guide has not been published yet.')).toBeTruthy()
  expect(screen.queryByRole('button', { name: /publish guide/i })).toBeNull()
  expect(screen.queryByLabelText('Guide file')).toBeNull()
})

test('the publish form stays hidden until the server status resolves', async () => {
  context.current.canPublishGuide = true
  let resolveStatus = (_value: { published: boolean; can_publish: boolean }) => {}
  const pending = new Promise<{ published: boolean; can_publish: boolean }>((resolve) => {
    resolveStatus = resolve
  })
  apiMock.mockImplementation((path: string) =>
    path === '/api/guide/status' ? pending : Promise.resolve([]),
  )
  render(<MemoryRouter><Guide /></MemoryRouter>)
  expect(screen.getByText('Checking guide availability…')).toBeTruthy()
  expect(screen.queryByRole('button', { name: /publish guide/i })).toBeNull()
  await act(async () => { resolveStatus({ published: false, can_publish: true }) })
  expect(await screen.findByRole('button', { name: /publish guide/i })).toBeTruthy()
})

test('managers can publish a guide file when the server allows it', async () => {
  manager() // no client-derived canPublishGuide; only /api/guide/status can open the form
  apiMock.mockImplementation((path: string, options?: RequestInit) => {
    if (path === '/api/guide/status') return Promise.resolve({ published: true, can_publish: true })
    if (path === '/api/guide/publish' && options?.method === 'POST') {
      return Promise.resolve({
        token: 'new-guide', name: 'new.pdf', mime_type: 'application/pdf', url: '/api/attachments/new-guide',
      })
    }
    if (path === '/api/guide') return Promise.resolve({
      token: 'guide-token', name: 'volunteer.pdf', mime_type: 'application/pdf', url: '/api/attachments/guide-token',
    })
    return Promise.resolve([])
  })
  render(<MemoryRouter><Guide /></MemoryRouter>)
  expect(await screen.findByRole('button', { name: /publish guide/i })).toBeTruthy()
  const file = new File(['guide'], 'new.pdf', { type: 'application/pdf' })
  fireEvent.change(screen.getByLabelText('Guide file'), { target: { files: [file] } })
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: /publish guide/i }))
  })
  const publish = apiMock.mock.calls.find(([path, options]) =>
    path === '/api/guide/publish' && options?.method === 'POST',
  )
  expect(publish?.[1]?.body).toBeInstanceOf(FormData)
  expect((publish?.[1]?.body as FormData).get('file')).toBeTruthy()
  // The component leaves multipart boundary headers to the browser/client.
  expect(publish?.[1]?.headers).toBeUndefined()
})

const callbackUri = 'https://app.example.test/api/drive/oauth/callback'
const authorizeUrl = 'https://consent.example.test/authorize'
const clientIdValue = 'client-id-value'
const clientSecretValue = 'client-secret-value'
const folderLinkValue = 'folder-link-value'

test('create team posts the exact Drive client keys and starts consent', async () => {
  apiMock.mockImplementation((path: string, options?: RequestInit) => {
    if (path === '/api/drive/oauth/defaults') return Promise.resolve({ redirect_uri: callbackUri })
    if (path === '/api/teams' && options?.method === 'POST') {
      return Promise.resolve({ team_id: 't1', name: 'Test Team', code: 'ABC-1234' })
    }
    if (path === '/api/teams/t1/drive/connect' && options?.method === 'POST') {
      return Promise.resolve({ authorize_url: authorizeUrl })
    }
    return Promise.resolve([])
  })
  render(<MemoryRouter initialEntries={['/create-team']}><CreateTeam /></MemoryRouter>)

  expect(await screen.findByText(callbackUri)).toBeTruthy()
  expect(screen.getByRole('button', { name: /copy callback uri/i })).toBeTruthy()
  expect((screen.getByLabelText(/client secret/i) as HTMLInputElement).type).toBe('password')
  expect(screen.queryByLabelText(/folder/i)).toBeNull()
  expect(screen.queryByLabelText(/connect this drive now/i)).toBeNull()

  fireEvent.change(screen.getByLabelText(/team name/i), { target: { value: 'Test Team' } })
  fireEvent.change(screen.getByLabelText(/client id/i), { target: { value: clientIdValue } })
  fireEvent.change(screen.getByLabelText(/client secret/i), { target: { value: clientSecretValue } })
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: /create team & connect drive/i }))
  })

  const create = apiMock.mock.calls.find(([path, options]) =>
    path === '/api/teams' && options?.method === 'POST',
  )
  expect(JSON.parse(String(create?.[1]?.body))).toEqual({
    name: 'Test Team',
    preset: 'Club',
    colour: '#E4572E',
    drive_client_id: clientIdValue,
    drive_client_secret: clientSecretValue,
  })
  expect(String(create?.[1]?.body)).not.toContain('drive_folder_id')
  await waitFor(() => expect(assignMock).toHaveBeenCalledWith(authorizeUrl))
  const connect = apiMock.mock.calls.find(([path, options]) =>
    path === '/api/teams/t1/drive/connect' && options?.method === 'POST',
  )
  expect(connect?.[1]).toEqual({ method: 'POST' })
  expect(connect?.[1]?.body).toBeUndefined()
  expect(apiMock.mock.calls.some(([path]) => path === '/api/drive/connect')).toBe(false)
  expect(screen.queryByLabelText(/client secret/i)).toBeNull()
  expect(document.body.innerHTML).not.toContain(clientSecretValue)
  expect(document.body.innerHTML).not.toContain(clientIdValue)
  expect(document.body.innerHTML).not.toContain(authorizeUrl)
})

test('create team uses the authorize_url from creation without a second connect call', async () => {
  apiMock.mockImplementation((path: string, options?: RequestInit) =>
    path === '/api/drive/oauth/defaults'
      ? Promise.resolve({ redirect_uri: callbackUri })
      : path === '/api/teams' && options?.method === 'POST'
        ? Promise.resolve({ team_id: 't1', name: 'Test Team', code: 'ABC-1234', authorize_url: authorizeUrl })
        : Promise.resolve([]),
  )
  render(<MemoryRouter initialEntries={['/create-team']}><CreateTeam /></MemoryRouter>)
  fireEvent.change(screen.getByLabelText(/team name/i), { target: { value: 'Test Team' } })
  fireEvent.change(screen.getByLabelText(/client id/i), { target: { value: clientIdValue } })
  fireEvent.change(screen.getByLabelText(/client secret/i), { target: { value: clientSecretValue } })
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: /create team & connect drive/i }))
  })
  await waitFor(() => expect(assignMock).toHaveBeenCalledWith(authorizeUrl))
  expect(apiMock.mock.calls.some(([path]) => path === '/api/teams/t1/drive/connect')).toBe(false)
  expect(apiMock.mock.calls.some(([path]) => path === '/api/drive/connect')).toBe(false)
  expect(document.body.innerHTML).not.toContain(clientSecretValue)
})

test('connected return links a folder with the exact body and reloads only coarse status', async () => {
  apiMock.mockImplementation((path: string, options?: RequestInit) => {
    if (path === '/api/drive/status') {
      return Promise.resolve({ connected: true, status: 'ok', hidden: 'hidden-value' })
    }
    if (path === '/api/drive/oauth/defaults') return Promise.resolve({ redirect_uri: callbackUri })
    if (path === `/api/teams/t1/drive/folder` && options?.method === 'POST') {
      return Promise.resolve({ connected: true, status: 'ok' })
    }
    return Promise.resolve([])
  })
  render(<MemoryRouter initialEntries={['/create-team?drive=connected']}><CreateTeam /></MemoryRouter>)
  const folderInput = await screen.findByLabelText(/team drive folder link/i)
  expect(screen.getByText(/google drive is connected/i)).toBeTruthy()

  fireEvent.change(folderInput, { target: { value: folderLinkValue } })
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: /link folder/i }))
  })

  expect(apiMock).toHaveBeenCalledWith('/api/teams/t1/drive/folder', {
    method: 'POST',
    body: JSON.stringify({ drive_folder_url: folderLinkValue }),
  })
  expect(apiMock.mock.calls.filter(([path]) => path === '/api/drive/status').length).toBeGreaterThanOrEqual(2)
  expect(screen.getByText(/drive connection confirmed/i)).toBeTruthy()
  expect(screen.getByText(/drive folder linked/i)).toBeTruthy()
  expect(document.body.innerHTML).not.toContain(folderLinkValue)
  expect(document.body.innerHTML).not.toContain('hidden-value')
  expect(document.body.innerHTML).not.toContain('drive.google.com')
  expect(document.body.innerHTML).not.toContain('folder_id')
})

test('Drive error returns never echo the OAuth reason', async () => {
  apiMock.mockImplementation((path: string) =>
    path === '/api/drive/oauth/defaults'
      ? Promise.resolve({ redirect_uri: callbackUri })
      : Promise.resolve([]),
  )
  render(<MemoryRouter initialEntries={['/create-team?drive=error&reason=hidden-value']}><CreateTeam /></MemoryRouter>)
  expect(await screen.findByText(/google drive could not be connected/i)).toBeTruthy()
  expect(document.body.innerHTML).not.toContain('hidden-value')
  expect(document.body.innerHTML).not.toContain('reason=')
})
