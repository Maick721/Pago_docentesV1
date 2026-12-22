-- 001: RBAC (RF-CORE-02, RNF-01). Permiso = (modulo, accion); rol_permiso asigna permisos a roles.
-- Idempotente. Se aplica después de create_schemas.sql.

-- RBAC: un permiso es el par (modulo, accion), p. ej. ('core', 'ver').
ALTER TABLE core.permisos ADD COLUMN IF NOT EXISTS modulo VARCHAR(100);
CREATE UNIQUE INDEX IF NOT EXISTS uq_permisos_modulo_accion ON core.permisos(modulo, accion);

-- ROL-PERMISO (asignación M:N de permisos a roles)
CREATE TABLE IF NOT EXISTS core.rol_permiso (
    id_rol_permiso  BIGSERIAL PRIMARY KEY,
    id_rol          BIGINT NOT NULL REFERENCES core.roles(id_rol) ON DELETE CASCADE,
    id_permiso      BIGINT NOT NULL REFERENCES core.permisos(id_permiso) ON DELETE CASCADE,
    estado          VARCHAR(20) NOT NULL DEFAULT 'activo',
    UNIQUE (id_rol, id_permiso)
);


-- Catálogo de permisos RBAC: {core, documentos} × {ver, crear, editar, eliminar}
INSERT INTO core.permisos (nombre, descripcion, modulo, accion, estado)
SELECT m || ':' || a, 'Permiso ' || a || ' en el módulo ' || m, m, a, TRUE
FROM unnest(ARRAY['core', 'documentos']) AS m,
     unnest(ARRAY['ver', 'crear', 'editar', 'eliminar']) AS a
ON CONFLICT (modulo, accion) DO NOTHING;

-- El rol consultor tiene solo lectura en core y documentos.
-- (administrador no necesita filas: pasa siempre el chequeo de permisos.)
INSERT INTO core.rol_permiso (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM core.roles r
JOIN core.permisos p ON p.accion = 'ver' AND p.modulo IN ('core', 'documentos')
WHERE r.nombre = 'consultor'
ON CONFLICT (id_rol, id_permiso) DO NOTHING;
