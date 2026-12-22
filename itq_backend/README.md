# ITQ Conecta — Backend API

Backend del sistema institucional **ITQ Conecta**, desarrollado con **FastAPI**, **SQLAlchemy 2.0 (Async)**, **PostgreSQL** y **Pydantic v2**.

Para consultar la descripción detallada de cada carpeta, archivo y flujo de trabajo del proyecto, revisa el documento dedicado:
📖 **[ESTRUCTURA_BACKEND.md](./ESTRUCTURA_BACKEND.md)**

---

## 🚀 Inicio Rápido

### 1. Requisitos Previos
* Python 3.12+
* PostgreSQL 16+

### 2. Instalación de Dependencias
```bash
python -m venv venv
venv\Scripts\activate   # En Windows  (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
```

### 3. Configuración de Base de Datos
Copia el archivo de variables de entorno y ajusta las credenciales:
```bash
# Editar archivo .env con la URL de tu base de datos:
# DATABASE_URL=postgresql+asyncpg://usuario:contraseña@localhost:5432/itq_db
```

Inicializa los esquemas y tablas ejecutando el script DDL:
```bash
psql -U postgres -d itq_db -f scripts/create_schemas.sql
```

Verifica la conexión y esquemas:
```bash
python -m scripts.check_db
```

Siembra el usuario administrador inicial:
```bash
python -m scripts.seed_admin
```

