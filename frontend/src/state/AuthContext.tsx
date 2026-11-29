import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import type { Session } from '@supabase/supabase-js'
import { supabase } from '../lib/supabase'
import { signInWithGoogleNow } from '../lib/google'

/** Google sign-in uses the direct ID-token flow verified by our own backend. */
export function signInWithGoogle(): void {
  signInWithGoogleNow()
}

export function signOut() {
  return supabase.auth.signOut()
}

type AuthValue = {
  session: Session | null
  loading: boolean
  signInWithGoogle: typeof signInWithGoogle
  signOut: typeof signOut
}

// Standalone pages (and tests) can use the auth actions without a provider.
const standalone: AuthValue = { session: null, loading: false, signInWithGoogle, signOut }
const AuthContext = createContext<AuthValue>(standalone)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let active = true

    supabase.auth
      .getSession()
      .then(({ data }) => {
        if (!active) return
        setSession(data.session ?? null)
        setLoading(false)
      })
      .catch(() => {
        if (active) setLoading(false)
      })

    const result = supabase.auth.onAuthStateChange((_event, nextSession) => {
      setSession(nextSession)
      setLoading(false)
    })
    const subscription = result?.data?.subscription

    return () => {
      active = false
      subscription?.unsubscribe()
    }
  }, [])

  const value = useMemo<AuthValue>(
    () => ({ session, loading, signInWithGoogle, signOut }),
    [session, loading],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthValue {
  return useContext(AuthContext)
}
