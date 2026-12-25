# SmartAttend — Attendance, Admin Approval & Reports Module

Focused full-stack module covering **only**:
1. **Attendance & Leave Management** (`/attendance`) — Complete attendance table, search by name/email, filter by month/type/status, and 75% Mon–Fri warning indicators.
2. **Admin Approval Management** (`/approvals`) — Pending attendance & leave requests table with Accept / Reject actions and Leave filter tab.
3. **Reports & CSV Download** (`/reports`) — Month/Year selector, per-user summary, CSV preview, and downloadable monthly CSV report.

## Tech Stack
- **Frontend:** React.js + Vite + JavaScript + Tailwind CSS + Axios + React Router
- **Backend:** Python 3.10+ + FastAPI + Uvicorn + PyMySQL + PyJWT + bcrypt
- **Database:** MySQL (`users` & `attendance` shared tables — no duplicate tables)

## Project Structure

```text
├── database/schema.sql
├── backend/
│   ├── requirements.txt
│   ├── .env / .env.example
│   ├── run.py                           # Real MySQL + JWT server (:5000)
│   ├── demo_server.py                   # In-memory preview server (no MySQL needed)
│   ├── seed.py                          # Idempotent MySQL seeder
│   ├── app/
│   │   ├── config.py
│   │   ├── db.py                        # PyMySQL queries
│   │   ├── demo_db.py                   # In-memory demo adapter
│   │   ├── auth.py                      # Shared JWT & ADMIN role guard
│   │   ├── attendance_stats.py          # Mon–Fri 75% calc & CSV escaping
│   │   ├── routes.py                    # 5 module endpoints
│   │   └── main.py                      # FastAPI app factory
│   └── tests/test_admin.py              # pytest suite
└── frontend/
    └── src/
        ├── api/axios.js                 # Attaches shared JWT token if present
        ├── components/                  # AdminLayout, StatusBadge, Toast
        └── pages/
            ├── AllAttendancePage.jsx    # Attendance & Leave Management
            ├── PendingRequestsPage.jsx  # Admin Approval Management
            └── MonthlyReportsPage.jsx   # Reports & CSV Download
```

## APIs

All `/api/admin/*` routes enforce `Authorization: Bearer <JWT>` (`ADMIN` role) when started via `run.py`:

| Method | Endpoint | Purpose |
|--------|----------|---------|
| `GET` | `/api/admin/attendance` | Attendance & leave table (`search`, `name`, `email`, `month`, `year`, `type`, `status`) + 75% stats |
| `GET` | `/api/admin/pending` | Pending requests queue (optional `?type=PRESENT\|LEAVE`) |
| `PUT` | `/api/admin/attendance/{id}/approve` | Atomically approve a `PENDING` request (`APPROVED`, leave displays as `LEAVE`) |
| `PUT` | `/api/admin/attendance/{id}/reject` | Atomically reject a `PENDING` request (`REJECTED`) |
| `GET` | `/api/admin/attendance/download` | Monthly CSV download (`User Name,Email,Attendance Date,Type,Status`) |

## Quick Start

### 1. Backend Setup
```bash
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

**Preview without MySQL:**
```bash
.venv\Scripts\python.exe demo_server.py
```

**Real MySQL + Part 1 JWT Auth:**
1. Run `mysql -u root -p < database/schema.sql` (skip if Part 1 already created the tables).
2. Configure `DB_*` and shared `JWT_SECRET` in `backend/.env`.
3. Optionally seed demo records: `.venv\Scripts\python.exe seed.py`.
4. Run `.venv\Scripts\python.exe run.py`.

### 2. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

## Automated Tests
```bash
cd backend
.venv\Scripts\pytest -v
```
