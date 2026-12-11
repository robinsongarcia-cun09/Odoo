
from odoo import fields, models
from odoo.exceptions import UserError

from ..services.s3_service import CunS3Error, CunS3Service


class CunErpProviderChangeDocument(models.Model):
    _name = "cun.erp.provider.change.document"
    _description = "CUN Provider Change Pending Document"
    _order = "document_type, id"

    request_id = fields.Many2one(
        "cun.erp.provider.change.request",
        string="Solicitud de cambio",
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
    storage_key = fields.Char(string="Clave S3", required=True, copy=False)
    s3_custom_name = fields.Char(string="Custom name enviado", copy=False)
    s3_bucket = fields.Char(string="Bucket S3", copy=False)
    filename = fields.Char(string="Nombre de archivo", required=True)
    mime_type = fields.Char(default="application/pdf")
    size = fields.Integer(string="Tamaño (bytes)")
    expedition_date = fields.Date(string="Fecha de expedición")
    uploaded_at = fields.Datetime(string="Cargado el", default=fields.Datetime.now)
    s3_response_data = fields.Json(string="Respuesta S3")
    s3_state = fields.Selection(
        [
            ("pending", "Pendiente de aprobación"),
            ("applied", "Aplicado"),
            ("deleted", "Eliminado de S3"),
            ("cleanup_error", "Error de limpieza"),
        ],
        default="pending",
        required=True,
        index=True,
    )
    cleanup_error = fields.Text()
    applied_document_id = fields.Many2one(
        "cun.erp.provider.document",
        string="Documento oficial aplicado",
        readonly=True,
    )

    _request_type_unique = models.Constraint(
        "UNIQUE(request_id, document_type)",
        "Solo puede existir un documento pendiente de cada tipo por solicitud de cambio.",
    )

    def _get_s3_download_action(self):
        self.ensure_one()
        if not self.storage_key or self.s3_state == "deleted":
            raise UserError("El documento pendiente ya no está disponible en S3.")
        try:
            url = CunS3Service(self.env).generate_download_url(
                self.storage_key,
                bucket=self.s3_bucket or None,
                filename=self.filename,
            )
        except CunS3Error as error:
            raise UserError(f"No fue posible generar el enlace temporal del documento: {error}") from error
        return {"type": "ir.actions.act_url", "url": url, "target": "new"}

    def action_view_pdf(self):
        """Display pending change-document PDF in the shared CUN backend modal."""
        self.ensure_one()
        if not (
            self.env.user.has_group("cun_erp_provider_management.group_cun_erp_provider_approver")
            or self.env.user.has_group("base.group_system")
        ):
            raise UserError("Solo un Aprobador CUN puede consultar este PDF.")
        if self.s3_state == "deleted" or not self.storage_key:
            raise UserError("Este documento ya no está disponible en S3.")
        viewer = self.env["cun.requisition.pdf.viewer.wizard"].create({
            "change_document_id": self.id,
        })
        return {
            "name": "Documento pendiente - %s" % (self.filename or "Proveedor"),
            "type": "ir.actions.act_window",
            "res_model": "cun.requisition.pdf.viewer.wizard",
            "view_mode": "form",
            "res_id": viewer.id,
            "target": "new",
        }

    def _delete_from_s3(self, raise_exception=True):
        all_ok = True
        service = CunS3Service(self.env)
        for record in self:
            if not record.storage_key or record.s3_state == "deleted":
                continue
            try:
                service.delete(record.storage_key, bucket=record.s3_bucket or None)
                record.write({"s3_state": "deleted", "cleanup_error": False})
            except CunS3Error as error:
                all_ok = False
                record.write({"s3_state": "cleanup_error", "cleanup_error": str(error)})
                if raise_exception:
                    raise UserError(f"No fue posible eliminar el documento pendiente de AWS S3: {error}") from error
        return all_ok

    def unlink(self):
        invalid = self.filtered(
            lambda record: record.request_id.state != "draft"
        )
        if invalid:
            raise UserError(
                "Los documentos pendientes solo pueden eliminarse mientras la solicitud está en Borrador."
            )
        self._delete_from_s3(raise_exception=True)
        return super().unlink()
