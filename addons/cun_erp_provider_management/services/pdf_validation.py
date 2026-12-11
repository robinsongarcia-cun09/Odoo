from io import BytesIO

try:
    from PyPDF2 import PdfReader
except ImportError:  # Odoo/Python newer environments may expose pypdf instead.
    try:
        from pypdf import PdfReader
    except ImportError:
        PdfReader = None


class CunPdfValidationError(Exception):
    """Raised when an uploaded PDF is unsafe or cannot be read reliably."""


def _protected_pdf_message(label):
    return (
        f"{label}: el PDF está cifrado o protegido con contraseña. "
        "Cargue una copia PDF sin contraseña ni protección."
    )


def validate_pdf_upload(filename, content, *, label="Documento", max_bytes=20 * 1024 * 1024):
    """Validate the PDF container before any upload or document analysis.

    The validation intentionally rejects *any* encrypted PDF, including files
    that use an empty user password or only permission restrictions. CUN needs
    documents that can be read server-side by Odoo, OCR and the AI validator
    without credentials or interactive unlock steps.
    """
    safe_filename = (filename or "").strip()
    content = content or b""

    if not safe_filename.lower().endswith(".pdf"):
        raise CunPdfValidationError(f"{label}: solo se aceptan archivos PDF.")
    if not content.startswith(b"%PDF-"):
        raise CunPdfValidationError(
            f"{label}: el archivo no contiene una cabecera PDF válida."
        )
    if len(content) < 100:
        raise CunPdfValidationError(f"{label}: el archivo PDF está vacío o incompleto.")
    if max_bytes and len(content) > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise CunPdfValidationError(
            f"{label}: el PDF supera el tamaño máximo permitido de {max_mb} MB."
        )
    if b"%%EOF" not in content[-4096:]:
        raise CunPdfValidationError(
            f"{label}: el PDF parece estar incompleto o dañado (fin de archivo no válido)."
        )

    if PdfReader is None:
        # `/Encrypt` is part of the PDF encryption dictionary/trailer. This
        # fallback still detects protected files when no PDF parser is present.
        if b"/Encrypt" in content:
            raise CunPdfValidationError(_protected_pdf_message(label))
        return True

    try:
        reader = PdfReader(BytesIO(content), strict=False)
        if bool(getattr(reader, "is_encrypted", False)):
            raise CunPdfValidationError(_protected_pdf_message(label))

        # Accessing the page tree catches structurally broken PDFs that may have
        # a valid header/EOF but cannot actually be consumed by Odoo/OCR.
        page_count = len(reader.pages)
        if page_count < 1:
            raise CunPdfValidationError(
                f"{label}: el PDF no contiene páginas legibles."
            )
    except CunPdfValidationError:
        raise
    except Exception as error:
        detail = str(error or "").lower()
        if b"/Encrypt" in content or any(
            token in detail
            for token in ("password", "decrypt", "encrypted", "encryption")
        ):
            raise CunPdfValidationError(_protected_pdf_message(label)) from error
        raise CunPdfValidationError(
            f"{label}: no fue posible leer el PDF. El archivo puede estar dañado o usar una protección no compatible."
        ) from error

    return True
