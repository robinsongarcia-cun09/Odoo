"""Signed, unique CUN service acceptance; Inventory goods receipts remain native."""

import base64
import binascii
import re

from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.float_utils import float_compare

from ..services.cun_service_report_brand import cun_service_report_logo_data_uri


class CunPurchaseServiceReceipt(models.Model):
    _name = "cun.purchase.service.receipt"
    _description = "Recibido de servicio CUN firmado"
    _order = "id desc"
    _rec_name = "order_id"
    _check_company_auto = True

    order_id = fields.Many2one(
        "purchase.order", string="Orden de compra", required=True,
        readonly=True, index=True, check_company=True, ondelete="restrict", copy=False,
    )
    company_id = fields.Many2one(
        related="order_id.company_id", store=True, readonly=True,
    )
    requisition_id = fields.Many2one(
        related="order_id.cun_requisition_id", string="Requisición CUN", readonly=True,
    )
    partner_id = fields.Many2one(
        related="order_id.partner_id", string="Proveedor", readonly=True,
    )
    state = fields.Selection(
        [("draft", "Pendiente de firma"), ("signed", "Recibido firmado")],
        string="Estado", default="draft", required=True, readonly=True, copy=False,
    )
    line_ids = fields.One2many(
        "cun.purchase.service.receipt.line", "receipt_id", string="Servicios recibidos",
        readonly=True, copy=False,
    )
    observations = fields.Text(string="Observaciones de la recepción", copy=False)
    receiver_signature = fields.Binary(
        string="Firma del responsable CUN", attachment=True, copy=False,
    )
    receiver_user_id = fields.Many2one(
        "res.users", string="Firmado por", readonly=True, copy=False,
    )
    receiver_name = fields.Char(string="Nombre del responsable", readonly=True, copy=False)
    received_at = fields.Datetime(string="Fecha y hora del recibido", readonly=True, copy=False)
    pdf_attachment_id = fields.Many2one(
        "ir.attachment", string="PDF firmado", readonly=True, copy=False,
    )

    def _cun_service_report_logo_data_uri(self):
        """Embed the already packaged CUN logo in historical receipts."""
        return cun_service_report_logo_data_uri()

    _unique_order_receipt = models.Constraint(
        "UNIQUE(order_id)",
        "Esta Orden de compra ya tiene un Recibido de servicio CUN. Debe utilizar el existente.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        # Compatibility records are preserved, but must never compete with the
        # new signed quantity ledger (partial receipts/returns).
        raise UserError(_(
            "Los recibidos antiguos son históricos. Para nuevas recepciones "
            "utilice Recibir servicio CUN desde la Orden de compra."
        ))

    def write(self, vals):
        protected = {"order_id", "company_id", "line_ids", "state", "receiver_user_id",
                     "receiver_name", "received_at", "pdf_attachment_id"}
        if protected & set(vals):
            raise UserError(_("No puede modificar datos técnicos del Recibido de servicio CUN."))
        if self.filtered(lambda receipt: receipt.state == "signed"):
            raise UserError(_("El Recibido de servicio ya está firmado y no puede modificarse."))
        return super().write(vals)

    def unlink(self):
        raise UserError(_("El Recibido CUN es evidencia permanente y no puede eliminarse."))

    def copy(self, default=None):
        raise UserError(_("No se permite duplicar el Recibido de servicio CUN."))

    def action_cun_open_signature_wizard(self):
        self.ensure_one()
        if self.state != 'draft':
            raise UserError(_('Este recibido ya está firmado.'))
        if not self.env.user.has_group('purchase.group_purchase_user'):
            raise UserError(_('Solo Compras puede firmar un recibido de servicio CUN.'))
        return {
            'name': _('Firmar recibido de servicio CUN'),
            'type': 'ir.actions.act_window',
            'res_model': 'cun.receipt.signature.wizard',
            'view_mode': 'form', 'target': 'new',
            'view_id': self.env.ref(
                'cun_erp_provider_management.view_cun_receipt_signature_wizard_form'
            ).id,
            'context': {'default_service_receipt_id': self.id},
        }

    def action_sign_receipt(self):
        self.ensure_one()
        if self.state != "draft":
            raise UserError(_("Este servicio ya cuenta con un recibido firmado."))
        if not self.env.user.has_group("purchase.group_purchase_user"):
            raise UserError(_("Solo el personal autorizado de Compras puede firmar el recibido."))
        order = self.order_id
        if order.cun_service_movement_ids:
            raise UserError(_(
                "Esta OC ya tiene movimientos parciales de servicio. No se puede firmar "
                "el recibido histórico por la cantidad completa. Use Recibir servicio CUN."
            ))
        order._cun_require_ready_for_receipt()
        current_service_lines = order._cun_service_receipt_lines()
        if set(self.line_ids.mapped("purchase_line_id").ids) != set(current_service_lines.ids):
            raise UserError(_("Las líneas de servicio cambiaron. Revise la Orden antes de firmar."))
        for snapshot in self.line_ids:
            line = snapshot.purchase_line_id
            if float_compare(
                snapshot.qty_ordered, line.product_qty,
                precision_rounding=line.product_uom_id.rounding or 0.01,
            ) != 0:
                raise UserError(_("La cantidad de '%s' cambió; no se puede firmar un detalle desactualizado.") % snapshot.description)
        signature = self.receiver_signature
        if not signature:
            raise ValidationError(_("Dibuje su firma antes de confirmar el recibido del servicio."))
        try:
            raw = base64.b64decode(signature, validate=True)
        except (binascii.Error, ValueError, TypeError) as error:
            raise ValidationError(_("La firma del responsable no tiene un formato válido.")) from error
        if not raw.startswith(b"\x89PNG\r\n\x1a\n") or len(raw) > 2 * 1024 * 1024:
            raise ValidationError(_("La firma debe ser una imagen PNG válida de hasta 2 MB."))
        # Internal ORM write intentionally bypasses the public write guard.
        # A client cannot bypass immutability by forging an RPC context flag.
        super(CunPurchaseServiceReceipt, self).write({
            "state": "signed",
            "receiver_user_id": self.env.user.id,
            "receiver_name": self.env.user.name,
            "received_at": fields.Datetime.now(),
        })
        # PDF is stored, not only shown temporarily. If rendering fails, the
        # whole transaction (including the signature) is rolled back.
        try:
            pdf_content, report_format = self.env["ir.actions.report"].sudo().with_context(
                force_report_rendering=True,
            )._render_qweb_pdf(
                "cun_erp_provider_management.action_report_cun_purchase_service_receipt", [self.id]
            )
        except Exception as error:
            raise UserError(_("No fue posible generar el PDF del recibido de servicio: %s") % error) from error
        if not pdf_content or not pdf_content.startswith(b"%PDF-"):
            raise UserError(_("No se pudo generar un PDF válido. El recibido no fue firmado."))
        safe_order_name = re.sub(r"[^A-Za-z0-9_-]+", "_", order.name or "OC")
        attachment = self.env["ir.attachment"].create({
            "name": "RECIBIDO_SERVICIO_CUN_%s.pdf" % safe_order_name,
            "type": "binary",
            "datas": base64.b64encode(pdf_content),
            "mimetype": "application/pdf",
            "res_model": self._name,
            "res_id": self.id,
        })
        super(CunPurchaseServiceReceipt, self).write({
            "pdf_attachment_id": attachment.id,
        })
        # Only a signed *service* receipt can update manually received service
        # quantities; goods still use stock.picking, unchanged.
        order._cun_finalize_service_acceptance()
        order.message_post(
            body=Markup(
                "<p><strong>Recibido de servicio CUN firmado.</strong></p>"
                "<p>Responsable: {} · Fecha: {} · PDF: {}</p>"
            ).format(
                escape(self.receiver_name or ""),
                escape(str(self.received_at or "")),
                escape(attachment.name),
            ),
            attachment_ids=[attachment.id],
            subtype_xmlid="mail.mt_note",
        )
        if order.cun_requisition_id:
            order.cun_requisition_id._cun_sync_post_purchase_flow()
        # Same authenticated signature may sign the Final Act on full acceptance,
        # provided the receiver actually has the CUN Act signer role.
        order._cun_sign_final_act_on_acceptance(
            self.receiver_signature,
            name=self.env.context.get('cun_final_signature_name'),
            document=self.env.context.get('cun_final_signature_document'),
            position=self.env.context.get('cun_final_signature_position'),
        )
        # Evaluación final del área solicitante: solo se prepara tras la firma.
        # Si la configuración es inválida, no se pierde la recepción firmada.
        order._cun_try_supplier_eval_sync('receipt_signed')
        return {
            "type": "ir.actions.act_window",
            "name": _("Recibido de servicio CUN"),
            "res_model": self._name,
            "view_mode": "form",
            "res_id": self.id,
            "target": "current",
        }

    def action_view_signed_pdf(self):
        """Preview the stored PDF in the shared CUN viewer, without regenerating it."""
        self.ensure_one()
        self.check_access("read")
        if self.state != "signed" or not self.pdf_attachment_id:
            raise UserError(_("El PDF firmado aún no está disponible."))
        return {
            "name": _("Recibido firmado - %s") % (self.order_id.name or ""),
            "type": "ir.actions.act_window",
            "res_model": "cun.requisition.pdf.viewer.wizard",
            "view_mode": "form",
            "view_id": self.env.ref(
                "cun_erp_provider_management.view_cun_requisition_pdf_viewer_wizard_form"
            ).id,
            "target": "new",
            "context": {
                "default_service_receipt_id": self.id,
                "active_model": self._name,
                "active_id": self.id,
            },
        }

    def action_download_signed_pdf(self):
        self.ensure_one()
        if self.state != "signed" or not self.pdf_attachment_id:
            raise UserError(_("El PDF firmado aún no está disponible."))
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % self.pdf_attachment_id.id,
            "target": "self",
        }


class CunPurchaseServiceReceiptLine(models.Model):
    _name = "cun.purchase.service.receipt.line"
    _description = "Detalle histórico del Recibido de servicio CUN"
    _order = "id"

    receipt_id = fields.Many2one(
        "cun.purchase.service.receipt", string="Recibido CUN", required=True,
        readonly=True, ondelete="restrict", index=True,
    )
    purchase_line_id = fields.Many2one(
        "purchase.order.line", string="Línea OC", readonly=True, ondelete="restrict",
    )
    product_id = fields.Many2one("product.product", string="Servicio", readonly=True)
    description = fields.Text(string="Descripción", required=True, readonly=True)
    qty_ordered = fields.Float(string="Cantidad recibida", readonly=True, digits="Product Unit of Measure")
    product_uom_id = fields.Many2one("uom.uom", string="Unidad", readonly=True)

    def write(self, vals):
        if self.filtered(lambda line: line.receipt_id.state == "signed"):
            raise UserError(_("Las líneas de un recibido firmado no pueden modificarse."))
        raise UserError(_("El detalle del recibido se conserva exactamente como la Orden original."))

    def unlink(self):
        raise UserError(_("Las líneas del recibido CUN no pueden eliminarse."))
