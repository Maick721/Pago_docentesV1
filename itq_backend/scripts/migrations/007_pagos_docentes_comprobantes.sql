-- 007: asociación de un comprobante físico con cada pago.
-- Los binarios se almacenan fuera de PostgreSQL; docs.file_assets conserva sus metadatos.

ALTER TABLE pagos_docentes.pagos
    ADD COLUMN IF NOT EXISTS id_comprobante_file BIGINT;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'pagos_id_comprobante_file_fkey'
          AND conrelid = 'pagos_docentes.pagos'::regclass
    ) THEN
        ALTER TABLE pagos_docentes.pagos
            ADD CONSTRAINT pagos_id_comprobante_file_fkey
            FOREIGN KEY (id_comprobante_file)
            REFERENCES docs.file_assets(id_file_asset)
            ON DELETE SET NULL;
    END IF;
END
$$;

CREATE UNIQUE INDEX IF NOT EXISTS uq_pagos_comprobante_file
    ON pagos_docentes.pagos(id_comprobante_file)
    WHERE id_comprobante_file IS NOT NULL;
