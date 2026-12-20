import { useQuery, useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import i18n from './i18n'
import { api, tokenStore } from './api'
import { signInLanguage } from './signInLanguage'
import type { AuthResponse, Me } from './types'

interface AuthState {
  user: Me | null
  loading: boolean
  signIn: (r: AuthResponse) => void
  signOut: () => void
}

const Ctx = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const qc = useQueryClient()
  const [hasTokens, setHasTokens] = useState(() => tokenStore.get() !== null)

  const me = useQuery({
    queryKey: ['me'],
    queryFn: () => api<Me>('/auth/me/'),
    enabled: hasTokens,
    retry: false,
    staleTime: 60_000,
  })

  // A failed /me (expired refresh, deleted user) means we are signed out.
  useEffect(() => {
    if (me.isError) {
      tokenStore.clear()
      setHasTokens(false)
    }
  }, [me.isError])

  // The server-stored language preference wins once we know the user.
  useEffect(() => {
    if (me.data && me.data.preferred_language !== i18n.language) {
      void i18n.changeLanguage(me.data.preferred_language)
    }
  }, [me.data])

  const signIn = useCallback(
    (r: AuthResponse) => {
      tokenStore.set({ access: r.access, refresh: r.refresh })
      const picked = signInLanguage.take()
      if (picked && picked !== r.user.preferred_language) {
        // Keep what the person chose on the sign-in screen, and save it to the account.
        qc.setQueryData(['me'], { ...r.user, preferred_language: picked })
        setHasTokens(true)
        void api<Me>('/auth/me/', { method: 'PATCH', body: { preferred_language: picked } })
          .then((me) => qc.setQueryData(['me'], me))
          .catch(() => {}) // the session still shows their choice; it is saved on the next change
        return
      }
      qc.setQueryData(['me'], r.user)
      setHasTokens(true)
    },
    [qc],
  )

  const signOut = useCallback(() => {
    signInLanguage.clear()
    tokenStore.clear()
    setHasTokens(false)
    qc.clear()
  }, [qc])

  const value = useMemo<AuthState>(
    () => ({
      user: hasTokens ? (me.data ?? null) : null,
      loading: hasTokens && me.isLoading,
      signIn,
      signOut,
    }),
    [hasTokens, me.data, me.isLoading, signIn, signOut],
  )
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useAuth(): AuthState {
  const v = useContext(Ctx)
  if (!v) throw new Error('useAuth outside AuthProvider')
  return v
}
