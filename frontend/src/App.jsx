import { useEffect, useState } from 'react'
import './App.css'

const API_BASE_URL = 'http://localhost:5000'
const TOKEN_STORAGE_KEY = 'tec_auth_token'

function formatToday() {
  return new Date().toLocaleDateString(undefined, {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  })
}

async function parseJsonSafe(response) {
  try {
    return await response.json()
  } catch {
    return null
  }
}

async function fetchMe(token) {
  const response = await fetch(`${API_BASE_URL}/api/auth/me`, {
    method: 'GET',
    headers: {
      Authorization: `Bearer ${token}`,
    },
  })
  const data = await parseJsonSafe(response)
  return {
    ok: response.ok,
    status: response.status,
    data,
  }
}

function App() {
  const [user, setUser] = useState(null)
  const [checkingSession, setCheckingSession] = useState(() =>
    Boolean(localStorage.getItem(TOKEN_STORAGE_KEY)),
  )
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    const token = localStorage.getItem(TOKEN_STORAGE_KEY)
    if (!token) {
      return
    }

    let active = true

    fetchMe(token)
      .then(({ ok, status, data }) => {
        if (!active) return
        if (ok && data?.user) {
          setUser(data.user)
          setError('')
        } else {
          if (status === 401 || status === 403) {
            localStorage.removeItem(TOKEN_STORAGE_KEY)
          }
          setUser(null)
          if (status >= 500) {
            setError(data?.error || 'Unable to verify session right now.')
          }
        }
      })
      .catch(() => {
        if (!active) return
        setUser(null)
        setError('Unable to reach server. Please try again.')
      })
      .finally(() => {
        if (active) {
          setCheckingSession(false)
        }
      })

    return () => {
      active = false
    }
  }, [])

  async function handleLogin(event) {
    event.preventDefault()
    setError('')
    setLoading(true)

    try {
      const loginResponse = await fetch(`${API_BASE_URL}/api/auth/login`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          email: email.trim(),
          password,
        }),
      })
      const loginData = await parseJsonSafe(loginResponse)

      if (!loginResponse.ok || !loginData?.token) {
        setError(loginData?.error || 'Login failed. Please try again.')
        return
      }

      localStorage.setItem(TOKEN_STORAGE_KEY, loginData.token)

      const meResult = await fetchMe(loginData.token)
      if (!meResult.ok || !meResult.data?.user) {
        localStorage.removeItem(TOKEN_STORAGE_KEY)
        setUser(null)
        setError(meResult.data?.error || 'Could not load user profile.')
        return
      }

      setPassword('')
      setUser(meResult.data.user)
    } catch {
      setError('Unable to reach server. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  function handleLogout() {
    localStorage.removeItem(TOKEN_STORAGE_KEY)
    setUser(null)
    setEmail('')
    setPassword('')
    setError('')
  }

  if (checkingSession) {
    return (
      <main className="page">
        <div className="card status-card">
          <p className="muted">Checking session...</p>
        </div>
      </main>
    )
  }

  if (user) {
    return (
      <main className="page">
        <section className="card dashboard-card" aria-label="User Dashboard">
          <header className="dashboard-header">
            <div>
              <p className="eyebrow">TEC Portal</p>
              <h1>Welcome, {user.name}</h1>
            </div>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={handleLogout}
            >
              Logout
            </button>
          </header>

          <dl className="info-list">
            <div className="info-item">
              <dt>Name</dt>
              <dd>{user.name}</dd>
            </div>
            <div className="info-item">
              <dt>Email</dt>
              <dd>{user.email}</dd>
            </div>
            <div className="info-item">
              <dt>Today</dt>
              <dd>{formatToday()}</dd>
            </div>
          </dl>
        </section>
      </main>
    )
  }

  return (
    <main className="page">
      <section className="card login-card" aria-label="Sign In">
        <p className="eyebrow">TEC Portal</p>
        <h1>Sign in</h1>
        <p className="subtitle">Enter your account details to continue.</p>

        <form className="login-form" onSubmit={handleLogin}>
          <div className="field">
            <label htmlFor="email">Email</label>
            <input
              id="email"
              name="email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="name@example.com"
              disabled={loading}
              required
            />
          </div>

          <div className="field">
            <label htmlFor="password">Password</label>
            <input
              id="password"
              name="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder="Enter password"
              disabled={loading}
              required
            />
          </div>

          {error && (
            <p className="error-message" role="alert">
              {error}
            </p>
          )}

          <button type="submit" className="btn btn-primary" disabled={loading}>
            {loading ? 'Signing in...' : 'Sign in'}
          </button>
        </form>
      </section>
    </main>
  )
}

export default App
