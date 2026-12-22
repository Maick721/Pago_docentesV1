-- 006: roles y permisos del módulo Pagos a Docentes.

DO $$
DECLARE
    id_financiero BIGINT;
    id_asistente BIGINT;
BEGIN
    SELECT id_rol INTO id_financiero
    FROM core.roles
    WHERE nombre = 'financiero';

    SELECT id_rol INTO id_asistente
    FROM core.roles
    WHERE nombre = 'asistente_financiero';

    IF id_financiero IS NOT NULL AND id_asistente IS NULL THEN
        UPDATE core.roles
        SET nombre = 'asistente_financiero',
            descripcion = 'Carga docentes y módulos, registra pagos y gestiona su pago y comprobante.'
        WHERE id_rol = id_financiero;
    ELSIF id_financiero IS NOT NULL AND id_asistente IS NOT NULL THEN
        WITH asignaciones_anteriores AS (
            SELECT id_usuario, bool_or(estado = 'activo') AS activa,
                   min(fecha_asignacion) AS fecha_asignacion
            FROM core.usuario_rol
            WHERE id_rol = id_financiero
            GROUP BY id_usuario
        )
        UPDATE core.usuario_rol existente
        SET estado = CASE WHEN anteriores.activa THEN 'activo' ELSE existente.estado END
        FROM asignaciones_anteriores anteriores
        WHERE existente.id_rol = id_asistente
          AND existente.id_usuario = anteriores.id_usuario;

        INSERT INTO core.usuario_rol (id_usuario, id_rol, fecha_asignacion, estado)
        SELECT anteriores.id_usuario, id_asistente, anteriores.fecha_asignacion,
               CASE WHEN anteriores.activa THEN 'activo' ELSE 'inactivo' END
        FROM (
            SELECT id_usuario, bool_or(estado = 'activo') AS activa,
                   min(fecha_asignacion) AS fecha_asignacion
            FROM core.usuario_rol
            WHERE id_rol = id_financiero
            GROUP BY id_usuario
        ) anteriores
        WHERE NOT EXISTS (
            SELECT 1
            FROM core.usuario_rol existente
            WHERE existente.id_rol = id_asistente
              AND existente.id_usuario = anteriores.id_usuario
        );

        UPDATE core.usuario_rol
        SET estado = 'inactivo'
        WHERE id_rol = id_financiero;

        UPDATE core.roles
        SET estado = 'inactivo',
            descripcion = 'Rol financiero reemplazado por asistente_financiero.'
        WHERE id_rol = id_financiero;
    END IF;
END
$$;

INSERT INTO core.roles (nombre, descripcion)
VALUES
    ('asistente_financiero', 'Carga docentes y módulos, registra pagos y gestiona su pago y comprobante.'),
    ('jefe_financiero', 'Gestiona pagos, aprueba o rechaza y configura el umbral de mora.')
ON CONFLICT (nombre) DO UPDATE
SET descripcion = EXCLUDED.descripcion;

INSERT INTO core.permisos (nombre, descripcion, modulo, accion, estado)
VALUES
    ('pagos_docentes:ver', 'Consultar información de Pagos a Docentes', 'pagos_docentes', 'ver', TRUE),
    ('pagos_docentes:cargar_docentes', 'Cargar docentes para Pagos a Docentes', 'pagos_docentes', 'cargar_docentes', TRUE),
    ('pagos_docentes:cargar_modulos', 'Cargar módulos para Pagos a Docentes', 'pagos_docentes', 'cargar_modulos', TRUE),
    ('pagos_docentes:registrar_pago', 'Registrar pagos a docentes', 'pagos_docentes', 'registrar_pago', TRUE),
    ('pagos_docentes:marcar_listo', 'Marcar pagos listos para revisión', 'pagos_docentes', 'marcar_listo', TRUE),
    ('pagos_docentes:marcar_pagado', 'Marcar pagos aprobados como pagados', 'pagos_docentes', 'marcar_pagado', TRUE),
    ('pagos_docentes:subir_comprobante', 'Subir comprobantes de pago', 'pagos_docentes', 'subir_comprobante', TRUE),
    ('pagos_docentes:aprobar_pago', 'Aprobar pagos de docentes', 'pagos_docentes', 'aprobar_pago', TRUE),
    ('pagos_docentes:rechazar_pago', 'Rechazar pagos de docentes', 'pagos_docentes', 'rechazar_pago', TRUE),
    ('pagos_docentes:configurar_umbral_mora', 'Configurar el umbral de mora', 'pagos_docentes', 'configurar_umbral_mora', TRUE)
ON CONFLICT (modulo, accion) DO UPDATE
SET nombre = EXCLUDED.nombre,
    descripcion = EXCLUDED.descripcion;

DELETE FROM core.rol_permiso asignacion
USING core.roles rol, core.permisos permiso
WHERE asignacion.id_rol = rol.id_rol
  AND asignacion.id_permiso = permiso.id_permiso
  AND rol.nombre IN ('asistente_financiero', 'jefe_financiero')
  AND permiso.modulo = 'pagos_docentes'
  AND NOT (
      (rol.nombre = 'asistente_financiero' AND permiso.accion IN (
          'ver', 'cargar_docentes', 'cargar_modulos', 'registrar_pago',
          'marcar_listo', 'marcar_pagado', 'subir_comprobante'
      ))
      OR
      (rol.nombre = 'jefe_financiero' AND permiso.accion IN (
          'ver', 'cargar_docentes', 'cargar_modulos', 'registrar_pago',
          'marcar_listo', 'marcar_pagado', 'subir_comprobante',
          'aprobar_pago', 'rechazar_pago', 'configurar_umbral_mora'
      ))
  );

INSERT INTO core.rol_permiso (id_rol, id_permiso)
SELECT rol.id_rol, permiso.id_permiso
FROM (VALUES
    ('asistente_financiero', 'ver'),
    ('asistente_financiero', 'cargar_docentes'),
    ('asistente_financiero', 'cargar_modulos'),
    ('asistente_financiero', 'registrar_pago'),
    ('asistente_financiero', 'marcar_listo'),
    ('asistente_financiero', 'marcar_pagado'),
    ('asistente_financiero', 'subir_comprobante'),
    ('jefe_financiero', 'ver'),
    ('jefe_financiero', 'cargar_docentes'),
    ('jefe_financiero', 'cargar_modulos'),
    ('jefe_financiero', 'registrar_pago'),
    ('jefe_financiero', 'marcar_listo'),
    ('jefe_financiero', 'marcar_pagado'),
    ('jefe_financiero', 'subir_comprobante'),
    ('jefe_financiero', 'aprobar_pago'),
    ('jefe_financiero', 'rechazar_pago'),
    ('jefe_financiero', 'configurar_umbral_mora')
) AS concesion(nombre_rol, accion)
JOIN core.roles rol ON rol.nombre = concesion.nombre_rol
JOIN core.permisos permiso
  ON permiso.modulo = 'pagos_docentes'
 AND permiso.accion = concesion.accion
ON CONFLICT (id_rol, id_permiso) DO UPDATE
SET estado = 'activo';
