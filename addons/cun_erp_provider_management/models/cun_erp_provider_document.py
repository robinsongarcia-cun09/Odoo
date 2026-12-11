from datetime import timedelta


from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..services.s3_service import CunS3Error, CunS3Service


class CunErpProviderDocument(models.Model):
    _name = "cun.erp.provider.document"
    _description = "CUN Provider Document Metadata"
    _order = "document_type, id"

    application_id = fields.Many2one(
        "cun.erp.provider.application",
        string="Solicitud",
        required=True,
        ondelete="cascade",
        index=True,
    )
    document_type = fields.Selection(
        [
            ("rut", "RUT actualizado"),
            ("identity", "Documento de identidad"),
            ("bank_reference", "Referencia bancaria"),
        ],
        string="Tipo de documento",
        required=True,
        index=True,
    )
    storage_key = fields.Char(
        string="Clave S3",
        required=True,
        readonly=True,
        copy=False,
    )
    s3_custom_name = fields.Char(
        string="Custom name enviado",
        readonly=True,
        copy=False,
    )
    s3_bucket = fields.Char(
        string="Bucket S3",
        readonly=True,
        copy=False,
    )
    filename = fields.Char(
        string="Nombre de archivo",
        required=True,
        readonly=True,
    )
    mime_type = fields.Char(
        string="Tipo MIME",
        default="application/pdf",
        readonly=True,
    )
    size = fields.Integer(
        string="Tamaño (bytes)",
        readonly=True,
    )
    pdf_validated = fields.Boolean(
        string="PDF técnico válido",
        default=False,
        readonly=True,
        help="Valida extensión, cabecera, integridad básica y cierre del PDF.",
    )
    content_validation_state = fields.Selection(
        [
            ("valid", "Validado documentalmente"),
            ("observed", "Observado"),
            ("rejected", "Rechazado"),
        ],
        string="Validación documental",
        readonly=True,
        copy=False,
        index=True,
    )
    document_class = fields.Char(
        string="Clase documental detectada",
        readonly=True,
        copy=False,
    )
    validation_summary = fields.Text(
        string="Resultado de validación",
        readonly=True,
        copy=False,
    )
    validation_engine = fields.Char(
        string="Motor de lectura",
        readonly=True,
        copy=False,
    )
    validation_data = fields.Json(
        string="Señales de validación",
        readonly=True,
        copy=False,
    )
    content_validated_at = fields.Datetime(
        string="Contenido validado el",
        readonly=True,
        copy=False,
    )
    ai_agent_used = fields.Boolean(
        string="Agente IA ejecutado",
        readonly=True,
        copy=False,
    )
    ai_provider = fields.Char(
        string="Proveedor IA",
        readonly=True,
        copy=False,
    )
    ai_model = fields.Char(
        string="Modelo IA",
        readonly=True,
        copy=False,
    )
    ai_decision = fields.Selection(
        [("valid", "Válido"), ("observed", "Observado"), ("rejected", "Rechazado")],
        string="Decisión Agente IA",
        readonly=True,
        copy=False,
        index=True,
    )
    ai_confidence = fields.Float(
        string="Confianza IA",
        digits=(4, 3),
        readonly=True,
        copy=False,
    )
    ai_response_id = fields.Char(
        string="Response ID IA",
        readonly=True,
        copy=False,
    )
    ai_validation_reason = fields.Text(
        string="Justificación Agente IA",
        readonly=True,
        copy=False,
    )
    sha256 = fields.Char(
        string="SHA-256",
        readonly=True,
        copy=False,
    )
    expedition_date = fields.Date(
        string="Fecha de expedición",
        readonly=True,
    )
    upload_state = fields.Selection(
        [
            ("uploaded", "Cargado"),
            ("error", "Error"),
        ],
        string="Estado de carga",
        default="uploaded",
        required=True,
        readonly=True,
    )
    error_message = fields.Text(
        string="Error",
        readonly=True,
    )
    uploaded_at = fields.Datetime(
        string="Cargado el",
        readonly=True,
    )
    s3_response_data = fields.Json(
        string="Respuesta S3",
        readonly=True,
    )

    _application_type_unique = models.Constraint(
        "UNIQUE(application_id, document_type)",
        "Solo puede existir un documento vigente de cada tipo por solicitud.",
    )

    @api.constrains("document_type", "expedition_date")
    def _check_reference_date(self):
        today = fields.Date.context_today(self)
        oldest_allowed = today - timedelta(days=30)
        for record in self:
            if record.document_type != "bank_reference":
                continue
            if not record.expedition_date:
                raise ValidationError(
                    self.env._(
                        "La Referencia bancaria requiere fecha de expedición."
                    )
                )
            if record.expedition_date > today:
                raise ValidationError(
                    self.env._(
                        "La fecha de expedición de la Referencia bancaria no puede ser futura."
                    )
                )
            if record.expedition_date < oldest_allowed:
                raise ValidationError(
                    self.env._(
                        "La Referencia bancaria no puede tener más de 30 días de expedición."
                    )
                )

    @api.model
    def cun_backfill_s3_metadata(self):
        """Use the real fileName returned by the upload API as the S3 key.

        Previous Phase 3 builds stored the requested customName in storage_key.
        The download API requires the exact fileName returned by S3 upload.
        """
        documents = self.search([])
        for document in documents:
            response_data = document.s3_response_data or {}
            if not isinstance(response_data, dict):
                continue

            file_name = response_data.get("fileName")
            bucket = response_data.get("bucket")
            values = {}

            if file_name and document.storage_key != file_name:
                if not document.s3_custom_name:
                    values["s3_custom_name"] = document.storage_key
                values["storage_key"] = file_name

            if bucket and document.s3_bucket != bucket:
                values["s3_bucket"] = bucket

            if values:
                document.write(values)
        return True

    def _get_s3_download_action(self):
        self.ensure_one()
        if not self.storage_key:
            raise UserError(self.env._("El documento no tiene una clave S3 disponible."))
        try:
            url = CunS3Service(self.env).generate_download_url(
                self.storage_key,
                bucket=self.s3_bucket or None,
                filename=self.filename,
            )
        except CunS3Error as error:
            raise UserError(
                self.env._("No fue posible generar el enlace temporal del documento: %(error)s", error=str(error))
            ) from error
        return {"type": "ir.actions.act_url", "url": url, "target": "new"}

    def _cun_get_pdf_content(self):
        """Read the provider PDF from S3 server-side for the internal viewer."""
        self.ensure_one()
        secure_document = self.sudo()
        storage_key = secure_document.storage_key
        storage_bucket = secure_document.s3_bucket
        filename = secure_document.filename or self.env._("Documento.pdf")
        mime_type = secure_document.mime_type or "application/pdf"

        if not storage_key:
            raise UserError(self.env._("El documento no tiene una clave S3 disponible."))

        try:
            content = CunS3Service(self.env).download_bytes(
                storage_key,
                bucket=storage_bucket or None,
            )
        except CunS3Error as error:
            raise UserError(
                self.env._(
                    "No fue posible leer el PDF almacenado en AWS S3: %(error)s",
                    error=str(error),
                )
            ) from error

        if not content.startswith(b"%PDF-"):
            raise UserError(self.env._("El archivo almacenado no corresponde a un PDF válido."))

        return content, filename, mime_type

    def action_view_pdf(self):
        """Open the provider document inside the shared CUN PDF modal."""
        self.ensure_one()
        if not (
            self.env.user.has_group(
                "cun_erp_provider_management.group_cun_erp_provider_approver"
            )
            or self.env.user.has_group("base.group_system")
        ):
            raise UserError(
                self.env._(
                    "Solo un Aprobador de proveedores CUN puede consultar este documento."
                )
            )

        viewer = self.env["cun.requisition.pdf.viewer.wizard"].create(
            {"provider_document_id": self.id}
        )
        return {
            "name": self.env._("Documento PDF - %s") % (self.filename or self.env._("Proveedor")),
            "type": "ir.actions.act_window",
            "res_model": "cun.requisition.pdf.viewer.wizard",
            "view_mode": "form",
            "res_id": viewer.id,
            "target": "new",
        }

    def unlink(self):
        invalid = self.filtered(
            lambda record: record.application_id.state != "draft"
        )
        if invalid:
            raise UserError(
                self.env._(
                    "Los documentos solo pueden modificarse mientras la solicitud está en Borrador."
                )
            )
        return super().unlink()
