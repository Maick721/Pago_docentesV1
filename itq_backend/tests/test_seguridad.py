"""Endurecimiento (RNF-01, RNF-02): CORS sin comodín y sin secretos en respuestas."""
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.main import app

PROHIBIDOS = ("contrasena", "hash", "token", "password")


def test_cors_rechaza_comodin():
    with pytest.raises(ValidationError):
        Settings(DATABASE_URL="x", SECRET_KEY="x", CORS_ORIGINS="https://a.itq.edu.ec,*")


def test_cors_lista_desde_variable():
    s = Settings(DATABASE_URL="x", SECRET_KEY="x", CORS_ORIGINS=" https://a.itq.edu.ec , ,https://b.itq.edu.ec")
    assert s.cors_origins_list == ["https://a.itq.edu.ec", "https://b.itq.edu.ec"]


async def test_cors_no_refleja_origen_ajeno(client):
    permitido = "http://localhost:5173"
    r = await client.options("/api/v1/core/usuarios", headers={
        "Origin": permitido, "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-origin") == permitido
    r = await client.options("/api/v1/core/usuarios", headers={
        "Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-origin") is None


def _propiedades(schema, componentes, vistos=None):
    """Nombres de propiedades alcanzables desde un schema OpenAPI (resolviendo $ref)."""
    vistos = vistos if vistos is not None else set()
    if not isinstance(schema, dict):
        return set()
    nombres = set()
    if "$ref" in schema:
        ref = schema["$ref"].rsplit("/", 1)[-1]
        if ref in vistos:
            return set()
        vistos.add(ref)
        return _propiedades(componentes[ref], componentes, vistos)
    for nombre, sub in schema.get("properties", {}).items():
        nombres.add(nombre)
        nombres |= _propiedades(sub, componentes, vistos)
    for clave in ("items", "additionalProperties"):
        nombres |= _propiedades(schema.get(clave), componentes, vistos)
    for clave in ("anyOf", "allOf", "oneOf"):
        for sub in schema.get(clave, []):
            nombres |= _propiedades(sub, componentes, vistos)
    return nombres


def test_respuestas_core_y_documentos_sin_hash_ni_tokens():
    spec = app.openapi()
    componentes = spec["components"]["schemas"]
    revisadas = 0
    for ruta, metodos in spec["paths"].items():
        if not ruta.startswith(("/api/v1/core", "/api/v1/documentos")):
            continue
        for metodo, op in metodos.items():
            for codigo, resp in op.get("responses", {}).items():
                if not codigo.startswith("2"):
                    continue
                for tipo, contenido in resp.get("content", {}).items():
                    schema = contenido.get("schema", {})
                    if tipo == "application/json" and schema:
                        # Un dict libre escaparía a esta revisión: toda respuesta JSON debe estar tipada.
                        assert schema.get("properties") or "$ref" in schema or "items" in schema, (metodo, ruta)
                    props = _propiedades(schema, componentes)
                    malas = {p for p in props if any(x in p.lower() for x in PROHIBIDOS)}
                    assert not malas, (metodo, ruta, malas)
                    revisadas += 1
    assert revisadas > 70
