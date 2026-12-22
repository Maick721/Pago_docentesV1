"""Trazabilidad (RF-CORE-04, RNF-03): cada escritura de core y documentos deja una fila en core.auditoria."""
import pytest
from sqlalchemy import func, select, text

from app.modules.core.models.core import Auditoria
from tests.soporte import PASSWORD, auth, filas_auditoria

IP = "10.0.0.7"


async def _ejecutar(client, h, metodo, url, json=None):
    r = await client.request(metodo, url, json=json, headers=h)
    assert r.status_code < 300, (metodo, url, r.status_code, r.text)
    return r.json() if r.content else None


async def _ultima_fila(db):
    return (await filas_auditoria(db))[-1]


async def _conteo(db):
    return await db.scalar(select(func.count()).select_from(Auditoria))


async def _comprobar(db, antes, admin, accion, tabla, id_registro):
    assert await _conteo(db) == antes + 1
    fila = await _ultima_fila(db)
    assert fila["id_usuario"] == admin.id_usuario
    assert fila["accion"] == accion
    assert fila["tabla_afectada"] == tabla
    assert fila["id_registro"] == id_registro
    assert fila["direccion_ip"] == IP
    assert fila["fecha_hora"] is not None


CATALOGOS_CORE = [
    # (ruta, tabla, pk, cuerpo de creación, cuerpo de edición)
    ("permisos", "core.permisos", "id_permiso",
     {"nombre": "reportes:ver", "modulo": "reportes", "accion": "ver"},
     {"nombre": "reportes:ver", "modulo": "reportes", "accion": "ver", "descripcion": "x"}),
    ("modulos", "core.modulos", "id_modulo", {"nombre": "Biblioteca"}, {"nombre": "Biblioteca 2"}),
    ("campus", "core.campus", "id_campus", {"codigo": "C1", "nombre": "Norte"},
     {"codigo": "C1", "nombre": "Norte 2"}),
]


@pytest.mark.parametrize("ruta,tabla,pk,crear,editar", CATALOGOS_CORE)
async def test_crud_catalogos_core_audita(client, db, admin, ruta, tabla, pk, crear, editar):
    h = auth(admin)
    antes = await _conteo(db)
    creado = await _ejecutar(client, h, "POST", f"/api/v1/core/{ruta}", crear)
    await _comprobar(db, antes, admin, "CREAR", tabla, creado[pk])

    await _ejecutar(client, h, "PUT", f"/api/v1/core/{ruta}/{creado[pk]}", editar)
    await _comprobar(db, antes + 1, admin, "EDITAR", tabla, creado[pk])

    await _ejecutar(client, h, "DELETE", f"/api/v1/core/{ruta}/{creado[pk]}")
    await _comprobar(db, antes + 2, admin, "ELIMINAR", tabla, creado[pk])


async def test_usuarios_y_roles_auditan(client, db, admin, sin_roles):
    h = auth(admin)
    antes = await _conteo(db)

    rol = await _ejecutar(client, h, "POST", "/api/v1/core/roles", {"nombre": "tesoreria"})
    await _comprobar(db, antes, admin, "CREAR", "core.roles", rol["id_rol"])
    await _ejecutar(client, h, "PUT", f"/api/v1/core/roles/{rol['id_rol']}", {"descripcion": "x"})
    await _comprobar(db, antes + 1, admin, "EDITAR", "core.roles", rol["id_rol"])

    usuario = await _ejecutar(
        client, h, "POST", "/api/v1/core/usuarios",
        {"nombre_usuario": "u_audit", "correo_institucional": "u_audit@itq.edu.ec", "contrasena": "ClaveNueva1"},
    )
    await _comprobar(db, antes + 2, admin, "CREAR", "core.usuarios", usuario["id_usuario"])

    await _ejecutar(client, h, "PUT", f"/api/v1/core/usuarios/{usuario['id_usuario']}", {"estado": "bloqueado"})
    await _comprobar(db, antes + 3, admin, "EDITAR", "core.usuarios", usuario["id_usuario"])

    asignacion = await _ejecutar(
        client, h, "POST", f"/api/v1/core/usuarios/{sin_roles.id_usuario}/roles", {"id_rol": rol["id_rol"]}
    )
    await _comprobar(db, antes + 4, admin, "ASIGNAR_ROL", "core.usuario_rol", asignacion["id_usuario_rol"])

    await _ejecutar(client, h, "DELETE", f"/api/v1/core/usuarios/{sin_roles.id_usuario}/roles/{rol['id_rol']}")
    await _comprobar(db, antes + 5, admin, "QUITAR_ROL", "core.usuario_rol", asignacion["id_usuario_rol"])

    await _ejecutar(client, h, "DELETE", f"/api/v1/core/roles/{rol['id_rol']}")
    await _comprobar(db, antes + 6, admin, "ELIMINAR", "core.roles", rol["id_rol"])

    await _ejecutar(
        client, h, "POST", f"/api/v1/core/usuarios/{admin.id_usuario}/cambiar-password",
        {"contrasena_actual": PASSWORD, "contrasena_nueva": "NuevaClave1"},
    )
    await _comprobar(db, antes + 7, admin, "CAMBIAR_PASSWORD", "core.usuarios", admin.id_usuario)


async def test_documentos_auditan(client, db, admin):
    h = auth(admin)
    antes = await _conteo(db)

    asset = await _ejecutar(
        client, h, "POST", "/api/v1/documentos/file-assets",
        {"nombre_original": "a.pdf", "nombre_almacenado": "a1.pdf", "ruta": "/tmp/a1.pdf"},
    )
    await _comprobar(db, antes, admin, "CREAR", "docs.file_assets", asset["id_file_asset"])

    doc = await _ejecutar(
        client, h, "POST", "/api/v1/documentos",
        {"titulo": "Acta", "tipo_documento": "acta", "modulo_origen": "core"},
    )
    await _comprobar(db, antes + 1, admin, "CREAR", "docs.documents", doc["id_document"])

    await _ejecutar(client, h, "PUT", f"/api/v1/documentos/{doc['id_document']}", {"titulo": "Acta 2"})
    await _comprobar(db, antes + 2, admin, "EDITAR", "docs.documents", doc["id_document"])

    await _ejecutar(client, h, "DELETE", f"/api/v1/documentos/{doc['id_document']}")
    await _comprobar(db, antes + 3, admin, "ELIMINAR", "docs.documents", doc["id_document"])

    await _ejecutar(client, h, "DELETE", f"/api/v1/documentos/file-assets/{asset['id_file_asset']}")
    await _comprobar(db, antes + 4, admin, "ELIMINAR", "docs.file_assets", asset["id_file_asset"])


async def test_si_la_auditoria_falla_no_queda_la_escritura(client, db, admin):
    """La escritura y su auditoría van en la misma transacción: si la auditoría falla, se revierte todo."""
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    await db.execute(text(
        "ALTER TABLE core.auditoria ADD CONSTRAINT bloquear_auditoria CHECK (accion <> 'CREAR')"
    ))
    await db.commit()

    transport = ASGITransport(app=app, raise_app_exceptions=False, client=(IP, 1))
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        r = await c.post("/api/v1/core/roles", json={"nombre": "fantasma"}, headers=auth(admin))
    assert r.status_code >= 400
    existe = await db.scalar(text("SELECT count(*) FROM core.roles WHERE nombre = 'fantasma'"))
    assert existe == 0