### 4. Ejecutar el Servidor
```bash
uvicorn app.main:app --reload
```
* **Swagger UI:** [http://localhost:8000/api/docs](http://localhost:8000/api/docs)
* **ReDoc:** [http://localhost:8000/api/redoc](http://localhost:8000/api/redoc)

> **Base existente:** `scripts/create_schemas.sql` es idempotente. Vuelve a ejecutarlo sobre una base ya creada para aplicar la columna `core.permisos.modulo`, la tabla `core.rol_permiso` y el catálogo de permisos RBAC.

### Migraciones SQL versionadas
`create_schemas.sql` ya no recibe cambios. Los cambios posteriores van en `scripts/migrations/` y se aplican en orden de nombre después del script base (todos son idempotentes):

```bash
for f in scripts/migrations/0*.sql; do psql -U postgres -d itq_db -v ON_ERROR_STOP=1 -f "$f"; done
```

| Migración | Contenido |
|---|---|
| `000a_core_legacy_status_compat.sql` | Convierte los estados booleanos heredados de usuarios, roles y asignaciones a `activo`/`inactivo` antes de RBAC |
| `001_rbac.sql` | Catálogo de permisos por módulo/acción y relación `core.rol_permiso` |
| `002_documentos_baja_logica_y_observaciones.sql` | `docs.documents.activo` y tabla `docs.document_observations` |
| `003_busqueda_indices.sql` | Extensión `pg_trgm` e índices trigram para la búsqueda parcial |
| `004_notificaciones_y_permiso_exportar.sql` | Tabla `core.notificaciones` y permiso `core:exportar` |
| `005_pagos_docentes.sql` | Tablas y campos del módulo Pagos a Docentes |
| `006_pagos_docentes_roles.sql` | Roles y permisos del asistente y jefe financiero; no asigna roles a usuarios |
| `007_pagos_docentes_comprobantes.sql` | Relación entre pagos y archivos de comprobante |

La 003 crea la extensión `pg_trgm` (incluida en PostgreSQL). El usuario que la ejecute necesita permiso para crear extensiones.

### Variables de entorno nuevas

| Variable | Por defecto | Uso |
|---|---|---|
| `CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173` | Orígenes permitidos, separados por comas. `*` se rechaza al arrancar. En producción, define aquí los dominios reales. |
| `SMTP_HOST` | vacío | Servidor SMTP. Si está vacío, los correos se registran en el log y no se envían. |
| `SMTP_PORT` | `587` | Puerto SMTP. |
| `SMTP_USER` / `SMTP_PASSWORD` | vacío | Credenciales (opcionales). |
| `SMTP_FROM` | `no-reply@itq.edu.ec` | Remitente. |
| `SMTP_STARTTLS` | `true` | Usa STARTTLS. |

### Worker de Celery
```bash
celery -A app.core.celery worker --loglevel=info
```
Registra la tarea `core.enviar_correo`. Usa `CELERY_BROKER_URL` (Redis por defecto).

---

## 🔐 Control de acceso (RBAC)

Todos los endpoints de `/api/v1/core` y `/api/v1/documentos` exigen JWT y un permiso `(modulo, accion)`. La dependencia es `require_permission(modulo, accion)`, definida en `app/core/security.py`.

| Método HTTP | Acción requerida |
|-------------|------------------|
| GET         | `ver`            |
| POST        | `crear`          |
| PUT         | `editar`         |
| DELETE      | `eliminar`       |

* El permiso se resuelve por `core.usuario_rol → core.roles → core.rol_permiso → core.permisos`. Solo cuentan las asignaciones, los roles y los permisos activos.
* El rol **`administrador`** siempre pasa, sin consultar permisos. No se puede renombrar ni desactivar.
* Las respuestas son **401** si falta el token, es inválido o expiró, y **403** si el usuario no tiene el permiso. Cada 403 queda registrado en `core.auditoria` con la acción `DENEGADO`.
* Semilla inicial: el catálogo `{core, documentos} × {ver, crear, editar, eliminar}`. El rol `consultor` tiene `ver` en ambos módulos. `coordinador` y `validador` no tienen permisos en core ni en documentos.
* Para dar un permiso a un rol, inserta una fila en `core.rol_permiso`. Todavía no hay endpoint para eso (ver Pendientes).
* Las exportaciones (`/core/reportes/*/exportar`) exigen la acción `exportar`. Esa acción no está asignada a ningún rol, así que hoy solo exporta el administrador.
* Tres endpoints no dependen de un permiso sino de la identidad: `POST /core/usuarios/{id}/cambiar-password`, `GET /core/notificaciones/mias` y `PUT /core/notificaciones/{id}/leida`. Solo el propio usuario puede usarlos.

### Pagos a Docentes

Todas las rutas de `/api/v1/finance/payments` requieren JWT y un permiso
específico del módulo `pagos_docentes`. `asistente_financiero` puede
cargar/editar módulos, marcarlos listos y registrar el pago con comprobante;
`jefe_financiero` tiene esos mismos permisos y, además, puede aprobar/rechazar
y configurar el umbral de mora.
`administrador` conserva acceso total. Las denegaciones se registran en
auditoría. Las migraciones RBAC crean roles y permisos, pero no asignan roles a
usuarios existentes: esa asignación debe hacerla un administrador autorizado.

El importe y la aprobación se mantienen manuales. La UI oculta acciones no
permitidas, y el backend valida cada permiso independientemente.

`DELETE /api/v1/finance/payments/{id}` requiere `pagos_docentes:cargar_modulos`
y anula únicamente módulos en borrador que todavía no tengan un pago asociado.
La anulación queda en el historial, se excluye de la bandeja y del total activo,
y puede consultarse con el filtro `estado=anulado`.

## 👥 Gestión de usuarios y roles (RF-CORE-02)

| Método y ruta (`/api/v1/core`) | Permiso | Descripción |
|---|---|---|
| `POST /usuarios` | core:crear | Crea un usuario con contraseña bcrypt y `roles: [id_rol]` opcional. La respuesta nunca incluye el hash. |
| `PUT /usuarios/{id}` | core:editar | Edita datos y estado. Si se envía `roles`, reemplaza los roles activos. Un campo `contrasena` en el cuerpo responde **422**. |
| `POST /usuarios/{id}/cambiar-password` | propio usuario | Recibe `contrasena_actual` y `contrasena_nueva` (mínimo 8). Responde 400 si la actual es incorrecta y 403 si el id no es del usuario autenticado. |
| `POST /usuarios/{id}/roles` | core:crear | Asigna un rol con `{"id_rol": n}`. Responde 409 si ya está activo. Si la asignación existía inactiva, la reactiva. |
| `DELETE /usuarios/{id}/roles/{rol_id}` | core:eliminar | Quita el rol con baja lógica (`estado = 'inactivo'`). |
| `GET /roles`, `GET /roles/{id}` | core:ver | Lista paginada (filtro `estado`) y detalle. |
| `POST /roles` | core:crear | Crea un rol. Responde 409 si el nombre ya existe. |
| `PUT /roles/{id}` | core:editar | Edita nombre, descripción o estado. |
| `DELETE /roles/{id}` | core:eliminar | Baja lógica (`estado = 'inactivo'`). |

Si se olvidó una contraseña, no se puede recuperar el texto original. Para
restablecerla localmente, desde `itq_backend/` ejecuta el siguiente comando; la
nueva contraseña se solicita dos veces sin mostrarse y el cambio queda
registrado en auditoría:

```powershell
..\.venv\Scripts\python.exe -m scripts.reset_user_password --username prueba_pagos_ui
```

## 🧾 Trazabilidad (RF-CORE-04, RNF-03)

* Cada escritura (POST, PUT y DELETE) de core y documentos registra una fila en `core.auditoria`. La fila guarda usuario, módulo, acción (`CREAR`, `EDITAR`, `ELIMINAR`, `ASIGNAR_ROL`, `QUITAR_ROL` o `CAMBIAR_PASSWORD`), tabla, id del registro, IP y fecha y hora.
* **Criterio transaccional:** la auditoría se escribe en la **misma transacción** que la operación de negocio, antes del `commit`. Si falla la auditoría, se revierte todo. Nunca queda una escritura sin su registro.
* Los intentos `DENEGADO` se guardan en una sesión propia con commit inmediato. Así no se pierden cuando la petición se revierte con el 403.
* Los `LOGIN_FALLIDO` y `LOGIN_CUENTA_INACTIVA` de `/auth/login` ahora se persisten. Antes se perdían con el rollback del 401/403.

## 📄 Gestión documental (RF-CORE-07, RNF-13)

* **Nada se borra físicamente.** `DELETE /documentos/{id}` y `DELETE /documentos/file-assets/{id}` hacen baja lógica (`activo=false`). Las versiones anteriores nunca se eliminan: una versión nueva solo cambia la marca `es_version_actual`.
* `GET /documentos` y `GET /documentos/file-assets` excluyen los inactivos. Para incluirlos, usa `?incluir_inactivos=true`. `GET /documentos/{id}` devuelve el documento aunque esté dado de baja.
* Un documento dado de baja no admite ediciones, versiones, revisiones ni observaciones nuevas (409).

| Método y ruta (`/api/v1/documentos`) | Permiso | Descripción |
|---|---|---|
| `GET /{id}/observaciones?estado=abierta\|resuelta` | documentos:ver | Lista las observaciones del documento. |
| `POST /{id}/observaciones` | documentos:crear | Cuerpo `{texto, id_version?}`. El revisor es el usuario autenticado. Si `id_version` no pertenece al documento, responde 400. |
| `PUT /{id}/observaciones/{obs_id}/resolver` | documentos:editar | Pasa de `abierta` a `resuelta` y fija `resolved_at`. Si ya estaba resuelta, responde 409. |

`docs.documents.estado` sigue siendo texto libre, porque el análisis no define su ciclo (ver Pendientes).

## 🔎 Búsqueda centralizada (RF-CORE-03)

`GET /api/v1/core/buscar?q=...&tipo=todos|personas|usuarios&skip=0&limit=20` (core:ver)

* Búsqueda parcial sin distinguir mayúsculas (`ILIKE`). En personas busca en cédula, nombres, apellidos y correo. En usuarios, en `nombre_usuario` y `correo_institucional`.
* `q` debe tener al menos 2 caracteres. `limit` admite como máximo 50. `%` y `_` se tratan como texto literal.
* Responde `{total, skip, limit, items: [{tipo, id, titulo, detalle}]}`.
* Los índices trigram de la migración 003 aceleran estas búsquedas.

## 🔁 Motor de estados (RF-CORE-05)

`app/shared/estados.py` expone `transicionar(entidad, actual, nuevo, mapa)`. Valida el cambio contra un mapa declarado de transiciones permitidas y responde **409** si no está permitido, con un mensaje que lista las transiciones válidas.

* **Core** — `core.usuarios.estado` (`TRANSICIONES_USUARIO`): se permite cualquier cambio entre `activo`, `inactivo` y `bloqueado`. Un estado desconocido o igual al actual responde 409. Se aplica en `PUT /core/usuarios/{id}`.
* **Documentos** — observaciones (`TRANSICIONES_OBSERVACION`): solo `abierta → resuelta`.
* **Otros módulos (Admisiones, Mentoría, PPP):** cada módulo declara su propio mapa con los estados de su análisis y llama a `transicionar` antes de asignar el estado:

```python
from app.shared.estados import MapaTransiciones, transicionar

TRANSICIONES_X: MapaTransiciones = {"estado_a": {"estado_b"}, "estado_b": {"estado_c"}}
obj.estado = transicionar("x", obj.estado, body.estado, TRANSICIONES_X)
```

## 🔔 Notificaciones (RF-CORE-06, RNF-15)

| Método y ruta (`/api/v1/core`) | Permiso | Descripción |
|---|---|---|
| `POST /notificaciones` | core:crear | Cuerpo `{id_destinatario, tipo, mensaje, enviar_correo?}`. Guarda la notificación en `core.notificaciones`. Con `enviar_correo=true`, encola `core.enviar_correo` hacia el correo institucional del destinatario. |
| `GET /notificaciones/mias?leida=` | propio usuario | Bandeja del usuario autenticado. |
| `PUT /notificaciones/{id}/leida` | propio usuario | Marca la notificación como leída. Si no es el destinatario, responde 403. |
| `GET /notificaciones?id_destinatario=&leida=` | core:ver | Listado administrativo. |

Si el broker no está disponible, la notificación se guarda igual y el error de encolado queda en el log. El correo no se reintenta en ese caso (ver Pendientes). Los errores SMTP dentro del worker sí se reintentan, hasta 3 veces.

## 📊 Reportes y exportación (RF-CORE-08)

| Método y ruta (`/api/v1/core`) | Permiso | Descripción |
|---|---|---|
| `GET /reportes/usuarios` | core:ver | Reporte JSON tipado. |
| `GET /reportes/usuarios/exportar?formato=csv\|xlsx&estado=&id_rol=` | core:exportar | Descarga con usuarios y sus roles activos. |
| `GET /reportes/personas/exportar?formato=csv\|xlsx&estado=&q=` | core:exportar | Descarga de personas. `q` filtra por cédula, nombres o apellidos. |

El CSV va en UTF-8 con BOM para que Excel lo abra correctamente. Cada exportación deja una fila `EXPORTAR` en `core.auditoria`, con la tabla exportada.

## 🛡️ Endurecimiento (RNF-01, RNF-02)

* CORS usa la lista de `CORS_ORIGINS` y nunca `*`.
* Ninguna respuesta de core ni de documentos expone hashes ni tokens. Un test recorre el OpenAPI y además exige que toda respuesta JSON esté tipada.

## 📑 Contrato OpenAPI

`docs/core_openapi.json` es el contrato de `/api/v1/core` y `/api/v1/documentos` para los demás módulos. Para regenerarlo:

```bash
python -m scripts.export_openapi
```

`tests/test_contrato.py` falla si el archivo queda desactualizado.

## ✅ Estado de requisitos del core

| Requisito | Estado | Dónde |
|---|---|---|
| RF-CORE-01 Autenticación y control de acceso | ✅ JWT + RBAC en core y documentos (graduación pendiente) | `app/core/security.py` |
| RF-CORE-02 Usuarios y roles | ✅ | `/core/usuarios`, `/core/roles` |
| RF-CORE-03 Búsqueda centralizada | ✅ | `/core/buscar` |
| RF-CORE-04 Auditoría | ✅ escrituras, denegados, exportaciones y login fallido | `app/middleware/audit_logging.py` |
| RF-CORE-05 Motor de estados | ✅ patrón + usuarios y observaciones (estados de documento sin definir) | `app/shared/estados.py` |
| RF-CORE-06 Notificaciones | ✅ bandeja + correo SMTP por Celery | `/core/notificaciones`, `app/core/tasks.py` |
| RF-CORE-07 Gestión documental | ✅ baja lógica, versiones, revisiones, observaciones | `/documentos` |
| RF-CORE-08 Reportes y exportación | ✅ CSV/XLSX de usuarios y personas | `/core/reportes` |

## 🧪 Pruebas

Las pruebas usan **una base PostgreSQL dedicada**, indicada en `TEST_DATABASE_URL`, y nunca la base de `.env`. El nombre de la base debe contener `test`. Antes de cada prueba se recrean los esquemas `core`, `docs` y `graduacion` con `scripts/create_schemas.sql` y después se aplican `scripts/migrations/*.sql`. Las pruebas no necesitan Redis ni SMTP: el encolado y el servidor SMTP se simulan.

```bash
docker run --name itq-test-db -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=itq_test -p 5433:5432 -d postgres:16
pip install -r requirements-dev.txt
export TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5433/itq_test
pytest
```

Si `TEST_DATABASE_URL` no está definida, pytest no recolecta ninguna prueba y muestra un aviso.

## ⏳ Limitaciones y pendientes

* **Logout (`POST /auth/logout`) no implementado.** Los JWT no tienen `jti` y no hay lista de revocación, así que un token sigue siendo válido hasta que expira (`ACCESS_TOKEN_EXPIRE_MINUTES`, 480 por defecto). El cliente solo puede descartar el token. Hacerlo bien requiere añadir `jti` y una lista de revocación (tabla o Redis) consultada en `get_current_user`.
* **Graduación y auth sin RBAC.** `/api/v1/graduacion/*` y `/api/v1/auth/*` siguen exigiendo solo JWT y no validan permisos. Queda pendiente aplicar `require_permission("graduacion", ...)` y sembrar sus permisos para `coordinador` y `validador`.
* No hay endpoints para asignar permisos a roles (`core.rol_permiso`). Por ahora se gestiona por SQL.
* Las lecturas (GET) no se auditan, solo las escrituras y los accesos denegados.
* **Ciclo de estados de documentos sin definir.** `docs.documents.estado` sigue siendo texto libre hasta que el análisis defina sus estados. Cuando estén definidos, se declara un mapa en `app/shared/estados.py` y se aplica en `PUT /documentos/{id}`.
* Si el broker de Celery no responde al crear una notificación con `enviar_correo=true`, el correo no se reintenta (la notificación sí queda guardada). Una cola de salida persistente resolvería esto.
* Las exportaciones se generan en memoria. Para volúmenes muy grandes convendrá generarlas en streaming o como tarea de Celery.
* Los estados de Admisiones, Mentoría y PPP los deben declarar esos módulos con `transicionar`.
