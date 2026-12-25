import { useCallback, useEffect, useState } from 'react'

const TABS = [
  { id: 'users', label: 'Users' },
  { id: 'approvals', label: 'Approvals' },
  { id: 'attendance', label: 'Attendance' },
  { id: 'reports', label: 'Reports' },
]

function parseMonthInput(monthParam) {
  const [year, month] = (monthParam || '').split('-')
  return { year: year || '', month: month || '' }
}

function getCsvFilename(contentDisposition, fallback) {
  if (!contentDisposition) return fallback
  const match = contentDisposition.match(/filename="?([^";]+)"?/i)
  return match?.[1] || fallback
}

async function parseJsonSafe(response) {
  try {
    return await response.json()
  } catch {
    return null
  }
}

function getBadgeClass(status) {
  switch (String(status || '').toUpperCase()) {
    case 'APPROVED':
    case 'PRESENT':
    case 'ACTIVE':
      return 'status-badge status-present'
    case 'PENDING':
      return 'status-badge status-upcoming'
    case 'LEAVE':
      return 'status-badge status-leave'
    case 'REJECTED':
    case 'INACTIVE':
      return 'status-badge status-rejected'
    default:
      return 'status-badge status-neutral'
  }
}

export default function AdminDashboard({
  user,
  apiBaseUrl,
  tokenStorageKey,
  formatToday,
  currentMonth,
  onLogout,
  onSessionExpired,
}) {
  const [activeTab, setActiveTab] = useState('users')
  const [notice, setNotice] = useState(null)
  const [busyKey, setBusyKey] = useState('')

  // Users tab state
  const [users, setUsers] = useState([])
  const [usersSearch, setUsersSearch] = useState('')
  const [usersRoleFilter, setUsersRoleFilter] = useState('')
  const [usersStatusFilter, setUsersStatusFilter] = useState('')
  const [usersLoadedKey, setUsersLoadedKey] = useState('')
  const [usersVersion, setUsersVersion] = useState(0)

  const [editingUserId, setEditingUserId] = useState(null)
  const [formName, setFormName] = useState('')
  const [formEmail, setFormEmail] = useState('')
  const [formPassword, setFormPassword] = useState('')
  const [formRole, setFormRole] = useState('User')
  const [formStatus, setFormStatus] = useState('ACTIVE')

  // Approvals tab state
  const [pendingRequests, setPendingRequests] = useState([])
  const [pendingTypeFilter, setPendingTypeFilter] = useState('')
  const [pendingLoadedKey, setPendingLoadedKey] = useState('')
  const [pendingVersion, setPendingVersion] = useState(0)

  // Attendance tab state
  const [attMonth, setAttMonth] = useState(currentMonth)
  const [attSearch, setAttSearch] = useState('')
  const [attTypeFilter, setAttTypeFilter] = useState('')
  const [attStatusFilter, setAttStatusFilter] = useState('')
  const [attData, setAttData] = useState(null)
  const [attLoadedKey, setAttLoadedKey] = useState('')
  const [attVersion, setAttVersion] = useState(0)

  // Reports tab state
  const [reportMonth, setReportMonth] = useState(currentMonth)
  const [reportData, setReportData] = useState(null)
  const [reportLoadedKey, setReportLoadedKey] = useState('')
  const [reportVersion, setReportVersion] = useState(0)

  const usersRequestKey = `${usersSearch}|${usersRoleFilter}|${usersStatusFilter}|${usersVersion}`
  const pendingRequestKey = `${pendingTypeFilter}|${pendingVersion}`
  const attRequestKey = `${attMonth}|${attSearch}|${attTypeFilter}|${attStatusFilter}|${attVersion}`
  const reportRequestKey = `${reportMonth}|${reportVersion}`

  const apiFetch = useCallback(
    async (path, options = {}) => {
      const token = localStorage.getItem(tokenStorageKey)
      if (!token) {
        onSessionExpired()
        return { stopped: true }
      }
      const response = await fetch(`${apiBaseUrl}${path}`, {
        ...options,
        headers: {
          Authorization: `Bearer ${token}`,
          ...(options.headers || {}),
        },
      })
      if (response.status === 401) {
        onSessionExpired()
        return { stopped: true }
      }
      return { stopped: false, response }
    },
    [apiBaseUrl, onSessionExpired, tokenStorageKey],
  )

  useEffect(() => {
    if (activeTab !== 'users') return
    let active = true
    const params = new URLSearchParams()
    if (usersSearch.trim()) params.set('search', usersSearch.trim())
    if (usersRoleFilter) params.set('role', usersRoleFilter)
    if (usersStatusFilter) params.set('status', usersStatusFilter)
    const qs = params.toString()

    apiFetch(`/api/admin/users${qs ? `?${qs}` : ''}`)
      .then(async (res) => {
        if (!active || res.stopped) return
        const data = await parseJsonSafe(res.response)
        if (!active) return
        if (!res.response.ok) {
          setNotice({ tone: 'error', text: data?.error || 'Could not load users.' })
          return
        }
        setUsers(Array.isArray(data?.users) ? data.users : [])
      })
      .catch(() => {
        if (active) {
          setNotice({ tone: 'error', text: 'Unable to reach server.' })
        }
      })
      .finally(() => {
        if (active) setUsersLoadedKey(usersRequestKey)
      })

    return () => {
      active = false
    }
  }, [
    activeTab,
    apiFetch,
    usersRequestKey,
    usersRoleFilter,
    usersSearch,
    usersStatusFilter,
  ])

  useEffect(() => {
    if (activeTab !== 'approvals') return
    let active = true
    const qs = pendingTypeFilter
      ? `?type=${encodeURIComponent(pendingTypeFilter)}`
      : ''

    apiFetch(`/api/admin/pending${qs}`)
      .then(async (res) => {
        if (!active || res.stopped) return
        const data = await parseJsonSafe(res.response)
        if (!active) return
        if (!res.response.ok) {
          setNotice({
            tone: 'error',
            text: data?.error || 'Could not load pending requests.',
          })
          return
        }
        setPendingRequests(Array.isArray(data?.requests) ? data.requests : [])
      })
      .catch(() => {
        if (active) {
          setNotice({ tone: 'error', text: 'Unable to reach server.' })
        }
      })
      .finally(() => {
        if (active) setPendingLoadedKey(pendingRequestKey)
      })

    return () => {
      active = false
    }
  }, [activeTab, apiFetch, pendingRequestKey, pendingTypeFilter])

  useEffect(() => {
    if (activeTab !== 'attendance') return
    let active = true
    const { year, month } = parseMonthInput(attMonth)
    const params = new URLSearchParams()
    if (month) params.set('month', month)
    if (year) params.set('year', year)
    if (attSearch.trim()) params.set('search', attSearch.trim())
    if (attTypeFilter) params.set('type', attTypeFilter)
    if (attStatusFilter) params.set('status', attStatusFilter)

    apiFetch(`/api/admin/attendance?${params.toString()}`)
      .then(async (res) => {
        if (!active || res.stopped) return
        const data = await parseJsonSafe(res.response)
        if (!active) return
        if (!res.response.ok) {
          setNotice({
            tone: 'error',
            text: data?.error || 'Could not load attendance records.',
          })
          return
        }
        setAttData(data)
      })
      .catch(() => {
        if (active) {
          setNotice({ tone: 'error', text: 'Unable to reach server.' })
        }
      })
      .finally(() => {
        if (active) setAttLoadedKey(attRequestKey)
      })

    return () => {
      active = false
    }
  }, [
    activeTab,
    apiFetch,
    attMonth,
    attRequestKey,
    attSearch,
    attStatusFilter,
    attTypeFilter,
  ])

  useEffect(() => {
    if (activeTab !== 'reports') return
    let active = true
    const { year, month } = parseMonthInput(reportMonth)
    const params = new URLSearchParams()
    if (month) params.set('month', month)
    if (year) params.set('year', year)

    apiFetch(`/api/admin/attendance?${params.toString()}`)
      .then(async (res) => {
        if (!active || res.stopped) return
        const data = await parseJsonSafe(res.response)
        if (!active) return
        if (!res.response.ok) {
          setNotice({
            tone: 'error',
            text: data?.error || 'Could not load monthly report.',
          })
          return
        }
        setReportData(data)
      })
      .catch(() => {
        if (active) {
          setNotice({ tone: 'error', text: 'Unable to reach server.' })
        }
      })
      .finally(() => {
        if (active) setReportLoadedKey(reportRequestKey)
      })

    return () => {
      active = false
    }
  }, [activeTab, apiFetch, reportMonth, reportRequestKey])

  function resetUserForm() {
    setEditingUserId(null)
    setFormName('')
    setFormEmail('')
    setFormPassword('')
    setFormRole('User')
    setFormStatus('ACTIVE')
  }

  function startEditUser(target) {
    setNotice(null)
    setEditingUserId(target.id)
    setFormName(target.name || '')
    setFormEmail(target.email || '')
    setFormPassword('')
    setFormRole(
      String(target.role || '').toUpperCase() === 'ADMIN' ? 'Admin' : 'User',
    )
    setFormStatus(
      String(target.status || 'ACTIVE').toUpperCase() === 'INACTIVE'
        ? 'INACTIVE'
        : 'ACTIVE',
    )
  }

  async function handleUserSubmit(event) {
    event.preventDefault()
    setNotice(null)
    setBusyKey('user-form')

    try {
      const payload = {
        name: formName.trim(),
        email: formEmail.trim(),
        role: formRole,
      }
      if (!editingUserId) {
        payload.password = formPassword
        payload.status = formStatus
      } else if (formPassword) {
        payload.password = formPassword
      }

      const path = editingUserId
        ? `/api/admin/users/${editingUserId}`
        : '/api/admin/users'
      const method = editingUserId ? 'PUT' : 'POST'
      const res = await apiFetch(path, {
        method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (res.stopped) return
      const data = await parseJsonSafe(res.response)
      if (!res.response.ok) {
        setNotice({
          tone: 'error',
          text: data?.error || 'Could not save user.',
        })
        return
      }
      setNotice({
        tone: 'success',
        text: data?.message || (editingUserId ? 'User updated.' : 'User created.'),
      })
      resetUserForm()
      setUsersVersion((v) => v + 1)
    } catch {
      setNotice({ tone: 'error', text: 'Unable to reach server.' })
    } finally {
      setBusyKey('')
    }
  }

  async function handleToggleUserStatus(target) {
    const nextStatus =
      String(target.status || 'ACTIVE').toUpperCase() === 'ACTIVE'
        ? 'INACTIVE'
        : 'ACTIVE'
    setNotice(null)
    setBusyKey(`status-${target.id}`)

    try {
      const res = await apiFetch(`/api/admin/users/${target.id}/status`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: nextStatus }),
      })
      if (res.stopped) return
      const data = await parseJsonSafe(res.response)
      if (!res.response.ok) {
        setNotice({
          tone: 'error',
          text: data?.error || 'Could not update user status.',
        })
        return
      }
      setNotice({
        tone: 'success',
        text: `${target.name} is now ${nextStatus}.`,
      })
      setUsersVersion((v) => v + 1)
    } catch {
      setNotice({ tone: 'error', text: 'Unable to reach server.' })
    } finally {
      setBusyKey('')
    }
  }

  async function handleApprovalDecision(req, decision) {
    setNotice(null)
    setBusyKey(`${decision}-${req.id}`)

    try {
      const res = await apiFetch(`/api/admin/attendance/${req.id}/${decision}`, {
        method: 'PUT',
      })
      if (res.stopped) return
      const data = await parseJsonSafe(res.response)
      if (!res.response.ok) {
        setNotice({
          tone: 'error',
          text: data?.error || `Could not ${decision} request.`,
        })
        return
      }
      setNotice({
        tone: 'success',
        text: data?.message || `Request ${decision}d.`,
      })
      setPendingVersion((v) => v + 1)
      setAttVersion((v) => v + 1)
      setReportVersion((v) => v + 1)
    } catch {
      setNotice({ tone: 'error', text: 'Unable to reach server.' })
    } finally {
      setBusyKey('')
    }
  }

  async function handleDownloadReportCsv() {
    setNotice(null)
    setBusyKey('download-csv')

    try {
      const { year, month } = parseMonthInput(reportMonth)
      const params = new URLSearchParams()
      if (month) params.set('month', month)
      if (year) params.set('year', year)

      const res = await apiFetch(`/api/admin/attendance/download?${params.toString()}`)
      if (res.stopped) return
      if (!res.response.ok) {
        const data = await parseJsonSafe(res.response)
        setNotice({
          tone: 'error',
          text: data?.error || 'Could not download CSV report.',
        })
        return
      }

      const blob = await res.response.blob()
      const filename = getCsvFilename(
        res.response.headers.get('Content-Disposition'),
        `smartattend-report-${reportMonth}.csv`,
      )
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      document.body.appendChild(link)
      link.click()
      link.remove()
      URL.revokeObjectURL(url)
    } catch {
      setNotice({
        tone: 'error',
        text: 'Unable to download CSV report. Please try again.',
      })
    } finally {
      setBusyKey('')
    }
  }

  const usersLoading = usersLoadedKey !== usersRequestKey
  const pendingLoading = pendingLoadedKey !== pendingRequestKey
  const attLoading = attLoadedKey !== attRequestKey
  const reportLoading = reportLoadedKey !== reportRequestKey

  const attRecords = Array.isArray(attData?.records) ? attData.records : []
  const reportUsers = Array.isArray(reportData?.usersSummary)
    ? reportData.usersSummary
    : []

  return (
    <div className="dashboard-shell">
      <header className="navbar">
        <div className="navbar-inner">
          <div className="navbar-brand">
            <span className="brand-mark" aria-hidden="true">
              TEC
            </span>
            <span>TEC Portal</span>
            <span className="status-badge status-upcoming">Admin</span>
          </div>
          <div className="navbar-actions">
            <span className="navbar-user">{user.name}</span>
            <button type="button" className="btn btn-secondary" onClick={onLogout}>
              Logout
            </button>
          </div>
        </div>
      </header>

      <main className="dashboard-main" aria-label="Admin Dashboard">
        <section className="welcome-banner">
          <p className="eyebrow">Administration</p>
          <h1>Admin Dashboard</h1>
          <p className="welcome-date">{formatToday()}</p>
        </section>

        <nav className="admin-tabs" aria-label="Admin sections">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              className={`admin-tab${activeTab === tab.id ? ' active' : ''}`}
              onClick={() => {
                setActiveTab(tab.id)
                setNotice(null)
              }}
              aria-current={activeTab === tab.id ? 'page' : undefined}
            >
              {tab.label}
            </button>
          ))}
        </nav>

        {notice && (
          <p
            className={`attendance-feedback notice-bar feedback-${notice.tone}`}
            role={notice.tone === 'error' ? 'alert' : 'status'}
            aria-live="polite"
          >
            {notice.text}
          </p>
        )}

        {activeTab === 'users' && (
          <>
            <section className="panel" aria-label="Create or edit user">
              <div className="panel-header">
                <div>
                  <h2>{editingUserId ? 'Edit User' : 'Create User'}</h2>
                  <p className="panel-subtitle">
                    {editingUserId
                      ? 'Update account details. Leave password blank to keep it unchanged.'
                      : 'Add a new User or Admin account.'}
                  </p>
                </div>
                {editingUserId && (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={resetUserForm}
                  >
                    Cancel edit
                  </button>
                )}
              </div>

              <form className="admin-form" onSubmit={handleUserSubmit}>
                <div className="field">
                  <label htmlFor="admin-user-name">Name</label>
                  <input
                    id="admin-user-name"
                    type="text"
                    value={formName}
                    onChange={(e) => setFormName(e.target.value)}
                    placeholder="Full name"
                    disabled={busyKey === 'user-form'}
                    required
                  />
                </div>
                <div className="field">
                  <label htmlFor="admin-user-email">Email</label>
                  <input
                    id="admin-user-email"
                    type="email"
                    value={formEmail}
                    onChange={(e) => setFormEmail(e.target.value)}
                    placeholder="user@example.com"
                    disabled={busyKey === 'user-form'}
                    required
                  />
                </div>
                <div className="field">
                  <label htmlFor="admin-user-password">
                    Password{editingUserId ? ' (optional)' : ''}
                  </label>
                  <input
                    id="admin-user-password"
                    type="password"
                    value={formPassword}
                    onChange={(e) => setFormPassword(e.target.value)}
                    placeholder={
                      editingUserId ? 'Leave blank to keep' : 'Set password'
                    }
                    disabled={busyKey === 'user-form'}
                    required={!editingUserId}
                  />
                </div>
                <div className="field">
                  <label htmlFor="admin-user-role">Role</label>
                  <select
                    id="admin-user-role"
                    value={formRole}
                    onChange={(e) => setFormRole(e.target.value)}
                    disabled={busyKey === 'user-form'}
                  >
                    <option value="User">User</option>
                    <option value="Admin">Admin</option>
                  </select>
                </div>
                {!editingUserId && (
                  <div className="field">
                    <label htmlFor="admin-user-status">Status</label>
                    <select
                      id="admin-user-status"
                      value={formStatus}
                      onChange={(e) => setFormStatus(e.target.value)}
                      disabled={busyKey === 'user-form'}
                    >
                      <option value="ACTIVE">ACTIVE</option>
                      <option value="INACTIVE">INACTIVE</option>
                    </select>
                  </div>
                )}
                <div className="admin-form-submit">
                  <button
                    type="submit"
                    className="btn btn-present"
                    disabled={busyKey === 'user-form'}
                  >
                    {busyKey === 'user-form'
                      ? 'Saving...'
                      : editingUserId
                        ? 'Save Changes'
                        : 'Create User'}
                  </button>
                </div>
              </form>
            </section>

            <section className="panel" aria-label="Users list">
              <div className="panel-header">
                <div>
                  <h2>Users</h2>
                  <p className="panel-subtitle">
                    Manage member and admin accounts.
                  </p>
                </div>
                <span className="status-badge status-neutral">
                  {users.length} {users.length === 1 ? 'user' : 'users'}
                </span>
              </div>

              <div className="filter-bar">
                <input
                  type="search"
                  className="filter-control"
                  placeholder="Search name or email"
                  value={usersSearch}
                  onChange={(e) => setUsersSearch(e.target.value)}
                />
                <select
                  className="filter-control"
                  value={usersRoleFilter}
                  onChange={(e) => setUsersRoleFilter(e.target.value)}
                  aria-label="Filter by role"
                >
                  <option value="">All roles</option>
                  <option value="USER">USER</option>
                  <option value="ADMIN">ADMIN</option>
                </select>
                <select
                  className="filter-control"
                  value={usersStatusFilter}
                  onChange={(e) => setUsersStatusFilter(e.target.value)}
                  aria-label="Filter by status"
                >
                  <option value="">All statuses</option>
                  <option value="ACTIVE">ACTIVE</option>
                  <option value="INACTIVE">INACTIVE</option>
                </select>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setUsersVersion((v) => v + 1)}
                >
                  Refresh
                </button>
              </div>

              {usersLoading ? (
                <p className="history-empty muted">Loading users...</p>
              ) : users.length === 0 ? (
                <p className="history-empty muted">No users found</p>
              ) : (
                <div className="history-table-wrap">
                  <table className="history-table">
                    <thead>
                      <tr>
                        <th scope="col">Name</th>
                        <th scope="col">Email</th>
                        <th scope="col">Role</th>
                        <th scope="col">Status</th>
                        <th scope="col">Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {users.map((item) => {
                        const isSelf = String(item.id) === String(user.id)
                        const isActive =
                          String(item.status || 'ACTIVE').toUpperCase() === 'ACTIVE'
                        return (
                          <tr key={item.id}>
                            <td>{item.name}</td>
                            <td className="muted">{item.email}</td>
                            <td>
                              <span className="status-badge status-neutral">
                                {item.role}
                              </span>
                            </td>
                            <td>
                              <span className={getBadgeClass(item.status)}>
                                {item.status}
                              </span>
                            </td>
                            <td>
                              <div className="table-actions">
                                <button
                                  type="button"
                                  className="btn btn-secondary btn-sm"
                                  onClick={() => startEditUser(item)}
                                >
                                  Edit
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-secondary btn-sm"
                                  disabled={
                                    (isSelf && isActive) ||
                                    busyKey === `status-${item.id}`
                                  }
                                  onClick={() => handleToggleUserStatus(item)}
                                >
                                  {isActive ? 'Deactivate' : 'Activate'}
                                </button>
                              </div>
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </>
        )}

        {activeTab === 'approvals' && (
          <section className="panel" aria-label="Pending approvals">
            <div className="panel-header">
              <div>
                <h2>Pending Approvals</h2>
                <p className="panel-subtitle">
                  Approve or reject pending attendance and leave requests.
                </p>
              </div>
              <span className="status-badge status-neutral">
                {pendingRequests.length} pending
              </span>
            </div>

            <div className="filter-bar">
              <select
                className="filter-control"
                value={pendingTypeFilter}
                onChange={(e) => setPendingTypeFilter(e.target.value)}
                aria-label="Filter pending by type"
              >
                <option value="">All types</option>
                <option value="PRESENT">PRESENT</option>
                <option value="LEAVE">LEAVE</option>
              </select>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setPendingVersion((v) => v + 1)}
              >
                Refresh
              </button>
            </div>

            {pendingLoading ? (
              <p className="history-empty muted">Loading pending requests...</p>
            ) : pendingRequests.length === 0 ? (
              <p className="history-empty muted">No pending requests</p>
            ) : (
              <div className="history-table-wrap">
                <table className="history-table">
                  <thead>
                    <tr>
                      <th scope="col">Name</th>
                      <th scope="col">Email</th>
                      <th scope="col">Date</th>
                      <th scope="col">Type</th>
                      <th scope="col">Status</th>
                      <th scope="col">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pendingRequests.map((req) => {
                      const isSelf = String(req.userId) === String(user.id)
                      const busy =
                        busyKey === `approve-${req.id}` ||
                        busyKey === `reject-${req.id}`
                      return (
                        <tr key={req.id}>
                          <td>{req.userName}</td>
                          <td className="muted">{req.email}</td>
                          <td>{req.attendanceDate}</td>
                          <td>{req.type}</td>
                          <td>
                            <span className={getBadgeClass(req.status)}>
                              {req.status}
                            </span>
                          </td>
                          <td>
                            <div className="table-actions">
                              <button
                                type="button"
                                className="btn btn-approve btn-sm"
                                disabled={isSelf || busy}
                                onClick={() =>
                                  handleApprovalDecision(req, 'approve')
                                }
                              >
                                Approve
                              </button>
                              <button
                                type="button"
                                className="btn btn-reject btn-sm"
                                disabled={isSelf || busy}
                                onClick={() =>
                                  handleApprovalDecision(req, 'reject')
                                }
                              >
                                Reject
                              </button>
                            </div>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}

        {activeTab === 'attendance' && (
          <section className="panel" aria-label="All attendance records">
            <div className="panel-header">
              <div>
                <h2>All Attendance</h2>
                <p className="panel-subtitle">
                  {attData
                    ? `${attData.period} · ${attData.workingDays} working days (Mon–Fri)`
                    : 'Search and filter attendance records.'}
                </p>
              </div>
              <span className="status-badge status-neutral">
                {attRecords.length} {attRecords.length === 1 ? 'record' : 'records'}
              </span>
            </div>

            <div className="filter-bar">
              <input
                type="month"
                className="filter-control"
                value={attMonth}
                onChange={(e) => setAttMonth(e.target.value)}
                aria-label="Filter by month"
              />
              <input
                type="search"
                className="filter-control"
                placeholder="Search name or email"
                value={attSearch}
                onChange={(e) => setAttSearch(e.target.value)}
              />
              <select
                className="filter-control"
                value={attTypeFilter}
                onChange={(e) => setAttTypeFilter(e.target.value)}
                aria-label="Filter by type"
              >
                <option value="">All types</option>
                <option value="PRESENT">PRESENT</option>
                <option value="LEAVE">LEAVE</option>
              </select>
              <select
                className="filter-control"
                value={attStatusFilter}
                onChange={(e) => setAttStatusFilter(e.target.value)}
                aria-label="Filter by status"
              >
                <option value="">All statuses</option>
                <option value="PENDING">PENDING</option>
                <option value="APPROVED">APPROVED</option>
                <option value="REJECTED">REJECTED</option>
              </select>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setAttVersion((v) => v + 1)}
              >
                Refresh
              </button>
            </div>

            {attLoading ? (
              <p className="history-empty muted">Loading attendance...</p>
            ) : attRecords.length === 0 ? (
              <p className="history-empty muted">No attendance records found</p>
            ) : (
              <div className="history-table-wrap">
                <table className="history-table">
                  <thead>
                    <tr>
                      <th scope="col">Name</th>
                      <th scope="col">Email</th>
                      <th scope="col">Date</th>
                      <th scope="col">Type</th>
                      <th scope="col">Status</th>
                      <th scope="col">Attendance %</th>
                    </tr>
                  </thead>
                  <tbody>
                    {attRecords.map((row) => (
                      <tr key={row.id}>
                        <td>{row.userName}</td>
                        <td className="muted">{row.email}</td>
                        <td>{row.attendanceDate}</td>
                        <td>{row.type}</td>
                        <td>
                          <span
                            className={getBadgeClass(
                              row.userDisplayStatus || row.status,
                            )}
                          >
                            {row.userDisplayStatus || row.status}
                          </span>
                        </td>
                        <td>
                          <span
                            className={
                              row.belowThreshold
                                ? 'status-badge status-rejected'
                                : 'status-badge status-present'
                            }
                          >
                            {row.attendancePercentage}%
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}

        {activeTab === 'reports' && (
          <section className="panel" aria-label="Monthly reports">
            <div className="panel-header">
              <div>
                <h2>Monthly Reports</h2>
                <p className="panel-subtitle">
                  {reportData
                    ? `${reportData.period} · ${reportData.workingDays} working days (Mon–Fri, 75% target)`
                    : 'View monthly summary and export CSV.'}
                </p>
              </div>
              <button
                type="button"
                className="btn btn-present"
                disabled={busyKey === 'download-csv'}
                onClick={handleDownloadReportCsv}
              >
                {busyKey === 'download-csv' ? 'Downloading...' : 'Download CSV'}
              </button>
            </div>

            <div className="filter-bar">
              <input
                type="month"
                className="filter-control"
                value={reportMonth}
                onChange={(e) => setReportMonth(e.target.value)}
                aria-label="Report month"
              />
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setReportVersion((v) => v + 1)}
              >
                Refresh
              </button>
            </div>

            {reportLoading ? (
              <p className="history-empty muted">Loading monthly report...</p>
            ) : reportUsers.length === 0 ? (
              <p className="history-empty muted">No users found</p>
            ) : (
              <div className="history-table-wrap">
                <table className="history-table">
                  <thead>
                    <tr>
                      <th scope="col">User</th>
                      <th scope="col">Email</th>
                      <th scope="col">Approved Present</th>
                      <th scope="col">Approved Leave</th>
                      <th scope="col">Working Days</th>
                      <th scope="col">Attendance %</th>
                    </tr>
                  </thead>
                  <tbody>
                    {reportUsers.map((summary) => (
                      <tr key={summary.userId}>
                        <td>{summary.userName}</td>
                        <td className="muted">{summary.email}</td>
                        <td>{summary.approvedPresentDays}</td>
                        <td>{summary.approvedLeaveDays}</td>
                        <td>{summary.workingDays}</td>
                        <td>
                          <span
                            className={
                              summary.belowThreshold
                                ? 'status-badge status-rejected'
                                : 'status-badge status-present'
                            }
                          >
                            {summary.attendancePercentage}%
                            {summary.belowThreshold ? ' · Below 75%' : ''}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  )
}
