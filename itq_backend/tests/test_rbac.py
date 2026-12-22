"""RBAC: permisos por (modulo, accion), administrador con acceso total, DENEGADO auditado."""
from fastapi.routing import APIRoute

from app.main import app
from tests.soporte import auth, filas_auditoria

# Endpoints de core/documentos sin require_permission: se protegen por
# identidad (solo el propio usuario), no por permiso.
EXCEPCIONES = {
    ("POST", "/api/v1/core/usuarios/{usuario_id}/cambiar-password"),
    ("GET", "/api/v1/core/notificaciones/mias"),
    ("PUT", "/api/v1/core/notificaciones/{notificacion_id}/leida"),
}
# Rutas cuya acción no sale del método HTTP.
ACCION_ESPECIAL = {
    "/api/v1/core/reportes/usuarios/exportar": "exportar",
    "/api/v1/core/reportes/personas/exportar": "exportar",
}
ACCION_POR_METODO = {"GET": "ver", "POST": "crear", "PUT": "editar", "DELETE": "eliminar"}


def test_todo_endpoint_core_y_documentos_exige_permiso():
    revisadas = 0
    for ruta in app.routes:
        if not isinstance(ruta, APIRoute):
            continue
        partes = ruta.path.split("/")  # ['', 'api', 'v1', '<modulo>', ...]
        modulo = partes[3] if len(partes) > 3 else None
        if modulo not in ("core", "documentos"):
            continue
        (metodo,) = ruta.methods
        if (metodo, ruta.path) in EXCEPCIONES:
            continue
        reglas = [getattr(d.call, "rbac", None) for d in ruta.dependant.dependencies]
        reglas = [r for r in reglas if r]
        accion = ACCION_ESPECIAL.get(ruta.path, ACCION_POR_METODO[metodo])
        assert reglas == [(modulo, accion)], (metodo, ruta.path, reglas)
        revisadas += 1
    assert revisadas > 70


async def test_consultor_puede_leer(client, consultor):
    assert (await client.get("/api/v1/core/usuarios", headers=auth(consultor))).status_code == 200
    assert (await client.get("/api/v1/core/roles", headers=auth(consultor))).status_code == 200
    assert (await client.get("/api/v1/documentos", headers=auth(consultor))).status_code == 200


async def test_consultor_no_puede_escribir_y_se_audita_denegado(client, db, consultor):
    r = await client.post(
        "/api/v1/core/roles", json={"nombre": "nuevo_rol"}, headers=auth(consultor)
    )
    assert r.status_code == 403
    assert r.json()["message"] == "No tiene permiso 'crear' en el módulo 'core'."

    denegados = await filas_auditoria(db, accion="DENEGADO")
    assert len(denegados) == 1
    fila = denegados[0]
    assert fila["id_usuario"] == consultor.id_usuario
    assert fila["modulo"] == "CORE"
    assert fila["tabla_afectada"] == "/api/v1/core/roles"
    assert fila["direccion_ip"] == "10.0.0.7"
    assert fila["fecha_hora"] is not None
    # La escritura denegada no ocurrió.
    assert await filas_auditoria(db, accion="CREAR") == []


async def test_usuario_sin_roles_recibe_403_en_lectura(client, sin_roles):
    for url in ("/api/v1/core/usuarios", "/api/v1/core/roles", "/api/v1/documentos"):
        assert (await client.get(url, headers=auth(sin_roles))).status_code == 403, url


async def test_rol_inactivo_no_otorga_permisos(client, db, consultor):
    from sqlalchemy import update

    from app.modules.core.models.core import Rol

    await db.execute(update(Rol).where(Rol.nombre == "consultor").values(estado="inactivo"))
    await db.commit()
    r = await client.get("/api/v1/core/usuarios", headers=auth(consultor))
    assert r.status_code == 403


async def test_administrador_tiene_acceso_total(client, admin):
    h = auth(admin)
    assert (await client.get("/api/v1/core/usuarios", headers=h)).status_code == 200
    assert (await client.get("/api/v1/documentos", headers=h)).status_code == 200
    r = await client.post("/api/v1/core/roles", json={"nombre": "auditor"}, headers=h)
    assert r.status_code == 201
    r = await client.post(
        "/api/v1/documentos",
        json={"titulo": "Acta", "tipo_documento": "acta", "modulo_origen": "core"},
        headers=h,
    )
    assert r.status_code == 201


async def test_permiso_asignado_a_rol_habilita_escritura(client, db, admin, crear_usuario):
    """Un rol nuevo con el permiso core:crear puede crear; sin él, no."""
    from sqlalchemy import select

    from app.modules.core.models.core import Permiso, Rol, RolPermiso

    editor = await crear_usuario("editor_test")
    h_admin = auth(admin)
    rol = (await client.post("/api/v1/core/roles", json={"nombre": "editor"}, headers=h_admin)).json()
    await client.post(
        f"/api/v1/core/usuarios/{editor.id_usuario}/roles", json={"id_rol": rol["id_rol"]}, headers=h_admin
    )
    body = {"nombre": "Campus", "codigo": "C1"}
    assert (await client.post("/api/v1/core/campus", json=body, headers=auth(editor))).status_code == 403

    permiso = (
        await db.execute(select(Permiso).where(Permiso.modulo == "core", Permiso.accion == "crear"))
    ).scalar_one()
    db.add(RolPermiso(id_rol=rol["id_rol"], id_permiso=permiso.id_permiso))
    await db.commit()
    assert (await client.post("/api/v1/core/campus", json=body, headers=auth(editor))).status_code == 201


