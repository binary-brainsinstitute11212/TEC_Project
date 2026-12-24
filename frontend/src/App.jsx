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
      <main className="page-center">
        <div className="status-card" role="status" aria-live="polite">
          <div className="spinner" aria-hidden="true" />
          <p className="muted">Checking session...</p>
        </div>
      </main>
    )
  }

  if (user) {
    return (
      <div className="dashboard-shell">
        <header className="navbar">
          <div className="navbar-inner">
            <div className="navbar-brand">
              <span className="brand-mark" aria-hidden="true">
                TEC
              </span>
              <span>TEC Portal</span>
            </div>
            <div className="navbar-actions">
              <span className="navbar-user">{user.name}</span>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={handleLogout}
              >
                Logout
              </button>
            </div>
          </div>
        </header>

        <main className="dashboard-main" aria-label="User Dashboard">
          <section className="welcome-banner">
            <p className="eyebrow">Student &amp; Member Portal</p>
            <h1>Welcome, {user.name}</h1>
            <p className="welcome-date">{formatToday()}</p>
          </section>

          <dl className="info-grid" aria-label="Account summary">
            <div className="info-card">
              <dt>Name</dt>
              <dd>{user.name}</dd>
            </div>
            <div className="info-card">
              <dt>Email</dt>
              <dd>{user.email}</dd>
            </div>
            <div className="info-card">
              <dt>Today</dt>
              <dd>{formatToday()}</dd>
            </div>
          </dl>

          <section className="panel" aria-label="Attendance">
            <div className="panel-header">
              <div>
                <h2>Today&apos;s Attendance</h2>
                <p className="panel-subtitle">
                  Daily status and check-in controls.
                </p>
              </div>
              <span className="status-badge status-neutral">Not marked</span>
            </div>

            <div className="attendance-body">
              <div className="attendance-actions">
                <button
                  type="button"
                  className="btn btn-attendance"
                  disabled
                  aria-disabled="true"
                >
                  Present
                </button>
                <button
                  type="button"
                  className="btn btn-attendance"
                  disabled
                  aria-disabled="true"
                >
                  Leave
                </button>
              </div>
              <p className="coming-next-note">
                <strong>Coming next:</strong> Attendance marking is not yet
                connected to the backend.
              </p>
            </div>
          </section>

          <section
            className="placeholder-section"
            aria-label="Upcoming Attendance Modules"
          >
            <h2 className="section-heading">Reports &amp; Records</h2>
            <div className="placeholder-grid">
              <article className="placeholder-card">
                <div className="placeholder-top">
                  <h3>Attendance %</h3>
                  <span className="status-badge status-upcoming">
                    Not connected
                  </span>
                </div>
                <p className="placeholder-value">—</p>
                <p className="placeholder-text">
                  Not yet connected. Attendance percentage will appear here once
                  tracking is enabled.
                </p>
              </article>

              <article className="placeholder-card">
                <div className="placeholder-top">
                  <h3>History</h3>
                  <span className="status-badge status-upcoming">
                    Not connected
                  </span>
                </div>
                <p className="placeholder-text">
                  Not yet connected. Your past daily attendance records will be
                  listed here.
                </p>
              </article>

              <article className="placeholder-card">
                <div className="placeholder-top">
                  <h3>Export CSV</h3>
                  <span className="status-badge status-upcoming">
                    Not connected
                  </span>
                </div>
                <p className="placeholder-text">
                  Not yet connected. Downloadable attendance reports will be
                  available in a future update.
                </p>
                <button
                  type="button"
                  className="btn btn-outline-muted"
                  disabled
                  aria-disabled="true"
                >
                  Export CSV
                </button>
              </article>
            </div>
          </section>
        </main>
      </div>
    )
  }

  return (
    <div className="auth-page">
      <section className="auth-hero" aria-label="TEC Portal Overview">
        <div className="auth-hero-content">
          <span className="brand-mark brand-mark-light" aria-hidden="true">
            TEC
          </span>
          <p className="auth-hero-eyebrow">Campus Portal</p>
          <h1>TEC Portal</h1>
          <p className="auth-hero-text">
            A simple, unified space to access your account and manage daily
            attendance records.
          </p>
        </div>
      </section>

      <main className="auth-panel">
        <section className="login-card" aria-label="Sign In">
          <p className="eyebrow">Member Access</p>
          <h2>Sign in</h2>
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
    </div>
  )
}

export default App
