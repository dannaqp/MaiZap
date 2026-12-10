from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.routes import router as auth_router
from app.storage import UserStore


def bootstrap_admin(store: UserStore, settings: Settings) -> None:
    if not (settings.admin_user and settings.admin_password):
        return
    if store.get(settings.admin_user):
        return
    store.create(
        username=settings.admin_user,
        password=settings.admin_password,
        email=f"{settings.admin_user}@maizap.local",
        full_name="Administrador MaiZap",
        role="admin",
        sede="Sede A",
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    app = FastAPI(
        title="MaiZap Auth Service",
        description="Servicio de autenticación y autorización para MaiZap",
        version="1.0.0",
    )
    app.state.settings = cfg
    app.state.store = UserStore(cfg.db_path)
    bootstrap_admin(app.state.store, cfg)

    @app.exception_handler(RequestValidationError)
    async def sanitized_validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        sanitized_errors = []
        for err in exc.errors():
            clean_err = {
                "type": err.get("type"),
                "loc": err.get("loc"),
                "msg": err.get("msg"),
            }
            sanitized_errors.append(clean_err)
        return JSONResponse(status_code=422, content={"detail": sanitized_errors})

    @app.get("/health")
    def health():
        return {"status": "ok"}

    app.include_router(auth_router)
    return app


app = create_app()