ACCIONES_PAGOS = {
    ("GET", "/api/v1/finance/payments/summary"): "ver",
    ("GET", "/api/v1/finance/payments/alerts"): "ver",
    ("GET", "/api/v1/finance/payments/settings"): "ver",
    ("PUT", "/api/v1/finance/payments/settings"): "configurar_umbral_mora",
    ("GET", "/api/v1/finance/payments/lookups"): "ver",
    ("GET", "/api/v1/finance/payments"): "ver",
    ("POST", "/api/v1/finance/payments"): "cargar_modulos",
    ("GET", "/api/v1/finance/payments/{payment_id}/editable"): "ver",
    ("PUT", "/api/v1/finance/payments/{payment_id}/editable"): "cargar_modulos",
    ("POST", "/api/v1/finance/payments/{payment_id}/ready"): "marcar_listo",
    ("POST", "/api/v1/finance/payments/{payment_id}/approval"): "aprobar_pago",
    ("POST", "/api/v1/finance/payments/{payment_id}/rejection"): "rechazar_pago",
    ("POST", "/api/v1/finance/payments/{payment_id}/receipt"): "subir_comprobante",
    ("GET", "/api/v1/finance/payments/{payment_id}/receipt"): "ver",
    ("POST", "/api/v1/finance/payments/{payment_id}/paid"): "marcar_pagado",
    ("GET", "/api/v1/finance/payments/{payment_id}/history"): "ver",
}


def test_todo_endpoint_pagos_exige_permiso_esperado():
    revisadas = {}
    for ruta in app.routes:
        if not isinstance(ruta, APIRoute) or not ruta.path.startswith(
            "/api/v1/finance/payments"
        ):
            continue
        (metodo,) = ruta.methods
        reglas = [getattr(d.call, "rbac", None) for d in ruta.dependant.dependencies]
        reglas = [regla for regla in reglas if regla]
        revisadas[(metodo, ruta.path)] = reglas

    assert set(revisadas) == set(ACCIONES_PAGOS)
    for endpoint, accion in ACCIONES_PAGOS.items():
        assert revisadas[endpoint] == [("pagos_docentes", accion)], endpoint


async def test_roles_financieros_tienen_permisos_separados(
    client,
    db,
    crear_usuario,
):
    asistente = await crear_usuario(
        "asistente_pagos_test", ("asistente_financiero",)
    )
    jefe = await crear_usuario("jefe_pagos_test", ("jefe_financiero",))

    assistant_headers = auth(asistente)
    jefe_headers = auth(jefe)

    assert (
        await client.get(
            "/api/v1/finance/payments/summary", headers=assistant_headers
        )
    ).status_code == 200
    assert (
        await client.get(
            "/api/v1/finance/payments/summary", headers=jefe_headers
        )
    ).status_code == 200

    assistant_approval = await client.post(
        "/api/v1/finance/payments/1/approval",
        json={},
        headers=assistant_headers,
    )
    assert assistant_approval.status_code == 403

    assistant_ready = await client.post(
        "/api/v1/finance/payments/1/ready",
        json={"monto": "1250.10"},
        headers=assistant_headers,
    )
    assert assistant_ready.status_code == 404

    assistant_create = await client.post(
        "/api/v1/finance/payments",
        json={
            "id_docente": 1,
            "id_periodo": 1,
            "id_carrera": 1,
            "nombre_modulo": "Módulo de prueba",
            "fecha_inicio": "2026-01-01",
            "fecha_fin": "2026-01-31",
        },
        headers=assistant_headers,
    )
    assert assistant_create.status_code == 404

    jefe_approval = await client.post(
        "/api/v1/finance/payments/1/approval",
        json={},
        headers=jefe_headers,
    )
    assert jefe_approval.status_code == 404

    jefe_create = await client.post(
        "/api/v1/finance/payments",
        json={
            "id_docente": 1,
            "id_periodo": 1,
            "id_carrera": 1,
            "nombre_modulo": "Módulo de prueba",
            "fecha_inicio": "2026-01-01",
            "fecha_fin": "2026-01-31",
        },
        headers=jefe_headers,
    )
    assert jefe_create.status_code == 404

    jefe_settings = await client.put(
        "/api/v1/finance/payments/settings",
        json={"valor": 30, "unidad": "DIAS"},
        headers=jefe_headers,
    )
    assert jefe_settings.status_code == 200

    assistant_settings = await client.put(
        "/api/v1/finance/payments/settings",
        json={"valor": 45, "unidad": "DIAS"},
        headers=assistant_headers,
    )
    assert assistant_settings.status_code == 403

    assert len(await filas_auditoria(db, accion="DENEGADO")) == 2


async def test_pagos_sin_token_responde_401(client):
    response = await client.get("/api/v1/finance/payments/summary")

    assert response.status_code == 401
