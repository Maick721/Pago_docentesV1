-- Normalize legacy boolean status columns before RBAC compares them to text states.
DO $$
DECLARE
    column_type TEXT;
BEGIN
    SELECT data_type INTO column_type
    FROM information_schema.columns
    WHERE table_schema = 'core' AND table_name = 'usuarios' AND column_name = 'estado';
    IF column_type = 'boolean' THEN
        ALTER TABLE core.usuarios ALTER COLUMN estado DROP DEFAULT;
        ALTER TABLE core.usuarios
            ALTER COLUMN estado TYPE VARCHAR(20)
            USING CASE WHEN estado IS TRUE THEN 'activo' ELSE 'inactivo' END;
    END IF;
    UPDATE core.usuarios SET estado = 'inactivo' WHERE estado IS NULL;
    ALTER TABLE core.usuarios ALTER COLUMN estado SET DEFAULT 'activo';
    ALTER TABLE core.usuarios ALTER COLUMN estado SET NOT NULL;

    SELECT data_type INTO column_type
    FROM information_schema.columns
    WHERE table_schema = 'core' AND table_name = 'roles' AND column_name = 'estado';
    IF column_type = 'boolean' THEN
        ALTER TABLE core.roles ALTER COLUMN estado DROP DEFAULT;
        ALTER TABLE core.roles
            ALTER COLUMN estado TYPE VARCHAR(20)
            USING CASE WHEN estado IS FALSE THEN 'inactivo' ELSE 'activo' END;
    END IF;
    UPDATE core.roles SET estado = 'activo' WHERE estado IS NULL;
    ALTER TABLE core.roles ALTER COLUMN estado SET DEFAULT 'activo';
    ALTER TABLE core.roles ALTER COLUMN estado SET NOT NULL;

    SELECT data_type INTO column_type
    FROM information_schema.columns
    WHERE table_schema = 'core' AND table_name = 'usuario_rol' AND column_name = 'estado';
    IF column_type = 'boolean' THEN
        ALTER TABLE core.usuario_rol ALTER COLUMN estado DROP DEFAULT;
        ALTER TABLE core.usuario_rol
            ALTER COLUMN estado TYPE VARCHAR(20)
            USING CASE WHEN estado IS TRUE THEN 'activo' ELSE 'inactivo' END;
    END IF;
    UPDATE core.usuario_rol SET estado = 'inactivo' WHERE estado IS NULL;
    ALTER TABLE core.usuario_rol ALTER COLUMN estado SET DEFAULT 'activo';
    ALTER TABLE core.usuario_rol ALTER COLUMN estado SET NOT NULL;
END
$$;
