import { createClient } from '@supabase/supabase-js'
import type { SupabaseClient } from '@supabase/supabase-js'
import { isDemoMode } from './demo'

const url = import.meta.env.VITE_SUPABASE_URL as string | undefined
const anonKey = import.meta.env.VITE_SUPABASE_ANON_KEY as string | undefined

if (!isDemoMode() && (!url || !anonKey)) {
  throw new Error('Questboard needs VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in frontend/.env')
}

/** The Pi demo build has no Supabase project; /api/auth/login owns its auth. */
function demoSupabase(): SupabaseClient {
  return {
    auth: {
      getSession: async () => ({ data: { session: null }, error: null }),
      onAuthStateChange: () => ({ data: { subscription: { unsubscribe: () => {} } } }),
      signInWithOAuth: async () => ({ data: { provider: null, url: null }, error: null }),
      signOut: async () => ({ error: null }),
      exchangeCodeForSession: async () => ({ data: { session: null, user: null }, error: null }),
    },
  } as unknown as SupabaseClient
}

export const supabase = isDemoMode()
  ? demoSupabase()
  : createClient(url as string, anonKey as string, {
      auth: {
        persistSession: true,
        autoRefreshToken: true,
        // AuthCallback.tsx performs the code exchange explicitly.
        detectSessionInUrl: false,
      },
    })
