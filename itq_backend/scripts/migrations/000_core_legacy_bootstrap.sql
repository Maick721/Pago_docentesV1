-- Compatibilidad para bases existentes que aún no tienen las tablas base de docs.
-- No crea usuarios ni modifica registros existentes; se ejecuta antes de 001-004.

CREATE SCHEMA IF NOT EXISTS docs;

CREATE TABLE IF NOT EXISTS docs.file_assets (
    id_file_asset BIGSERIAL PRIMARY KEY,
    nombre_original VARCHAR(500) NOT NULL,
    nombre_almacenado VARCHAR(500) NOT NULL UNIQUE,
    ruta TEXT NOT NULL,
    mime_type VARCHAR(150),
    tamano_bytes BIGINT,
    checksum_sha256 VARCHAR(64),
    fecha_subida TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    subido_por BIGINT,
    activo BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS docs.documents (
    id_document BIGSERIAL PRIMARY KEY,
    titulo VARCHAR(500) NOT NULL,
    descripcion TEXT,
    tipo_documento VARCHAR(100) NOT NULL,
    modulo_origen VARCHAR(100) NOT NULL,
    id_entidad_origen BIGINT,
    estado VARCHAR(50) NOT NULL DEFAULT 'borrador',
    fecha_creacion TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    creado_por BIGINT,
    fecha_actualizacion TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS docs.document_versions (
    id_version BIGSERIAL PRIMARY KEY,
    id_document BIGINT NOT NULL
        REFERENCES docs.documents(id_document) ON DELETE CASCADE,
    id_file_asset BIGINT NOT NULL
        REFERENCES docs.file_assets(id_file_asset) ON DELETE RESTRICT,
    numero_version INTEGER NOT NULL DEFAULT 1,
    comentario TEXT,
    es_version_actual BOOLEAN NOT NULL DEFAULT TRUE,
    fecha_version TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    creado_por BIGINT
);

CREATE TABLE IF NOT EXISTS docs.document_reviews (
    id_review BIGSERIAL PRIMARY KEY,
    id_document BIGINT NOT NULL
        REFERENCES docs.documents(id_document) ON DELETE CASCADE,
    id_revisor BIGINT NOT NULL,
    etapa VARCHAR(100) NOT NULL,
    resultado VARCHAR(50) NOT NULL,
    comentario TEXT,
    fecha_revision TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO core.roles (nombre, descripcion)
SELECT seed.nombre, seed.descripcion
FROM (VALUES
    ('administrador', 'Acceso total al sistema ITQ Conecta'),
    ('coordinador', 'Coordinador de eventos de graduación'),
    ('validador', 'Personal de validación de acceso en ceremonia'),
    ('consultor', 'Acceso de solo lectura')
) AS seed(nombre, descripcion)
WHERE NOT EXISTS (
    SELECT 1 FROM core.roles existing WHERE existing.nombre = seed.nombre
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_roles_nombre_legacy
    ON core.roles(nombre);
