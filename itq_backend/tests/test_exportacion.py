"""Reportes y exportación (RF-CORE-08)."""
import csv
import io

from openpyxl import load_workbook
from sqlalchemy import text

from tests.soporte import auth, filas_auditoria


async def test_exportar_usuarios_csv_auditado(client, db, admin, consultor):
    r = await client.get("/api/v1/core/reportes/usuarios/exportar", params={"formato": "csv"}, headers=auth(admin))
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    filas = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert filas[0] == ["id_usuario", "nombre_usuario", "correo_institucional", "estado", "fecha_creacion", "roles"]
    por_usuario = {f[1]: f for f in filas[1:]}
    assert por_usuario["consultor_test"][5] == "consultor"
    assert "$2b$" not in r.text

    expo = await filas_auditoria(db, accion="EXPORTAR")
    assert len(expo) == 1
    assert expo[0]["tabla_afectada"] == "core.usuarios" and expo[0]["id_usuario"] == admin.id_usuario


async def test_exportar_usuarios_xlsx_con_filtro_rol(client, db, admin, consultor):
    id_rol = await db.scalar(text("SELECT id_rol FROM core.roles WHERE nombre = 'consultor'"))
    r = await client.get(
        "/api/v1/core/reportes/usuarios/exportar",
        params={"formato": "xlsx", "id_rol": id_rol},
        headers=auth(admin),
    )
    assert r.status_code == 200
    hoja = load_workbook(io.BytesIO(r.content)).active
    filas = list(hoja.iter_rows(values_only=True))
    assert filas[0][1] == "nombre_usuario"
    assert [f[1] for f in filas[1:]] == ["consultor_test"]
    assert len(await filas_auditoria(db, accion="EXPORTAR")) == 1


async def test_exportar_personas_filtrado(client, db, admin):
    await db.execute(text(
        "INSERT INTO core.personas (cedula, nombres, apellidos) VALUES "
        "('1712345678', 'Ana', 'López'), ('0912345678', 'Luis', 'Mora')"
    ))
    await db.commit()
    r = await client.get("/api/v1/core/reportes/personas/exportar", params={"q": "1712"}, headers=auth(admin))
    filas = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert [f[1] for f in filas[1:]] == ["1712345678"]
    assert (await filas_auditoria(db, accion="EXPORTAR"))[0]["tabla_afectada"] == "core.personas"


async def test_consultor_no_puede_exportar(client, db, consultor):
    r = await client.get("/api/v1/core/reportes/usuarios/exportar", headers=auth(consultor))
    assert r.status_code == 403
    assert await filas_auditoria(db, accion="EXPORTAR") == []
    assert len(await filas_auditoria(db, accion="DENEGADO")) == 1


async def test_formato_invalido_da_422(client, admin):
    r = await client.get("/api/v1/core/reportes/usuarios/exportar", params={"formato": "pdf"}, headers=auth(admin))
    assert r.status_code == 422
