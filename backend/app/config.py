import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    port: int = int(os.getenv("PORT", "5000"))
    cors_origin: str = os.getenv("CORS_ORIGIN", "http://localhost:5173")

    db_host: str = os.getenv("DB_HOST", "localhost")
    db_port: int = int(os.getenv("DB_PORT", "3306"))
    db_user: str = os.getenv("DB_USER", "root")
    db_password: str = os.getenv("DB_PASSWORD", "")
    db_name: str = os.getenv("DB_NAME", "smartattend")

    jwt_secret: str = os.getenv("JWT_SECRET", "smartattend_shared_jwt_secret_change_me_in_prod")


settings = Settings()
