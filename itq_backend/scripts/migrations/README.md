# Migraciones SQL versionadas

`scripts/create_schemas.sql` es la base inicial y ya no recibe cambios. Cada cambio posterior va en un archivo `NNN_descripcion.sql` de esta carpeta. Todos son idempotentes y se aplican en orden numérico. `000_core_legacy_bootstrap.sql` agrega las tablas base de documentos que faltan en instalaciones antiguas y crea los roles de sistema sin crear un usuario predeterminado:

`006_pagos_docentes_roles.sql` registra los roles `asistente_financiero` y `jefe_financiero`, renombra o reemplaza de forma segura el rol legado `financiero`, y prepara sus permisos de Pagos a Docentes. No asigna roles a usuarios ni protege las rutas; la autenticación sigue pendiente.

`007_pagos_docentes_comprobantes.sql` vincula cada pago con metadatos del archivo en `docs.file_assets`. Los binarios se guardan en `PAYMENT_RECEIPT_DIR`, fuera de PostgreSQL.

```bash
for f in scripts/migrations/0*.sql; do psql -U postgres -d itq_db -v ON_ERROR_STOP=1 -f "$f"; done
```
