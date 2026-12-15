import pyotp
import pytest
from fastapi.testclient import TestClient

from app.config import AuthConfig
from app.main import create_app
from app import security


@pytest.fixture
def client(tmp_path):
    cfg = AuthConfig(
        host="127.0.0.1",
        port=8000,
        secret_key="test-secret-key-at-least-32-chars-long!!",
        token_ttl_minutes=30,
        db_path=str(tmp_path / "maizap.json"),
        admin_user="admin",
        admin_password="AdminPrueba123*",
    )
    app = create_app(cfg)
    return TestClient(app), app, cfg


def test_password_is_hashed(client):
    test_client, app, _ = client
    resp = test_client.post(
        "/auth/register",
        json={"username": "emilio.c", "password": "ClaveEmilio123*", "sede": "Sede B"},
    )
    assert resp.status_code == 201
    stored = app.state.store.get("emilio.c")
    assert stored is not None
    assert stored["password_hash"] != "ClaveEmilio123*"
    assert stored["password_hash"].startswith("$2b$")


def test_login_and_validate(client):
    test_client, _, _ = client
    login_resp = test_client.post(
        "/auth/login",
        json={"username": "admin", "password": "AdminPrueba123*"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]

    val_resp = test_client.get(
        "/auth/validate",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert val_resp.status_code == 200
    assert val_resp.json()["valid"] is True
    assert val_resp.json()["username"] == "admin"
    assert val_resp.json()["role"] == "admin"


@pytest.mark.parametrize(
    "creds",
    [
        {"username": "admin", "password": "Incorrecta123*"},
        {"username": "noexiste", "password": "AdminPrueba123*"},
    ],
)
def test_invalid_credentials(client, creds):
    test_client, _, _ = client
    resp = test_client.post("/auth/login", json=creds)
    assert resp.status_code == 401


def test_duplicate_user(client):
    test_client, _, _ = client
    payload = {"username": "camila.v", "password": "ClaveCamila123*"}
    assert test_client.post("/auth/register", json=payload).status_code == 201
    assert test_client.post("/auth/register", json=payload).status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"username": "ab", "password": "ClaveValida123*"},
        {"username": "usuario_valido", "password": "123"},
        {"username": "user con espacios", "password": "ClaveValida123*"},
        {"username": "", "password": ""},
        {"username": "usuario_valido", "password": "ClaveSinSimbolo123"},
        {"username": "usuario_valido", "password": "clavesinmayus123*"},
        {"username": "usuario_valido", "password": "ClaveSinNumero*"},
    ],
)
def test_input_validation_does_not_echo_password(client, body):
    test_client, _, _ = client
    resp = test_client.post("/auth/register", json=body)
    assert resp.status_code == 422
    if body["password"]:
        assert body["password"] not in resp.text


def test_public_cannot_create_admin(client):
    test_client, _, _ = client
    resp = test_client.post(
        "/auth/register",
        json={"username": "atacante", "password": "ClaveAtacante123*", "role": "admin"},
    )
    assert resp.status_code == 201
    assert resp.json()["role"] == "user"


def test_rbac_user_list(client):
    test_client, _, _ = client
    test_client.post("/auth/register", json={"username": "emilio.c", "password": "ClaveEmilio123*"})

    user_token = test_client.post(
        "/auth/login", json={"username": "emilio.c", "password": "ClaveEmilio123*"}
    ).json()["access_token"]
    admin_token = test_client.post(
        "/auth/login", json={"username": "admin", "password": "AdminPrueba123*"}
    ).json()["access_token"]

    assert (
        test_client.get("/auth/users", headers={"Authorization": f"Bearer {user_token}"}).status_code
        == 403
    )
    ok = test_client.get("/auth/users", headers={"Authorization": f"Bearer {admin_token}"})
    assert ok.status_code == 200
    assert len(ok.json()) == 2


def test_expired_and_forged_tokens(client):
    test_client, _, cfg = client
    expired = security.create_access_token(
        subject="admin", role="admin", secret_key=cfg.secret_key, ttl_minutes=-5
    )
    forged = security.create_access_token(
        subject="admin", role="admin", secret_key="otra-clave-secreta-diferente-32b"
    )
    assert (
        test_client.get("/auth/validate", headers={"Authorization": f"Bearer {expired}"}).status_code
        == 401
    )
    assert (
        test_client.get("/auth/validate", headers={"Authorization": f"Bearer {forged}"}).status_code
        == 401
    )


def test_deactivation_revokes_access(client):
    test_client, _, _ = client
    test_client.post("/auth/register", json={"username": "emilio.c", "password": "ClaveEmilio123*"})
    user_token = test_client.post(
        "/auth/login", json={"username": "emilio.c", "password": "ClaveEmilio123*"}
    ).json()["access_token"]
    admin_token = test_client.post(
        "/auth/login", json={"username": "admin", "password": "AdminPrueba123*"}
    ).json()["access_token"]

    patch_resp = test_client.patch(
        "/auth/users/emilio.c",
        json={"active": False},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert patch_resp.status_code == 200
    assert (
        test_client.get("/auth/validate", headers={"Authorization": f"Bearer {user_token}"}).status_code
        == 401
    )


def test_admin_cannot_demote_self(client):
    test_client, _, _ = client
    admin_token = test_client.post(
        "/auth/login", json={"username": "admin", "password": "AdminPrueba123*"}
    ).json()["access_token"]
    resp = test_client.patch(
        "/auth/users/admin",
        json={"role": "user"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 400


def test_brute_force_lockout_after_10_attempts(client):
    test_client, _, _ = client
    test_client.post("/auth/register", json={"username": "victima", "password": "ClaveVictima123*"})

    for _ in range(9):
        r = test_client.post("/auth/login", json={"username": "victima", "password": "Incorrecta123*"})
        assert r.status_code == 401

    locked_resp = test_client.post(
        "/auth/login", json={"username": "victima", "password": "Incorrecta123*"}
    )
    assert locked_resp.status_code == 429

    blocked_valid = test_client.post(
        "/auth/login", json={"username": "victima", "password": "ClaveVictima123*"}
    )
    assert blocked_valid.status_code == 429


def test_totp_two_factor_flow(client):
    test_client, _, _ = client
    test_client.post("/auth/register", json={"username": "seguro.u", "password": "ClaveSegura123*"})
    tok = test_client.post(
        "/auth/login", json={"username": "seguro.u", "password": "ClaveSegura123*"}
    ).json()["access_token"]

    setup = test_client.post("/auth/2fa/enable", headers={"Authorization": f"Bearer {tok}"})
    assert setup.status_code == 200
    secret = setup.json()["secret"]

    no_code = test_client.post(
        "/auth/login", json={"username": "seguro.u", "password": "ClaveSegura123*"}
    )
    assert no_code.status_code == 401

    code = security.compute_totp(secret)
    ok = test_client.post(
        "/auth/login",
        json={"username": "seguro.u", "password": "ClaveSegura123*", "totp_code": code},
    )
    assert ok.status_code == 200
    assert "access_token" in ok.json()