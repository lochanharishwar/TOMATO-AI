import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Eye, EyeOff, LockKeyhole, X } from 'lucide-react'
import { api, TOKEN_KEY } from '../lib/api'
import { Button, ErrorBox } from '../components/ui'

export default function Login({
  onLogin, onCancel,
}: {
  onLogin: () => void
  onCancel: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const element = dialog.current
    if (element && !element.open) element.showModal()
    return () => element?.close()
  }, [])
  const [password, setPassword] = useState('')
  const [visible, setVisible] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function login() {
    setBusy(true)
    setError('')
    try {
      const data = await api<{ access_token: string }>('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ password }),
      })
      sessionStorage.setItem(TOKEN_KEY, data.access_token)
      onLogin()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <dialog
      ref={dialog}
      className="workspace-dialog"
      aria-label="Access live workspace"
      onCancel={event => {
        event.preventDefault()
        if (!busy) onCancel()
      }}
    >
      <button className="icon-button workspace-dialog-close"
        type="button" aria-label="Close sign in"
        disabled={busy} onClick={onCancel}>
        <X size={19} />
      </button>
      <div className="login-signin">
          <div className="login-icon"><LockKeyhole size={23} strokeWidth={1.8} /></div>
          <h1>Access live workspace</h1>
          <p>Access your Tomato AI workspace.</p>
          <form className="login-form" onSubmit={event => { event.preventDefault(); void login() }}>
            <label htmlFor="admin-password">Password</label>
            <div className="password-field">
              <input id="admin-password" autoComplete="current-password" type={visible ? 'text' : 'password'}
                value={password} onChange={e => setPassword(e.target.value)} required autoFocus />
              <button className="icon-button" type="button" onClick={() => setVisible(value => !value)}
                aria-label={visible ? 'Hide password' : 'Show password'} aria-pressed={visible}>
                {visible ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </div>
            {error && <ErrorBox>{error}</ErrorBox>}
            <Button disabled={busy || !password} type="submit" aria-busy={busy}>
              {busy ? 'Signing in...' : 'Sign in'} {!busy && <ArrowRight size={17} />}
            </Button>
          </form>
        <button
          type="button"
          className="workspace-cancel"
          disabled={busy}
          onClick={onCancel}
        >
          Continue exploring demo
        </button>
      </div>
    </dialog>
  )
}
