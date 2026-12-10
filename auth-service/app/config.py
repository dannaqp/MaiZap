import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    secret_key: str = os.getenv("AUTH_SECRET_KEY", "clave-secreta-maizap-integrador-2026-32bytes")
    db_path: str = os.getenv("AUTH_DB_PATH", "data/auth.db")
    token_ttl_minutes: int = int(os.getenv("AUTH_TOKEN_TTL_MINUTES", "30"))
    host: str = os.getenv("AUTH_HOST", "0.0.0.0")
    port: int = int(os.getenv("AUTH_PORT", "8000"))
    admin_user: str = os.getenv("AUTH_ADMIN_USER", "danna.s")
    admin_password: str = os.getenv("AUTH_ADMIN_PASSWORD", "Danna2026*")


def get_settings() -> Settings:
    return Settings()