from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from starlette.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.security import Actor, require_permission
from app.modules.pagos_docentes import services as servicios
from app.modules.pagos_docentes.enums import PaymentStatus
from app.modules.pagos_docentes.schemas import (
    PaymentAlertRead,
    PaymentApproval,
    PaymentCompletion,
    PaymentCreate,
    PaymentDraftRead,
    PaymentHistoryRead,
    PaymentLookups,
    PaymentPage,
    PaymentRead,
    PaymentRejection,
    PaymentReady,
    PaymentSettingsRead,
    PaymentSettingsUpdate,
    PaymentSummary,
    PaymentUpdate,
)

router = APIRouter(prefix="/finance/payments", tags=["Pagos docentes"])
DbSession = Annotated[AsyncSession, Depends(get_db_session)]
PaymentReaderActor = Annotated[
    Actor, Depends(require_permission("pagos_docentes", "ver"))
]
PaymentModuleActor = Annotated[
    Actor, Depends(require_permission("pagos_docentes", "cargar_modulos"))
]
PaymentReadyActor = Annotated[
    Actor, Depends(require_permission("pagos_docentes", "marcar_listo"))
]
PaymentApprovalActor = Annotated[
    Actor, Depends(require_permission("pagos_docentes", "aprobar_pago"))
]
PaymentRejectionActor = Annotated[
    Actor, Depends(require_permission("pagos_docentes", "rechazar_pago"))
]
PaymentReceiptActor = Annotated[
    Actor, Depends(require_permission("pagos_docentes", "subir_comprobante"))
]
PaymentPaidActor = Annotated[
    Actor, Depends(require_permission("pagos_docentes", "marcar_pagado"))
]
PaymentSettingsActor = Annotated[
    Actor, Depends(require_permission("pagos_docentes", "configurar_umbral_mora"))
]


@router.get("/summary", response_model=PaymentSummary)
async def get_summary(
    session: DbSession,
    _actor: PaymentReaderActor,
) -> PaymentSummary:
    return await servicios.obtener_resumen(session)


@router.get("/alerts", response_model=list[PaymentAlertRead])
async def list_alerts(
    session: DbSession,
    _actor: PaymentReaderActor,
) -> list[PaymentAlertRead]:
    return await servicios.listar_alertas(session)


@router.get("/settings", response_model=PaymentSettingsRead)
async def read_settings(
    session: DbSession,
    _actor: PaymentReaderActor,
) -> PaymentSettingsRead:
    return await servicios.leer_configuracion(session)


@router.get("/lookups", response_model=PaymentLookups)
async def list_lookups(
    session: DbSession,
    _actor: PaymentReaderActor,
) -> PaymentLookups:
    return await servicios.listar_opciones(session)


@router.put("/settings", response_model=PaymentSettingsRead)
async def update_settings(
    body: PaymentSettingsUpdate,
    session: DbSession,
    actor: PaymentSettingsActor,
) -> PaymentSettingsRead:
    return await servicios.actualizar_configuracion(
        body, session, actor.usuario.id_usuario
    )


@router.get("", response_model=PaymentPage)
async def list_payments(
    session: DbSession,
    _actor: PaymentReaderActor,
    periodo: str | None = None,
    mes: int | None = Query(default=None, ge=1, le=12),
    carrera: str | None = None,
    estado: PaymentStatus | None = None,
    q: str | None = Query(default=None, max_length=160),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> PaymentPage:
    return await servicios.listar_pagos(
        session,
        periodo,
        mes,
        carrera,
        estado,
        q,
        page,
        page_size,
    )


@router.post("", response_model=PaymentRead, status_code=status.HTTP_201_CREATED)
async def create_payment(
    body: PaymentCreate,
    session: DbSession,
    actor: PaymentModuleActor,
) -> PaymentRead:
    return await servicios.crear_pago(body, session, actor.usuario.id_usuario)


@router.delete("/{payment_id}", response_model=PaymentRead)
async def cancel_payment_module(
    payment_id: int,
    session: DbSession,
    actor: PaymentModuleActor,
) -> PaymentRead:
    return await servicios.anular_modulo(
        payment_id, session, actor.usuario.id_usuario
    )


@router.get("/{payment_id}/editable", response_model=PaymentDraftRead)
async def get_editable_payment(
    payment_id: int,
    session: DbSession,
    _actor: PaymentReaderActor,
) -> PaymentDraftRead:
    return await servicios.obtener_modulo_editable(payment_id, session)


@router.put("/{payment_id}/editable", response_model=PaymentRead)
async def update_editable_payment(
    payment_id: int,
    body: PaymentUpdate,
    session: DbSession,
    actor: PaymentModuleActor,
) -> PaymentRead:
    return await servicios.editar_modulo(
        payment_id, body, session, actor.usuario.id_usuario
    )


@router.post("/{payment_id}/ready", response_model=PaymentRead)
async def mark_ready(
    payment_id: int,
    body: PaymentReady,
    session: DbSession,
    actor: PaymentReadyActor,
) -> PaymentRead:
    return await servicios.marcar_listo(
        payment_id, body, session, actor.usuario.id_usuario
    )


@router.post("/{payment_id}/approval", response_model=PaymentRead)
async def record_approval(
    payment_id: int,
    body: PaymentApproval,
    session: DbSession,
    actor: PaymentApprovalActor,
) -> PaymentRead:
    return await servicios.registrar_aprobacion(
        payment_id, body, session, actor.usuario.id_usuario
    )


@router.post("/{payment_id}/rejection", response_model=PaymentRead)
async def reject_payment(
    payment_id: int,
    body: PaymentRejection,
    session: DbSession,
    actor: PaymentRejectionActor,
) -> PaymentRead:
    return await servicios.rechazar_pago(
        payment_id, body, session, actor.usuario.id_usuario
    )


@router.post("/{payment_id}/receipt", response_model=PaymentRead)
async def upload_receipt(
    payment_id: int,
    session: DbSession,
    actor: PaymentReceiptActor,
    file: UploadFile = File(...),
) -> PaymentRead:
    return await servicios.subir_comprobante(
        payment_id, file, session, actor.usuario.id_usuario
    )


@router.get("/{payment_id}/receipt")
async def download_receipt(
    payment_id: int,
    session: DbSession,
    _actor: PaymentReaderActor,
) -> FileResponse:
    return await servicios.descargar_comprobante(payment_id, session)


@router.post("/{payment_id}/paid", response_model=PaymentRead)
async def mark_paid(
    payment_id: int,
    body: PaymentCompletion,
    session: DbSession,
    actor: PaymentPaidActor,
) -> PaymentRead:
    return await servicios.marcar_pagado(
        payment_id, body, session, actor.usuario.id_usuario
    )


@router.get("/{payment_id}/history", response_model=list[PaymentHistoryRead])
async def payment_history(
    payment_id: int,
    session: DbSession,
    _actor: PaymentReaderActor,
) -> list[PaymentHistoryRead]:
    return await servicios.historial_pago(payment_id, session)
