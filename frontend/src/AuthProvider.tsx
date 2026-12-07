import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { createAuthenticatedApi, fetchProfile, login } from './api'
import { AuthContext } from './AuthContext.tsx'
import type { AuthSession } from './AuthContext.tsx'
import type { LoginCredentials } from './authTypes'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<AuthSession | null>(null)
  const [notice, setNotice] = useState('')
  const active = useRef<AbortController | null>(null)

  useEffect(() => () => active.current?.abort(), [])

  function clearSession(message = '') {
    active.current?.abort()
    active.current = null
    setSession(null)
    setNotice(message)
  }

  async function signIn(credentials: LoginCredentials, signal: AbortSignal) {
    setNotice('')
    const token = await login(credentials, signal)
    const profile = await fetchProfile(token, signal)
    signal.throwIfAborted()
    active.current?.abort()
    const controller = new AbortController()
    active.current = controller
    const api = createAuthenticatedApi(token, controller.signal, () => {
      if (active.current === controller) clearSession('Your session ended. Please sign in again.')
    })
    setSession({ profile, api, signal: controller.signal })
  }

  return (
    <AuthContext.Provider value={{ session, notice, signIn, signOut: () => clearSession() }}>
      {children}
    </AuthContext.Provider>
  )
}
