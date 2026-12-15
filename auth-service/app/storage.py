import json
import os
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.security import hash_password

MAX_FAILED_ATTEMPTS = 10
LOCKOUT_MINUTES = 30


class UserStore:
    """Almacenamiento JSON unificado en app-go/data/maizap.json sin SQL."""

    def __init__(self, json_path: str) -> None:
        self.json_path = json_path
        self._lock = threading.RLock()
        directory = os.path.dirname(json_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        self._init_store()

    def _read_doc(self) -> Dict[str, Any]:
        if not os.path.exists(self.json_path):
            return {
                "next_user_seq": 0,
                "next_message_seq": 0,
                "users": [],
                "messages": [],
                "entries": [],
                "auth_users": {},
            }
        with open(self.json_path, "r", encoding="utf-8") as fh:
            doc = json.load(fh)
        if not isinstance(doc, dict):
            doc = {}
        doc.setdefault("next_user_seq", 0)
        doc.setdefault("next_message_seq", 0)
        doc.setdefault("users", [])
        doc.setdefault("messages", [])
        doc.setdefault("entries", [])
        doc.setdefault("auth_users", {})
        return doc

    def _write_doc(self, doc: Dict[str, Any]) -> None:
        directory = os.path.dirname(self.json_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        tmp_path = f"{self.json_path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=2, ensure_ascii=False)
        os.replace(tmp_path, self.json_path)

    def _init_store(self) -> None:
        with self._lock:
            doc = self._read_doc()
            if not os.path.exists(self.json_path):
                self._write_doc(doc)

    def get(self, username: str) -> Optional[Dict[str, Any]]:
        target = username.strip().lower()
        with self._lock:
            auth_users = self._read_doc().get("auth_users", {})
            if target in auth_users:
                return dict(auth_users[target])
            for record in auth_users.values():
                if record.get("email", "").strip().lower() == target:
                    return dict(record)
            return None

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

        with self._lock:
            doc = self._read_doc()
            auth_users = doc["auth_users"]
            if clean_user in auth_users:
                raise ValueError("El usuario ya existe")

            record: Dict[str, Any] = {
                "username": clean_user,
                "email": clean_email,
                "full_name": clean_name,
                "password_hash": pwd_hash,
                "role": role,
                "sede": sede,
                "active": True,
                "failed_attempts": 0,
                "locked_until": None,
                "totp_secret": None,
            }
            auth_users[clean_user] = record
            self._write_doc(doc)
            return dict(record)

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
        with self._lock:
            doc = self._read_doc()
            auth_users = doc["auth_users"]
            existing = auth_users.get(target)
            if not existing:
                for u in auth_users.values():
                    if u.get("email", "").strip().lower() == target:
                        existing = u
                        break
            if not existing:
                return 0
            attempts = int(existing.get("failed_attempts") or 0) + 1
            existing["failed_attempts"] = attempts
            if attempts >= MAX_FAILED_ATTEMPTS:
                existing["locked_until"] = (
                    datetime.now(timezone.utc) + timedelta(minutes=LOCKOUT_MINUTES)
                ).isoformat()
            auth_users[existing["username"]] = existing
            self._write_doc(doc)
            return attempts

    def reset_failed_attempts(self, username: str) -> None:
        target = username.strip().lower()
        with self._lock:
            doc = self._read_doc()
            if target in doc["auth_users"]:
                doc["auth_users"][target]["failed_attempts"] = 0
                doc["auth_users"][target]["locked_until"] = None
                self._write_doc(doc)

    def set_totp_secret(self, username: str, secret: Optional[str]) -> Optional[Dict[str, Any]]:
        target = username.strip().lower()
        with self._lock:
            doc = self._read_doc()
            if target not in doc["auth_users"]:
                return None
            doc["auth_users"][target]["totp_secret"] = secret
            self._write_doc(doc)
            return dict(doc["auth_users"][target])

    def list_all(self) -> List[Dict[str, Any]]:
        with self._lock:
            auth_users = self._read_doc()["auth_users"]
            return [dict(auth_users[k]) for k in sorted(auth_users.keys())]

    def update(
        self,
        username: str,
        role: Optional[str] = None,
        active: Optional[bool] = None,
    ) -> Optional[Dict[str, Any]]:
        target = username.strip().lower()
        with self._lock:
            doc = self._read_doc()
            if target not in doc["auth_users"]:
                return None
            if role is not None:
                doc["auth_users"][target]["role"] = role
            if active is not None:
                doc["auth_users"][target]["active"] = bool(active)
            self._write_doc(doc)
            return dict(doc["auth_users"][target])