# Migraciones SQL versionadas

`scripts/create_schemas.sql` crea la base inicial. Cada cambio posterior va en un archivo `NNN_descripcion.sql` de esta carpeta. Las migraciones se aplican en orden numérico; se probaron dos veces sobre bases desechables para verificar que puedan repetirse.

`000_core_legacy_bootstrap.sql` agrega las tablas base de documentos que faltan en instalaciones antiguas y crea los roles del sistema sin crear un usuario predeterminado.

`006_pagos_docentes_roles.sql` registra los roles `asistente_financiero` y `jefe_financiero`, migra las asignaciones del rol legado `financiero` a `asistente_financiero` y configura sus permisos. No asigna roles a usuarios que no tuvieran el rol legado. La API requiere JWT y aplica permisos RBAC.

`007_pagos_docentes_comprobantes.sql` vincula cada pago con metadatos del archivo en `docs.file_assets`. Los binarios se guardan en `PAYMENT_RECEIPT_DIR`, fuera de PostgreSQL.

## Esquema histórico `financiera`

La secuencia actual crea el esquema operativo normalizado `pagos_docentes`, pero
no copia los registros históricos de `financiera.pagos_docentes`,
`financiera.historial_pagos_docentes` ni `financiera.configuracion_pagos`.
Aplicar las migraciones no elimina esas tablas ni sus datos; sin embargo, la
aplicación actual no consulta ese esquema legado. Antes de retirar o dejar de
respaldar una base antigua, se necesita una migración de datos planificada que
relacione los registros con empleados, períodos y carreras del esquema actual.

```bash
for f in scripts/migrations/0*.sql; do psql -U postgres -d itq_db -v ON_ERROR_STOP=1 -f "$f"; done
```
