# MaiZap - Gestión de Correos Internos

Sistema de **correos internos** con arquitectura **cliente-servidor** y microservicio de autenticación independiente, desarrollado en **Go** y **Python (FastAPI)** para el Proyecto Integrador de tercer semestre.

El servidor de correo (`app-go`), el servicio de autenticación (`auth-service`) y el cliente (`cmd/client`) son componentes independientes que se comunican mediante HTTP y JSON. Los colaboradores de la Sede A y la Sede B pueden registrarse con contraseña segura, identificarse mediante tokens JWT, redactar mensajes, consultar su bandeja de entrada y sus enviados, leer mensajes y eliminarlos de su buzón, sin depender de servicios SMTP externos.

---

## Tabla de contenido

1. [Descripción de la aplicación](#descripción-de-la-aplicación)
2. [Funcionalidades implementadas](#funcionalidades-implementadas)
3. [Requisitos de software y hardware](#requisitos-de-software-y-hardware)
4. [Instalación](#instalación)
5. [Iniciar los servicios](#iniciar-los-servicios)
6. [Ejecutar el cliente](#ejecutar-el-cliente)
7. [Dirección IP, puerto y parámetros configurables](#dirección-ip-puerto-y-parámetros-configurables)
8. [Datos y archivos de prueba](#datos-y-archivos-de-prueba)
9. [Guion de demostración](#guion-de-demostración)
10. [API de los servidores](#api-de-los-servidores)
11. [Estructura de carpetas](#estructura-de-carpetas)
12. [Limitaciones conocidas](#limitaciones-conocidas)
13. [Autores y contribuciones](#autores-y-contribuciones)
14. [Créditos, licencia y declaración de uso de IA](#créditos-licencia-y-declaración-de-uso-de-ia)

---

## Descripción de la aplicación

MaiZap reemplaza los canales informales de comunicación entre las dos sedes de la empresa con un canal corporativo propio y trazable:

- **Servicio de autenticación (`auth-service`)**: microservicio REST en Python con FastAPI y SQLite que gestiona el registro de credenciales, hashing con `bcrypt`, emisión de tokens **JWT (HS256)** con expiración configurable, control de acceso basado en roles (**RBAC**) y validación de sesiones.
- **Servidor de correo (`app-go/cmd/server`)**: recibe las solicitudes, valida los datos, delega la autenticación y verificación de tokens a FastAPI mediante `services.FastAPIAuthenticator`, aplica las reglas de negocio (destinatarios válidos, permisos sobre cada mensaje, eliminación lógica) y guarda la información de buzones en un archivo JSON.
- **Cliente (`app-go/cmd/client`)**: aplicación de consola con menús. Envía solicitudes HTTP al servidor y muestra las respuestas y los errores en lenguaje claro.

## Funcionalidades implementadas

| # | Funcionalidad | Cliente (menú) | Servidor |
|---|---------------|----------------|----------|
| 1 | Registrar usuario con contraseña segura | `1) Registrar usuario` | `POST /api/v1/users` $\rightarrow$ `POST /auth/register` |
| 2 | Identificar usuario e iniciar sesión con JWT | `2) Identificarse` | `POST /api/v1/sessions` $\rightarrow$ `POST /auth/login` |
| 3 | Crear y enviar un mensaje interno (uno o varios destinatarios) | `1) Redactar y enviar mensaje` | `POST /api/v1/messages` |
| 4 | Consultar la bandeja de entrada (con marca de no leídos) | `2) Bandeja de entrada` | `GET /api/v1/mailbox/inbox` |
| 5 | Consultar los mensajes enviados | `3) Mensajes enviados` | `GET /api/v1/mailbox/sent` |
| 6 | Leer el contenido de un mensaje (lo marca como leído) | `4) Leer mensaje` | `GET /api/v1/messages/{id}` |
| 7 | Eliminar un mensaje del buzón propio (eliminación lógica) | `5) Eliminar mensaje` | `DELETE /api/v1/messages/{id}` |
| 8 | Consultar el directorio de usuarios | `6) Directorio de usuarios` | `GET /api/v1/users` |
| 9 | Desactivar un usuario (solo administrador) | `7) Desactivar usuario` | `POST /api/v1/users/{id}/deactivate` |
| 10 | Cerrar sesión (revocación de token) | `8) Cerrar sesión` | `DELETE /api/v1/sessions/current` |

**Validaciones y manejo de errores**

| Situación | Respuesta |
|-----------|-----------|
| Datos vacíos o incompletos (nombre, correo, contraseña, sede, área, asunto, cuerpo) | `400` / `422`, con el detalle de los campos con problemas |
| Contraseña débil (menos de 8 caracteres, o sin mayúscula, minúscula, número o carácter especial) | Rechazo previo en cliente o `400` / `422` en servidor (sin reflejar la contraseña en la respuesta) |
| Correo fuera del dominio `@maizap.com` o `@maizap.local` | `400` |
| Destinatario inexistente o desactivado, o envío a uno mismo | `400`, con el detalle de cada destinatario rechazado |
| Asunto de más de 150 caracteres, cuerpo de más de 5000 o más de 20 destinatarios | `400` |
| Opción de menú inexistente | El cliente muestra «la opción "9" no existe» |
| Usuario, mensaje, carpeta o ruta no encontrados | `404` |
| Correo o usuario ya registrado | `409` |
| Credenciales incorrectas, solicitud sin token, con token inválido, revocado o expirado | `401` |
| Leer o eliminar un mensaje ajeno, desactivar usuarios sin ser administrador o iniciar sesión con una cuenta desactivada | `403` |
| Formato no permitido: `Content-Type` distinto de `application/json`, JSON mal formado, campos desconocidos o cuerpo mayor a 64 KB | `400` |
| Servicio de autenticación apagado o fallo interno | `500` con mensaje claro en el cliente; el detalle queda en el log del servidor |
| Servidor apagado, IP o puerto incorrectos, o tiempo de espera agotado | El cliente muestra `[Error de conexión] ...` y sigue funcionando |
| IP o puerto inválidos al iniciar | El programa termina con un mensaje claro (por ejemplo, `el puerto 99999 está fuera del rango 1-65535`) |

El proyecto en Go no usa `panic` para manejar errores. Todas las funciones que pueden fallar devuelven un valor de tipo `error`.

## Requisitos de software y hardware

| Software | Versión |
|----------|---------|
| Go | **1.22 o superior** (se usan los patrones de rutas de `net/http` introducidos en 1.22). Probado con **Go 1.24 / 1.27**. |
| Python | **3.11 o superior** con `venv` y `pip` (para ejecutar `auth-service` con FastAPI, Uvicorn, Pydantic v2, PyJWT y bcrypt). |
| Git | Cualquier versión reciente |
| Sistema operativo | Linux, macOS o Windows (Git Bash, PowerShell o CMD) |

| Hardware | Mínimo |
|----------|--------|
| Equipo | Cualquier computador capaz de ejecutar Go y Python (x86-64 o ARM64), con 512 MB de RAM libres y 100 MB de disco |
| Red | Para una demostración local basta un solo equipo. Para cliente y servidores en equipos distintos se necesita conectividad IP entre ambos y los puertos `8000` y `8080` habilitados en el firewall |

Para verificar las versiones instaladas:

```bash
go version
python --version
```

## Instalación

```bash
git clone https://github.com/dannaqp/MaiZap.git
cd MaiZap
```

**1. Preparar el microservicio de autenticación (`auth-service`)**

```bash
cd auth-service
python -m venv .venv
source .venv/Scripts/activate   # En Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -v
cd ..
```

Cree un archivo `auth-service/.env` con las variables de entorno (ver sección de parámetros configurables).

**2. Compilar y probar el servidor y cliente en Go (`app-go`)**

```bash
cd app-go
go build ./...
go test -v ./...
```

Opcionalmente, se pueden compilar los ejecutables:

```bash
go build -o bin/maizap-server ./cmd/server
go build -o bin/maizap-client ./cmd/client
```

En Windows se agrega la extensión: `go build -o bin\maizap-server.exe .\cmd\server`.

## Iniciar los servicios

Para el funcionamiento completo se requieren **dos terminales** para los servicios (más una tercera para el cliente).

**Terminal 1 — Iniciar el servicio de autenticación (`auth-service`)**

```bash
cd auth-service
source .venv/Scripts/activate   # En Linux/macOS: source .venv/bin/activate
set -a && source .env && set +a
uvicorn app.main:app --host "$AUTH_HOST" --port "$AUTH_PORT"
```

La documentación interactiva Swagger queda disponible en `http://127.0.0.1:8000/docs`.

**Terminal 2 — Iniciar el servidor de correo (`app-go`)**

```bash
cd app-go
go run ./cmd/server -auth-url http://127.0.0.1:8000
```

Salida esperada:

```text
2026/12/10 01:51:29 MaiZap servidor escuchando en http://127.0.0.1:8080
2026/12/10 01:51:29 Auth Service (FastAPI): http://127.0.0.1:8000 | Datos: data/maizap.json
```

El servidor registra cada solicitud (origen, método, ruta, estado y duración) sin guardar el contenido de los mensajes ni contraseñas. Se detiene con `Ctrl+C` y el cierre es ordenado.

Para aceptar clientes de otros equipos de la red, por ejemplo en el laboratorio:

```bash
go run ./cmd/server -host 0.0.0.0 -port 9000 -auth-url http://127.0.0.1:8000
```

## Ejecutar el cliente

En una **tercera terminal**, desde `app-go`:

```bash
go run ./cmd/client
```

Para conectarse a un servidor en otro equipo:

```bash
go run ./cmd/client -host 192.168.1.20 -port 9000
```

Al iniciar, el cliente comprueba la conexión con `GET /health`. Si el servidor no responde, lo informa y permite reintentar desde la opción `3) Probar conexión con el servidor`.

**Uso básico**

1. `1) Registrar usuario` ingresando nombre, correo corporativo (`@maizap.com`), contraseña segura (mínimo 8 caracteres, mayúscula, minúscula, número y símbolo), sede (`A` o `B`) y área.
2. `2) Identificarse` con el correo o nombre de usuario y su contraseña.
3. `1) Redactar y enviar mensaje`. Los destinatarios se separan con comas. El cuerpo puede ocupar varias líneas y termina con una línea que contenga solo un punto (`.`).
4. `2) Bandeja de entrada` y `3) Mensajes enviados` muestran el ID de cada mensaje (por ejemplo, `MSG-000003`), que se usa en `4) Leer` y `5) Eliminar`.

## Dirección IP, puerto y parámetros configurables

Cada parámetro se puede indicar con una **opción de línea de comandos** o con una **variable de entorno**. La opción de línea de comandos tiene prioridad.

**Servicio de Autenticación (`auth-service/.env`)**

| Variable de entorno | Valor por defecto | Descripción |
|---------------------|-------------------|-------------|
| `AUTH_HOST` | `127.0.0.1` | IP en la que escucha FastAPI (`0.0.0.0` para todas las interfaces) |
| `AUTH_PORT` | `8000` | Puerto TCP del servicio de autenticación |
| `AUTH_SECRET_KEY` | *(obligatoria)* | Clave secreta de al menos 32 caracteres para firmar los JWT |
| `AUTH_DB_PATH` | `data/auth.db` | Ruta de la base de datos SQLite de credenciales |
| `AUTH_TOKEN_TTL_MINUTES` | `30` | Tiempo de vigencia del token JWT en minutos |
| `AUTH_ADMIN_USER` | `admin` | Usuario administrador creado automáticamente al iniciar |
| `AUTH_ADMIN_PASSWORD` | *(configurable)* | Contraseña inicial del administrador |

**Servidor de Correo (`app-go`)**

| Opción | Variable de entorno | Valor por defecto | Descripción |
|--------|---------------------|-------------------|-------------|
| `-host` | `MAIZAP_HOST` | `127.0.0.1` | IP en la que escucha (`0.0.0.0` para todas las interfaces) |
| `-port` | `MAIZAP_PORT` | `8080` | Puerto TCP (1-65535) |
| `-auth-url` | `AUTH_SERVICE_URL` | `http://127.0.0.1:8000` | URL base del microservicio FastAPI de autenticación |
| `-data` | `MAIZAP_DATA` | `data/maizap.json` | Archivo JSON donde se guardan los datos de buzones |
| `-seed` | `MAIZAP_SEED` | `data/seed.json` | Datos iniciales, copiados solo si el archivo de datos no existe |
| `-session-ttl` | `MAIZAP_SESSION_TTL` | `30m` | Inactividad máxima antes de que expire una sesión (mínimo `1m`) |

**Cliente (`app-go`)**

| Opción | Variable de entorno | Valor por defecto | Descripción |
|--------|---------------------|-------------------|-------------|
| `-host` | `MAIZAP_SERVER_HOST` | `127.0.0.1` | IP del servidor |
| `-port` | `MAIZAP_SERVER_PORT` | `8080` | Puerto del servidor |
| `-timeout` | `MAIZAP_TIMEOUT` | `5s` | Tiempo máximo de espera por solicitud |

Para ver la ayuda:

```bash
go run ./cmd/server -h
```

```bash
go run ./cmd/client -h
```

Ejemplo con variables de entorno en Linux o macOS:

```bash
MAIZAP_PORT=9000 AUTH_SERVICE_URL=http://127.0.0.1:8000 go run ./cmd/server
```

Ejemplo en PowerShell:

```powershell
$env:MAIZAP_PORT="9000"; $env:AUTH_SERVICE_URL="http://127.0.0.1:8000"; go run ./cmd/server
```

## Datos y archivos de prueba

`app-go/data/seed.json` contiene datos ficticios para el directorio y buzones iniciales. En el primer arranque el servidor lo copia a `app-go/data/maizap.json`. Este segundo archivo y la base `auth-service/data/auth.db` son los que se modifican durante el uso y Git los ignora.

| ID | Nombre | Correo | Sede | Rol | Estado |
|----|--------|--------|------|-----|--------|
| USR-0001 | Administrador TI | `admin@maizap.com` | A | administrador | activo |
| USR-0002 | Ana Torres | `ana.torres@maizap.com` | A | usuario | activo |
| USR-0003 | Luis Paredes | `luis.paredes@maizap.com` | B | usuario | activo |
| USR-0004 | Marta Ruiz | `marta.ruiz@maizap.com` | B | usuario | **desactivado** (sirve para probar el error 403) |

También incluye dos mensajes (`MSG-000001` y `MSG-000002`) entre Ana y Luis, con copia al administrador, para que las bandejas no empiecen vacías. Al iniciar `auth-service`, además se crea automáticamente el usuario administrador configurado en `AUTH_ADMIN_USER` / `AUTH_ADMIN_PASSWORD`.

Para **reiniciar los datos** a su estado inicial, detenga ambos servidores y borre `app-go/data/maizap.json` y `auth-service/data/auth.db`:

```bash
rm app-go/data/maizap.json auth-service/data/auth.db
```

Para ejecutar las pruebas automatizadas de ambos componentes:

```bash
# Pruebas de autenticación, hashing, JWT y RBAC (17 pruebas)
cd auth-service && python -m pytest -v

# Pruebas de modelos, servicios y recorrido HTTP en Go
cd app-go && go test -v ./...
```

## Guion de demostración

1. **Arranque de servicios**: iniciar `uvicorn` en `auth-service` (`:8000`) y `go run ./cmd/server` en `app-go` (`:8080`), verificando `/health` en ambos.
2. **Registro con validación de seguridad**: desde el cliente Go (`1) Registrar usuario`), intentar primero una contraseña débil (ej. `12345678`) para demostrar el rechazo, y luego registrar a un colaborador en Sede A y otro en Sede B con contraseña segura (ej. `ClaveSegura2026*`).
3. **Autenticación y control de acceso (RBAC)**: iniciar sesión con un usuario estándar (`2) Identificarse`), intentar desactivar una cuenta (`7) Desactivar usuario`) y comprobar el rechazo `403 Forbidden`.
4. **Flujo de mensajería entre sedes**: redactar y enviar un correo (`1) Redactar y enviar mensaje`) de Sede A hacia Sede B, cerrar sesión (`8`), ingresar con el destinatario, revisar `2) Bandeja de entrada`, leer el mensaje (`4`) y eliminarlo (`5`).
5. **Prueba de credenciales inválidas y cierre**: intentar iniciar sesión con clave errónea (`401 Unauthorized`) y cerrar sesión verificando que el token revocado ya no permite consultar `/api/v1/me`.

## API de los servidores

### 1. Servidor de Correo (`app-go` — puerto `8080`)

Todas las respuestas son JSON con el mismo formato:

```json
{ "ok": true, "data": { } }
{ "ok": false, "error": { "code": "validation", "message": "...", "details": ["..."] } }
```

Las rutas protegidas requieren el encabezado `Authorization: Bearer <token>`, con el JWT obtenido en `POST /api/v1/sessions`.

| Método | Ruta | Protegida | Descripción |
|--------|------|-----------|-------------|
| GET | `/health` | No | Estado del servidor |
| POST | `/api/v1/users` | No | Registrar usuario `{name, email, password, site, area}` |
| POST | `/api/v1/sessions` | No | Identificarse `{email, password}` y recibir un token JWT |
| DELETE | `/api/v1/sessions/current` | Sí | Cerrar la sesión y revocar el token |
| GET | `/api/v1/me` | Sí | Perfil del usuario identificado |
| GET | `/api/v1/users` | Sí | Directorio de usuarios |
| POST | `/api/v1/users/{id}/deactivate` | Sí, solo administrador | Desactivar un usuario |
| POST | `/api/v1/messages` | Sí | Enviar `{to: [correos], subject, body}` |
| GET | `/api/v1/mailbox/inbox` | Sí | Bandeja de entrada |
| GET | `/api/v1/mailbox/sent` | Sí | Mensajes enviados |
| GET | `/api/v1/messages/{id}` | Sí | Leer un mensaje (lo marca como leído) |
| DELETE | `/api/v1/messages/{id}` | Sí | Eliminar un mensaje del buzón propio |

### 2. Microservicio de Autenticación (`auth-service` — puerto `8000`)

| Método | Ruta | Protegida | Descripción |
|--------|------|-----------|-------------|
| GET | `/health` | No | Estado del servicio de autenticación |
| POST | `/auth/register` | No | Registrar credenciales `{username, password, email, full_name, sede}` |
| POST | `/auth/login` | No | Verificar credenciales y emitir token JWT `{access_token, expires_in, user}` |
| GET | `/auth/validate` | Sí (Bearer JWT) | Validar firma, expiración y estado activo del usuario |
| GET | `/auth/users` | Sí (`admin`) | Listar cuentas registradas |
| PATCH | `/auth/users/{username}` | Sí (`admin`) | Modificar rol o activar/desactivar cuenta |

Ejemplo con `curl`, con ambos servidores en ejecución:

```bash
curl -s -X POST http://127.0.0.1:8080/api/v1/sessions -H "Content-Type: application/json" -d '{"email":"admin","password":"AdminMaiZap2026*"}'
```

## Estructura de carpetas

```text
.
├── app-go/
│   ├── cmd/
│   │   ├── client/main.go         Punto de entrada del cliente de consola
│   │   └── server/main.go         Punto de entrada del servidor HTTP
│   ├── internal/
│   │   ├── models/                Entidades: User, Message, Envelope, MailboxEntry, Session
│   │   ├── services/              Lógica de negocio: usuarios, correo y adaptador FastAPIAuthenticator
│   │   ├── handlers/              Rutas HTTP, autorización por token y respuestas JSON
│   │   ├── storage/               Persistencia en archivo JSON con escritura atómica
│   │   ├── protocol/              Contrato de mensajes compartido por cliente y servidor
│   │   ├── client/                Cliente HTTP y menús de consola
│   │   ├── config/                Opciones y variables de entorno (IP, puerto, AUTH_SERVICE_URL)
│   │   └── apperr/                Tipo de error de la aplicación con categorías
│   ├── data/
│   │   └── seed.json              Datos de prueba
│   ├── go.mod
│   └── README.md
├── auth-service/
│   ├── app/
│   │   ├── config.py              Configuración mediante variables de entorno
│   │   ├── main.py                App FastAPI, bootstrap admin y manejador sanitizado de errores 422
│   │   ├── models.py              Esquemas Pydantic y validación de complejidad de contraseñas
│   │   ├── routes.py              Endpoints /auth/register, /auth/login, /auth/validate y RBAC
│   │   ├── security.py            Hashing bcrypt y generación/verificación de JWT (HS256)
│   │   └── storage.py             Persistencia SQLite con consultas parametrizadas
│   ├── tests/
│   │   └── test_auth.py           Suite de 17 pruebas automatizadas (pytest)
│   ├── requirements.txt
│   └── README.md
├── docs/
│   └── documentacion-tecnica.md   Base de la documentación técnica (exportar a PDF)
├── network/                       Componente de red: VLSM, VLAN, configuraciones y diagramas
│   ├── addressing/                Plan de direccionamiento VLSM y tabla de VLAN
│   ├── configs/                   Configuraciones de switches y routers de cada sede
│   └── diagrams/                  Diagramas, prototipo en Packet Tracer y evidencias
├── .gitignore
├── LICENSE
└── README.md
```

## Limitaciones conocidas

- **Almacenamiento en archivo JSON y SQLite local**: adecuado para el entorno de laboratorio y demostración multi-sede, pero no diseñado para alta concurrencia distribuida a gran escala. Cada escritura en `app-go` reescribe el archivo JSON de forma atómica (archivo temporal y luego reemplazo).
- **HTTP sin cifrar**: la comunicación local entre cliente, servidor Go y FastAPI utiliza HTTP plano. En un despliegue productivo entre sedes debe encapsularse sobre HTTPS / TLS.
- **Revocación local en memoria del lado de Go**: aunque los JWT tienen expiración verificada criptográficamente por FastAPI, la lista de tokens cerrados explícitamente mediante `DELETE /api/v1/sessions/current` se mantiene en memoria en el servidor Go.
- **Sin archivos adjuntos, sin respuestas en hilo, sin búsqueda ni paginación** de mensajes.
- **Eliminación lógica**: el mensaje desaparece solo del buzón de quien lo elimina y no existe una papelera para recuperarlo.

## Autores y contribuciones

- **Danna Simaluisa**: arquitectura cliente-servidor en Go, microservicio de autenticación en FastAPI (`bcrypt`, JWT, RBAC), integración entre servicios y suite de pruebas automatizadas.
- **Emilio Cuenca**: implementación de servicios de mensajería, validaciones de negocio y pruebas funcionales.
- **Camila Villagran**: diseño de red multi-sede (VLSM, VLAN, Packet Tracer), documentación técnica y análisis socio-tecnológico.

## Créditos, licencia y declaración de uso de IA

**Licencia**: [MIT](LICENSE), © 2026 Emilio Cuenca, Danna Simaluisa y Camila Villagran. Se eligió MIT porque es una licencia breve y permisiva, adecuada para un proyecto académico que se puede reutilizar citando a sus autores.

**Créditos**: el módulo `app-go` usa exclusivamente la biblioteca estándar de Go (`net/http`, `encoding/json`, `flag`, `sync`, `unicode`, entre otras). El módulo `auth-service` utiliza `FastAPI`, `Uvicorn`, `Pydantic`, `PyJWT` y `bcrypt` bajo sus respectivas licencias open-source.

**Declaración de uso de herramientas de inteligencia artificial**: el equipo utilizó un asistente de IA generativa como herramienta de apoyo para proponer la estructura inicial del código, redactar borradores de documentación y sugerir casos de prueba. Los integrantes revisaron, ejecutaron y validaron todo el contenido generado y lo adaptaron a los requisitos del proyecto. Los autores del trabajo son los integrantes del equipo, que son responsables de su contenido y pueden explicarlo.