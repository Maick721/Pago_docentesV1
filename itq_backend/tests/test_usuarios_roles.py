"""Gestión de usuarios y roles (RF-CORE-02)."""
from sqlalchemy import select

from app.core.security import verify_password
from app.modules.core.models.core import Rol, Usuario
from tests.soporte import PASSWORD, auth


async def _id_rol(db, nombre: str) -> int:
    return (await db.execute(select(Rol.id_rol).where(Rol.nombre == nombre))).scalar_one()


async def test_crear_usuario_no_expone_hash(client, db, admin):
    id_consultor = await _id_rol(db, "consultor")
    r = await client.post(
        "/api/v1/core/usuarios",
        json={
            "nombre_usuario": "nuevo",
            "correo_institucional": "nuevo@itq.edu.ec",
            "contrasena": "ClaveNueva1",
            "roles": [id_consultor],
        },
        headers=auth(admin),
    )
    assert r.status_code == 201, r.text
    assert "contrasena" not in r.text and "hash" not in r.text and "$2b$" not in r.text
    body = r.json()
    assert [a["rol"]["nombre"] for a in body["roles"]] == ["consultor"]

    guardado = (
        await db.execute(select(Usuario).where(Usuario.id_usuario == body["id_usuario"]))
    ).scalar_one()
    assert guardado.contrasena_hash.startswith("$2b$")
    assert verify_password("ClaveNueva1", guardado.contrasena_hash)

    login = await client.post(
        "/api/v1/auth/login", json={"nombre_usuario": "nuevo", "contrasena": "ClaveNueva1"}
    )
    assert login.status_code == 200


async def test_crear_usuario_duplicado_da_409(client, admin):
    body = {"nombre_usuario": "admin_test", "correo_institucional": "otro@itq.edu.ec", "contrasena": "ClaveNueva1"}
    r = await client.post("/api/v1/core/usuarios", json=body, headers=auth(admin))
    assert r.status_code == 409


async def test_crear_usuario_con_rol_inexistente_da_400(client, admin):
    body = {"nombre_usuario": "x_user", "correo_institucional": "x@itq.edu.ec",
            "contrasena": "ClaveNueva1", "roles": [9999]}
    r = await client.post("/api/v1/core/usuarios", json=body, headers=auth(admin))
    assert r.status_code == 400


async def test_editar_usuario_no_permite_cambiar_password(client, admin, sin_roles):
    r = await client.put(
        f"/api/v1/core/usuarios/{sin_roles.id_usuario}",
        json={"contrasena": "OtraClave99"},
        headers=auth(admin),
    )
    assert r.status_code == 422


async def test_editar_usuario_datos_estado_y_roles(client, db, admin, consultor):
    id_coord = await _id_rol(db, "coordinador")
    r = await client.put(
        f"/api/v1/core/usuarios/{consultor.id_usuario}",
        json={"estado": "inactivo", "roles": [id_coord]},
        headers=auth(admin),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["estado"] == "inactivo"
    activos = {a["rol"]["nombre"] for a in body["roles"] if a["estado"] == "activo"}
    assert activos == {"coordinador"}


async def test_cambiar_password_propia(client, consultor):
    url = f"/api/v1/core/usuarios/{consultor.id_usuario}/cambiar-password"
    mala = await client.post(
        url, json={"contrasena_actual": "incorrecta", "contrasena_nueva": "NuevaClave1"}, headers=auth(consultor)
    )
    assert mala.status_code == 400
    ok = await client.post(
        url, json={"contrasena_actual": PASSWORD, "contrasena_nueva": "NuevaClave1"}, headers=auth(consultor)
    )
    assert ok.status_code == 204
    login = await client.post(
        "/api/v1/auth/login", json={"nombre_usuario": "consultor_test", "contrasena": "NuevaClave1"}
    )
    assert login.status_code == 200


async def test_no_puede_cambiar_password_ajena(client, admin, consultor):
    r = await client.post(
        f"/api/v1/core/usuarios/{admin.id_usuario}/cambiar-password",
        json={"contrasena_actual": PASSWORD, "contrasena_nueva": "NuevaClave1"},
        headers=auth(consultor),
    )
    assert r.status_code == 403


async def test_crud_roles_y_baja_logica(client, admin):
    h = auth(admin)
    creado = await client.post("/api/v1/core/roles", json={"nombre": "secretaria"}, headers=h)
    assert creado.status_code == 201
    rol_id = creado.json()["id_rol"]
    assert (await client.get(f"/api/v1/core/roles/{rol_id}", headers=h)).json()["nombre"] == "secretaria"
    editado = await client.put(f"/api/v1/core/roles/{rol_id}", json={"descripcion": "Secretaría"}, headers=h)
    assert editado.json()["descripcion"] == "Secretaría"
    assert (await client.delete(f"/api/v1/core/roles/{rol_id}", headers=h)).status_code == 204
    assert (await client.get(f"/api/v1/core/roles/{rol_id}", headers=h)).json()["estado"] == "inactivo"
    duplicado = await client.post("/api/v1/core/roles", json={"nombre": "consultor"}, headers=h)
    assert duplicado.status_code == 409


async def test_rol_administrador_no_se_puede_desactivar(client, db, admin):
    id_admin = await _id_rol(db, "administrador")
    r = await client.delete(f"/api/v1/core/roles/{id_admin}", headers=auth(admin))
    assert r.status_code == 400


async def test_asignar_y_quitar_rol(client, db, admin, sin_roles):
    h = auth(admin)
    id_consultor = await _id_rol(db, "consultor")
    base = f"/api/v1/core/usuarios/{sin_roles.id_usuario}/roles"

    r = await client.post(base, json={"id_rol": id_consultor}, headers=h)
    assert r.status_code == 201
    assert r.json()["rol"]["nombre"] == "consultor"
    assert (await client.post(base, json={"id_rol": id_consultor}, headers=h)).status_code == 409
    # Con el rol asignado, el usuario ya puede leer.
    assert (await client.get("/api/v1/core/roles", headers=auth(sin_roles))).status_code == 200

    assert (await client.delete(f"{base}/{id_consultor}", headers=h)).status_code == 204
    assert (await client.delete(f"{base}/{id_consultor}", headers=h)).status_code == 404
    assert (await client.get("/api/v1/core/roles", headers=auth(sin_roles))).status_code == 403
    # Reasignar reactiva la asignación existente.
    assert (await client.post(base, json={"id_rol": id_consultor}, headers=h)).status_code == 201
