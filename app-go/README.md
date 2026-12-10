# MaiZap · Servidor y Cliente de Correo (`app-go`)

Implementación en **Go** del servidor HTTP REST (`/api/v1`) y cliente interactivo de consola para la gestión de correos internos de **MaiZap** entre la Sede A y la Sede B, integrado con el microservicio de autenticación `auth-service` (FastAPI).

## Descripción

* **Servidor (`cmd/server`)**: expone la API REST `/api/v1`, aplica las reglas de negocio de mensajería interna, gestiona buzones (`inbox` y `sent`) en almacenamiento JSON atómico y delega el registro de credenciales, inicio de sesión y validación de tokens JWT al microservicio `auth-service` mediante `services.FastAPIAuthenticator`.
* **Cliente (`cmd/client`)**: aplicación de línea de comandos con menús interactivos que valida previamente la complejidad de contraseñas en el registro, administra el token `Bearer` de la sesión activa y presenta errores descriptivos.

## Estructura de carpetas

```text
app-go/
├── cmd/
│   ├── client/main.go          Punto de entrada del cliente de consola
│   └── server/main.go          Punto de entrada del servidor HTTP
├── data/
│   └── seed.json               Datos iniciales de directorio y mensajes de prueba
├── internal/
│   ├── apperr/                 Categorización tipada de errores de dominio y códigos HTTP
│   ├── client/                 Cliente HTTP (api.go) e interfaz de consola (console.go)
│   ├── config/                 Carga y validación de flags y variables de entorno
│   ├── handlers/               Rutas HTTP, middleware Bearer y respuestas JSON uniformes
│   ├── models/                 Entidades de dominio (User, Message, Envelope, MailboxEntry, Session)
│   ├── protocol/               Contratos JSON compartidos entre cliente y servidor
│   ├── services/               Reglas de negocio de correo/usuarios y adaptador FastAPIAuthenticator
│   └── storage/                Persistencia concurrente en archivo JSON y almacenamiento en memoria
└── go.mod
```

## Requisitos

* **Go 1.22 o superior** (sin dependencias externas; utiliza únicamente la biblioteca estándar de Go).
* Microservicio `auth-service` en ejecución (por defecto en `http://127.0.0.1:8000`).

## Ejecución

### Iniciar el servidor
```bash
go run ./cmd/server -host 127.0.0.1 -port 8080 -auth-url http://127.0.0.1:8000
```

Parámetros configurables (por flag o variable de entorno):

| Flag | Variable de entorno | Valor por defecto | Descripción |
| :--- | :--- | :--- | :--- |
| `-host` | `MAIZAP_HOST` | `127.0.0.1` | Dirección IP de escucha |
| `-port` | `MAIZAP_PORT` | `8080` | Puerto TCP del servidor |
| `-auth-url` | `AUTH_SERVICE_URL` | `http://127.0.0.1:8000` | URL base del microservicio FastAPI |
| `-data` | `MAIZAP_DATA` | `data/maizap.json` | Archivo JSON de persistencia de buzones |
| `-seed` | `MAIZAP_SEED` | `data/seed.json` | Archivo semilla para el primer arranque |
| `-session-ttl` | `MAIZAP_SESSION_TTL` | `30m` | Tiempo de inactividad antes de expirar la sesión |

### Iniciar el cliente
En otra terminal dentro de `app-go/`:

```bash
go run ./cmd/client -host 127.0.0.1 -port 8080
```

## Pruebas automatizadas

```bash
go test -v ./...
```