/** Demo mode powers the Pi build: no Supabase project, token issued by the API. */
const DEMO_TOKEN_KEY = 'questboard.demo.access_token'

export function isDemoMode(): boolean {
  return import.meta.env.VITE_DEMO_MODE === 'true'
}

export function getDemoToken(): string | null {
  if (typeof window === 'undefined') return null
  return window.localStorage.getItem(DEMO_TOKEN_KEY)
}

export const AUTH_CHANGED_EVENT = 'questboard:auth-changed'

function notifyAuthChanged(): void {
  if (typeof window !== 'undefined') window.dispatchEvent(new Event(AUTH_CHANGED_EVENT))
}

export function setDemoToken(token: string): void {
  window.localStorage.setItem(DEMO_TOKEN_KEY, token)
  notifyAuthChanged()
}

export function clearDemoToken(): void {
  window.localStorage.removeItem(DEMO_TOKEN_KEY)
  notifyAuthChanged()
}
