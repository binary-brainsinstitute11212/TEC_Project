import { useCallback, useEffect, useState } from 'react'
import AdminDashboard from './AdminDashboard'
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

function getCurrentMonthParam(date = new Date()) {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  return `${year}-${month}`
}

function formatMonthLabel(monthParam) {
  const [yearStr, monthStr] = monthParam.split('-')
  const year = Number(yearStr)
  const monthIndex = Number(monthStr) - 1
  if (!Number.isFinite(year) || !Number.isFinite(monthIndex)) {
    return monthParam
  }
  return new Date(year, monthIndex, 1).toLocaleDateString(undefined, {
    month: 'long',
    year: 'numeric',
  })
}

function formatTimestamp(isoString) {
  if (!isoString) return '—'
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) return isoString
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function isWeekendDate(date = new Date()) {
  const day = date.getDay()
  return day === 0 || day === 6
}

function formatDistance(meters) {
  if (typeof meters !== 'number' || !Number.isFinite(meters)) {
    return 'unknown distance'
  }
  return `${meters.toFixed(1)} m`
}

function getStatusLabel(status) {
  switch (String(status || '').toUpperCase()) {
    case 'PRESENT':
    case 'APPROVED':
      return 'Present'
    case 'PRESENT_REQUESTED':
      return 'Present Pending'
    case 'LEAVE':
      return 'Leave'
    case 'LEAVE_REQUESTED':
      return 'Leave Pending'
    case 'PENDING':
      return 'Pending'
    case 'REJECTED':
      return 'Rejected'
    default:
      return 'Not marked'
  }
}

function getStatusBadgeClass(status) {
  switch (String(status || '').toUpperCase()) {
    case 'PRESENT':
    case 'APPROVED':
      return 'status-badge status-present'
    case 'PRESENT_REQUESTED':
    case 'LEAVE_REQUESTED':
    case 'PENDING':
      return 'status-badge status-upcoming'
    case 'LEAVE':
      return 'status-badge status-leave'
    case 'REJECTED':
      return 'status-badge status-rejected'
    default:
      return 'status-badge status-neutral'
  }
}

function getRecordDisplayStatus(record) {
  if (!record) return ''
  return record.display_status || record.status || ''
}

function getCurrentPosition() {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject({ code: 'UNSUPPORTED' })
      return
    }
    navigator.geolocation.getCurrentPosition(resolve, reject, {
      enableHighAccuracy: true,
      timeout: 10000,
      maximumAge: 0,
    })
  })
}

