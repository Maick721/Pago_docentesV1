"""Autenticación: login, token vencido, token ausente/inválido."""
from datetime import timedelta

from app.core.security import create_access_token
from tests.soporte import PASSWORD, filas_auditoria


async def test_login_valido(client, admin):
    r = await client.post(
        "/api/v1/auth/login", json={"nombre_usuario": "admin_test", "contrasena": PASSWORD}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["access_token"]
    assert body["usuario"]["roles"] == ["administrador"]

    me = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"}
    )
    assert me.status_code == 200
    assert me.json()["nombre_usuario"] == "admin_test"


async def test_login_invalido_se_audita(client, db, admin):
    r = await client.post(
        "/api/v1/auth/login", json={"nombre_usuario": "admin_test", "contrasena": "incorrecta"}
    )
    assert r.status_code == 401
    assert "access_token" not in r.json()
    filas = await filas_auditoria(db, accion="LOGIN_FALLIDO")
    assert len(filas) == 1


async def test_token_vencido_da_401(client, admin):
    token = create_access_token(subject=admin.id_usuario, expires_delta=timedelta(seconds=-1))
    r = await client.get("/api/v1/core/usuarios", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


async def test_sin_token_da_401(client):
    r = await client.get("/api/v1/core/usuarios")
    assert r.status_code == 401


async def test_token_invalido_da_401(client):
    r = await client.get(
        "/api/v1/core/usuarios", headers={"Authorization": "Bearer no.es.un.jwt"}
    )
    assert r.status_code == 401
