import { withBase } from './basePath'

const CLIENT_ID = (import.meta.env.VITE_GOOGLE_CLIENT_ID as string | undefined) ?? ''
const NONCE_KEY = 'questboard.google.nonce'

export function isGoogleEnabled(): boolean {
  return CLIENT_ID.trim().length > 0
}

export function googleRedirectUri(): string {
  return new URL(withBase('/auth/google'), window.location.origin).toString()
}

export function signInWithGoogleNow(): void {
  if (!isGoogleEnabled()) throw new Error('Google sign-in is not configured')
  const nonce = crypto.randomUUID()
  window.sessionStorage.setItem(NONCE_KEY, nonce)
  const params = new URLSearchParams({
    client_id: CLIENT_ID.trim(),
    redirect_uri: googleRedirectUri(),
    response_type: 'id_token',
    scope: 'openid email profile',
    nonce,
    prompt: 'select_account',
  })
  window.location.assign(`https://accounts.google.com/o/oauth2/v2/auth?${params}`)
}

export function consumeGoogleNonce(): string | null {
  const nonce = window.sessionStorage.getItem(NONCE_KEY)
  window.sessionStorage.removeItem(NONCE_KEY)
  return nonce
}
