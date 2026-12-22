import pytest

from app.modules.pagos_docentes.services.comprobantes import _tipo_comprobante


@pytest.mark.parametrize(
    ("filename", "content", "expected_type"),
    [
        ("receipt.pdf", b"%PDF-1.7", "application/pdf"),
        ("receipt.png", b"\x89PNG\r\n\x1a\nimage", "image/png"),
        ("receipt.jpg", b"\xff\xd8\xffimage", "image/jpeg"),
        ("receipt.jpeg", b"\xff\xd8\xffimage", "image/jpeg"),
        ("receipt.webp", b"RIFF\x04\x00\x00\x00WEBPimage", "image/webp"),
    ],
)
def test_receipt_type_requires_supported_extension_and_signature(
    filename: str,
    content: bytes,
    expected_type: str,
) -> None:
    assert _tipo_comprobante(filename, content) == expected_type


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("receipt.exe", b"%PDF-1.7"),
        ("receipt.pdf", b"not a PDF"),
        ("receipt.png", b"\x89PNGnot-a-png"),
        ("receipt.webp", b"RIFFnot-webp"),
    ],
)
def test_receipt_type_rejects_mismatched_or_unsupported_files(
    filename: str,
    content: bytes,
) -> None:
    assert _tipo_comprobante(filename, content) is None
