import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError } from './api'
import { useAuth } from './AuthContext.tsx'
import './LoginPage.css'

export default function LoginPage() {
  const { signIn, notice } = useAuth()
  const [showPassword, setShowPassword] = useState(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const request = useRef<AbortController | null>(null)
  useEffect(() => () => request.current?.abort(), [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (request.current) return
    const form = event.currentTarget
    const data = new FormData(form)
    const username = String(data.get('username') ?? '')
    const password = String(data.get('password') ?? '')
    const passwordInput = form.querySelector<HTMLInputElement>('#login-password')

    const controller = new AbortController()
    request.current = controller
    setError('')
    setShowPassword(false)
    setPending(true)
    if (passwordInput) passwordInput.value = ''
    try {
      await signIn({ username, password }, controller.signal)
    } catch (error: unknown) {
      if (controller.signal.aborted) return
      setError(error instanceof ApiError && (error.status === 401 || error.status === 422)
        ? 'Sign-in failed. Check your username and password.'
        : error instanceof Error ? error.message : 'Sign-in failed. Please try again.')
    } finally {
      if (!controller.signal.aborted) {
        request.current = null
        setPending(false)
      }
    }
  }

  return (
    <main className="login-page">
      <section className="login-card" aria-labelledby="login-title">
        <div className="login-brand"><span aria-hidden="true">N</span> NetPulse</div>
        <p className="login-eyebrow">NETWORK OPERATIONS</p>
        <h1 id="login-title">Sign in to NetPulse</h1>
        <p>Access your device inventory and alert analytics.</p>
        {notice && <p className="login-notice" role="status">{notice}</p>}
        <form onSubmit={submit} aria-busy={pending}>
          <label htmlFor="login-username">Username</label>
          <input id="login-username" name="username" autoComplete="username" required maxLength={100} disabled={pending} />
          <label htmlFor="login-password">Password</label>
          <div className="login-password">
            <input id="login-password" type={showPassword ? 'text' : 'password'} name="password"
              autoComplete="current-password" required maxLength={1024} disabled={pending} />
            <button type="button" aria-controls="login-password" disabled={pending}
              onClick={() => setShowPassword((visible) => !visible)}>
              {showPassword ? 'Hide password' : 'Show password'}
            </button>
          </div>
          {error && <p className="login-error" role="alert">{error}</p>}
          <button className="login-submit" type="submit" disabled={pending}>
            {pending ? 'Signing in...' : 'Sign in'}
          </button>
        </form>
      </section>
    </main>
  )
}
