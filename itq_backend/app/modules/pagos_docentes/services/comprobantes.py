import hashlib
import logging
import os
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status
from starlette.exceptions import HTTPException
from starlette.responses import FileResponse

from app.core.config import settings
from app.modules.documentos.models.documentos import FileAsset
from app.modules.pagos_docentes.enums import (
    PaymentEvent,
    PaymentRecordStatus,
    PaymentStatus,
)
from app.modules.pagos_docentes.models import Payment
from app.modules.pagos_docentes.schemas import PaymentRead
from app.modules.pagos_docentes.services.comun import (
    _agregar_historial,
    _obtener_modulo,
    _obtener_respuesta_pago,
)

MAX_RECEIPT_SIZE = 10 * 1024 * 1024
_LOGGER = logging.getLogger(__name__)


def _tipo_comprobante(filename: str, content: bytes) -> str | None:
    extension = Path(filename).suffix.lower()
    if extension == ".pdf" and content.startswith(b"%PDF-"):
        return "application/pdf"
    if extension == ".png" and content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if extension in (".jpg", ".jpeg") and content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if extension == ".webp" and content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return "image/webp"
    return None


def _storage_root() -> Path:
    return Path(settings.PAYMENT_RECEIPT_DIR).expanduser().resolve()


async def subir_comprobante(
    payment_id: int,
    upload: UploadFile,
    session: AsyncSession,
    actor_id: int,
) -> PaymentRead:
    module = await _obtener_modulo(session, payment_id)
    if module.estado not in (PaymentStatus.APROBADO.value, PaymentStatus.PAGADO.value):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Solo se puede adjuntar un comprobante a un pago aprobado o pagado.",
        )

    payment = await session.scalar(
        select(Payment).where(Payment.id_modulo == module.id_modulo)
    )
    if payment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No se encontró el pago del módulo.")
    expected_payment_status = (
        PaymentRecordStatus.PAGADO.value
        if module.estado == PaymentStatus.PAGADO.value
        else PaymentRecordStatus.POR_PAGAR.value
    )
    if payment.estado != expected_payment_status:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "El estado del pago no coincide con el estado del módulo.",
        )

    filename = (upload.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    filename = "".join(character for character in filename if character.isprintable()).strip()
    if not filename or len(filename) > 500:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "El nombre del archivo no es válido.")

    content = await upload.read(MAX_RECEIPT_SIZE + 1)
    if not content:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "El comprobante está vacío.")
    if len(content) > MAX_RECEIPT_SIZE:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            "El comprobante no puede superar 10 MB.",
        )

    mime_type = _tipo_comprobante(filename, content)
    if mime_type is None:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "Adjunte un archivo PDF, PNG, JPG o WebP válido.",
        )
    checksum = hashlib.sha256(content).hexdigest()

    previous_asset = None
    if payment.id_comprobante_file is not None:
        previous_asset = await session.get(FileAsset, payment.id_comprobante_file)
        if (
            previous_asset is not None
            and previous_asset.activo
            and previous_asset.checksum_sha256 == checksum
        ):
            return await _obtener_respuesta_pago(session, payment_id)
        if module.estado == PaymentStatus.PAGADO.value:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "No se puede reemplazar el comprobante de un pago ya realizado.",
            )

    root = _storage_root()
    stored_name = f"{uuid4().hex}{Path(filename).suffix.lower()}"
    target = root / stored_name
    temporary = root / f".{uuid4().hex}.tmp"
    try:
        root.mkdir(parents=True, exist_ok=True)
        temporary.write_bytes(content)
        os.replace(temporary, target)
    except OSError as exc:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            _LOGGER.exception("No se pudo limpiar el archivo temporal del comprobante.")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "No se pudo guardar el comprobante.",
        ) from exc

    asset = FileAsset(
        nombre_original=filename,
        nombre_almacenado=stored_name,
        ruta=stored_name,
        mime_type=mime_type,
        tamano_bytes=len(content),
        checksum_sha256=checksum,
        subido_por=actor_id,
        activo=True,
    )
    try:
        session.add(asset)
        await session.flush()
        if previous_asset is not None:
            previous_asset.activo = False
        payment.id_comprobante_file = asset.id_file_asset
        await _agregar_historial(
            session,
            module,
            module.estado,
            PaymentEvent.COMPROBANTE_SUBIDO.value,
            actor_id,
            f"Comprobante adjunto: {filename}",
        )
        await session.commit()
    except SQLAlchemyError:
        await session.rollback()
        try:
            target.unlink(missing_ok=True)
        except OSError:
            _LOGGER.exception("No se pudo limpiar el comprobante tras fallar su registro.")
        raise

    return await _obtener_respuesta_pago(session, payment_id)


async def descargar_comprobante(
    payment_id: int,
    session: AsyncSession,
) -> FileResponse:
    module = await _obtener_modulo(session, payment_id)
    payment = await session.scalar(
        select(Payment).where(Payment.id_modulo == module.id_modulo)
    )
    if payment is None or payment.id_comprobante_file is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "El pago no tiene comprobante adjunto.")

    asset = await session.get(FileAsset, payment.id_comprobante_file)
    if asset is None or not asset.activo:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No se encontró el comprobante.")

    stored_name = asset.nombre_almacenado
    if Path(stored_name).name != stored_name:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No se encontró el comprobante.")
    root = _storage_root()
    file_path = (root / stored_name).resolve()
    if file_path.parent != root or not file_path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No se encontró el archivo del comprobante.")

    return FileResponse(
        file_path,
        media_type=asset.mime_type or "application/octet-stream",
        filename=asset.nombre_original,
    )
