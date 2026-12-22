"""
app/shared/estados.py
Motor de estados reutilizable (RF-CORE-05).

Cada módulo declara SU mapa de transiciones permitidas y llama a `transicionar`
antes de cambiar el estado de una entidad. Una transición no declarada responde
409 Conflict con un mensaje que lista las transiciones válidas.

Uso en un módulo nuevo (Admisiones, Mentoría, PPP, ...):

    # app/modules/<modulo>/estados.py
    from app.shared.estados import MapaTransiciones

    TRANSICIONES_<ENTIDAD>: MapaTransiciones = {
        "<estado_a>": {"<estado_b>"},       # estados definidos por el análisis del módulo
        "<estado_b>": {"<estado_c>"},
    }

    # en el router, antes de asignar y auditar:
    obj.estado = transicionar("<entidad>", obj.estado, body.estado, TRANSICIONES_<ENTIDAD>)

Este archivo solo declara los mapas del core. Los estados de otros módulos se
definen en esos módulos, según su análisis de requisitos.
"""
from fastapi import HTTPException, status

MapaTransiciones = dict[str, frozenset[str] | set[str]]


def transicionar(entidad: str, actual: str, nuevo: str, mapa: MapaTransiciones) -> str:
    """
    Valida `actual → nuevo` contra `mapa` y devuelve `nuevo`.
    Lanza 409 si la transición no está declarada (incluye repetir el mismo estado
    salvo que el mapa lo permita explícitamente).
    """
    permitidas = mapa.get(actual, frozenset())
    if nuevo not in permitidas:
        opciones = ", ".join(sorted(permitidas)) or "ninguna"
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Transición de {entidad} no permitida: '{actual}' → '{nuevo}'. "
                f"Permitidas desde '{actual}': {opciones}."
            ),
        )
    return nuevo


# ─── Mapas del core ───────────────────────────────────────────────────────────

# core.usuarios.estado: cualquier cambio entre los tres estados es válido.
_ESTADOS_USUARIO = ("activo", "inactivo", "bloqueado")
TRANSICIONES_USUARIO: MapaTransiciones = {
    e: frozenset(x for x in _ESTADOS_USUARIO if x != e) for e in _ESTADOS_USUARIO
}

# docs.document_observations.estado
TRANSICIONES_OBSERVACION: MapaTransiciones = {
    "abierta": frozenset({"resuelta"}),
}
