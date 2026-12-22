-- 003: Índices para la búsqueda parcial (ILIKE '%q%') de /core/buscar (RF-CORE-03).
-- Un índice B-tree no sirve para ILIKE con comodín inicial; se usan índices trigram (pg_trgm).
-- Idempotente. Requiere permiso para crear la extensión (incluida en PostgreSQL contrib).

CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE INDEX IF NOT EXISTS idx_personas_cedula_trgm    ON core.personas USING gin (cedula gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_personas_nombres_trgm   ON core.personas USING gin (nombres gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_personas_apellidos_trgm ON core.personas USING gin (apellidos gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_personas_correo_trgm    ON core.personas USING gin (correo gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_usuarios_nombre_trgm    ON core.usuarios USING gin (nombre_usuario gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_usuarios_correo_trgm    ON core.usuarios USING gin (correo_institucional gin_trgm_ops);
