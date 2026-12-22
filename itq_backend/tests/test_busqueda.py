"""Búsqueda centralizada (RF-CORE-03)."""
from sqlalchemy import text

from tests.soporte import auth


async def _sembrar_personas(db, n: int = 12):
    for i in range(n):
        await db.execute(text(
            "INSERT INTO core.personas (cedula, nombres, apellidos, correo) "
            "VALUES (:c, :n, :a, :e)"
        ), {"c": f"17000000{i:02d}", "n": f"Nombre{i}", "a": "Pérez", "e": f"p{i}@mail.com"})
    await db.execute(text(
        "INSERT INTO core.personas (cedula, nombres, apellidos) VALUES ('0999999999', 'Ana', 'López')"
    ))
    await db.commit()


async def test_busqueda_por_cedula_parcial_paginada(client, db, consultor):
    await _sembrar_personas(db)
    h = auth(consultor)
    p1 = (await client.get("/api/v1/core/buscar", params={"q": "170000", "tipo": "personas", "limit": 5}, headers=h)).json()
    assert p1["total"] == 12 and len(p1["items"]) == 5
    assert all(i["tipo"] == "persona" and i["detalle"].startswith("170000") for i in p1["items"])
    p3 = (await client.get("/api/v1/core/buscar", params={"q": "170000", "tipo": "personas", "limit": 5, "skip": 10}, headers=h)).json()
    assert len(p3["items"]) == 2
    vistos = {i["id"] for i in p1["items"]} | {i["id"] for i in p3["items"]}
    assert len(vistos) == 7


async def test_busqueda_nombres_y_usuarios(client, db, admin):
    await _sembrar_personas(db, 1)
    h = auth(admin)
    r = (await client.get("/api/v1/core/buscar", params={"q": "lópez"}, headers=h)).json()
    assert [i["titulo"] for i in r["items"]] == ["Ana López"]
    r = (await client.get("/api/v1/core/buscar", params={"q": "admin_te", "tipo": "usuarios"}, headers=h)).json()
    assert r["items"][0] == {"tipo": "usuario", "id": admin.id_usuario, "titulo": "admin_test",
                             "detalle": "admin_test@itq.edu.ec"}
    assert "hash" not in str(r) and "contrasena" not in str(r)


async def test_busqueda_todos_combina_y_escapa_comodines(client, db, admin):
    await _sembrar_personas(db, 1)
    h = auth(admin)
    r = (await client.get("/api/v1/core/buscar", params={"q": "test"}, headers=h)).json()
    assert {i["tipo"] for i in r["items"]} == {"usuario"}
    # '%' es literal: no debe coincidir con todo.
    r = (await client.get("/api/v1/core/buscar", params={"q": "%%"}, headers=h)).json()
    assert r["total"] == 0


async def test_busqueda_validaciones(client, admin, sin_roles):
    h = auth(admin)
    assert (await client.get("/api/v1/core/buscar", params={"q": "ab", "limit": 51}, headers=h)).status_code == 422
    assert (await client.get("/api/v1/core/buscar", params={"q": "a"}, headers=h)).status_code == 422
    assert (await client.get("/api/v1/core/buscar", params={"q": "ab", "tipo": "x"}, headers=h)).status_code == 422
    assert (await client.get("/api/v1/core/buscar", params={"q": "ab"}, headers=auth(sin_roles))).status_code == 403


async def test_indices_trigram_existen(db):
    nombres = set((await db.execute(text(
        "SELECT indexname FROM pg_indexes WHERE schemaname = 'core' AND indexname LIKE '%_trgm'"
    ))).scalars())
    assert nombres == {
        "idx_personas_cedula_trgm", "idx_personas_nombres_trgm", "idx_personas_apellidos_trgm",
        "idx_personas_correo_trgm", "idx_usuarios_nombre_trgm", "idx_usuarios_correo_trgm",
    }
