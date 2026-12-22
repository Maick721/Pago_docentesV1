"""
app/middleware/audit_logging.py
Servicio de auditoría transversal: registra acciones de usuario en core.auditoria.

Criterio transaccional (RF-CORE-04 / RNF-03):
  - Las escrituras de negocio se auditan con `auditar_escritura` dentro de la MISMA
    transacción, antes del commit. Si la auditoría falla, la operación completa
    se revierte: nunca queda una escritura sin su fila de auditoría.
  - Los intentos DENEGADOS se registran con `registrar_denegado` en una sesión
    propia con commit inmediato, porque la petición termina en 403 y la
    transacción del request se revierte.
"""
from datetime import datetime, timezone

from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.security import Actor
from app.modules.core.models.core import Auditoria


async def registrar_auditoria(
    db: AsyncSession,
    id_usuario: int | None,
    modulo: str,
    accion: str,
    tabla_afectada: str | None,
    id_registro: int | None = None,
    ip: str | None = None,
) -> Auditoria:
    """
    Inserta un registro de auditoría en la tabla core.auditoria.

    Args:
        db:             Sesión asíncrona de SQLAlchemy.
        id_usuario:     ID del usuario que realizó la acción (puede ser None en login fallido).
        modulo:         Módulo del sistema (ej. "AUTH", "GRADUACION", "CORE").
        accion:         Descripción de la acción (ej. "LOGIN", "VALIDAR_QR", "CONSULTAR_PERSONA").
        tabla_afectada: Nombre de la tabla afectada (ej. "graduacion.qr").
        id_registro:    ID del registro afectado (opcional).
        ip:             Dirección IP del cliente (opcional).

    Returns:
        Instancia de Auditoria recién creada y persistida.
    """
    entrada = Auditoria(
        id_usuario=id_usuario,
        modulo=modulo,
        accion=accion,
        tabla_afectada=tabla_afectada,
        id_registro=id_registro,
        fecha_hora=datetime.now(timezone.utc),
        direccion_ip=ip,
    )
    db.add(entrada)
    await db.flush()  # Persiste sin cerrar la transacción (el commit lo gestiona get_db)
    return entrada


async def auditar_escritura(
    db: AsyncSession,
    actor: Actor,
    modulo: str,
    accion: str,
    obj=None,
    tabla_afectada: str | None = None,
) -> Auditoria:
    """
    Audita una escritura dentro de la transacción en curso (no hace commit).
    Con `obj` (modelo SQLAlchemy) toma la tabla y el id del propio registro;
    hace flush antes para que los registros nuevos ya tengan id.
    """
    id_registro = None
    if obj is not None:
        await db.flush()
        tabla_afectada = obj.__table__.fullname
        identidad = inspect(obj).identity
        id_registro = identidad[0] if identidad else None
    return await registrar_auditoria(
        db=db,
        id_usuario=actor.usuario.id_usuario,
        modulo=modulo.upper(),
        accion=accion,
        tabla_afectada=tabla_afectada,
        id_registro=id_registro,
        ip=actor.ip,
    )


async def registrar_denegado(actor: Actor, modulo: str, recurso: str) -> None:
    """Registra un acceso DENEGADO en su propia transacción (sobrevive al 403)."""
    async with AsyncSessionLocal() as session:
        await registrar_auditoria(
            db=session,
            id_usuario=actor.usuario.id_usuario,
            modulo=modulo.upper(),
            accion="DENEGADO",
            tabla_afectada=recurso,
            ip=actor.ip,
        )
        await session.commit()
