-- 002: Baja lógica de documentos (RNF-13) y observaciones de documentos (RF-CORE-07).
-- Idempotente.

ALTER TABLE docs.documents ADD COLUMN IF NOT EXISTS activo BOOLEAN NOT NULL DEFAULT TRUE;
CREATE INDEX IF NOT EXISTS idx_documents_activo ON docs.documents(activo);

-- ON DELETE RESTRICT: el historial de observaciones no se pierde por borrados.
CREATE TABLE IF NOT EXISTS docs.document_observations (
    id_observation  BIGSERIAL PRIMARY KEY,
    id_document     BIGINT NOT NULL REFERENCES docs.documents(id_document) ON DELETE RESTRICT,
    id_version      BIGINT REFERENCES docs.document_versions(id_version) ON DELETE RESTRICT,
    id_revisor      BIGINT NOT NULL REFERENCES core.usuarios(id_usuario) ON DELETE RESTRICT,
    texto           TEXT NOT NULL,
    estado          VARCHAR(20) NOT NULL DEFAULT 'abierta'
                    CONSTRAINT ck_observation_estado CHECK (estado IN ('abierta', 'resuelta')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at     TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_observations_document ON docs.document_observations(id_document);
