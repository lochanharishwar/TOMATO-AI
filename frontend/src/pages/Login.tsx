import { useState } from 'react'

import { ArrowRight, LockKeyhole } from 'lucide-react'

import { api, TOKEN_KEY } from '../lib/api'
import { Brand } from '../components/Layout'
import { Button, ErrorBox } from '../components/ui'

export default function Login({
  onLogin,
}: {
  onLogin: () => void
}) {
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function login() {
    setBusy(true)
    setError('')

    try {
      const data = await api<{ access_token: string }>(
        '/api/auth/login',
        {
          method: 'POST',
          body: JSON.stringify({ password }),
        },
      )

      sessionStorage.setItem(TOKEN_KEY, data.access_token)

      onLogin()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login-page">
      <div className="login-brand-panel">
        <Brand />
        <div>
          <h1>One gateway.<br />Every AI workflow.</h1>
          <p>
            Manage routing, model usage, budgets,
            evaluations and operational reliability.
          </p>
        </div>
      </div>

      <div className="login-content">
        <form
          className="login-form"
          onSubmit={e => {
            e.preventDefault()
            void login()
          }}
        >
          <LockKeyhole size={26} />
          <h1>Administrator sign in</h1>
          <p>Enter your platform administrator password.</p>

          <label>
            Password
            <input
              autoComplete="current-password"
              type="password"
              value={password}
              onChange={e => setPassword(e.target.value)}
              required
              autoFocus
            />
          </label>

          {error && <ErrorBox>{error}</ErrorBox>}

          <Button disabled={busy || !password} type="submit">
            {busy ? 'Signing in...' : 'Sign in'}
            <ArrowRight size={17} />
          </Button>
        </form>
      </div>
    </div>
  )
}