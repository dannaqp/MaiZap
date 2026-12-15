import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    secret_key: str = os.getenv(
        "AUTH_SECRET_KEY",
        "6376ec766446de24f9ff3bc0570d5c439f15f23bb55bc79683e8e8",
    )
    db_path: str = os.getenv("AUTH_DB_PATH", "../app-go/data/maizap.json")
    token_ttl_minutes: int = int(os.getenv("AUTH_TOKEN_TTL_MINUTES", "30"))
    host: str = os.getenv("AUTH_HOST", "0.0.0.0")
    port: int = int(os.getenv("AUTH_PORT", "8000"))
    admin_user: str = os.getenv("AUTH_ADMIN_USER", "danna.s")
    admin_password: str = os.getenv("AUTH_ADMIN_PASSWORD", "Danna2026*")


def get_settings() -> Settings:
    return Settings()


AuthConfig = Settings