function getGeolocationErrorMessage(geoError) {
  switch (geoError?.code) {
    case 'UNSUPPORTED':
      return 'Geolocation is not supported by your browser.'
    case 1:
      return 'Location permission denied. Please allow location access and try again.'
    case 2:
      return 'Location unavailable. Please check your GPS or network and try again.'
    case 3:
      return 'Location request timed out. Please try again.'
    default:
      return 'Unable to get your location. Please try again.'
  }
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

async function fetchAttendanceBundle(token, month) {
  const headers = { Authorization: `Bearer ${token}` }
  const [todayRes, percentageRes, historyRes] = await Promise.all([
    fetch(`${API_BASE_URL}/api/attendance/today`, { headers }),
    fetch(`${API_BASE_URL}/api/attendance/percentage`, { headers }),
    fetch(
      `${API_BASE_URL}/api/attendance/history?month=${encodeURIComponent(month)}`,
      { headers },
    ),
  ])

  const [todayData, percentageData, historyData] = await Promise.all([
    parseJsonSafe(todayRes),
    parseJsonSafe(percentageRes),
    parseJsonSafe(historyRes),
  ])

  if (
    todayRes.status === 401 ||
    percentageRes.status === 401 ||
    historyRes.status === 401
  ) {
    return { unauthorized: true }
  }

  if (!todayRes.ok || !percentageRes.ok || !historyRes.ok) {
    return {
      unauthorized: false,
      error:
        todayData?.error ||
        percentageData?.error ||
        historyData?.error ||
        'Could not load attendance data.',
    }
  }

  return {
    unauthorized: false,
    error: '',
    todayRecord: todayData?.record ?? null,
    percentage: percentageData ?? null,
    history: Array.isArray(historyData?.records) ? historyData.records : [],
  }
}

function getCsvFilename(contentDisposition) {
  if (!contentDisposition) return 'attendance.csv'
  const match = contentDisposition.match(/filename="?([^";]+)"?/i)
  return match?.[1] || 'attendance.csv'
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

  const [todayRecord, setTodayRecord] = useState(null)
  const [percentageData, setPercentageData] = useState(null)
  const [historyRecords, setHistoryRecords] = useState([])
  const [dashboardLoaded, setDashboardLoaded] = useState(false)
  const [dashboardError, setDashboardError] = useState('')
  const [actionLoading, setActionLoading] = useState('')
  const [attendanceNotice, setAttendanceNotice] = useState(null)

  const isAdmin = String(user?.role || '').toUpperCase() === 'ADMIN'
  const dashboardLoading =
    Boolean(user) && !isAdmin && !dashboardLoaded && !dashboardError
  const isWeekend = isWeekendDate()
  const currentMonth = getCurrentMonthParam()
  const alreadyMarked = Boolean(todayRecord)
  const buttonsDisabled = isWeekend || alreadyMarked || Boolean(actionLoading)

  const resetAttendanceState = useCallback(() => {
    setTodayRecord(null)
    setPercentageData(null)
    setHistoryRecords([])
    setDashboardLoaded(false)
    setDashboardError('')
    setActionLoading('')
    setAttendanceNotice(null)
  }, [])

  const expireSession = useCallback(
    (message = 'Session expired. Please sign in again.') => {
      localStorage.removeItem(TOKEN_STORAGE_KEY)
      setUser(null)
      resetAttendanceState()
      setError(message)
    },
    [resetAttendanceState],
  )

  const refreshAttendance = useCallback(
    async (token) => {
      setDashboardError('')
      const result = await fetchAttendanceBundle(token, currentMonth)
      if (result.unauthorized) {
        expireSession()
        return
      }
      if (result.error) {
        setDashboardError(result.error)
        return
      }
      setTodayRecord(result.todayRecord)
      setPercentageData(result.percentage)
      setHistoryRecords(result.history)
      setDashboardLoaded(true)
    },
    [currentMonth, expireSession],
  )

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

  useEffect(() => {
    if (!user || isAdmin) {
      return
    }

    const token = localStorage.getItem(TOKEN_STORAGE_KEY)
    if (!token) {
      return
    }

    let active = true

    fetchAttendanceBundle(token, currentMonth)
      .then((result) => {
        if (!active) return
        if (result.unauthorized) {
          expireSession()
          return
        }
        if (result.error) {
          setDashboardError(result.error)
          return
        }
        setTodayRecord(result.todayRecord)
        setPercentageData(result.percentage)
        setHistoryRecords(result.history)
        setDashboardLoaded(true)
      })
      .catch(() => {
        if (!active) return
        setDashboardError('Unable to load attendance records. Please try again.')
      })

    return () => {
      active = false
    }
  }, [user, isAdmin, currentMonth, expireSession])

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
    resetAttendanceState()
  }

  async function handlePresentClick() {
    if (buttonsDisabled) {
      return
    }

    const token = localStorage.getItem(TOKEN_STORAGE_KEY)
    if (!token) {
      expireSession()
      return
    }

    setAttendanceNotice(null)
    setActionLoading('present')

    try {
      const position = await getCurrentPosition()
      const { latitude, longitude, accuracy } = position.coords

      const response = await fetch(`${API_BASE_URL}/api/attendance/present`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ latitude, longitude, accuracy }),
      })
      const data = await parseJsonSafe(response)

      if (response.status === 401) {
        expireSession(data?.error || 'Session expired. Please sign in again.')
        return
      }

      if (response.status === 403) {
        if (data?.inside === false) {
          const distanceText = formatDistance(data.distance_meters)
          setAttendanceNotice({
            tone: 'warning',
            text: `Outside college radius (${distanceText} away). Attendance was NOT marked.`,
          })
          return
        }
        expireSession(data?.error || 'Access denied. Please sign in again.')
        return
      }

      if (response.status === 409) {
        setAttendanceNotice({
          tone: 'warning',
          text: data?.error || 'Attendance already recorded for today.',
        })
        await refreshAttendance(token)
        return
      }

      if (!response.ok || !data?.record) {
        setAttendanceNotice({
          tone: 'error',
          text: data?.error || 'Could not mark attendance. Please try again.',
        })
        return
      }

      const distanceText = formatDistance(data?.gps?.distance_meters)
      setTodayRecord(data.record)
      setAttendanceNotice({
        tone: 'success',
        text: `Present request submitted (${distanceText} away).`,
      })
      await refreshAttendance(token)
    } catch (err) {
      if (err && typeof err === 'object' && 'code' in err) {
        setAttendanceNotice({
          tone: 'error',
          text: getGeolocationErrorMessage(err),
        })
      } else {
        setAttendanceNotice({
          tone: 'error',
          text: 'Unable to reach server. Please try again.',
        })
      }
    } finally {
      setActionLoading('')
    }
  }

  async function handleLeaveClick() {
    if (buttonsDisabled) {
      return
    }

    const token = localStorage.getItem(TOKEN_STORAGE_KEY)
    if (!token) {
      expireSession()
      return
    }

    setAttendanceNotice(null)
    setActionLoading('leave')

    try {
      const response = await fetch(`${API_BASE_URL}/api/attendance/leave`, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
        },
      })
      const data = await parseJsonSafe(response)

      if (response.status === 401) {
        expireSession(data?.error || 'Session expired. Please sign in again.')
        return
      }

      if (response.status === 409) {
        setAttendanceNotice({
          tone: 'warning',
          text: data?.error || 'Attendance already recorded for today.',
        })
        await refreshAttendance(token)
        return
      }

      if (!response.ok || !data?.record) {
        setAttendanceNotice({
          tone: 'error',
          text: data?.error || 'Could not submit leave request. Please try again.',
        })
        return
      }

      setTodayRecord(data.record)
      setAttendanceNotice({
        tone: 'success',
        text: 'Leave request submitted for today.',
      })
      await refreshAttendance(token)
    } catch {
      setAttendanceNotice({
        tone: 'error',
        text: 'Unable to reach server. Please try again.',
      })
    } finally {
      setActionLoading('')
    }
  }

  async function handleDownloadCsv() {
    if (actionLoading) {
      return
    }

    const token = localStorage.getItem(TOKEN_STORAGE_KEY)
    if (!token) {
      expireSession()
      return
    }

    setAttendanceNotice(null)
    setActionLoading('csv')

    try {
      const response = await fetch(`${API_BASE_URL}/api/attendance/export.csv`, {
        method: 'GET',
        headers: {
          Authorization: `Bearer ${token}`,
        },
      })

      if (response.status === 401) {
        expireSession()
        return
      }

      if (!response.ok) {
        const data = await parseJsonSafe(response)
        setAttendanceNotice({
          tone: 'error',
          text: data?.error || 'Could not download CSV report.',
        })
        return
      }

      const blob = await response.blob()
      const filename = getCsvFilename(response.headers.get('Content-Disposition'))
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      document.body.appendChild(link)
      link.click()
      link.remove()
      URL.revokeObjectURL(url)
    } catch {
      setAttendanceNotice({
        tone: 'error',
        text: 'Unable to download CSV report. Please try again.',
      })
    } finally {
      setActionLoading('')
    }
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

  if (user && isAdmin) {
    return (
      <AdminDashboard
        user={user}
        apiBaseUrl={API_BASE_URL}
        tokenStorageKey={TOKEN_STORAGE_KEY}
        formatToday={formatToday}
        currentMonth={currentMonth}
        onLogout={handleLogout}
        onSessionExpired={expireSession}
      />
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

          {dashboardError && (
            <p className="attendance-feedback feedback-error" role="alert">
              {dashboardError}
            </p>
          )}

          <section className="panel" aria-label="Attendance">
            <div className="panel-header">
              <div>
                <h2>Today&apos;s Attendance</h2>
                <p className="panel-subtitle">
                  Daily status and check-in controls.
                </p>
              </div>
              <span
                className={getStatusBadgeClass(
                  getRecordDisplayStatus(todayRecord),
                )}
              >
                {dashboardLoading && !todayRecord
                  ? 'Loading...'
                  : getStatusLabel(getRecordDisplayStatus(todayRecord))}
              </span>
            </div>

            <div className="attendance-body">
              <div className="attendance-actions">
                <button
                  type="button"
                  className="btn btn-present"
                  onClick={handlePresentClick}
                  disabled={buttonsDisabled}
                  aria-disabled={buttonsDisabled}
                >
                  {actionLoading === 'present' ? 'Locating...' : 'Present'}
                </button>
                <button
                  type="button"
                  className="btn btn-leave"
                  onClick={handleLeaveClick}
                  disabled={buttonsDisabled}
                  aria-disabled={buttonsDisabled}
                >
                  {actionLoading === 'leave' ? 'Submitting...' : 'Leave'}
                </button>
              </div>
              {isWeekend ? (
                <p className="attendance-feedback feedback-warning" role="status">
                  Weekend — attendance closed
                </p>
              ) : alreadyMarked ? (
                String(todayRecord.status || '').toUpperCase() === 'PENDING' ? (
                  <p className="coming-next-note">
                    <strong>Pending approval:</strong> Your{' '}
                    {String(todayRecord.type || '').toUpperCase() === 'LEAVE'
                      ? 'leave'
                      : 'present'}{' '}
                    request is waiting for admin approval.
                  </p>
                ) : (
                  <p className="coming-next-note">
                    <strong>Recorded:</strong> Attendance for today is marked as{' '}
                    {getStatusLabel(getRecordDisplayStatus(todayRecord))}.
                  </p>
                )
              ) : (
                <p className="coming-next-note">
                  <strong>Location check:</strong> Present verifies your GPS
                  position against the college radius before recording.
                </p>
              )}
            </div>

            {!isWeekend && attendanceNotice && (
              <p
                className={`attendance-feedback feedback-${attendanceNotice.tone}`}
                role={attendanceNotice.tone === 'error' ? 'alert' : 'status'}
                aria-live="polite"
              >
                {attendanceNotice.text}
              </p>
            )}
          </section>

          <section className="reports-grid" aria-label="Attendance Summary">
            <article className="panel summary-card">
              <p className="summary-label">Attendance %</p>
              <p className="summary-value">
                {percentageData ? `${percentageData.percentage}%` : '—'}
              </p>
              <p className="panel-subtitle">
                {percentageData
                  ? `${percentageData.present_total} present · ${percentageData.leave_total} leave · ${percentageData.total_records} total`
                  : dashboardLoading
                    ? 'Loading summary...'
                    : 'No summary available'}
              </p>
            </article>

            <article className="panel summary-card">
              <p className="summary-label">Export Records</p>
              <p className="panel-subtitle">
                Download your attendance history as a CSV file.
              </p>
              <button
                type="button"
                className="btn btn-secondary export-btn"
                onClick={handleDownloadCsv}
                disabled={Boolean(actionLoading)}
                aria-disabled={Boolean(actionLoading)}
              >
                {actionLoading === 'csv' ? 'Downloading...' : 'Download CSV'}
              </button>
            </article>
          </section>

          <section className="panel" aria-label="Monthly Attendance History">
            <div className="panel-header">
              <div>
                <h2>Attendance History</h2>
                <p className="panel-subtitle">
                  {formatMonthLabel(currentMonth)}
                </p>
              </div>
              <span className="status-badge status-neutral">
                {historyRecords.length}{' '}
                {historyRecords.length === 1 ? 'record' : 'records'}
              </span>
            </div>

            {dashboardLoading ? (
              <p className="history-empty muted">Loading records...</p>
            ) : historyRecords.length === 0 ? (
              <p className="history-empty muted">No records yet</p>
            ) : (
              <div className="history-table-wrap">
                <table className="history-table">
                  <thead>
                    <tr>
                      <th scope="col">Date</th>
                      <th scope="col">Type</th>
                      <th scope="col">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {historyRecords.map((record) => {
                      const displayStatus = getRecordDisplayStatus(record)
                      return (
                        <tr key={record.id}>
                          <td>{record.date || record.attendance_date}</td>
                          <td>
                            {record.type ||
                              (record.created_at
                                ? formatTimestamp(record.created_at)
                                : '—')}
                          </td>
                          <td>
                            <span className={getStatusBadgeClass(displayStatus)}>
                              {getStatusLabel(displayStatus)}
                            </span>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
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
