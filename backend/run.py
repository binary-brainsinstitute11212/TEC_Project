"""Production/MySQL entrypoint (with JWT & ADMIN role enforcement).

Run with:
    .venv\\Scripts\\python.exe run.py
"""

import uvicorn

from app.config import settings
from app.db import MySQLDatabase
from app.main import create_app

db = MySQLDatabase()
try:
    db.ping()
    print(f'[SmartAttend] Connected to MySQL database "{settings.db_name}"')
except Exception as exc:
    print(f"[SmartAttend] Warning: Could not connect to MySQL yet: {exc}")
    print("[SmartAttend] Ensure MySQL is running and database/schema.sql has been executed.")

app = create_app(db, skip_auth=False)

if __name__ == "__main__":
    print(f"[SmartAttend] Python FastAPI listening on http://localhost:{settings.port}")
    uvicorn.run(app, host="0.0.0.0", port=settings.port)
