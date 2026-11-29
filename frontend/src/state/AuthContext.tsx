import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { signInWithGoogleNow } from '../lib/google'
import {
  AUTH_CHANGED_EVENT,
  clearAccessToken,
  clearUserId,
  getAccessToken,
} from '../lib/session'

/** Google sign-in uses the direct ID-token flow verified by our own backend. */
export function signInWithGoogle(): void {
  signInWithGoogleNow()
}

/** Drop the backend-issued token and its user id; no remote session to revoke. */
export function signOut(): void {
  clearAccessToken()
  clearUserId()
}

type AuthValue = {
  /** The backend-issued app token, or null when signed out. */
  session: string | null
  loading: boolean
  signInWithGoogle: typeof signInWithGoogle
  signOut: typeof signOut
}

// Standalone pages (and tests) can use the auth actions without a provider.
const standalone: AuthValue = { session: null, loading: false, signInWithGoogle, signOut }
const AuthContext = createContext<AuthValue>(standalone)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<string | null>(() => getAccessToken())

  useEffect(() => {
    const onAuthChanged = () => setSession(getAccessToken())
    window.addEventListener(AUTH_CHANGED_EVENT, onAuthChanged)
    // Catch a token written between the first render and this subscription.
    onAuthChanged()
    return () => window.removeEventListener(AUTH_CHANGED_EVENT, onAuthChanged)
  }, [])

  const value = useMemo<AuthValue>(
    () => ({ session, loading: false, signInWithGoogle, signOut }),
    [session],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthValue {
  return useContext(AuthContext)
}
