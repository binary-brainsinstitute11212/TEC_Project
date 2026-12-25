import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify
from flask_cors import CORS

load_dotenv(Path(__file__).resolve().parent / ".env")

from admin import admin_bp
from attendance import attendance_bp
from auth import auth_bp, get_jwt_secret
from gps import gps_bp

app = Flask(__name__)
CORS(
    app,
    origins=["http://localhost:5173"],
    expose_headers=["Content-Disposition"],
)
app.register_blueprint(auth_bp)
app.register_blueprint(gps_bp)
app.register_blueprint(attendance_bp)
app.register_blueprint(admin_bp)


@app.get("/health")
def health():
    return jsonify({"status": "ok"}), 200


if __name__ == "__main__":
    get_jwt_secret()
    debug = os.getenv("FLASK_DEBUG", "false").lower() in ("1", "true", "yes")
    port = int(os.getenv("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=debug)
