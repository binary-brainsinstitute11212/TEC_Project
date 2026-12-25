"""In-memory demo server for immediate preview without a local MySQL instance.

Run with:
    .venv\\Scripts\\python.exe demo_server.py

Switch to real MySQL + JWT protection anytime with:
    .venv\\Scripts\\python.exe run.py
"""

import uvicorn

from app.config import settings
from app.demo_db import create_seeded_demo_db
from app.main import create_app

demo_db = create_seeded_demo_db()
app = create_app(demo_db, skip_auth=True)

if __name__ == "__main__":
    print(f"[SmartAttend] DEMO MODE Python FastAPI listening on http://localhost:{settings.port}")
    print("[SmartAttend] Modules: Attendance & Leave | Admin Approval | Reports & CSV")
    print("[SmartAttend] (Switch to MySQL + JWT anytime with: run.py)")
    uvicorn.run(app, host="0.0.0.0", port=settings.port)
