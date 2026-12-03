import { useState } from 'react'
import { apiRequest } from '../../services/api.js'

export default function AuthScreen({ onAuthenticated }) {
  const [mode, setMode] = useState('login')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      if (mode === 'register') {
        const response = await apiRequest('/api/v1/auth/register', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ display_name: name, email, password }),
        })
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Account registration failed.')
      }
      const response = await apiRequest('/api/v1/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Sign in failed.')
      localStorage.setItem('accessToken', data.access_token)
      onAuthenticated(data.user)
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Authentication failed.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="auth-page">
      <form className="auth-card" onSubmit={submit}>
        <span className="brand-mark">RP</span>
        <p className="eyebrow">TALENTDESK SECURE ACCESS</p>
        <h1>{mode === 'login' ? 'Welcome back' : 'Create candidate account'}</h1>
        <p>Use your role-based account to access recruitment workflows.</p>
        {mode === 'register' && (
          <label>Full name<input required minLength="1" value={name} onChange={(event) => setName(event.target.value)} /></label>
        )}
        <label>Email<input required type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} /></label>
        <label>Password<input required type="password" autoComplete={mode === 'login' ? 'current-password' : 'new-password'} minLength="12" value={password} onChange={(event) => setPassword(event.target.value)} /></label>
        {error && <div className="screening-error" role="alert">{error}</div>}
        <button className="analyze-button" type="submit" disabled={busy}>
          {busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}
        </button>
        <button className="auth-mode-button" type="button" onClick={() => { setError(''); setMode(mode === 'login' ? 'register' : 'login') }}>
          {mode === 'login' ? 'New candidate? Create an account' : 'Already registered? Sign in'}
        </button>
      </form>
    </main>
  )
}
