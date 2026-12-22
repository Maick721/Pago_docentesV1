from pathlib import Path

import asyncpg
import pytest
from sqlalchemy import select

from app.modules.core.models.core import Permiso, Rol, RolPermiso, UsuarioRol
from tests.soporte import TEST_DATABASE_URL, _asyncpg_dsn


PERMISOS_ESPERADOS = {
    ("asistente_financiero", "ver"),
    ("asistente_financiero", "cargar_docentes"),
    ("asistente_financiero", "cargar_modulos"),
    ("asistente_financiero", "registrar_pago"),
    ("asistente_financiero", "marcar_listo"),
    ("asistente_financiero", "marcar_pagado"),
    ("asistente_financiero", "subir_comprobante"),
    ("jefe_financiero", "ver"),
    ("jefe_financiero", "aprobar_pago"),
    ("jefe_financiero", "rechazar_pago"),
    ("jefe_financiero", "configurar_umbral_mora"),
}


async def test_catalogo_y_permisos_de_pagos(db):
    roles = set((await db.execute(select(Rol.nombre))).scalars())
    assert {"administrador", "asistente_financiero", "jefe_financiero"} <= roles

    asignaciones = (
        await db.execute(
            select(Rol.nombre, Permiso.accion)
            .join(RolPermiso, RolPermiso.id_rol == Rol.id_rol)
            .join(Permiso, Permiso.id_permiso == RolPermiso.id_permiso)
            .where(Permiso.modulo == "pagos_docentes", RolPermiso.estado == "activo")
        )
    ).all()
    assert set(asignaciones) == PERMISOS_ESPERADOS


async def test_migracion_renombra_financiero_y_preserva_asignacion(db, crear_usuario):
    rol_asistente = (
        await db.execute(select(Rol).where(Rol.nombre == "asistente_financiero"))
    ).scalar_one()
    rol_asistente.nombre = "financiero"
    await db.commit()

    usuario = await crear_usuario("financiero_legacy_test", ("financiero",))
    migration = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "migrations"
        / "006_pagos_docentes_roles.sql"
    ).read_text(encoding="utf-8")
    conn = await asyncpg.connect(_asyncpg_dsn(TEST_DATABASE_URL))
    try:
        await conn.execute(migration)
    finally:
        await conn.close()

    rol_asignado = await db.scalar(
        select(Rol.nombre)
        .join(UsuarioRol, UsuarioRol.id_rol == Rol.id_rol)
        .where(UsuarioRol.id_usuario == usuario.id_usuario, UsuarioRol.estado == "activo")
    )
    assert rol_asignado == "asistente_financiero"

    roles_activos = set(
        (
            await db.execute(select(Rol.nombre).where(Rol.estado == "activo"))
        ).scalars()
    )
    assert "financiero" not in roles_activos


async def test_migracion_consolida_asignaciones_si_existen_ambos_roles(db, crear_usuario):
    usuario = await crear_usuario(
        "financiero_duplicado_test", ("asistente_financiero",)
    )
    rol_anterior = Rol(
        nombre="financiero",
        descripcion="Rol financiero anterior",
    )
    db.add(rol_anterior)
    await db.flush()
    db.add(UsuarioRol(id_usuario=usuario.id_usuario, id_rol=rol_anterior.id_rol))
    await db.commit()

    migration = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "migrations"
        / "006_pagos_docentes_roles.sql"
    ).read_text(encoding="utf-8")
    conn = await asyncpg.connect(_asyncpg_dsn(TEST_DATABASE_URL))
    try:
        await conn.execute(migration)
    finally:
        await conn.close()

    asignaciones = (
        await db.execute(
            select(Rol.nombre, Rol.estado, UsuarioRol.estado)
            .join(UsuarioRol, UsuarioRol.id_rol == Rol.id_rol)
            .where(UsuarioRol.id_usuario == usuario.id_usuario)
            .order_by(Rol.nombre)
        )
    ).all()
    assert asignaciones == [
        ("asistente_financiero", "activo", "activo"),
        ("financiero", "inactivo", "inactivo"),
    ]
