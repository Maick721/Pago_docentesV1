from pathlib import Path

import asyncpg

from tests.soporte import TEST_DATABASE_URL


async def test_legacy_boolean_statuses_normalize_without_granting_access(
    crear_usuario,
):
    active_user = await crear_usuario("legacy_active_test")
    null_user = await crear_usuario("legacy_null_test")
    assigned_user = await crear_usuario(
        "legacy_assignment_test", ("consultor",)
    )
    connection_string = TEST_DATABASE_URL.replace(
        "postgresql+asyncpg://", "postgresql://", 1
    )
    migration = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "migrations"
        / "000a_core_legacy_status_compat.sql"
    ).read_text(encoding="utf-8")

    conn = await asyncpg.connect(connection_string)
    try:
        await conn.execute(
            """
            ALTER TABLE core.usuarios ALTER COLUMN estado DROP DEFAULT;
            ALTER TABLE core.usuarios ALTER COLUMN estado DROP NOT NULL;
            ALTER TABLE core.usuarios ALTER COLUMN estado TYPE BOOLEAN
                USING estado = 'activo';
            ALTER TABLE core.roles ALTER COLUMN estado DROP DEFAULT;
            ALTER TABLE core.roles ALTER COLUMN estado DROP NOT NULL;
            ALTER TABLE core.roles ALTER COLUMN estado TYPE BOOLEAN
                USING estado = 'activo';
            ALTER TABLE core.usuario_rol ALTER COLUMN estado DROP DEFAULT;
            ALTER TABLE core.usuario_rol ALTER COLUMN estado DROP NOT NULL;
            ALTER TABLE core.usuario_rol ALTER COLUMN estado TYPE BOOLEAN
                USING estado = 'activo';
            """
        )
        await conn.execute(
            "UPDATE core.usuarios SET estado = NULL WHERE id_usuario = $1",
            null_user.id_usuario,
        )
        await conn.execute(
            "UPDATE core.roles SET estado = NULL WHERE nombre = 'consultor'"
        )
        await conn.execute(
            "UPDATE core.roles SET estado = FALSE WHERE nombre = 'validador'"
        )
        await conn.execute(
            "UPDATE core.usuario_rol SET estado = NULL WHERE id_usuario = $1",
            assigned_user.id_usuario,
        )
        await conn.execute(migration)
        await conn.execute(migration)

        user_states = await conn.fetch(
            """
            SELECT id_usuario, estado
            FROM core.usuarios
            WHERE id_usuario = ANY($1::BIGINT[])
            """,
            [active_user.id_usuario, null_user.id_usuario],
        )
        user_states_by_id = {
            row["id_usuario"]: row["estado"] for row in user_states
        }
        role_states = await conn.fetch(
            """
            SELECT nombre, estado
            FROM core.roles
            WHERE nombre IN ('consultor', 'validador')
            """
        )
        role_states_by_name = {
            row["nombre"]: row["estado"] for row in role_states
        }
        assignment_state = await conn.fetchval(
            """
            SELECT estado
            FROM core.usuario_rol
            WHERE id_usuario = $1
            """,
            assigned_user.id_usuario,
        )
    finally:
        await conn.close()

    assert user_states_by_id[active_user.id_usuario] == "activo"
    assert user_states_by_id[null_user.id_usuario] == "inactivo"
    assert role_states_by_name == {
        "consultor": "activo",
        "validador": "inactivo",
    }
    assert assignment_state == "inactivo"
