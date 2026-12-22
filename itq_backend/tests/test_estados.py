"""Motor de estados (RF-CORE-05)."""
import pytest
from fastapi import HTTPException

from app.shared.estados import TRANSICIONES_USUARIO, transicionar
from tests.soporte import auth


def test_transicionar_valida_y_rechaza():
    assert transicionar("usuario", "activo", "bloqueado", TRANSICIONES_USUARIO) == "bloqueado"
    with pytest.raises(HTTPException) as e:
        transicionar("usuario", "activo", "activo", TRANSICIONES_USUARIO)
    assert e.value.status_code == 409
    with pytest.raises(HTTPException) as e:
        transicionar("usuario", "activo", "eliminado", TRANSICIONES_USUARIO)
    assert e.value.status_code == 409
    with pytest.raises(HTTPException):
        transicionar("usuario", "desconocido", "activo", TRANSICIONES_USUARIO)


async def test_put_usuario_transicion_invalida_da_409(client, db, admin, consultor):
    url = f"/api/v1/core/usuarios/{consultor.id_usuario}"
    h = auth(admin)
    r = await client.put(url, json={"estado": "suspendido"}, headers=h)
    assert r.status_code == 409
    assert "no permitida" in r.json()["message"]
    assert (await client.put(url, json={"estado": "activo"}, headers=h)).status_code == 409

    for nuevo in ("bloqueado", "inactivo", "activo"):
        r = await client.put(url, json={"estado": nuevo}, headers=h)
        assert r.status_code == 200 and r.json()["estado"] == nuevo
