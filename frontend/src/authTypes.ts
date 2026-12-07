export type LoginCredentials = {
  username: string
  password: string
}

export type UserProfile = {
  id: number
  username: string
  role: 'admin' | 'viewer'
  is_active: boolean
  created_at: string
}
