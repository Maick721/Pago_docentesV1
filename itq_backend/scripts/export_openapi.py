"""
scripts/export_openapi.py
Exporta el contrato OpenAPI de core y documentos a docs/core_openapi.json,
para que los demás módulos (Admisiones, Mentoría, PPP, ...) lo consuman.

Uso:  python -m scripts.export_openapi
(No se conecta a la base de datos; solo importa la app.)
"""
import json
from pathlib import Path

PREFIJOS = ("/api/v1/core", "/api/v1/documentos")
DESTINO = Path(__file__).resolve().parents[1] / "docs" / "core_openapi.json"


def _refs(nodo, encontrados: set[str]) -> None:
    if isinstance(nodo, dict):
        ref = nodo.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
            encontrados.add(ref.rsplit("/", 1)[-1])
        for v in nodo.values():
            _refs(v, encontrados)
    elif isinstance(nodo, list):
        for v in nodo:
            _refs(v, encontrados)


def contrato_core() -> dict:
    from app.main import app

    spec = app.openapi()
    paths = {p: ops for p, ops in spec["paths"].items() if p.startswith(PREFIJOS)}
    todos = spec.get("components", {}).get("schemas", {})

    # Cierre transitivo de los schemas referenciados por esas rutas.
    usados: set[str] = set()
    pendientes: set[str] = set()
    _refs(paths, pendientes)
    while pendientes:
        nombre = pendientes.pop()
        if nombre in usados:
            continue
        usados.add(nombre)
        _refs(todos[nombre], pendientes)

    componentes = {"schemas": {n: todos[n] for n in sorted(usados)}}
    if "securitySchemes" in spec.get("components", {}):
        componentes["securitySchemes"] = spec["components"]["securitySchemes"]
    return {
        "openapi": spec["openapi"],
        "info": {**spec["info"], "title": f"{spec['info']['title']} — contrato Core y Documentos"},
        "paths": paths,
        "components": componentes,
    }


def main() -> None:
    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    DESTINO.write_text(
        json.dumps(contrato_core(), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"Contrato escrito en {DESTINO}")


if __name__ == "__main__":
    main()
