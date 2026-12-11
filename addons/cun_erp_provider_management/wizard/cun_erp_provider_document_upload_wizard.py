import base64


from odoo import fields, models
from odoo.exceptions import UserError, ValidationError

from ..services.s3_service import CunS3Error, CunS3Service
from ..services.document_validation import CunProviderDocumentValidator
from ..services.pdf_validation import CunPdfValidationError, validate_pdf_upload


class CunErpProviderDocumentUploadWizard(models.TransientModel):
    _name = "cun.erp.provider.document.upload.wizard"
    _description = "Upload CUN Provider Document to S3"

    application_id = fields.Many2one(
        "cun.erp.provider.application",
        string="Solicitud",
        required=True,
        readonly=True,
    )
    document_type = fields.Selection(
        [
            ("rut", "RUT actualizado"),
            ("identity", "Documento de identidad"),
            ("bank_reference", "Referencia bancaria"),
        ],
        string="Tipo de documento",
        required=True,
        readonly=True,
    )
    file_data = fields.Binary(
        string="Archivo PDF",
        required=True,
        attachment=False,
    )
    filename = fields.Char(
        string="Nombre de archivo",
        required=True,
    )
    expedition_date = fields.Date(
        string="Fecha de expedición",
    )

    def _validate_pdf(self, content):
        self.ensure_one()
        try:
            validate_pdf_upload(
                self.filename,
                content,
                label=self.env._("Documento"),
            )
        except CunPdfValidationError as error:
            raise ValidationError(str(error)) from error

    def _validate_expedition_date(self):
        self.ensure_one()
        if self.document_type != "bank_reference":
            return False

        if not self.expedition_date:
            raise ValidationError(
                self.env._(
                    "La Referencia bancaria requiere fecha de expedición."
                )
            )

        today = fields.Date.context_today(self)
        delta = (today - self.expedition_date).days

        if delta < 0:
            raise ValidationError(
                self.env._(
                    "La fecha de expedición de la Referencia bancaria no puede ser futura."
                )
            )
        if delta > 30:
            raise ValidationError(
                self.env._(
                    "La Referencia bancaria debe tener una fecha de expedición no mayor a 30 días."
                )
            )
        return True

    def _document_validation_context(self):
        self.ensure_one()
        application = self.application_id
        return {
            "vat": application.vat or "",
            "provider_name": application.provider_name or "",
            "person_type": "legal" if application.is_company else "natural",
            "is_company": bool(application.is_company),
            "country_code": application.country_id.code or "CO",
            "bank_name": application.bank_id.name or "",
            "bank_account_number": application.bank_account_number or "",
            "bank_account_type": application.bank_account_type or "",
            "bank_account_name": application.bank_account_name or "",
            "expedition_date": self.expedition_date or False,
        }

    def _build_storage_key(self):
        self.ensure_one()
        object_names = {
            "rut": "rut.pdf",
            "identity": "documento_identidad.pdf",
            "bank_reference": "certificacion_bancaria.pdf",
        }
        service = CunS3Service(self.env)
        if self.application_id.approved_partner_id:
            entity_id = service.opaque_entity_id(
                "partner", "res.partner", self.application_id.approved_partner_id.id
            )
        else:
            entity_id = service.opaque_entity_id(
                "application", "cun.erp.provider.application", self.application_id.id
            )
        return service.build_cun_object_key(
            entity_id=entity_id,
            role="proveedor",
            module_code="documentos_proveedor",
            request_id=self.application_id.name or f"cun_prov_{self.application_id.id}",
            object_name=object_names[self.document_type],
        )

    def action_upload(self):
        self.ensure_one()
        if self.application_id.state != "draft":
            raise UserError(
                self.env._("Los documentos solo pueden cargarse o reemplazarse mientras la solicitud está en Borrador.")
            )
        try:
            content = base64.b64decode(self.file_data or b"", validate=True)
        except Exception as error:
            raise ValidationError(self.env._("No fue posible leer el archivo seleccionado.")) from error
        self._validate_pdf(content)
        self._validate_expedition_date()
        validation = CunProviderDocumentValidator(self.env).validate(
            self.document_type,
            content,
            self._document_validation_context(),
        )
        if validation.get("validation_state") == "rejected":
            raise ValidationError(
                validation.get("validation_summary")
                or self.env._("El documento no supera la validación documental CUN.")
            )
        storage_key = self._build_storage_key()
        service = CunS3Service(self.env)
        try:
            response_data = service.upload_bytes(
                storage_key,
                content,
                content_type="application/pdf",
                metadata={
                    "source": "odoo-provider-onboarding",
                    "application": self.application_id.name or str(self.application_id.id),
                    "document_type": self.document_type,
                },
            )
        except CunS3Error as error:
            raise UserError(self.env._("No fue posible cargar el documento en AWS S3: %(error)s", error=str(error))) from error

        Document = self.env["cun.erp.provider.document"]
        document = Document.search([
            ("application_id", "=", self.application_id.id),
            ("document_type", "=", self.document_type),
        ], limit=1)
        old_key = document.storage_key if document else False
        old_bucket = document.s3_bucket if document else False
        values = {
            "application_id": self.application_id.id,
            "document_type": self.document_type,
            "storage_key": storage_key,
            "s3_custom_name": storage_key,
            "s3_bucket": response_data.get("bucket"),
            "filename": self.filename,
            "mime_type": "application/pdf",
            "size": len(content),
            "pdf_validated": True,
            "sha256": __import__("hashlib").sha256(content).hexdigest(),
            "content_validation_state": validation.get("validation_state"),
            "document_class": validation.get("document_class"),
            "validation_summary": validation.get("validation_summary"),
            "validation_engine": validation.get("validation_engine"),
            "validation_data": validation.get("validation_data") or {},
            "content_validated_at": fields.Datetime.now(),
            "ai_agent_used": bool(validation.get("ai_agent_used")),
            "ai_provider": validation.get("ai_provider") or False,
            "ai_model": validation.get("ai_model") or False,
            "ai_decision": validation.get("ai_decision") or False,
            "ai_confidence": float(validation.get("ai_confidence") or 0.0),
            "ai_response_id": validation.get("ai_response_id") or False,
            "ai_validation_reason": validation.get("ai_validation_reason") or False,
            "expedition_date": self.expedition_date if self.document_type == "bank_reference" else False,
            "upload_state": "uploaded",
            "error_message": False,
            "uploaded_at": fields.Datetime.now(),
            "s3_response_data": response_data,
        }
        try:
            if document:
                document.write(values)
            else:
                Document.create(values)
        except Exception:
            try:
                service.delete(storage_key, bucket=response_data.get("bucket"))
            except Exception:
                pass
            raise
        if old_key and old_key != storage_key:
            try:
                service.delete(old_key, bucket=old_bucket or None)
            except CunS3Error:
                pass
        return {"type": "ir.actions.act_window_close"}

