# ITQ Conecta

Aplicación web institucional para administrar procesos académicos y financieros.
Este repositorio reúne una API en FastAPI, una interfaz Angular y los scripts
SQL de los módulos. La prioridad funcional de esta versión es **Pagos a
Docentes**; otros módulos todavía requieren completar su integración de base de
datos, permisos o pruebas.

## Evolución del módulo Pagos a Docentes

| Antes | Estado actual |
|---|---|
| Editar y rechazar no tenían un flujo claro y podían dejar formularios o filtros confusos. | Edición y acciones se presentan en diálogos; el rechazo exige un motivo, devuelve el registro a borrador y muestra ese estado. |
| Detalles e historial ocupaban espacio dentro de la tabla. | Detalles e historial se consultan en ventanas independientes. |
| No estaba definida una eliminación segura. | “Eliminar” anula únicamente borradores sin pago registrado; conserva la trazabilidad y permite consultar el estado Anulado. |
| Los campos obligatorios no siempre señalaban dónde corregir. | El formulario identifica campos faltantes, permite saltar al control y muestra errores de validación. |
| El acceso financiero no tenía los permisos por rol que requiere el flujo. | Las rutas del módulo validan JWT y permisos RBAC en el backend, además de ocultar las acciones no autorizadas en la interfaz. |

## Funciones actuales

- Registro de módulos en los modelos Carrera y Validación, con filtros por
  docente, carrera, período, mes y estado.
- Flujo: **Borrador → Listo para pago → Por pagar → Pagado**. Un rechazo
  justificado devuelve el módulo a borrador para corregirlo y reenviarlo.
- Edición permitida solo mientras el módulo está en borrador.
- Registro manual de aprobación y carga de comprobante antes de marcar un pago
  como pagado. **La aplicación no realiza transferencias bancarias.**
- Historial de cambios con usuario y observación; alertas de mora y umbral
  configurable.
- Anulación auditada de borradores sin pago. No borra físicamente el módulo ni
  permite anular registros con pagos.
- Autenticación JWT y permisos financieros verificados también por el backend.
  `asistente_financiero` registra/corrige módulos y procesa pagos con
  comprobante; `jefe_financiero` puede hacer lo mismo y además aprobar,
  rechazar y configurar alertas. El rol `administrador` conserva acceso total.

## Tecnologías y carpetas

- **Frontend:** Angular 22, TypeScript y Angular Material (`frontend/`).
- **Backend:** Python, FastAPI, SQLAlchemy asíncrono y Pydantic (`itq_backend/`).
- **Datos/servicios locales:** PostgreSQL 16 y Redis mediante Docker Compose.
- **Procesos asíncronos:** Celery está preparado, pero las tareas de negocio aún
  están pendientes.

```text
frontend/                         Interfaz web
itq_backend/app/                  API y módulos institucionales
itq_backend/database/             SQL inicial de módulos
itq_backend/scripts/              Preparación, diagnóstico y migraciones
itq_backend/tests/                Pruebas del backend
scripts/setup.ps1                 Preparación del entorno Windows
compose.yaml                      PostgreSQL y Redis locales
```

## Preparación en Windows

Requisitos: Git, Python 3.13 con el launcher `py`, Node.js 24 LTS/npm y Docker
Desktop si se usarán los servicios locales.

Desde la raíz:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

