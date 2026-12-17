# MaiZap - Gestión de Correos Internos

Sistema de **correos internos** con arquitectura **cliente-servidor** y microservicio de autenticación independiente, desarrollado en **Go** y **Python (FastAPI)** para el Proyecto Integrador de tercer semestre.

El servidor de correo (`app-go`), el servicio de autenticación (`auth-service`) y el cliente (`cmd/client`) son componentes independientes que se comunican mediante HTTP y JSON. Los colaboradores de la Sede A y la Sede B pueden registrarse con contraseña segura, identificarse mediante tokens JWT, redactar mensajes, consultar su bandeja de entrada y sus enviados, leer mensajes y eliminarlos de su buzón, sin depender de servicios SMTP externos.

---

## Tabla de contenido

1. [Descripción de la aplicación](#descripción-de-la-aplicación)
2. [Funcionalidades implementadas](#funcionalidades-implementadas)
3. [Requisitos de software y hardware](#requisitos-de-software-y-hardware)
4. [Instalación](#instalación)
5. [Iniciar los servicios en la red del laboratorio](#iniciar-los-servicios-en-la-red-del-laboratorio)
6. [Ejecutar el cliente](#ejecutar-el-cliente)
7. [Opcional: Ejecución local en una sola computadora](#opcional-ejecución-local-en-una-sola-computadora)
8. [Dirección IP, puerto y parámetros configurables](#dirección-ip-puerto-y-parámetros-configurables)
9. [Datos y archivos de prueba](#datos-y-archivos-de-prueba)
10. [Guion de demostración](#guion-de-demostración)
11. [API de los servidores](#api-de-los-servidores)
12. [Estructura de carpetas](#estructura-de-carpetas)
13. [Limitaciones conocidas](#limitaciones-conocidas)
14. [Autores y contribuciones](#autores-y-contribuciones)
15. [Créditos, licencia y declaración de uso de IA](#créditos-licencia-y-declaración-de-uso-de-ia)

---

## Descripción de la aplicación

MaiZap reemplaza los canales informales de comunicación entre las dos sedes de la empresa con un canal corporativo propio y trazable:

- **Servicio de autenticación (`auth-service`)**: microservicio REST en Python con FastAPI que gestiona el registro de credenciales, hashing con `bcrypt`, emisión de tokens **JWT (HS256)** con expiración configurable, bloqueo por intentos fallidos (`10` intentos / `30` minutos), soporte **2FA (`pyotp`)**, control de acceso basado en roles (**RBAC**) y validación de sesiones. No utiliza SQL ni SQLite: guarda las cuentas en la clave `auth_users` del archivo JSON unificado (`app-go/data/maizap.json`).
- **Servidor de correo (`app-go/cmd/server`)**: recibe las solicitudes, valida los datos, delega la autenticación y verificación de tokens a FastAPI mediante `services.FastAPIAuthenticator`, aplica las reglas de negocio (destinatarios válidos, permisos sobre cada mensaje, eliminación lógica), cifra el cuerpo de los mensajes en reposo con **AES-256-GCM** y persiste los buzones en `app-go/data/maizap.json` preservando el bloque `auth_users`.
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
| Bloqueo temporal tras 10 intentos fallidos de inicio de sesión | Bloqueo de 30 minutos (`LOCKOUT_MINUTES = 30`) |
| Formato no permitido: `Content-Type` distinto de `application/json`, JSON mal formado, campos desconocidos o cuerpo mayor a 64 KB | `400` |
| Servicio de autenticación apagado o fallo interno | `500` con mensaje claro en el cliente; el detalle queda en el log del servidor |
| Servidor apagado, IP o puerto incorrectos, o tiempo de espera agotado | El cliente muestra `[Error de conexión] ...` y sigue funcionando |
| IP o puerto inválidos al iniciar | El programa termina con un mensaje claro (por ejemplo, `el puerto 99999 está fuera del rango 1-65535`) |

El proyecto en Go no usa `panic` para manejar errores. Todas las funciones que pueden fallar devuelven un valor de tipo `error`.

## Requisitos de software y hardware

| Software | Versión |
|----------|---------|
| Go | **1.27.0** (alineado en `app-go/go.mod` y `go.work` en la raíz)[cite: 2, 3]. |
| Python | **3.11 o superior** (probado con **Python 3.13.5**) con `venv` y `pip` (FastAPI, Uvicorn, Pydantic v2, PyJWT, bcrypt, pyotp, pytest, httpx). |
| Git | Cualquier versión reciente |
| Sistema operativo | Linux (Debian / Arch), macOS o Windows (Git Bash, PowerShell o CMD) |

| Hardware | Mínimo |
|----------|--------|
| Equipo | Cualquier computador capaz de ejecutar Go y Python (x86-64 o ARM64), con 512 MB de RAM libres y 100 MB de disco |
| Red | Para una demostración local basta un solo equipo. Para el laboratorio multi-sede se requiere conectividad IP entre sedes (vía hotspot `PI_3S_RED` y OSPF) y el puerto `8080` habilitado en el firewall del servidor |

Para verificar las versiones instaladas:

```bash
go version
python --version
```

## Instalación

```bash
git clone [https://github.com/dannaqp/MaiZap.git](https://github.com/dannaqp/MaiZap.git)
cd MaiZap
```

**1. Preparar el microservicio de autenticación (`auth-service`)**

```bash
cd auth-service
python3 -m venv .venv
source .venv/Scripts/activate   # En Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -v
cd ..
```

Cree el archivo `auth-service/.env` con las variables de entorno (ver sección de parámetros configurables).

**2. Compilar y probar el servidor y cliente en Go (`app-go`)**

```bash
cd app-go
go build ./...
go test -v ./...
```

Opcionalmente, se pueden compilar los ejecutables antes de conectarse a la red del laboratorio (útil si el hotspot no tiene salida a internet):

```bash
go build -o bin/maizap-server ./cmd/server
go build -o bin/maizap-client ./cmd/client
```

En Windows se agrega la extensión: `go build -o bin\maizap-server.exe .\cmd\server`.

## Iniciar los servicios en la red del laboratorio

En el entorno de red del laboratorio, el **Servidor** corre en `10.10.20.2`. Se requieren **dos terminales** en la máquina servidor:

**Terminal 1 — `auth-service` (solo local, no requiere firewall)**

```bash
cd MaiZap/auth-service && source .venv/bin/activate
set -a && source .env && set +a
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

La documentación interactiva Swagger queda disponible localmente en `http://127.0.0.1:8000/docs`.

**Terminal 2 — Servidor Go (escucha en todas las interfaces)**

```bash
cd MaiZap/app-go
go run ./cmd/server -host 0.0.0.0 -port 8080 -auth-url [http://127.0.0.1:8000](http://127.0.0.1:8000)
```

**Abrir el puerto `8080` en el firewall del servidor**

El puerto `8000` no hace falta abrirlo porque solo lo consulta el servidor Go en `127.0.0.1`.

* **Windows (PowerShell como Administrador):**
  ```powershell
  New-NetFirewallRule -DisplayName "MaiZap" -Direction Inbound -Protocol TCP -LocalPort 8080 -Action Allow
  ```
  *(En Windows, el `ping` solo funciona si el servidor también permite ICMPv4 con `New-NetFirewallRule`).*

* **Linux (Arch / Debian):**
  ```bash
  # Con ufw
  sudo ufw allow 8080/tcp
  sudo ufw reload

  # O con nftables
  sudo nft add rule inet filter input tcp dport 8080 accept
  ```

### Avisos importantes de red

- **Port-security:** los puertos de usuarios en los switches guardan las 2 primeras MAC que ven. Si cambias de laptop y se queda sin red, ejecuta `clear port-security sticky interface fa0/X` en el switch.
- **Enlace entre sedes:** el Cliente 2 (Sede B) llega al servidor por el Wi-Fi del hotspot `PI_3S_RED` y OSPF. Antes de probar MaiZap, comprueba en cada Raspberry Pi que el vecino esté en estado **`Full`**:
  ```bash
  vtysh -c "show ip ospf neighbor"
  ```
- **Auth-service:** el requisito de escuchar en `0.0.0.0` aplica únicamente al servidor Go (puerto `8080`). `auth-service` se queda en `127.0.0.1:8000` porque solo lo consulta el servidor Go.
- **Cambio de IP del servidor:** si usas otra IP de servidor (por ejemplo `10.10.20.5`), debes cambiar `SRV_IPS` en el bloque de la Parte 7 de configuración en las dos Raspberry Pi.

## Ejecutar el cliente

En **Cliente 1** y **Cliente 2** se ejecuta exactamente el mismo comando:

```bash
cd MaiZap/app-go
go run ./cmd/client -host 10.10.20.2 -port 8080
```

### Verificación desde cada cliente

* **Windows (PowerShell):**
  ```powershell
  ping 10.10.20.2
  Test-NetConnection 10.10.20.2 -Port 8080
  ```
* **Linux (Debian / Arch):**
  ```bash
  ping -c 4 10.10.20.2
  nc -zv 10.10.20.2 8080
  ```

Al iniciar, el cliente comprueba la conexión con `GET /health`. Si el servidor no responde, lo informa y permite reintentar desde la opción `3) Probar conexión con el servidor`.

**Uso básico**

1. `1) Registrar usuario` ingresando nombre, correo corporativo (`@maizap.com`), contraseña segura (mínimo 8 caracteres, mayúscula, minúscula, número y símbolo), sede (`A` o `B`) y área.
2. `2) Identificarse` con el correo o nombre de usuario y su contraseña.
3. `1) Redactar y enviar mensaje`. Los destinatarios se separan con comas. El cuerpo puede ocupar varias líneas y termina con una línea que contenga solo un punto (`.`).
4. `2) Bandeja de entrada` y `3) Mensajes enviados` muestran el ID de cada mensaje (por ejemplo, `MSG-000003`), que se usa en `4) Leer` y `5) Eliminar`.

## Opcional: Ejecución local en una sola computadora

Si quieres probar todo el sistema en una única máquina sin conectarte a la red del laboratorio, abre tres terminales usando `127.0.0.1`:

```bash
# Terminal 1: auth-service (127.0.0.1:8000)
cd MaiZap/auth-service && source .venv/bin/activate
set -a && source .env && set +a
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```bash
# Terminal 2: servidor Go (127.0.0.1:8080)
cd MaiZap/app-go
go run ./cmd/server -host 127.0.0.1 -port 8080 -auth-url [http://127.0.0.1:8000](http://127.0.0.1:8000)
```

```bash
# Terminal 3: cliente Go (127.0.0.1:8080)
cd MaiZap/app-go
go run ./cmd/client -host 127.0.0.1 -port 8080
```

## Dirección IP, puerto y parámetros configurables

Cada parámetro se puede indicar con una **opción de línea de comandos** o con una **variable de entorno**. La opción de línea de comandos tiene prioridad.

**Servicio de Autenticación (`auth-service/.env`)**

| Variable de entorno | Valor por defecto | Descripción |
|---------------------|-------------------|-------------|
| `AUTH_HOST` | `127.0.0.1` | IP en la que escucha FastAPI (`127.0.0.1` recomendado; solo lo consume el servidor Go) |
| `AUTH_PORT` | `8000` | Puerto TCP del servicio de autenticación |
| `AUTH_SECRET_KEY` | *(obligatoria)* | Clave secreta de al menos 32 caracteres para firmar los JWT |
| `AUTH_DB_PATH` | `../app-go/data/maizap.json` | Ruta al archivo JSON unificado (compartido con `app-go` mediante la clave `auth_users`) |
| `AUTH_TOKEN_TTL_MINUTES` | `30` | Tiempo de vigencia del token JWT en minutos |
| `AUTH_ADMIN_USER` | `admin@maizap.com` | Usuario administrador creado automáticamente al iniciar |
| `AUTH_ADMIN_PASSWORD` | *(configurable)* | Contraseña inicial del administrador |

**Servidor de Correo (`app-go`)**

| Opción | Variable de entorno | Valor por defecto | Descripción |
|--------|---------------------|-------------------|-------------|
| `-host` | `MAIZAP_HOST` | `127.0.0.1` | IP en la que escucha (`0.0.0.0` para aceptar clientes en red) |
| `-port` | `MAIZAP_PORT` | `8080` | Puerto TCP (1-65535) |
| `-auth-url` | `AUTH_SERVICE_URL` | `http://127.0.0.1:8000` | URL base del microservicio FastAPI de autenticación |
| `-data` | `MAIZAP_DATA` | `data/maizap.json` | Archivo JSON donde se guardan los datos de buzones y `auth_users` |
| `-seed` | `MAIZAP_SEED` | `data/seed.json` | Datos iniciales, copiados solo si el archivo de datos no existe |
| `-session-ttl` | `MAIZAP_SESSION_TTL` | `30m` | Inactividad máxima antes de que expire una sesión (mínimo `1m`) |
| *(N/A)* | `MAIZAP_ENCRYPTION_KEY` | *(clave dev por defecto)* | Clave para derivar el cifrado AES-256-GCM del cuerpo de los mensajes |

**Cliente (`app-go`)**

| Opción | Variable de entorno | Valor por defecto | Descripción |
|--------|---------------------|-------------------|-------------|
| `-host` | `MAIZAP_SERVER_HOST` | `127.0.0.1` | IP del servidor (`10.10.20.2` en el laboratorio) |
| `-port` | `MAIZAP_SERVER_PORT` | `8080` | Puerto del servidor |
| `-timeout` | `MAIZAP_TIMEOUT` | `5s` | Tiempo máximo de espera por solicitud |

Para ver la ayuda:

```bash
go run ./cmd/server -h
```

```bash
go run ./cmd/client -h
```

## Datos y archivos de prueba

Los datos de la aplicación se almacenan exclusivamente en formato JSON en **`app-go/data/maizap.json`** (no se utiliza SQLite ni `auth.db`). Este único archivo reúne los usuarios de dominio (`users`), los mensajes cifrados (`messages`), las entradas de buzón (`entries`) y las credenciales gestionadas por FastAPI (`auth_users`). Git lo ignora mediante `.gitignore`.

*(Si el archivo `app-go/data/maizap.json` no existe en el primer arranque, el servidor Go puede inicializarlo a partir de `app-go/data/seed.json`).*

**Usuarios registrados actualmente en el entorno de pruebas (`app-go/data/maizap.json`):**

| ID | Nombre | Correo | Sede | Área | Rol | Estado |
|----|--------|--------|------|------|-----|--------|
| `USR-0001` | Administrador TI | `admin@maizap.com` | A | Operaciones | usuario *(ajustar a `administrador` para pruebas RBAC)* | activo |
| `USR-0002` | Danna Simaluisa | `dannas@maizap.com` | B | Financiero | usuario | activo |

No hay mensajes iniciales (`messages: []`, `entries: []`); se generan al probar el envío entre Sede A y Sede B desde el cliente.

Para **reiniciar los datos** a cero, detén ambos servidores y borra únicamente el archivo JSON:

```bash
rm -f app-go/data/maizap.json
```

Para ejecutar las pruebas automatizadas de ambos componentes:

Pruebas de autenticación, hashing, JWT, bloqueo y RBAC
```bash
cd auth-service && source .venv/bin/activate && python -m pytest -v
```

Pruebas de modelos, servicios y recorrido HTTP en Go
```bash
cd app-go && go test -v ./...
```

## Guion de demostración

1. **Verificación de red y arranque de servicios**: comprobar en las Raspberry Pi que OSPF esté en estado `Full` (`vtysh -c "show ip ospf neighbor"`), iniciar `uvicorn` en `auth-service` (`127.0.0.1:8000`) y `go run ./cmd/server -host 0.0.0.0 -port 8080 -auth-url http://127.0.0.1:8000` en `10.10.20.2`.
2. **Conectividad desde clientes**: validar `ping 10.10.20.2` y puerto `8080` desde Cliente 1 y Cliente 2, e iniciar `./cmd/client -host 10.10.20.2 -port 8080`.
3. **Registro con validación de seguridad**: desde el cliente Go (`1) Registrar usuario`), intentar primero una contraseña débil (ej. `12345678`) para demostrar el rechazo, y luego registrar un colaborador en Sede A y otro en Sede B con contraseña segura (ej. `ClaveSegura2026*`).
4. **Autenticación y control de acceso (RBAC)**: iniciar sesión con un usuario estándar (`2) Identificarse`), intentar desactivar una cuenta (`7) Desactivar usuario`) y comprobar el rechazo `403 Forbidden`.
5. **Flujo de mensajería entre sedes**: redactar y enviar un correo (`1) Redactar y enviar mensaje`) de Sede A hacia Sede B, cerrar sesión (`8`), ingresar con el destinatario en Cliente 2, revisar `2) Bandeja de entrada`, leer el mensaje (`4`) y eliminarlo (`5`).
6. **Prueba de credenciales inválidas y cierre**: intentar iniciar sesión con clave errónea (`401 Unauthorized`) y cerrar sesión verificando que el token revocado ya no permite consultar `/api/v1/me`.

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
curl -s -X POST [http://127.0.0.1:8080/api/v1/sessions](http://127.0.0.1:8080/api/v1/sessions) -H "Content-Type: application/json" -d '{"email":"admin@maizap.com","password":"AdminMaiZap2026*"}'
```

## Estructura de carpetas

```text
.
├── app-go/
│   ├── cmd/
│   │   ├── client/
│   │   │   └── main.go                  Punto de entrada del cliente de consola
│   │   └── server/
│   │       └── main.go                  Punto de entrada del servidor HTTP
│   ├── internal/
│   │   ├── apperr/                      Tipo de error de la aplicación con categorías
│   │   ├── client/                      Cliente HTTP (api.go) y menús de consola (console.go)
│   │   ├── config/                      Opciones y variables de entorno (IP, puerto, AUTH_SERVICE_URL)
│   │   ├── handlers/                    Rutas HTTP, autorización por token y respuestas JSON
│   │   ├── models/                      Entidades: User, Message, Envelope, MailboxEntry, Session
│   │   ├── protocol/                    Contrato de mensajes compartido por cliente y servidor
│   │   ├── services/                    Lógica de negocio: usuarios, correo y FastAPIAuthenticator
│   │   └── storage/                     Persistencia JSON unificada (records.go, json_store.go con AES-256-GCM y auth_users)
│   ├── data/
│   │   └── seed.json                    Datos semilla opcionales (maizap.json se ignora en Git)
│   ├── go.mod                           Módulo Go (go 1.27.0)
│   └── README.md
├── auth-service/
│   ├── app/
│   │   ├── config.py                    Configuración mediante variables de entorno
│   │   ├── main.py                      App FastAPI, bootstrap admin y manejador sanitizado de errores 422
│   │   ├── models.py                    Esquemas Pydantic y validación de complejidad de contraseñas
│   │   ├── routes.py                    Endpoints /auth/register, /auth/login, /auth/validate y RBAC
│   │   ├── security.py                  Hashing bcrypt, soporte 2FA (pyotp) y JWT (HS256)
│   │   └── storage.py                   Persistencia JSON en app-go/data/maizap.json (clave auth_users)
│   ├── tests/
│   │   └── test_auth.py                 Suite de pruebas automatizadas (pytest)
│   ├── requirements.txt                 Dependencias (fastapi, uvicorn, pydantic, bcrypt, PyJWT, pyotp, pytest, httpx)
│   └── README.md
├── docs/
│   └── documentacion-tecnica.md         Documentación técnica del proyecto
├── network/                             Componente de red multi-sede
│   ├── addressing/                      Plan de direccionamiento VLSM y tabla de VLAN
│   ├── configs/                         Configuraciones de switches y routers (Sede A y Sede B)
│   └── diagrams/                        Diagramas, prototipo en Packet Tracer y evidencias
├── research/                            Medición de tiempos y análisis estadístico
│   ├── medir_tiempos.py                 Script de pruebas de rendimiento y generación de tablas
│   └── resultados/
│       └── 20261214_191458_sedeA/
│           ├── datos_crudos.csv         Mediciones sin procesar
│           ├── resumen.csv              Estadísticas descriptivas generales
│           ├── tabla_frecuencias_bandeja.csv
│           ├── tabla_frecuencias_enviar.csv
│           ├── tabla_frecuencias_leer.csv
│           └── tabla_frecuencias_login.csv
├── go.work                              Workspace alineado con Go 1.27.0
├── .gitignore
├── LICENSE
└── README.md
```
[cite: 3]

## Limitaciones conocidas

- **Almacenamiento en archivo JSON unificado**: adecuado para el entorno de laboratorio y demostración multi-sede, pero no diseñado para alta concurrencia distribuida a gran escala. Cada escritura reescribe el archivo JSON de forma atómica (archivo temporal y luego reemplazo).
- **HTTP sin cifrar**: la comunicación entre cliente, servidor Go y FastAPI utiliza HTTP plano. En un despliegue productivo entre sedes debe encapsularse sobre HTTPS / TLS.
- **Revocación local en memoria del lado de Go**: aunque los JWT tienen expiración verificada criptográficamente por FastAPI, la lista de tokens cerrados explícitamente mediante `DELETE /api/v1/sessions/current` se mantiene en memoria en el servidor Go.
- **Sin archivos adjuntos, sin respuestas en hilo, sin búsqueda ni paginación** de mensajes.
- **Eliminación lógica**: el mensaje desaparece solo del buzón de quien lo elimina y no existe una papelera para recuperarlo.

## Autores y contribuciones

- **Danna Simaluisa**: arquitectura cliente-servidor en Go, microservicio de autenticación en FastAPI (`bcrypt`, JWT, RBAC), integración entre servicios y suite de pruebas automatizadas.
- **Emilio Cuenca**: implementación de servicios de mensajería, validaciones de negocio y pruebas funcionales.
- **Camila Villagran**: diseño de red multi-sede (VLSM, VLAN, Packet Tracer), documentación técnica y análisis socio-tecnológico.

## Créditos, licencia y declaración de uso de IA

**Licencia**: [MIT](LICENSE), © 2026 Emilio Cuenca, Danna Simaluisa y Camila Villagran. Se eligió MIT porque es una licencia breve y permisiva, adecuada para un proyecto académico que se puede reutilizar citando a sus autores.

**Créditos**: el módulo `app-go` usa exclusivamente la biblioteca estándar de Go (`net/http`, `encoding/json`, `crypto/aes`, `crypto/cipher`, `flag`, `sync`, `unicode`, entre otras). El módulo `auth-service` utiliza `FastAPI`, `Uvicorn`, `Pydantic`, `PyJWT`, `bcrypt` y `pyotp` bajo sus respectivas licencias open-source.

**Declaración de uso de herramientas de inteligencia artificial**: el equipo utilizó un asistente de IA generativa como herramienta de apoyo para proponer la estructura inicial del código, redactar borradores de documentación y sugerir casos de prueba. Los integrantes revisaron, ejecutaron y validaron todo el contenido generado y lo adaptaron a los requisitos del proyecto. Los autores del trabajo son los integrantes del equipo, que son responsables de su contenido y pueden explicarlo.
