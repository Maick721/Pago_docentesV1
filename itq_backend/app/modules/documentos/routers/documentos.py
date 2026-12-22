"""
app/modules/documentos/routers/documentos.py
Endpoints de gestión documental transversal (RF-CORE-07).
Exponen FileAsset, Document, DocumentVersion, DocumentReview y DocumentObservation.
Nada se borra físicamente (RNF-13): documentos y archivos usan baja lógica (activo=false)
y las versiones anteriores se conservan; solo cambia la marca es_version_actual.
Todos los endpoints requieren JWT y el permiso RBAC del módulo "documentos" (ver/crear/editar/eliminar).
Toda escritura se audita en core.auditoria dentro de la misma transacción.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.security import Actor, require_permission
from app.middleware.audit_logging import auditar_escritura
from app.modules.documentos.models.documentos import (
    FileAsset,
    Document,
    DocumentVersion,
    DocumentReview,
    DocumentObservation,
)
from app.modules.documentos.schemas.documentos import (
    FileAssetOut,
    FileAssetCreate,
    DocumentOut,
    DocumentCreate,
    DocumentUpdate,
    DocumentVersionOut,
    DocumentVersionCreate,
    DocumentReviewOut,
    DocumentReviewCreate,
    ObservacionCreate,
    ObservacionOut,
)
from app.shared.estados import TRANSICIONES_OBSERVACION, transicionar

router = APIRouter(prefix="/documentos", tags=["Gestión Documental"])


# ─── Helper genérico ───────────────────────────────────────────────────────────

async def _get_or_404(db: AsyncSession, model, entity_id: int, pk_column: str):
    result = await db.execute(select(model).where(getattr(model, pk_column) == entity_id))
    obj = result.scalar_one_or_none()
    if not obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{model.__name__} con id {entity_id} no encontrado.",
        )
    return obj


async def _documento_activo(db: AsyncSession, document_id: int) -> Document:
    """404 si no existe; 409 si fue dado de baja (no admite cambios nuevos)."""
    doc = await _get_or_404(db, Document, document_id, "id_document")
    if not doc.activo:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"El documento {document_id} está dado de baja y no admite cambios.",
        )
    return doc


# ─── FileAsset ─────────────────────────────────────────────────────────────────

@router.get(
    "/file-assets",
    response_model=list[FileAssetOut],
    summary="Listar archivos físicos",
)
async def listar_file_assets(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    incluir_inactivos: bool = Query(default=False, description="Incluir archivos dados de baja."),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("documentos", "ver")),
):
    query = select(FileAsset).order_by(FileAsset.id_file_asset)
    if not incluir_inactivos:
        query = query.where(FileAsset.activo.is_(True))
    result = await db.execute(query.offset(skip).limit(limit))
    return result.scalars().all()


@router.post(
    "/file-assets",
    response_model=FileAssetOut,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar archivo físico",
)
async def crear_file_asset(
    body: FileAssetCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("documentos", "crear")),
):
    obj = FileAsset(**body.model_dump())
    db.add(obj)
    await auditar_escritura(db, actor, "documentos", "CREAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.get(
    "/file-assets/{asset_id}",
    response_model=FileAssetOut,
    summary="Obtener archivo por ID",
)
async def obtener_file_asset(
    asset_id: int,
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("documentos", "ver")),
):
    return await _get_or_404(db, FileAsset, asset_id, "id_file_asset")


@router.delete(
    "/file-assets/{asset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Desactivar archivo",
)
async def desactivar_file_asset(
    asset_id: int,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("documentos", "eliminar")),
):
    obj = await _get_or_404(db, FileAsset, asset_id, "id_file_asset")
    obj.activo = False
    await auditar_escritura(db, actor, "documentos", "ELIMINAR", obj)
    await db.commit()


# ─── Document ──────────────────────────────────────────────────────────────────

@router.get(
    "",
    response_model=list[DocumentOut],
    summary="Listar documentos lógicos",
)
async def listar_documentos(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    modulo_origen: str | None = Query(default=None, description="Filtrar por módulo de origen."),
    estado: str | None = Query(default=None, description="Filtrar por estado del documento."),
    incluir_inactivos: bool = Query(default=False, description="Incluir documentos dados de baja."),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("documentos", "ver")),
):
    query = select(Document).order_by(Document.id_document)
    if not incluir_inactivos:
        query = query.where(Document.activo.is_(True))
    if modulo_origen:
        query = query.where(Document.modulo_origen == modulo_origen)
    if estado:
        query = query.where(Document.estado == estado)
    result = await db.execute(query.offset(skip).limit(limit))
    return result.scalars().all()


@router.post(
    "",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear documento lógico",
)
async def crear_documento(
    body: DocumentCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("documentos", "crear")),
):
    obj = Document(**body.model_dump())
    db.add(obj)
    await auditar_escritura(db, actor, "documentos", "CREAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.get(
    "/{document_id}",
    response_model=DocumentOut,
    summary="Obtener documento por ID",
)
async def obtener_documento(
    document_id: int,
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("documentos", "ver")),
):
    return await _get_or_404(db, Document, document_id, "id_document")


@router.put(
    "/{document_id}",
    response_model=DocumentOut,
    summary="Actualizar documento",
)
async def actualizar_documento(
    document_id: int,
    body: DocumentUpdate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("documentos", "editar")),
):
    obj = await _documento_activo(db, document_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    await auditar_escritura(db, actor, "documentos", "EDITAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Dar de baja documento (baja lógica)",
    description="Marca activo=false. No borra el documento, sus versiones, revisiones ni observaciones.",
)
async def eliminar_documento(
    document_id: int,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("documentos", "eliminar")),
):
    obj = await _documento_activo(db, document_id)
    obj.activo = False
    await auditar_escritura(db, actor, "documentos", "ELIMINAR", obj)
    await db.commit()


# ─── DocumentVersion ───────────────────────────────────────────────────────────

@router.get(
    "/{document_id}/versiones",
    response_model=list[DocumentVersionOut],
    summary="Listar versiones de un documento",
)
async def listar_versiones_documento(
    document_id: int,
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("documentos", "ver")),
):
    await _get_or_404(db, Document, document_id, "id_document")
    result = await db.execute(
        select(DocumentVersion)
        .where(DocumentVersion.id_document == document_id)
        .order_by(DocumentVersion.numero_version.desc())
    )
    return result.scalars().all()


@router.post(
    "/{document_id}/versiones",
    response_model=DocumentVersionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear nueva versión de documento",
)
async def crear_version_documento(
    document_id: int,
    body: DocumentVersionCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("documentos", "crear")),
):
    await _documento_activo(db, document_id)
    # Si se marca como actual, desmarcar las demás versiones (nunca se eliminan).
    if body.es_version_actual:
        await db.execute(
            update(DocumentVersion)
            .where(DocumentVersion.id_document == document_id)
            .values(es_version_actual=False)
        )
    obj = DocumentVersion(**body.model_dump(), id_document=document_id)
    db.add(obj)
    await auditar_escritura(db, actor, "documentos", "CREAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


# ─── DocumentReview ────────────────────────────────────────────────────────────

@router.get(
    "/{document_id}/revisiones",
    response_model=list[DocumentReviewOut],
    summary="Listar revisiones de un documento",
)
async def listar_revisiones_documento(
    document_id: int,
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("documentos", "ver")),
):
    await _get_or_404(db, Document, document_id, "id_document")
    result = await db.execute(
        select(DocumentReview)
        .where(DocumentReview.id_document == document_id)
        .order_by(DocumentReview.fecha_revision.desc())
    )
    return result.scalars().all()


@router.post(
    "/{document_id}/revisiones",
    response_model=DocumentReviewOut,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar revisión/aprobación de documento",
)
async def crear_revision_documento(
    document_id: int,
    body: DocumentReviewCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("documentos", "crear")),
):
    await _documento_activo(db, document_id)
    # id_document sale de la ruta (antes se pasaba dos veces y fallaba con TypeError).
    obj = DocumentReview(**body.model_dump(exclude={"id_document"}), id_document=document_id)
    db.add(obj)
    await auditar_escritura(db, actor, "documentos", "CREAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


# ─── DocumentObservation ───────────────────────────────────────────────────────

@router.get(
    "/{document_id}/observaciones",
    response_model=list[ObservacionOut],
    summary="Listar observaciones de un documento",
)
async def listar_observaciones(
    document_id: int,
    estado: str | None = Query(default=None, pattern="^(abierta|resuelta)$"),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("documentos", "ver")),
):
    await _get_or_404(db, Document, document_id, "id_document")
    query = (
        select(DocumentObservation)
        .where(DocumentObservation.id_document == document_id)
        .order_by(DocumentObservation.id_observation)
    )
    if estado:
        query = query.where(DocumentObservation.estado == estado)
    return (await db.execute(query)).scalars().all()


@router.post(
    "/{document_id}/observaciones",
    response_model=ObservacionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar observación sobre un documento",
)
async def crear_observacion(
    document_id: int,
    body: ObservacionCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("documentos", "crear")),
):
    await _documento_activo(db, document_id)
    if body.id_version is not None:
        version = await db.scalar(
            select(DocumentVersion.id_version).where(
                DocumentVersion.id_version == body.id_version,
                DocumentVersion.id_document == document_id,
            )
        )
        if version is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"La versión {body.id_version} no pertenece al documento {document_id}.",
            )
    obj = DocumentObservation(
        id_document=document_id,
        id_version=body.id_version,
        id_revisor=actor.usuario.id_usuario,
        texto=body.texto,
        estado="abierta",
    )
    db.add(obj)
    await auditar_escritura(db, actor, "documentos", "CREAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.put(
    "/{document_id}/observaciones/{observation_id}/resolver",
    response_model=ObservacionOut,
    summary="Resolver observación",
    description="Transición abierta → resuelta. Resolver una observación ya resuelta responde 409.",
)
async def resolver_observacion(
    document_id: int,
    observation_id: int,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("documentos", "editar")),
):
    obj = await db.scalar(
        select(DocumentObservation).where(
            DocumentObservation.id_observation == observation_id,
            DocumentObservation.id_document == document_id,
        )
    )
    if obj is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Observación {observation_id} no encontrada en el documento {document_id}.",
        )
    obj.estado = transicionar("observación", obj.estado, "resuelta", TRANSICIONES_OBSERVACION)
    obj.resolved_at = datetime.now(timezone.utc)
    await auditar_escritura(db, actor, "documentos", "RESOLVER_OBSERVACION", obj)
    await db.commit()
    await db.refresh(obj)
    return obj
