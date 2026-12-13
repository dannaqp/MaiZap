import os
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.security import hash_password

MAX_FAILED_ATTEMPTS = 10
LOCKOUT_MINUTES = 30


class UserStore:
    """Almacenamiento SQLite concurrente para usuarios, bloqueo por fuerza bruta y 2FA."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        directory = os.path.dirname(db_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    email TEXT NOT NULL,
                    full_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'user',
                    sede TEXT NOT NULL DEFAULT 'Sede A',
                    active INTEGER NOT NULL DEFAULT 1,
                    failed_attempts INTEGER NOT NULL DEFAULT 0,
                    locked_until TEXT DEFAULT NULL,
                    totp_secret TEXT DEFAULT NULL
                )
                """
            )
            cols = {row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
            if "failed_attempts" not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN failed_attempts INTEGER NOT NULL DEFAULT 0")
            if "locked_until" not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN locked_until TEXT DEFAULT NULL")
            if "totp_secret" not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN totp_secret TEXT DEFAULT NULL")
            conn.commit()

    def _row_to_dict(self, row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
        if row is None:
            return None
        return {
            "username": row["username"],
            "email": row["email"],
            "full_name": row["full_name"],
            "password_hash": row["password_hash"],
            "role": row["role"],
            "sede": row["sede"],
            "active": bool(row["active"]),
            "failed_attempts": int(row["failed_attempts"] or 0),
            "locked_until": row["locked_until"],
            "totp_secret": row["totp_secret"],
        }

    def get(self, username: str) -> Optional[Dict[str, Any]]:
        target = username.strip().lower()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "SELECT * FROM users WHERE username = ? OR email = ?",
                (target, target),
            )
            return self._row_to_dict(cur.fetchone())

    def create(
        self,
        username: str,
        password: str,
        email: Optional[str] = None,
        full_name: Optional[str] = None,
        role: str = "user",
        sede: str = "Sede A",
    ) -> Dict[str, Any]:
        clean_user = username.strip().lower()
        clean_email = (email or f"{clean_user}@maizap.local").strip().lower()
        clean_name = (full_name or clean_user).strip()
        pwd_hash = hash_password(password)

        with self._lock, self._connect() as conn:
            cur = conn.execute("SELECT 1 FROM users WHERE username = ?", (clean_user,))
            if cur.fetchone():
                raise ValueError("El usuario ya existe")

            conn.execute(
                """
                INSERT INTO users (username, email, full_name, password_hash, role, sede, active)
                VALUES (?, ?, ?, ?, ?, ?, 1)
                """,
                (clean_user, clean_email, clean_name, pwd_hash, role, sede),
            )
            conn.commit()
        return self.get(clean_user)  # type: ignore[return-value]

    def is_locked(self, user: Dict[str, Any]) -> bool:
        raw_until = user.get("locked_until")
        if not raw_until:
            return False
        until = datetime.fromisoformat(raw_until)
        if datetime.now(timezone.utc) < until:
            return True
        self.reset_failed_attempts(user["username"])
        return False

    def record_failed_attempt(self, username: str) -> int:
        target = username.strip().lower()
        with self._lock, self._connect() as conn:
            existing = self.get(target)
            if not existing:
                return 0
            attempts = existing["failed_attempts"] + 1
            locked_until = None
            if attempts >= MAX_FAILED_ATTEMPTS:
                locked_until = (datetime.now(timezone.utc) + timedelta(minutes=LOCKOUT_MINUTES)).isoformat()
            conn.execute(
                "UPDATE users SET failed_attempts = ?, locked_until = ? WHERE username = ?",
                (attempts, locked_until, existing["username"]),
            )
            conn.commit()
            return attempts

    def reset_failed_attempts(self, username: str) -> None:
        target = username.strip().lower()
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE users SET failed_attempts = 0, locked_until = NULL WHERE username = ?",
                (target,),
            )
            conn.commit()

    def set_totp_secret(self, username: str, secret: Optional[str]) -> Optional[Dict[str, Any]]:
        target = username.strip().lower()
        with self._lock, self._connect() as conn:
            existing = self.get(target)
            if not existing:
                return None
            conn.execute(
                "UPDATE users SET totp_secret = ? WHERE username = ?",
                (secret, existing["username"]),
            )
            conn.commit()
        return self.get(target)

    def list_all(self) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            cur = conn.execute("SELECT * FROM users ORDER BY username ASC")
            return [self._row_to_dict(r) for r in cur.fetchall() if r is not None]

    def update(
        self,
        username: str,
        role: Optional[str] = None,
        active: Optional[bool] = None,
    ) -> Optional[Dict[str, Any]]:
        target = username.strip().lower()
        with self._lock, self._connect() as conn:
            existing = self.get(target)
            if not existing:
                return None
            new_role = role if role is not None else existing["role"]
            new_active = 1 if (active if active is not None else existing["active"]) else 0
            conn.execute(
                "UPDATE users SET role = ?, active = ? WHERE username = ?",
                (new_role, new_active, target),
            )
            conn.commit()
        return self.get(target)