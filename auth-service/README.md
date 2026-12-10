# MaiZap Auth Service (FastAPI)

Microservicio empresarial de autenticación, emisión de sesiones JWT y control de acceso basado en roles (RBAC) para la plataforma distribuida **MaiZap** (Sede A y Sede B).

## Requisitos cubiertos
- **RF-SW-03:** Validación de sesiones vía `GET /auth/validate` para el servidor de correos en Go (`app-go`).
- **RF-SEC-01:** Registro (`POST /auth/register`), inicio de sesión (`POST /auth/login`) y control de acceso por roles (`PATCH /auth/users/{user_id}`).
- **RF-SEC-02:** Almacenamiento seguro de credenciales mediante hash `bcrypt` (sin contraseñas en texto plano).

## Instalación y ejecución
```bash
cd auth-service
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --host 0.0.0.0 --port 8000

Usuarios semilla por defecto
Admin (Sede A): danna.s / Danna2026*

Usuario (Sede B): emilio.c / Emilio2026*

Usuario (Sede B): camila.v / Camila2026*

Pruebas automatizadas

pytest -v

### 5. `auth-service/tests/test_auth.py`
Actualiza las pruebas de login inicial en `test_auth.py` para usar las credenciales de los usuarios semilla (`danna.s` / `Danna2026*` y `emilio.c` / `Emilio2026*`):
```python
import json
import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture()
def client(tmp_path):
    users_path = tmp_path / "users.json"
    app = create_app(users_file=str(users_path), seed_file="")
    return TestClient(app), users_path


def test_health_check(client):
    test_client, _ = client
    resp = test_client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_register_hashes_password_with_bcrypt(client):
    test_client, users_path = client
    payload = {
        "username": "nuevo.usuario",
        "email": "nuevo.usuario@maizap.local",
        "password": "ClaveSegura2026*",
        "full_name": "Usuario Prueba",
        "role": "user",
        "sede": "Sede A",
    }
    resp = test_client.post("/auth/register", json=payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["username"] == "nuevo.usuario"
    assert "password_hash" not in data

    raw_disk = json.loads(users_path.read_text(encoding="utf-8"))
    stored = next(u for u in raw_disk["users"] if u["username"] == "nuevo.usuario")
    assert stored["password_hash"] != "ClaveSegura2026*"
    assert stored["password_hash"].startswith("$2b$")


def test_login_valid_and_invalid_credentials(client):
    test_client, _ = client
    ok_resp = test_client.post(
        "/auth/login",
        json={"username": "danna.s", "password": "Danna2026*"},
    )
    assert ok_resp.status_code == 200
    body = ok_resp.json()
    assert "access_token" in body
    assert body["user"]["role"] == "admin"
    assert body["user"]["sede"] == "Sede A"

    bad_resp = test_client.post(
        "/auth/login",
        json={"username": "danna.s", "password": "PasswordIncorrecta"},
    )
    assert bad_resp.status_code == 401


def test_validate_session_and_rbac(client):
    test_client, _ = client
    user_token = test_client.post(
        "/auth/login",
        json={"username": "emilio.c", "password": "Emilio2026*"},
    ).json()["access_token"]

    val_resp = test_client.get(
        "/auth/validate",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert val_resp.status_code == 200
    assert val_resp.json()["valid"] is True
    assert val_resp.json()["sede"] == "Sede B"

    forbidden = test_client.patch(
        "/auth/users/usr-003",
        json={"role": "admin"},
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert forbidden.status_code == 403

    unauth = test_client.get("/auth/validate", headers={"Authorization": "Bearer token-falso"})
    assert unauth.status_code == 401