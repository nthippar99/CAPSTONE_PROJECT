import { createContext, useContext } from 'react'
import type { AuthenticatedApi } from './api'
import type { LoginCredentials, UserProfile } from './authTypes'

export type AuthSession = {
  profile: UserProfile
  api: AuthenticatedApi
  signal: AbortSignal
}

type Auth = {
  session: AuthSession | null
  notice: string
  signIn: (credentials: LoginCredentials, signal: AbortSignal) => Promise<void>
  signOut: () => void
}

export const AuthContext = createContext<Auth | null>(null)

export function useAuth(): Auth {
  const auth = useContext(AuthContext)
  if (!auth) throw new Error('Missing NetPulse auth provider.')
  return auth
}
