"""Gestión documental (RF-CORE-07, RNF-13): baja lógica, versiones conservadas, observaciones."""
from sqlalchemy import text

from tests.soporte import auth, filas_auditoria


_contador = iter(range(1, 10_000))


async def _crear_doc_con_versiones(client, h):
    n = next(_contador)
    asset = (await client.post(
        "/api/v1/documentos/file-assets",
        json={"nombre_original": "a.pdf", "nombre_almacenado": f"a{n}.pdf", "ruta": f"/x/a{n}.pdf"},
        headers=h,
    )).json()
    doc = (await client.post(
        "/api/v1/documentos",
        json={"titulo": "Acta", "tipo_documento": "acta", "modulo_origen": "core"},
        headers=h,
    )).json()
    versiones = []
    for n in (1, 2):
        r = await client.post(
            f"/api/v1/documentos/{doc['id_document']}/versiones",
            json={"id_file_asset": asset["id_file_asset"], "numero_version": n},
            headers=h,
        )
        assert r.status_code == 201, r.text
        versiones.append(r.json())
    return doc, versiones


async def test_baja_logica_no_borra_documento_ni_versiones(client, db, admin):
    h = auth(admin)
    doc, _ = await _crear_doc_con_versiones(client, h)
    doc_id = doc["id_document"]

    assert (await client.delete(f"/api/v1/documentos/{doc_id}", headers=h)).status_code == 204

    fila = (await db.execute(text(
        "SELECT activo FROM docs.documents WHERE id_document = :id"), {"id": doc_id})).one()
    assert fila.activo is False
    n_versiones = await db.scalar(text(
        "SELECT count(*) FROM docs.document_versions WHERE id_document = :id"), {"id": doc_id})
    assert n_versiones == 2

    # Excluido por defecto; visible con el filtro; el detalle sigue disponible.
    ids = [d["id_document"] for d in (await client.get("/api/v1/documentos", headers=h)).json()]
    assert doc_id not in ids
    ids = [d["id_document"] for d in (await client.get(
        "/api/v1/documentos", params={"incluir_inactivos": True}, headers=h)).json()]
    assert doc_id in ids
    detalle = await client.get(f"/api/v1/documentos/{doc_id}", headers=h)
    assert detalle.status_code == 200 and detalle.json()["activo"] is False

    # Un documento dado de baja no admite cambios ni una segunda baja.
    assert (await client.put(f"/api/v1/documentos/{doc_id}", json={"titulo": "x"}, headers=h)).status_code == 409
    assert (await client.delete(f"/api/v1/documentos/{doc_id}", headers=h)).status_code == 409


async def test_version_nueva_solo_cambia_la_marca_actual(client, admin):
    h = auth(admin)
    doc, _ = await _crear_doc_con_versiones(client, h)
    versiones = (await client.get(f"/api/v1/documentos/{doc['id_document']}/versiones", headers=h)).json()
    assert len(versiones) == 2
    assert [v["es_version_actual"] for v in versiones] == [True, False]  # orden desc por número


async def test_crear_y_resolver_observacion(client, db, admin):
    h = auth(admin)
    doc, versiones = await _crear_doc_con_versiones(client, h)
    base = f"/api/v1/documentos/{doc['id_document']}/observaciones"

    r = await client.post(base, json={"texto": "Falta firma", "id_version": versiones[0]["id_version"]}, headers=h)
    assert r.status_code == 201, r.text
    obs = r.json()
    assert obs["estado"] == "abierta" and obs["id_revisor"] == admin.id_usuario and obs["resolved_at"] is None

    abiertas = (await client.get(base, params={"estado": "abierta"}, headers=h)).json()
    assert [o["id_observation"] for o in abiertas] == [obs["id_observation"]]

    r = await client.put(f"{base}/{obs['id_observation']}/resolver", headers=h)
    assert r.status_code == 200
    assert r.json()["estado"] == "resuelta" and r.json()["resolved_at"] is not None

    # abierta → resuelta solo una vez: resolver de nuevo es una transición inválida.
    again = await client.put(f"{base}/{obs['id_observation']}/resolver", headers=h)
    assert again.status_code == 409

    acciones = [f["accion"] for f in await filas_auditoria(db, tabla_afectada="docs.document_observations")]
    assert acciones == ["CREAR", "RESOLVER_OBSERVACION"]


async def test_observacion_con_version_de_otro_documento_da_400(client, admin):
    h = auth(admin)
    _, versiones = await _crear_doc_con_versiones(client, h)
    otro, _ = await _crear_doc_con_versiones(client, h)
    r = await client.post(
        f"/api/v1/documentos/{otro['id_document']}/observaciones",
        json={"texto": "x", "id_version": versiones[0]["id_version"]},
        headers=h,
    )
    assert r.status_code == 400


async def test_crear_revision_documento(client, admin):
    """Regresión: id_document venía en el body y en la ruta y fallaba con 500."""
    h = auth(admin)
    doc, _ = await _crear_doc_con_versiones(client, h)
    r = await client.post(
        f"/api/v1/documentos/{doc['id_document']}/revisiones",
        json={"id_document": doc["id_document"], "id_revisor": admin.id_usuario,
              "etapa": "coordinacion", "resultado": "aprobado"},
        headers=h,
    )
    assert r.status_code == 201, r.text


async def test_consultor_no_puede_crear_observacion(client, admin, consultor):
    doc, _ = await _crear_doc_con_versiones(client, auth(admin))
    r = await client.post(
        f"/api/v1/documentos/{doc['id_document']}/observaciones", json={"texto": "x"}, headers=auth(consultor)
    )
    assert r.status_code == 403
