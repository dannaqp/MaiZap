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


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)


class UserResponse(BaseModel):
    username: str
    email: str
    full_name: str
    role: RoleType
    sede: str
    active: bool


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