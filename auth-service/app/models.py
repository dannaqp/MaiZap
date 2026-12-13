import re
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator

RoleType = Literal["admin", "user", "auditor"]


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9._-]+$")
    password: str = Field(..., min_length=8, max_length=128)
    email: Optional[str] = Field(default=None, max_length=120)
    full_name: Optional[str] = Field(default=None, max_length=100)
    sede: Literal["Sede A", "Sede B"] = "Sede A"

    @field_validator("username")
    @classmethod
    def normalize_username(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("password")
    @classmethod
    def validate_password_complexity(cls, v: str) -> str:
        missing = []
        if not re.search(r"[A-Z]", v):
            missing.append("una mayúscula")
        if not re.search(r"[a-z]", v):
            missing.append("una minúscula")
        if not re.search(r"\d", v):
            missing.append("un número")
        if not re.search(r"[^A-Za-z0-9]", v):
            missing.append("un carácter especial")
        if missing:
            raise ValueError("La contraseña debe incluir al menos: " + ", ".join(missing))
        return v


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)
    totp_code: Optional[str] = Field(default=None, max_length=10)


class UserResponse(BaseModel):
    username: str
    email: str
    full_name: str
    role: RoleType
    sede: str
    active: bool
    totp_enabled: bool = False


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class ValidateResponse(BaseModel):
    valid: bool
    username: str
    role: RoleType
    sede: str


class UpdateUserRequest(BaseModel):
    role: Optional[RoleType] = None
    active: Optional[bool] = None


class TOTPSetupResponse(BaseModel):
    username: str
    secret: str
    provisioning_uri: str