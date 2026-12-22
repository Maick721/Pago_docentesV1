-- 004: Notificaciones internas (RF-CORE-06) y permiso de exportación (RF-CORE-08).
-- Idempotente.

CREATE TABLE IF NOT EXISTS core.notificaciones (
    id_notificacion BIGSERIAL PRIMARY KEY,
    id_destinatario BIGINT NOT NULL REFERENCES core.usuarios(id_usuario) ON DELETE CASCADE,
    tipo            VARCHAR(50) NOT NULL,
    mensaje         TEXT NOT NULL,
    leida           BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_notificaciones_destinatario
    ON core.notificaciones(id_destinatario, leida);

-- Exportar datos personales en bloque es una acción aparte de "ver".
-- No se asigna a ningún rol: solo administrador exporta hasta que se asigne.
INSERT INTO core.permisos (nombre, descripcion, modulo, accion, estado)
VALUES ('core:exportar', 'Exportar reportes (CSV/XLSX) del módulo core', 'core', 'exportar', TRUE)
ON CONFLICT (modulo, accion) DO NOTHING;
