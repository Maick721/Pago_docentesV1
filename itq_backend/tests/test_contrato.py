"""El contrato docs/core_openapi.json debe coincidir con la API actual."""
import json

from scripts.export_openapi import DESTINO, contrato_core


def test_contrato_openapi_actualizado():
    # Se comparan rutas y schemas; "info" depende de APP_NAME/APP_VERSION del entorno.
    guardado = json.loads(DESTINO.read_text(encoding="utf-8"))
    actual = json.loads(json.dumps(contrato_core()))
    assert {k: guardado[k] for k in ("paths", "components")} == {k: actual[k] for k in ("paths", "components")}, (
        "docs/core_openapi.json está desactualizado: ejecute `python -m scripts.export_openapi`."
    )
