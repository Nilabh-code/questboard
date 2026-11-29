/** Task 4: category-aware, opaque-reference attachment UI. */
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import GigDetail from '../pages/GigDetail'
import { AttachmentGallery } from '../components/AttachmentPicker'
import { getAccessToken } from '../lib/session'

const { apiMock, fetchMock } = vi.hoisted(() => ({
  apiMock: vi.fn(),
  fetchMock: vi.fn(),
}))

vi.mock('../api/client', () => ({ api: apiMock }))

const gig = {
  id: 'g1',
  team_id: 't1',
  title: 'Build the site',
  brief: 'Ship a working example.',
  category_id: 'cat-art',
  deadline: '2027-03-01T00:00:00Z',
  points: 100,
  status: 'in_progress',
  max_groups: 1,
  open_gig: false,
}
const group = { id: 'grp1', gig_id: 'g1', team_id: 't1', name: 'Group 1', status: 'in_progress' }

let categoryName = 'Art & Craft'
let versions: Array<Record<string, unknown>> = []

function mountedGigDetail() {
  return render(
    <MemoryRouter initialEntries={['/gigs/g1']} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Routes>
        <Route path="/gigs/:gigId" element={<GigDetail />} />
      </Routes>
    </MemoryRouter>,
  )
}

async function loaded() {
  const view = mountedGigDetail()
  expect(await screen.findByText('Build the site')).toBeTruthy()
  expect(await screen.findByRole('button', { name: /submit work/i })).toBeTruthy()
  expect(await screen.findByText('Add a version')).toBeTruthy()
  return view
}

beforeEach(() => {
  apiMock.mockReset()
  fetchMock.mockReset()
  categoryName = 'Art & Craft'
  versions = []
  window.localStorage.setItem('questboard.access_token', 'app-token')
  vi.stubGlobal('fetch', fetchMock)
  apiMock.mockImplementation((path: string, options?: RequestInit) => {
    if (path === '/api/gigs/g1') return Promise.resolve(gig)
    if (path === '/api/gigs/g1/groups') return Promise.resolve([group])
    if (path === '/api/teams/t1/categories') {
      return Promise.resolve([{ id: 'cat-art', name: categoryName, team_id: 't1' }])
    }
    if (path === '/api/gigs/g1/groups/grp1/versions') {
      if (options?.method === 'POST') return Promise.resolve({ ...versions[0], id: 'v2' })
      return Promise.resolve(versions)
    }
    if (path === '/api/gigs/g1/groups/grp1/comments') return Promise.resolve([])
    return Promise.resolve([])
  })
  fetchMock.mockImplementation(async (_url: string, options?: RequestInit) => {
    const body = options?.body as FormData
    const file = body?.get('file')
    const token = typeof file === 'object' && file instanceof File ? `tok-${file.name}` : 'tok-upload'
    return {
      ok: true,
      status: 201,
      text: async () => JSON.stringify({
        token,
        name: file instanceof File ? file.name : 'file',
        mime_type: file instanceof File ? file.type : 'application/octet-stream',
        url: '/api/attachments/' + token,
      }),
    }
  })
})

afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

async function upload(file: File, label: RegExp) {
  const input = screen.getByLabelText(label) as HTMLInputElement
  await act(async () => {
    fireEvent.change(input, { target: { files: [file] } })
  })
  await waitFor(() => expect(screen.getByText(file.name)).toBeTruthy())
}

test('art and craft gets gallery and camera inputs, never a Drive URL', async () => {
  await loaded()
  const gallery = screen.getByLabelText(/add from gallery/i) as HTMLInputElement
  const camera = screen.getByLabelText(/open camera/i) as HTMLInputElement
  expect(gallery.type).toBe('file')
  expect(gallery.getAttribute('accept')).toBe('image/*')
  expect(gallery.hasAttribute('capture')).toBe(false)
  expect(camera.type).toBe('file')
  expect(camera.getAttribute('accept')).toBe('image/*')
  expect(camera.getAttribute('capture')).toBe('environment')
  expect(screen.getByLabelText(/add a link/i)).toBeTruthy()
  expect(screen.getByLabelText(/add a file/i)).toBeTruthy()
  expect(screen.queryByLabelText(/github/i)).toBeNull()
  expect(document.body.textContent).not.toMatch(/drive/i)
  expect(document.body.innerHTML).not.toContain('drive.google.com')
})

test('coders get GitHub, link, image and video inputs', async () => {
  categoryName = 'Tech/Coding'
  await loaded()
  expect(await screen.findByLabelText(/github/i)).toBeTruthy()
  expect(screen.getByLabelText(/add a link/i)).toBeTruthy()
  expect((screen.getByLabelText(/add an image/i) as HTMLInputElement).getAttribute('accept')).toBe('image/*')
  expect((screen.getByLabelText(/add a video/i) as HTMLInputElement).getAttribute('accept')).toBe('video/*')
  expect(screen.getByLabelText(/add a file/i)).toBeTruthy()
  expect(screen.queryByLabelText(/add from gallery/i)).toBeNull()
  expect(screen.queryByLabelText(/open camera/i)).toBeNull()
})

test('every category accepts links and files', async () => {
  categoryName = 'Logistics'
  await loaded()
  expect(screen.getByLabelText(/add a link/i)).toBeTruthy()
  expect(screen.getByLabelText(/add a file/i)).toBeTruthy()
  expect(screen.getByLabelText(/add an image/i)).toBeTruthy()
  expect(screen.getByLabelText(/add a video/i)).toBeTruthy()
})

