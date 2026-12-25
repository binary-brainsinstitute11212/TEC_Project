# TEC_Project

College attendance portal with role-based authentication (`USER` / `ADMIN`), GPS radius verification, attendance/leave request workflow, admin approvals, user management, and monthly CSV reports.

## Tech Stack
- **Frontend:** React + Vite + plain CSS (`fetch` API, `tec_auth_token` in `localStorage`)
- **Backend:** Python + Flask + flask-cors + PyMySQL + PyJWT + bcrypt + python-dotenv
- **Database:** MySQL 8.0 (`smartattend` shared schema in `database/schema.sql`)

## Project Structure
```text
database/schema.sql        # MySQL schema (users + attendance)
backend/
  app.py                   # Flask entrypoint (registers auth, gps, attendance, admin)
  db.py                    # PyMySQL helper (DictCursor, utf8mb4)
  auth.py                  # BCrypt + HS256 JWT login & /me (USER + ADMIN)
  gps.py                   # Haversine college radius verification
  attendance.py            # USER present/leave/today/history/percentage/export.csv
  admin.py                 # ADMIN users CRUD/status, pending, approve/reject, reports/CSV
  seed.py                  # Idempotent dev seed (1 Admin + 1 User)
  tests/                   # unittest suites (fake DBs + synthetic coords)
frontend/
  src/App.jsx              # Login, User dashboard, role routing
  src/AdminDashboard.jsx   # Admin dashboard (Users, Approvals, Attendance, Reports)
```

## Setup & Run Steps (PowerShell)

### 1. Start MySQL 8 in Docker (Host Port `3308`)
Replace `<YOUR_MYSQL_ROOT_PASSWORD>` with your own local password:
```powershell
docker run -d --name tec-mysql -e MYSQL_ROOT_PASSWORD=<YOUR_MYSQL_ROOT_PASSWORD> -e MYSQL_DATABASE=smartattend -p 3308:3306 mysql:8.0
```

### 2. Load the Database Schema
Wait ~15–20 seconds after starting the container, then run:
```powershell
Get-Content -Raw D:\TEC_project\database\schema.sql | docker exec -i tec-mysql mysql -u root -p<YOUR_MYSQL_ROOT_PASSWORD>
```

### 3. Configure `backend/.env`
Copy `backend/.env.example` to `backend/.env` (gitignored) and fill in these keys:
```env
FLASK_DEBUG=
PORT=
JWT_SECRET=
JWT_EXPIRES_MINUTES=
COLLEGE_LAT=
COLLEGE_LNG=
GPS_RADIUS_METERS=
DB_HOST=
DB_PORT=
DB_USER=
DB_PASSWORD=
DB_NAME=
```
Use `DB_HOST=127.0.0.1`, `DB_PORT=3308`, `DB_NAME=smartattend`, and plain signed decimal degrees for `COLLEGE_LAT` / `COLLEGE_LNG`. Use a strong `JWT_SECRET` (at least 32 bytes recommended).

### 4. Install Backend Dependencies & Seed Dev Users
```powershell
cd D:\TEC_project\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe seed.py
```
`seed.py` is idempotent and creates two local-dev demo accounts (BCrypt-hashed, duplicate emails skipped):
- **Admin:** `admin@tec.local` (role: `Admin`)
- **User:** `user@tec.local` (role: `User`)

*(Check `_SEED_ACCOUNTS` in `backend/seed.py` locally for the dev passwords — do not use dev credentials in production.)*

### 5. Run the Backend
```powershell
cd D:\TEC_project\backend
.\.venv\Scripts\python.exe app.py
```
Server runs on `http://127.0.0.1:5000` (`GET /health` returns `{"status": "ok"}`).

### 6. Run the Frontend
```powershell
cd D:\TEC_project\frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

## Checks (Tests, Lint, Build)
```powershell
# Backend unit tests (fake DBs, no real DB touched)
cd D:\TEC_project
backend\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v

# Frontend lint & production build
cd D:\TEC_project\frontend
npm run lint
npm run build
```

## Notes
- Submitting **Present** verifies browser GPS against `COLLEGE_LAT`/`COLLEGE_LNG`/`GPS_RADIUS_METERS` and saves `type='Present', status='Pending'`.
- Submitting **Leave** requires no GPS and saves `type='Leave', status='Pending'`.
- Both **Present** and **Leave** are blocked on weekends (Saturday/Sunday) and duplicate same-day submissions return `409`.
- Requests stay `Pending` until an `ADMIN` approves or rejects them under the **Approvals** tab.
