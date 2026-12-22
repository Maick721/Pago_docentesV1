# Pruebas de Pagos a Docentes

## Pruebas automatizadas

Desde `itq_backend/`, ejecuta las pruebas del módulo con:

```powershell
..\.venv\Scripts\python.exe -m pytest tests\pagos_docentes -q
```

Las pruebas de flujo y permisos necesitan una base PostgreSQL desechable
indicada por `TEST_DATABASE_URL`. Su nombre debe contener `test`; las fixtures
eliminan y recrean los esquemas `core`, `docs`, `graduacion` y
`pagos_docentes`. **Nunca uses la base de desarrollo compartida ni producción.**
Sin esa variable, pytest omite la colección de pruebas según `pytest.ini`.

Ejemplo de configuración para una base local aislada (reemplaza los
marcadores con los datos de tu entorno; no guardes credenciales en el
repositorio):

```powershell
$env:TEST_DATABASE_URL = "postgresql+asyncpg://<usuario>:<contraseña>@localhost:5433/itq_conecta_test"
```

Cobertura funcional de los archivos:

- `test_pagos_docentes_schemas.py`: validación de contratos, referencias,
  estados iniciales, fechas, importes y configuración.
- `test_payment_amount_contract.py`: precisión decimal y contrato HTTP del
  monto.
- `test_payment_workflow.py`: ciclo completo de borrador, envío, rechazo con
  motivo, edición, reenvío, aprobación, comprobante, pago e historial. También
  comprueba que solo se pueda anular un borrador sin pago y que el anulado
  conserve historial.
- `test_receipt_file_types.py`: tipos y límites de archivos adjuntos.

Para toda la suite:

```powershell
..\.venv\Scripts\python.exe -m pytest -q
```

`.\start-pago.cmd`, desde la raíz del repositorio, ejecuta únicamente las
pruebas de este módulo; no inicia la API.

## Smoke tests con Postman

Importa:

- `postman/PagoDocentes.postman_collection.json`
- `postman/PagoDocentes.local.postman_environment.json`

La colección requiere un JWT. Obtén uno con `POST /api/v1/auth/login` usando
`{"nombre_usuario":"...","contrasena":"..."}` y copia `access_token` en la
variable secreta `accessToken` del entorno local. No guardes usuarios,
contraseñas ni tokens en la colección exportada. Para el POST negativo de
validación usa una cuenta administradora o con permiso
`pagos_docentes:cargar_modulos`.

La colección hace consultas de lectura, prueba el rechazo de token inválido y
envía un alta incompleta que debe responder 422 sin insertar datos. No ejecuta
altas ni transiciones correctas de pago; esas escrituras se cubren en la suite
automatizada sobre la base desechable.

## Reglas del flujo cubiertas

- El alta inicia en `borrador`; solo se edita mientras permanece en ese estado.
- Marcar listo requiere monto positivo. Aprobar y rechazar requieren
  `pagos_docentes:aprobar_pago` y `pagos_docentes:rechazar_pago`,
  respectivamente.
- El rechazo requiere motivo, devuelve el módulo a borrador y deja el motivo
  en el historial.
- Marcar pagado requiere aprobación vigente y comprobante válido. Esta acción
  registra información; no realiza una transferencia bancaria.
- `DELETE /api/v1/finance/payments/{id}` anula solo borradores sin pago
  asociado, conserva el historial y requiere
  `pagos_docentes:cargar_modulos`. No es un borrado físico.
- Las rutas requieren JWT. Un token faltante o inválido responde 401; un usuario
  sin el permiso requerido responde 403.

## Límites funcionales pendientes

- Integrar el proveedor institucional de correo para capturar aprobaciones.
- Definir con Finanzas el cálculo de honorarios, tarifas, horas y deducciones;
  el monto se ingresa manualmente.
- No hay transferencia bancaria ni conciliación automática.
- Ejecutar las pruebas en CI con PostgreSQL desechable y conservar el reporte de
  cada ejecución.

Los datos de demostración que se hayan creado en una base local no forman parte
de estas pruebas ni se incluyen en el repositorio.
