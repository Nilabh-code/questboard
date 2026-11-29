/**
 * The only browser session: the app JWT issued by the backend after Google
 * ID-token verification. No Supabase SDK and no offline identity live here.
 */
export const AUTH_CHANGED_EVENT = 'questboard:auth-changed'

const TOKEN_KEY = 'questboard.access_token'
const USER_KEY = 'questboard.user_id'

function storage(): Storage | null {
  if (typeof window === 'undefined') return null
  return window.localStorage
}

function notifyAuthChanged(): void {
  if (typeof window !== 'undefined') window.dispatchEvent(new Event(AUTH_CHANGED_EVENT))
}

export function getAccessToken(): string | null {
  return storage()?.getItem(TOKEN_KEY) ?? null
}

export function setAccessToken(token: string): void {
  storage()?.setItem(TOKEN_KEY, token)
  notifyAuthChanged()
}

export function clearAccessToken(): void {
  storage()?.removeItem(TOKEN_KEY)
  notifyAuthChanged()
}

export function getUserId(): string | null {
  return storage()?.getItem(USER_KEY) ?? null
}

export function setUserId(userId: string): void {
  storage()?.setItem(USER_KEY, userId)
}

export function clearUserId(): void {
  storage()?.removeItem(USER_KEY)
}
