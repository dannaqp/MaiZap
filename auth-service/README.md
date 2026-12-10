# MaiZap · Microservicio de Autenticación (`auth-service`)

Microservicio REST desarrollado en **Python** con **FastAPI**, **Pydantic v2** y **SQLite** encargado del registro de credenciales, hashing con `bcrypt`, emisión y validación de tokens **JWT (HS256)** y control de acceso basado en roles (**RBAC**) para el sistema **MaiZap**.

## Estructura de carpetas

```text
auth-service/
├── app/
│   ├── config.py               Lectura y validación de variables de entorno (.env)
│   ├── main.py                 Aplicación FastAPI, bootstrap del administrador y sanitización de errores 422
│   ├── models.py               Esquemas Pydantic y validador de complejidad de contraseñas
│   ├── routes.py               Endpoints /auth/register, /auth/login, /auth/validate y /auth/users
│   ├── security.py             Hashing bcrypt y generación/verificación de tokens JWT
│   └── storage.py              Persistencia en SQLite con consultas parametrizadas
├── tests/
│   └── test_auth.py            Suite de 17 pruebas automatizadas con pytest
└── requirements.txt
```

## Endpoints

| Método | Ruta | Protegida | Descripción |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | No | Verificación de estado del servicio |
| `POST` | `/auth/register` | No | Registra un usuario nuevo con rol `user` y contraseña hasheada con `bcrypt` |
| `POST` | `/auth/login` | No | Verifica credenciales y emite un token `Bearer` JWT con expiración |
| `GET` | `/auth/validate` | Sí (Bearer JWT) | Valida firma, vigencia del token y estado activo de la cuenta |
| `GET` | `/auth/users` | Sí (`admin`) | Lista todas las cuentas registradas (`403` para roles no administradores) |
| `PATCH` | `/auth/users/{username}` | Sí (`admin`) | Actualiza rol o estado activo/desactivado de un usuario |

## Controles de seguridad implementados

* **Política de contraseñas (`RF-SEC-01`)**: exige un mínimo de 8 caracteres, al menos 1 letra mayúscula, 1 letra minúscula, 1 número y 1 carácter especial.
* **Sanitización de errores de validación**: el manejador global de `RequestValidationError` elimina los campos `input` y `ctx` en respuestas `HTTP 422` para evitar que las contraseñas en texto plano se reflejen en las respuestas HTTP.
* **Revocación inmediata por desactivación**: al desactivar una cuenta (`active = false`), cualquier validación posterior de su token en `GET /auth/validate` responde `HTTP 401`.

## Instalación y ejecución

```bash
python -m venv .venv
source .venv/Scripts/activate   # En Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
set -a && source .env && set +a
uvicorn app.main:app --host "$AUTH_HOST" --port "$AUTH_PORT"
```

Documentación interactiva disponible en `http://127.0.0.1:8000/docs`.

## Pruebas automatizadas

```bash
python -m pytest -v
```