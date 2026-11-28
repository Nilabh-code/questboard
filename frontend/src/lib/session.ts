/** Demo identity is local: the login response carries the fake user id. */
const USER_KEY = 'questboard.demo.user_id'

export function getDemoUserId(): string | null {
  if (typeof window === 'undefined') return null
  return window.localStorage.getItem(USER_KEY)
}

export function setDemoUserId(userId: string): void {
  window.localStorage.setItem(USER_KEY, userId)
}

export function clearDemoUserId(): void {
  window.localStorage.removeItem(USER_KEY)
}
