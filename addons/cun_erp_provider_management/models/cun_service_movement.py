"""Quantitative service movements for CUN purchase orders.

Receipts are signed documentary evidence; returns are immutable audit entries.
Neither operation creates stock moves.
Legacy one-per-PO signed service receipts remain immutable and count as baseline.
"""
import base64
import binascii
import math
import re

from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.float_utils import float_compare

from ..services.s3_service import CunS3Error, CunS3Service
from ..services.cun_service_report_brand import cun_service_report_logo_data_uri


class CunPurchaseServiceMovement(models.Model):
    _name = "cun.purchase.service.movement"
    _description = "Recepción firmada o devolución registrada de servicio CUN"
    _order = "id desc"
    _check_company_auto = True

    name = fields.Char(string="Consecutivo", default="Nuevo", readonly=True, copy=False, required=True)
    order_id = fields.Many2one("purchase.order", string="Orden de compra", required=True, readonly=True,
                               check_company=True, ondelete="restrict", index=True)
    company_id = fields.Many2one(related="order_id.company_id", string="Compañía", store=True, readonly=True)
    partner_id = fields.Many2one(related="order_id.partner_id", string="Proveedor", readonly=True)
    operation = fields.Selection([("receive", "Recepción"), ("return", "Devolución"),
                                  ("revalidate", "Confirmación de recibido")],
                                 string="Movimiento", required=True, readonly=True)
    line_ids = fields.One2many("cun.purchase.service.movement.line", "movement_id",
                               string="Detalle", readonly=True, copy=False)
    reason = fields.Text(string="Motivo / observaciones", readonly=True)
    signed_by = fields.Many2one("res.users", string="Registrado por", readonly=True)
    signer_name = fields.Char(string="Responsable CUN", readonly=True)
    signer_document = fields.Char(string="Documento de identificación", readonly=True)
    signer_position = fields.Char(string="Cargo", readonly=True)
    signature = fields.Binary(string="Firma del responsable CUN", readonly=True, attachment=True, copy=False)
    signed_at = fields.Datetime(string="Fecha de registro", readonly=True)
    pdf_storage_key = fields.Char(string="Ubicación PDF en S3", readonly=True, copy=False)
    pdf_s3_bucket = fields.Char(readonly=True, copy=False)

    def _cun_service_report_logo_data_uri(self):
        """Embed the already packaged CUN logo in signed PDFs."""
        return cun_service_report_logo_data_uri()

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group("purchase.group_purchase_user"):
            raise AccessError(_("Solo Compras puede registrar movimientos de servicios CUN."))
        if len(vals_list) != 1:
            raise ValidationError(_("Registre los movimientos de servicio de uno en uno."))
        for vals in vals_list:
            order = self.env["purchase.order"].browse(vals.get("order_id") or 0).exists()
            if not order or not order.cun_requisition_id or order.state not in ("purchase", "done"):
                raise UserError(_("Solo se permiten movimientos sobre órdenes CUN confirmadas."))
            if not order.cun_po_sent_at:
                raise UserError(_("Envíe primero la OC CUN al proveedor."))
            order._cun_require_initial_act_before_receipt()
            operation = vals.get("operation")
            if operation not in ("receive", "return", "revalidate"):
                raise ValidationError(_("Seleccione recepción o devolución."))
            if operation == "revalidate" and (not order.cun_service_reconfirmation_pending
                                                  or order._cun_active_service_bills()):
                raise UserError(_("La confirmación nueva requiere una factura cancelada/eliminada y ningún documento vigente."))
            if operation == "return" and order.cun_requisition_contract_required and order.cun_final_act_state in ("pending_provider", "signed"):
                raise UserError(_("El Acta Final ya fue firmada por CUN o por ambas partes. Tramite la novedad contractual antes de devolver servicios aceptados."))
            if operation == "return" and not (vals.get("reason") or "").strip():
                raise ValidationError(_("Indique el motivo de la devolución del servicio."))
            lines = vals.get("line_ids") or []
            if not lines or any(cmd[0] != 0 or len(cmd) < 3 for cmd in lines):
                raise ValidationError(_("Indique al menos una línea con cantidad válida."))
            # Serialize concurrent actions on the same PO; we re-check the actual
            # signed ledger under the lock before accepting each new movement.
            self.env.cr.execute("SELECT id FROM purchase_order WHERE id = %s FOR UPDATE", [order.id])
            order.invalidate_recordset(["cun_service_movement_ids", "cun_service_receipt_ids"])
            recorded = set()
            for command in lines:
                entry = command[2]
                line = self.env["purchase.order.line"].browse(entry.get("purchase_line_id") or 0).exists()
                if not line or line.order_id != order or line.product_id.type != "service" or line.display_type:
                    raise ValidationError(_("El detalle debe corresponder a un servicio de esta OC."))
                if line.id in recorded:
                    raise ValidationError(_("No repita un mismo servicio en el movimiento."))
                recorded.add(line.id)
                qty = float(entry.get("quantity") or 0)
                rounding = line.product_uom_id.rounding or 0.01
                if not math.isfinite(qty) or float_compare(qty, 0, precision_rounding=rounding) <= 0:
                    raise ValidationError(_("La cantidad de %(service)s debe ser mayor que cero.") % {"service": line.product_id.display_name})
                accepted = order._cun_service_accepted_quantity(line)
                available = (max(0.0, line.product_qty - accepted) if operation == "receive"
                             else max(0.0, accepted))
                if float_compare(qty, available, precision_rounding=rounding) > 0:
                    raise ValidationError(_(
                        "%(action)s: solo hay %(available)s %(unit)s disponibles para %(service)s."
                    ) % {"action": (_("Recibir") if operation == "receive" else
                                   (_("Confirmar") if operation == "revalidate" else _("Devolver"))),
                         "available": available, "unit": line.product_uom_id.name,
                         "service": line.product_id.display_name})
                entry["description"] = line.name or line.product_id.display_name
                entry["product_uom_id"] = line.product_uom_id.id
            # Receipts preserve the existing handwritten signature and S3 PDF.
            # Service returns are an auditable reversal (quantity + reason + user),
            # not a newly signed acceptance, and never require a PDF.
            if operation in ("receive", "revalidate"):
                signature = vals.get("signature")
                try:
                    raw = base64.b64decode(signature or b"", validate=True)
                except (ValueError, binascii.Error, TypeError) as err:
                    raise ValidationError(_("Dibuje una firma PNG válida.")) from err
                if not raw.startswith(b"\x89PNG\r\n\x1a\n") or not 100 <= len(raw) <= 2 * 1024 * 1024:
                    raise ValidationError(_("La firma debe ser PNG y de máximo 2 MB."))
                vals["signer_name"] = (vals.get("signer_name") or "").strip()
                if not vals["signer_name"] or len(vals["signer_name"]) > 120:
                    raise ValidationError(_("Indique un nombre de firmante válido (máximo 120 caracteres)."))
                document = (vals.get("signer_document") or "").strip()
                if document and not re.fullmatch(r"[0-9]{1,20}", document):
                    raise ValidationError(_("Documento del firmante: solo dígitos, hasta 20."))
                if len(vals.get("signer_position") or "") > 100:
                    raise ValidationError(_("El cargo admite máximo 100 caracteres."))
            else:
                # Never trust a client-supplied signature or signer on returns.
                vals.update({"signature": False, "signer_name": self.env.user.display_name,
                             "signer_document": False, "signer_position": False})
            if len(vals.get("reason") or "") > 1000:
                raise ValidationError(_("El motivo u observaciones admiten máximo 1.000 caracteres."))
            vals["name"] = "Nuevo"
            # Stamp *after* nested line creation: this timestamp also locks the
            # immutable child ledger for both signed receipts and unsigned returns.
            vals.pop("signed_by", None)
            vals.pop("signed_at", None)
            vals.pop("pdf_storage_key", None)
            vals.pop("pdf_s3_bucket", None)
        records = super().create(vals_list)
        for movement in records:
            # Finalize atomically with the child quantities. The parent and
            # children become immutable as soon as signed_at is assigned.
            super(CunPurchaseServiceMovement, movement.sudo()).write({
                "name": "CUN-SRV-%05d" % movement.id,
                "signed_by": self.env.uid,
                "signed_at": fields.Datetime.now(),
            })
            order = movement.order_id
            if movement.operation in ("receive", "revalidate"):
                pdf, _pdf_format = self.env["ir.actions.report"].sudo()._render_qweb_pdf(
                    "cun_erp_provider_management.action_report_cun_service_movement", [movement.id])
                if not pdf or not pdf.startswith(b"%PDF-"):
                    raise UserError(_("No se pudo generar la constancia PDF; el movimiento no fue registrado."))
                service = CunS3Service(self.env)
                key = service.build_cun_object_key(
                    entity_id=service.opaque_entity_id("purchase", "purchase.order", order.id),
                    role="compras", module_code="recibos_servicio_cun",
                    request_id=order.name or str(order.id), object_name="%s.pdf" % movement.name,
                )
                try:
                    response = service.upload_bytes(
                        key, pdf, content_type="application/pdf",
                        metadata={"source": "odoo-cun-service-movement", "operation": movement.operation,
                                  "purchase_order": order.name or "", "movement": movement.name},
                    )
                except CunS3Error as error:
                    raise UserError(_("No fue posible guardar la constancia en AWS S3 CUN: %s") % error) from error
                super(CunPurchaseServiceMovement, movement.sudo()).write({
                    "pdf_storage_key": key, "pdf_s3_bucket": response.get("bucket"),
                })
            # An unsigned return intentionally has no PDF/S3 key.
            order._cun_finalize_service_acceptance()
            order.order_line.invalidate_recordset(["qty_received", "qty_to_invoice"])
            order.invalidate_recordset(["invoice_status", "cun_service_receipt_signed"])
            summary = ", ".join("%s: %s" % (l.purchase_line_id.product_id.display_name, l.quantity)
                                for l in movement.line_ids)
            if movement.operation in ("receive", "revalidate"):
                message = Markup(
                    '<p><strong>Constancia de servicio CUN</strong>: {}</p><p>{}</p>'
                    '<p>Responsable: {}</p>'
                    '<p><a href="/cun/compras/servicio/{}/pdf">Ver constancia firmada (S3)</a></p>'
                ).format(escape(movement.name), escape(summary),
                         escape(movement.signer_name), movement.id)
            else:
                message = Markup(
                    '<p><strong>Devolución de servicio registrada</strong>: {}</p>'
                    '<p>{}</p><p><strong>Motivo:</strong> {}</p>'
                    '<p>Registrada por: {} — {}</p>'
                ).format(escape(movement.name), escape(summary), escape(movement.reason),
                         escape(self.env.user.display_name), escape(str(movement.signed_at)))
            order.message_post(body=message, subtype_xmlid="mail.mt_note")
            if movement.operation == "return" and any(
                l.purchase_line_id.qty_invoiced > 0 for l in movement.line_ids):
                order.message_post(body=_(
                    "Atención: se ha devuelto un servicio con cantidades previamente facturadas. "
                    "Contabilidad debe evaluar la nota de crédito del proveedor; no se altera la factura existente."
                ), subtype_xmlid="mail.mt_note")
            if order.cun_requisition_id:
                order.cun_requisition_id._cun_sync_post_purchase_flow()
            if movement.operation == "revalidate":
                # Evidencia adicional inmutable. No altera el saldo neto ni
                # vuelve a firmar el Acta Final contractual.
                order.sudo().write({"cun_service_reconfirmation_pending": False})
            if movement.operation == "receive":
                order._cun_sign_final_act_on_acceptance(
                    movement.signature, name=movement.signer_name,
                    document=movement.signer_document, position=movement.signer_position)
        return records

    def write(self, vals):
        raise UserError(_("El movimiento de servicio es inmutable. Registre otro movimiento para corregir cantidades."))

    def unlink(self):
        raise UserError(_("No se pueden eliminar movimientos de servicio registrados."))

    def action_view_pdf(self):
        self.ensure_one()
        self.check_access("read")
        if not self.pdf_storage_key:
            raise UserError(_("No hay constancia PDF disponible."))
        return {
            "type": "ir.actions.act_window", "name": _("Ver constancia firmada"),
            "res_model": "cun.requisition.pdf.viewer.wizard", "view_mode": "form",
            "view_id": self.env.ref("cun_erp_provider_management.view_cun_requisition_pdf_viewer_wizard_form").id,
            "target": "new", "context": {"default_service_movement_id": self.id},
        }

    def action_download_pdf(self):
        self.ensure_one()
        self.check_access("read")
        if not self.pdf_storage_key:
            raise UserError(_("El PDF del movimiento todavía no está disponible."))
        return {"type": "ir.actions.act_url", "url": "/cun/compras/servicio/%s/pdf?download=1" % self.id,
                "target": "self"}


class CunPurchaseServiceMovementLine(models.Model):
    _name = "cun.purchase.service.movement.line"
    _description = "Detalle registrado del movimiento de servicio CUN"

    movement_id = fields.Many2one("cun.purchase.service.movement", required=True,
                                  ondelete="restrict", readonly=True, index=True)
    purchase_line_id = fields.Many2one("purchase.order.line", required=True,
                                      readonly=True, ondelete="restrict")
    description = fields.Text(readonly=True)
    quantity = fields.Float(required=True, digits="Product Unit of Measure", readonly=True)
    product_uom_id = fields.Many2one("uom.uom", readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            movement = self.env["cun.purchase.service.movement"].browse(vals.get("movement_id") or 0).exists()
            line = self.env["purchase.order.line"].browse(vals.get("purchase_line_id") or 0).exists()
            if not movement or movement.signed_at or movement.pdf_storage_key or not line or line.order_id != movement.order_id:
                raise ValidationError(_("El detalle registrado no puede modificarse ni ampliarse."))
        return super().create(vals_list)

    def write(self, vals):
        raise UserError(_("No se permite modificar líneas registradas."))

    def unlink(self):
        raise UserError(_("Las líneas de movimientos registrados son inmutables."))
