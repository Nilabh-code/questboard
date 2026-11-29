import { getAccessToken } from '../lib/session'
import { withBase } from '../lib/basePath'

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly body: unknown = null,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

const baseUrl = String(import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')

/** Call the FastAPI service with the backend-issued app token attached. */
export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getAccessToken() ?? undefined

  const headers = new Headers(options.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (options.body !== undefined && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const url = baseUrl ? `${baseUrl}${path}` : withBase(path)
  const response = await fetch(url, { ...options, headers })
  const text = await response.text()
  let payload: unknown = null
  try {
    payload = text ? JSON.parse(text) : null
  } catch {
    payload = text
  }

  if (!response.ok) {
    const detail =
      payload && typeof payload === 'object' && 'detail' in payload
        ? String((payload as { detail: unknown }).detail)
        : response.statusText || 'Request failed'
    throw new ApiError(response.status, `${response.status}: ${detail}`, payload)
  }

  return payload as T
}
