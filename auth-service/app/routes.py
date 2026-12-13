from typing import List

import jwt
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

from app.config import Settings
from app.models import (
    LoginRequest,
    RegisterRequest,
    TOTPSetupResponse,
    TokenResponse,
    UpdateUserRequest,
    UserResponse,
    ValidateResponse,
)
from app.security import (
    create_access_token,
    decode_access_token,
    generate_totp_secret,
    verify_password_constant_time,
    verify_totp,
)
from app.storage import LOCKOUT_MINUTES, UserStore

router = APIRouter(prefix="/auth", tags=["Autenticación"])


def get_store(request: Request) -> UserStore:
    return request.app.state.store


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def _to_user_response(user: dict) -> UserResponse:
    return UserResponse(
        username=user["username"],
        email=user["email"],
        full_name=user["full_name"],
        role=user["role"],
        sede=user["sede"],
        active=user["active"],
        totp_enabled=bool(user.get("totp_secret")),
    )


def get_current_user(
    authorization: str | None = Header(default=None),
    store: UserStore = Depends(get_store),
    settings: Settings = Depends(get_app_settings),
) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token faltante o formato Bearer inválido",
        )
    token = authorization.removeprefix("Bearer ").strip()
    try:
        claims = decode_access_token(token, settings.secret_key)
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expirado",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido",
        ) from exc

    user = store.get(claims.get("sub", ""))
    if not user or not user["active"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario inactivo o no encontrado",
        )
    return user


def require_admin(current_user: dict = Depends(get_current_user)) -> dict:
    if current_user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requieren privilegios de administrador",
        )
    return current_user


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, store: UserStore = Depends(get_store)):
    try:
        user = store.create(
            username=payload.username,
            password=payload.password,
            email=payload.email,
            full_name=payload.full_name,
            role="user",
            sede=payload.sede,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _to_user_response(user)


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    store: UserStore = Depends(get_store),
    settings: Settings = Depends(get_app_settings),
):
    user = store.get(payload.username)
    if user and store.is_locked(user):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Cuenta bloqueada temporalmente por múltiples intentos fallidos ({LOCKOUT_MINUTES} min)",
        )

    pwd_hash = user["password_hash"] if user else None
    if not verify_password_constant_time(payload.password, pwd_hash) or not user:
        if user:
            attempts = store.record_failed_attempt(user["username"])
            if attempts >= 10:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Cuenta bloqueada temporalmente por múltiples intentos fallidos ({LOCKOUT_MINUTES} min)",
                )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas",
        )

    if not user["active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cuenta desactivada",
        )

    if user.get("totp_secret"):
        if not payload.totp_code or not verify_totp(user["totp_secret"], payload.totp_code):
            store.record_failed_attempt(user["username"])
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Código TOTP de segundo factor requerido o inválido",
            )

    store.reset_failed_attempts(user["username"])

    token = create_access_token(
        subject=user["username"],
        role=user["role"],
        secret_key=settings.secret_key,
        ttl_minutes=settings.token_ttl_minutes,
        extra_claims={"sede": user["sede"]},
    )
    return TokenResponse(
        access_token=token,
        expires_in=settings.token_ttl_minutes * 60,
        user=_to_user_response(user),
    )


@router.post("/2fa/enable", response_model=TOTPSetupResponse)
def enable_totp(
    current_user: dict = Depends(get_current_user),
    store: UserStore = Depends(get_store),
):
    secret = generate_totp_secret()
    store.set_totp_secret(current_user["username"], secret)
    uri = f"otpauth://totp/MaiZap:{current_user['username']}?secret={secret}&issuer=MaiZap"
    return TOTPSetupResponse(
        username=current_user["username"],
        secret=secret,
        provisioning_uri=uri,
    )


@router.get("/validate", response_model=ValidateResponse)
def validate(current_user: dict = Depends(get_current_user)):
    return ValidateResponse(
        valid=True,
        username=current_user["username"],
        role=current_user["role"],
        sede=current_user["sede"],
    )


@router.get("/users", response_model=List[UserResponse])
def list_users(
    _: dict = Depends(require_admin),
    store: UserStore = Depends(get_store),
):
    return [_to_user_response(u) for u in store.list_all()]


@router.patch("/users/{username}", response_model=UserResponse)
def update_user(
    username: str,
    payload: UpdateUserRequest,
    admin_user: dict = Depends(require_admin),
    store: UserStore = Depends(get_store),
):
    target = username.strip().lower()
    if target == admin_user["username"] and payload.role and payload.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Un administrador no puede degradar su propio rol",
        )
    updated = store.update(target, role=payload.role, active=payload.active)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")
    return _to_user_response(updated)