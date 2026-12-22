from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.core.config import settings
from app.modules.core.models.core import CatalogoAcademico, Empleado, Persona
from app.modules.pagos_docentes.models.aprobaciones import Approval
from app.modules.pagos_docentes.models.docentes import AcademicPeriod, Teacher
from app.modules.pagos_docentes.models.historial import HistoryEntry
from app.modules.pagos_docentes.models.modulos import TeacherModule
from app.modules.pagos_docentes.models.pagos import Payment
from app.modules.documentos.models.documentos import FileAsset
from tests.soporte import auth


async def test_payment_lifecycle_through_api_and_database(
    client,
    db,
    admin,
    monkeypatch,
    tmp_path,
):
    client.headers.update(auth(admin))
    monkeypatch.setattr(settings, "PAYMENT_RECEIPT_DIR", tmp_path)
    persona = Persona(
        cedula="1720000001",
        nombres="Ana",
        apellidos="Docente",
        correo="ana.docente@example.test",
    )
    db.add(persona)
    await db.flush()

    empleado = Empleado(
        id_persona=persona.id_persona,
        codigo_empleado="DOC-001",
        cargo="Docente",
    )
    career = CatalogoAcademico(
        tipo="CARRERA",
        codigo="SIS",
        nombre="Sistemas",
        descripcion="Tecnología Superior en Desarrollo de Software",
        estado=True,
    )
    updated_career = CatalogoAcademico(
        tipo="CARRERA",
        codigo="RED",
        nombre="Redes",
        descripcion="Tecnología Superior en Redes",
        estado=True,
    )
    period = AcademicPeriod(
        nombre="2026-A",
        fecha_inicio=date(2026, 1, 1),
        fecha_fin=date(2026, 6, 30),
        estado=True,
    )
    updated_period = AcademicPeriod(
        nombre="2026-B",
        fecha_inicio=date(2026, 7, 1),
        fecha_fin=date(2026, 12, 31),
        estado=True,
    )
    db.add_all([empleado, career, updated_career, period, updated_period])
    await db.flush()

    teacher = Teacher(
        id_empleado=empleado.id_empleado,
        correo_notificacion=persona.correo,
        estado=True,
    )
    db.add(teacher)
    await db.commit()

    created = await client.post(
        "/api/v1/finance/payments",
        json={
            "id_docente": teacher.id_docente,
            "id_periodo": period.id_periodo,
            "id_carrera": career.id_catalogo,
            "nombre_modulo": "Matemática",
            "paralelo": "A",
            "numero_modulo": 1,
            "fecha_inicio": "2026-01-01",
            "fecha_fin": "2026-01-31",
            "codigo_eva": "EVA-ANTERIOR",
            "contrato": "CT-ANTERIOR",
            "datos_modelo": {
                "modelo": "carrera",
                "horas_proyectadas": 24,
                "observaciones": "Datos originales",
            },
        },
    )
    assert created.status_code == 201, created.text
    payment_id = created.json()["id"]
    assert created.json()["estado"] == "borrador"
    assert created.json()["monto"] is None

    premature_approval = await client.post(
        f"/api/v1/finance/payments/{payment_id}/approval",
        json={"observacion": "No debe aprobarse todavía"},
    )
    assert premature_approval.status_code == 409
    premature_rejection = await client.post(
        f"/api/v1/finance/payments/{payment_id}/rejection",
        json={"motivo": "No debe rechazarse todavía"},
    )
    assert premature_rejection.status_code == 409
    premature_receipt = await client.post(
        f"/api/v1/finance/payments/{payment_id}/receipt",
        files={"file": ("comprobante.pdf", b"%PDF-1.7", "application/pdf")},
    )
    assert premature_receipt.status_code == 409

    ready = await client.post(
        f"/api/v1/finance/payments/{payment_id}/ready",
        json={"monto": "1250.10"},
    )
    assert ready.status_code == 200, ready.text
    assert ready.json()["estado"] == "listo"
    assert ready.json()["monto"] == "1250.10"
    assert (
        await client.get(
            f"/api/v1/finance/payments/{payment_id}/editable"
        )
    ).status_code == 409

    blank_rejection = await client.post(
        f"/api/v1/finance/payments/{payment_id}/rejection",
        json={"motivo": "   "},
    )
    assert blank_rejection.status_code == 422

    rejected = await client.post(
        f"/api/v1/finance/payments/{payment_id}/rejection",
        json={"motivo": "Corregir el monto según el acta."},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["estado"] == "borrador"
    assert rejected.json()["monto"] == "1250.10"

    editable = await client.get(
        f"/api/v1/finance/payments/{payment_id}/editable"
    )
    assert editable.status_code == 200, editable.text
    assert editable.json()["id_docente"] == teacher.id_docente
    assert editable.json()["id_periodo"] == period.id_periodo
    assert editable.json()["id_carrera"] == career.id_catalogo
    assert editable.json()["datos_modelo"]["observaciones"] == "Datos originales"

    edited_data = {
        **editable.json(),
        "id_periodo": updated_period.id_periodo,
        "id_carrera": updated_career.id_catalogo,
        "nombre_modulo": "Matemática corregida",
        "paralelo": "B",
        "numero_modulo": 2,
        "fecha_inicio": "2026-02-01",
        "fecha_fin": "2026-02-28",
        "codigo_eva": "EVA-CORREGIDO",
        "contrato": "CT-CORREGIDO",
        "datos_modelo": {
            "modelo": "carrera",
            "horas_proyectadas": 32,
            "observaciones": "Datos corregidos tras rechazo",
        },
    }
    invalid_dates = {
        **edited_data,
        "fecha_inicio": "2026-03-01",
        "fecha_fin": "2026-02-28",
    }
    invalid_edit = await client.put(
        f"/api/v1/finance/payments/{payment_id}/editable",
        json=invalid_dates,
    )
    assert invalid_edit.status_code == 422

    updated = await client.put(
        f"/api/v1/finance/payments/{payment_id}/editable",
        json=edited_data,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["estado"] == "borrador"
    assert updated.json()["monto"] == "1250.10"
    assert updated.json()["modulo"] == "Matemática corregida"
    assert updated.json()["carrera"] == "Redes"
    assert updated.json()["periodo_academico"] == "2026-B"

    edited_draft = await client.get(
        f"/api/v1/finance/payments/{payment_id}/editable"
    )
    assert edited_draft.status_code == 200
    assert edited_draft.json()["id_carrera"] == updated_career.id_catalogo
    assert edited_draft.json()["id_periodo"] == updated_period.id_periodo
    assert edited_draft.json()["paralelo"] == "B"
    assert edited_draft.json()["codigo_eva"] == "EVA-CORREGIDO"
    assert edited_draft.json()["contrato"] == "CT-CORREGIDO"
    assert edited_draft.json()["datos_modelo"]["horas_proyectadas"] == 32

    resubmitted = await client.post(
        f"/api/v1/finance/payments/{payment_id}/ready",
        json={"monto": "1200.00"},
    )
    assert resubmitted.status_code == 200, resubmitted.text
    assert resubmitted.json()["estado"] == "listo"
    assert resubmitted.json()["monto"] == "1200.00"

    duplicate_ready = await client.post(
        f"/api/v1/finance/payments/{payment_id}/ready",
        json={"monto": "1250.10"},
    )
    assert duplicate_ready.status_code == 409

    premature_payment = await client.post(
        f"/api/v1/finance/payments/{payment_id}/paid",
        json={"numero_comprobante": "TRX-2026-001"},
    )
    assert premature_payment.status_code == 409

    approved = await client.post(
        f"/api/v1/finance/payments/{payment_id}/approval",
        json={"observacion": "Aprobado para pago"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["estado"] == "aprobado"

    duplicate_approval = await client.post(
        f"/api/v1/finance/payments/{payment_id}/approval",
        json={"observacion": "Aprobación duplicada"},
    )
    assert duplicate_approval.status_code == 409

    paid_without_receipt = await client.post(
        f"/api/v1/finance/payments/{payment_id}/paid",
        json={"numero_comprobante": "TRX-2026-001"},
    )
    assert paid_without_receipt.status_code == 409

    invalid_receipt = await client.post(
        f"/api/v1/finance/payments/{payment_id}/receipt",
        files={"file": ("comprobante.exe", b"MZ-invalid", "application/octet-stream")},
    )
    assert invalid_receipt.status_code == 415
    oversized_receipt = await client.post(
        f"/api/v1/finance/payments/{payment_id}/receipt",
        files={
            "file": (
                "comprobante.pdf",
                b"%PDF-" + b"x" * (10 * 1024 * 1024),
                "application/pdf",
            )
        },
    )
    assert oversized_receipt.status_code == 413

    receipt_content = b"%PDF-1.7" + b"x" * (10 * 1024 * 1024 - len(b"%PDF-1.7"))
    receipt = await client.post(
        f"/api/v1/finance/payments/{payment_id}/receipt",
        files={"file": ("comprobante.pdf", receipt_content, "application/pdf")},
    )
    assert receipt.status_code == 200, receipt.text
    assert receipt.json()["archivo_comprobante"] == "comprobante.pdf"

    downloaded_receipt = await client.get(
        f"/api/v1/finance/payments/{payment_id}/receipt"
    )
    assert downloaded_receipt.status_code == 200
    assert downloaded_receipt.content == receipt_content
    assert downloaded_receipt.headers["content-type"] == "application/pdf"
    assert "attachment" in downloaded_receipt.headers["content-disposition"]

    retry_upload = await client.post(
        f"/api/v1/finance/payments/{payment_id}/receipt",
        files={"file": ("comprobante.pdf", receipt_content, "application/pdf")},
    )
    assert retry_upload.status_code == 200

    paid = await client.post(
        f"/api/v1/finance/payments/{payment_id}/paid",
        json={
            "observacion": "Transferencia realizada",
            "numero_factura": "F-2026-001",
            "numero_comprobante": "TRX-2026-001",
        },
    )
    assert paid.status_code == 200, paid.text
    assert paid.json()["estado"] == "pagado"
    assert paid.json()["monto"] == "1200.00"
    assert paid.json()["pagado_en"] is not None
    assert paid.json()["numero_factura"] == "F-2026-001"
    assert paid.json()["numero_comprobante"] == "TRX-2026-001"

    repeated_payment = await client.post(
        f"/api/v1/finance/payments/{payment_id}/paid",
        json={"numero_comprobante": "TRX-2026-001"},
    )
    assert repeated_payment.status_code == 409
    assert (
        await client.get(
            f"/api/v1/finance/payments/{payment_id}/editable"
        )
    ).status_code == 409

    history_response = await client.get(
        f"/api/v1/finance/payments/{payment_id}/history"
    )
    assert history_response.status_code == 200
    assert [entry["evento"] for entry in history_response.json()] == [
        "PAGADO",
        "COMPROBANTE_SUBIDO",
        "APROBADO",
        "LISTO_PAGO",
        "MODULO_EDITADO",
        "RECHAZADO",
        "LISTO_PAGO",
        "EN_CURSO",
    ]

    stored_module = await db.get(TeacherModule, payment_id)
    stored_payment = await db.scalar(
        select(Payment).where(Payment.id_modulo == payment_id)
    )
    stored_approval = await db.scalar(
        select(Approval).where(Approval.id_modulo == payment_id)
    )
    stored_asset = await db.scalar(
        select(FileAsset).where(FileAsset.nombre_original == "comprobante.pdf")
    )
    stored_history = (
        await db.execute(
            select(HistoryEntry).where(HistoryEntry.id_modulo == payment_id)
        )
    ).scalars().all()

    assert stored_module is not None and stored_module.estado == "PAGADO"
    assert stored_payment is not None
    assert stored_payment.estado == "PAGADO"
    assert stored_payment.monto == Decimal("1200.00")
    assert stored_payment.numero_comprobante == "TRX-2026-001"
    assert stored_asset is not None
    assert stored_asset.subido_por == admin.id_usuario
    assert stored_payment.id_comprobante_file == stored_asset.id_file_asset
    assert (tmp_path / stored_asset.nombre_almacenado).read_bytes() == receipt_content
    assert stored_approval is not None and stored_approval.estado == "VIGENTE"
    assert len(stored_history) == 8
    assert all(entry.id_usuario == admin.id_usuario for entry in stored_history)
    assert stored_module.id_carrera == updated_career.id_catalogo
    assert stored_module.id_periodo == updated_period.id_periodo
    assert stored_module.nombre_modulo == "Matemática corregida"
    assert stored_module.datos_modelo["observaciones"] == "Datos corregidos tras rechazo"

    protected_delete = await client.delete(
        f"/api/v1/finance/payments/{payment_id}"
    )
    assert protected_delete.status_code == 409

    draft = await client.post(
        "/api/v1/finance/payments",
        json={
            "id_docente": teacher.id_docente,
            "id_periodo": period.id_periodo,
            "id_carrera": career.id_catalogo,
            "nombre_modulo": "Módulo anulable de prueba",
            "fecha_inicio": "2026-03-01",
            "fecha_fin": "2026-03-31",
            "datos_modelo": {"modelo": "carrera"},
        },
    )
    assert draft.status_code == 201, draft.text
    draft_id = draft.json()["id"]

    annulled = await client.delete(f"/api/v1/finance/payments/{draft_id}")
    assert annulled.status_code == 200, annulled.text
    assert annulled.json()["estado"] == "anulado"

    annulled_history = await client.get(
        f"/api/v1/finance/payments/{draft_id}/history"
    )
    assert annulled_history.status_code == 200
    assert annulled_history.json()[0]["evento"] == "ANULADO"
    assert "historial" in annulled_history.json()[0]["detalle"]

    active_draft_search = await client.get(
        "/api/v1/finance/payments",
        params={"q": "Módulo anulable de prueba"},
    )
    assert active_draft_search.status_code == 200
    assert active_draft_search.json()["total"] == 0

    archived_search = await client.get(
        "/api/v1/finance/payments",
        params={"q": "Módulo anulable de prueba", "estado": "anulado"},
    )
    assert archived_search.status_code == 200
    assert [item["id"] for item in archived_search.json()["items"]] == [draft_id]