El script crea los `.env` locales solo si faltan, prepara `.venv`, instala las
dependencias de Python y Angular y levanta PostgreSQL/Redis. Para preparar las
dependencias sin iniciar Docker:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -SkipDocker
```

Los archivos `.env` contienen configuración local y no deben subirse ni
compartirse. Usa claves y contraseñas propias, largas y distintas en cada
entorno; los valores de ejemplo son solo para desarrollo.

### Base de datos: revisar antes de ejecutar

Levantar Docker **no deja automáticamente lista la base actual de todos los
módulos**. `compose.yaml` monta `itq_backend/database/pagos_docentes/init.sql`,
que inicializa un esquema histórico (`financiera`); el backend actual usa
esquemas y migraciones versionadas en `itq_backend/scripts/`.

Antes de conectar la API a una base existente:

1. Usa una base de desarrollo o prueba dedicada y haz respaldo.
2. Compara su estructura con `itq_backend/scripts/create_schemas.sql` y
   `itq_backend/scripts/migrations/`.
3. Aplica las migraciones en orden solo después de revisar su impacto.
4. Comprueba conexión y esquemas desde `itq_backend/`:

   ```powershell
   ..\.venv\Scripts\python.exe -m scripts.check_db
   ```

No ejecutes inicializaciones o pruebas destructivas contra producción ni
asumas que un volumen existente quedó actualizado. Las instrucciones detalladas
están en [itq_backend/README.md](./itq_backend/README.md).

### Cuenta administradora local

Después de preparar los esquemas y conectar la base, desde `itq_backend/`:

```powershell
..\.venv\Scripts\python.exe -m scripts.seed_admin
```

El script solicita una contraseña nueva y no la muestra. Si `admin` ya existe,
la reemplaza; úsalo solo cuando realmente quieras crear o restablecer esa
cuenta. Para restablecer una cuenta específica, revisa el procedimiento de
[itq_backend/README.md](./itq_backend/README.md).

## Ejecutar la aplicación

Abre dos terminales desde la raíz del repositorio.

Terminal 1, API:

```powershell
.\start-backend.cmd
```

Terminal 2, interfaz:

```powershell
.\start-frontend.cmd
```

- Interfaz: <http://localhost:4200>
- API y Swagger: <http://localhost:8000/api/docs>
- Health check: <http://localhost:8000/api/v1/health>

Inicia sesión con una cuenta existente y un rol asignado en la base; no se
publican usuarios ni contraseñas de prueba en este README. En Pagos a Docentes,
registra un borrador, completa los campos requeridos y usa las acciones según
el estado y los permisos de tu rol. **Marcar pagado registra el proceso y el
comprobante; no confirma una transferencia bancaria real.**

### Rutas principales de Pagos a Docentes

La API usa `/api/v1/finance/payments` y exige token y permiso apropiado:

| Método / ruta | Función |
|---|---|
| `GET /summary`, `/alerts`, `/settings`, `/lookups` | Resumen, alertas, configuración y opciones. |
| `GET /` y `POST /` | Buscar/listar y crear módulos. |
| `GET /{id}/editable`, `PUT /{id}/editable` | Cargar y corregir un borrador. |
| `POST /{id}/ready`, `/approval`, `/rejection`, `/receipt`, `/paid` | Transiciones del flujo financiero. |
| `GET /{id}/history`, `GET /{id}/receipt` | Historial y descarga del comprobante. |
| `DELETE /{id}` | Anular un borrador sin pago; conserva historial. |

El listado normal oculta los anulados; se pueden consultar con el filtro
`estado=anulado`.

## Pruebas

Compilar la interfaz:

```powershell
Set-Location .\frontend
npm run build
```

Ejecutar las pruebas del backend desde `itq_backend/`:

```powershell
..\.venv\Scripts\python.exe -m pytest -q
```

Las pruebas de integración requieren `TEST_DATABASE_URL` apuntando a una base
PostgreSQL **desechable cuyo nombre contenga `test`**. Las fixtures recrean
esquemas completos antes de probar; no apuntes esta variable a la base de
trabajo o producción. Sin esa variable, la configuración de pytest omite las
pruebas. `.\start-pago.cmd` ejecuta las pruebas específicas de Pagos a Docentes;
no inicia la aplicación.

## Pendientes conocidos

1. Alinear la inicialización de Compose con los esquemas/migraciones actuales y
   validar el despliegue desde una base vacía y una ya existente.
2. Conectar el proveedor institucional de correo y automatizar la captura de
   aprobaciones; actualmente las aprobaciones son manuales.
3. Definir e implementar, con Finanzas, el cálculo de honorarios, horas,
   deducciones, tarifas y reglas de duplicidad. El monto actual se ingresa
   manualmente.
4. Completar permisos, relaciones con usuarios autenticados y pruebas de
   integración de Admisiones y Vacaciones.
5. Verificar los esquemas pendientes de Documentos y Graduación contra la base
   de desarrollo.
6. Completar y monitorizar las tareas Celery/Redis de correo y alertas.
7. Ejecutar la suite completa con una base aislada en CI y resolver los fallos
   conocidos fuera del flujo de Pagos antes de liberar.

La última ejecución completa registrada en la documentación anterior fue de
232 pruebas aprobadas y 4 fallidas (rutas de Admisiones y Vacaciones). Ese dato
debe confirmarse ejecutando de nuevo la suite con la base de pruebas correcta;
no es una certificación del estado actual.