test('uploaded file becomes an opaque token attached to the version submission', async () => {
  await loaded()
  await upload(new File(['bits'], 'poster.png', { type: 'image/png' }), /add from gallery/i)
  const uploadCall = fetchMock.mock.calls.find((call) => String(call[0]).includes('/api/attachments'))
  expect(uploadCall).toBeTruthy()
  const sent = uploadCall?.[1] as RequestInit
  expect(sent.method).toBe('POST')
  const form = sent.body as FormData
  expect(form.get('team_id')).toBe('t1')
  expect((form.get('file') as File).name).toBe('poster.png')
  const headers = sent.headers as Headers
  expect(headers.get('Authorization')).toBe('Bearer app-token')

  fireEvent.change(screen.getByLabelText('Change note'), { target: { value: 'New poster' } })
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: /add version/i }))
  })
  const post = apiMock.mock.calls.find(
    (call) => call[0] === '/api/gigs/g1/groups/grp1/versions' && call[1]?.method === 'POST',
  )
  expect(post).toBeTruthy()
  const payload = JSON.parse(String(post?.[1]?.body))
  expect(payload.note).toBe('New poster')
  expect(payload.attachments).toContain('tok-poster.png')
  expect(payload.links).toContain('/api/attachments/tok-poster.png')
  expect(JSON.stringify(payload)).not.toContain('drive.google.com')
})

test('version links typed into the link and GitHub fields are submitted', async () => {
  categoryName = 'Tech/Coding'
  await loaded()
  await screen.findByLabelText(/github/i)
  fireEvent.change(screen.getByLabelText('Change note'), { target: { value: 'Repo ready' } })
  fireEvent.change(screen.getByLabelText(/github/i), {
    target: { value: 'https://github.com/example/repo' },
  })
  fireEvent.change(screen.getByLabelText(/add a link/i), {
    target: { value: 'https://example.org/example' },
  })
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: /add version/i }))
  })
  const post = apiMock.mock.calls.find(
    (call) => call[0] === '/api/gigs/g1/groups/grp1/versions' && call[1]?.method === 'POST',
  )
  const payload = JSON.parse(String(post?.[1]?.body))
  expect(payload.links).toContain('https://github.com/example/repo')
  expect(payload.links).toContain('https://example.org/example')
})

test('media renders from opaque URLs only, including a leaked Drive url in the response', async () => {
  versions = [{
    id: 'v1',
    version: 1,
    note: 'Media version',
    links: ['/api/attachments/img1', '/api/attachments/vid1', 'https://example.org/example'],
    attachments: [
      { token: 'img1', name: 'poster.png', mime_type: 'image/png', url: '/api/attachments/img1' },
      { token: 'vid1', name: 'walkthrough.mp4', mime_type: 'video/mp4', url: '/api/attachments/vid1' },
    ],
  }]
  const { container } = await loaded()
  const image = container.querySelector('img[src="/api/attachments/img1"]') as HTMLImageElement
  const video = container.querySelector('video[src="/api/attachments/vid1"]') as HTMLVideoElement
  expect(image).toBeTruthy()
  expect(image.getAttribute('alt')).toBe('poster.png')
  expect(video).toBeTruthy()
  expect(screen.getByText('Media version')).toBeTruthy()
  expect(screen.getByRole('link', { name: /open version link/i }).getAttribute('href')).toBe('https://example.org/example')
  expect(container.innerHTML).not.toContain('drive.google.com')

  // A hostile response URL is discarded: the token still produces a platform path.
  fetchMock.mockImplementation(async () => ({
    ok: true,
    status: 201,
    text: async () => JSON.stringify({
      token: 'safe1',
      name: 'shot.png',
      mime_type: 'image/png',
      url: 'https://drive.google.com/uc?id=secret-file-id',
    }),
  }))
  await upload(new File(['bits'], 'shot.png', { type: 'image/png' }), /add an image/i)
  expect(document.body.innerHTML).not.toContain('drive.google.com')
  expect(document.body.innerHTML).not.toContain('secret-file-id')
  const safeImage = document.querySelector('img[src="/api/attachments/safe1"]')
  expect(safeImage).toBeTruthy()
})

test('showcase gallery reuses the same opaque media renderer', () => {
  const { container } = render(
    <AttachmentGallery
      attachments={[
        { token: 'p1', name: 'winner.png', mime_type: 'image/png', url: '/api/attachments/p1' },
      ]}
      links={['https://example.org/work']}
      linkName="View work"
    />,
  )
  expect((container.querySelector('img') as HTMLImageElement).getAttribute('src')).toBe('/api/attachments/p1')
  expect(container.innerHTML).not.toContain('drive.google.com')
  expect(screen.getByRole('link', { name: /view work/i }).getAttribute('href')).toBe('https://example.org/work')
  expect(getAccessToken()).toBe('app-token')
  expect(window.localStorage.getItem('questboard.demo.access_token')).toBeNull()
})

test('stale Drive credentials show a reconnect message instead of a generic error', async () => {
  await loaded()
  fetchMock.mockImplementation(async () => ({
    ok: false,
    status: 409,
    text: async () => JSON.stringify({ detail: 'Team Drive is not connected' }),
  }))
  const input = screen.getByLabelText(/add a file/i) as HTMLInputElement
  await act(async () => {
    fireEvent.change(input, { target: { files: [new File(['x'], 'stale.pdf', { type: 'application/pdf' })] } })
  })
  expect(await screen.findByText(/reconnect it in team settings/i)).toBeTruthy()
})
