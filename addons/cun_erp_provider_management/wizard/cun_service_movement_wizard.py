"""Modal for signed service acceptance and audit-only quantity reversals."""
import re

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.float_utils import float_compare


class CunServiceMovementWizard(models.TransientModel):
    _name = "cun.service.movement.wizard"
    _description = "Recibir o devolver cantidades de servicio CUN"

    order_id = fields.Many2one("purchase.order", required=True, readonly=True)
    operation = fields.Selection([("receive", "Recibir"), ("return", "Devolver"),
                                   ("revalidate", "Confirmar recibido anterior")], required=True, readonly=True)
    line_ids = fields.One2many("cun.service.movement.wizard.line", "wizard_id", string="Servicios")
    reason = fields.Text(string="Motivo / observaciones", help="En devoluciones es obligatorio indicar el motivo; máximo 1.000 caracteres.")
    signer_name = fields.Char(string="Nombre del firmante", default=lambda self: self.env.user.display_name)
    signer_document = fields.Char(string="Documento del firmante", help="Solo números; máximo 20 dígitos.")
    signer_position = fields.Char(string="Cargo del firmante")
    signature = fields.Binary(string="Firma del responsable CUN", attachment=False)

    @api.model
    def default_get(self, fields_list):
        vals = super().default_get(fields_list)
        order = self.env["purchase.order"].browse(self.env.context.get("default_order_id") or 0).exists()
        operation = self.env.context.get("default_operation") or "receive"
        if not order or not order.cun_requisition_id or operation not in ("receive", "return", "revalidate"):
            raise UserError(_("Se requiere una Orden CUN y una operación válida."))
        vals.update({"order_id": order.id, "operation": operation})
        if "line_ids" in fields_list:
            commands = []
            for line in order._cun_service_receipt_lines():
                accepted = order._cun_service_accepted_quantity(line)
                available = max(0.0, line.product_qty - accepted) if operation == "receive" else max(0.0, accepted)
                if float_compare(available, 0, precision_rounding=line.product_uom_id.rounding or 0.01) <= 0:
                    continue
                commands.append((0, 0, {
                    "purchase_line_id": line.id,
                    "qty_ordered": line.product_qty,
                    "qty_accepted": accepted,
                    "qty_available": available,
                    "quantity": available if operation == "revalidate" else 0.0,
                }))
            vals["line_ids"] = commands
        return vals

    def action_confirm(self):
        self.ensure_one()
        order = self.order_id
        order._cun_require_ready_for_receipt()
        if self.operation == "revalidate" and (not order.cun_service_reconfirmation_pending
                                               or order._cun_active_service_bills()):
            raise UserError(_("Ya no corresponde confirmar un recibido anterior de servicio."))
        if self.operation == "receive" and order._cun_active_service_bills():
            raise UserError(_("Ya existe una factura de proveedor vigente para esta OC."))
        if self.operation == "return" and order.cun_requisition_contract_required and order.cun_final_act_state in ("pending_provider", "signed"):
            raise UserError(_("El Acta Final ya registra firma CUN. Tramite la novedad contractual antes de devolver un servicio."))
        rows = []
        for line in self.line_ids:
            rounding = line.purchase_line_id.product_uom_id.rounding or 0.01
            if float_compare(line.quantity, 0, precision_rounding=rounding) < 0:
                raise ValidationError(_("No se permiten cantidades negativas."))
            if float_compare(line.quantity, 0, precision_rounding=rounding) == 0:
                continue
            rows.append((0, 0, {"purchase_line_id": line.purchase_line_id.id, "quantity": line.quantity}))
        if not rows:
            raise ValidationError(_("Indique una cantidad mayor que cero en al menos un servicio."))
        if self.operation == "return" and not (self.reason or "").strip():
            raise ValidationError(_("Es obligatorio explicar por qué devuelve el servicio."))
        vals = {
            "order_id": order.id, "operation": self.operation,
            "line_ids": rows, "reason": self.reason or "",
        }
        if self.operation in ("receive", "revalidate"):
            if not (self.signer_name or "").strip() or len(self.signer_name) > 120:
                raise ValidationError(_("Indique el nombre del responsable (máximo 120 caracteres)."))
            if self.signer_document and not re.fullmatch(r"[0-9]{1,20}", self.signer_document):
                raise ValidationError(_("El documento debe contener solo dígitos (máximo 20)."))
            if len(self.signer_position or "") > 100:
                raise ValidationError(_("El cargo admite máximo 100 caracteres."))
            vals.update({"signature": self.signature, "signer_name": self.signer_name,
                         "signer_document": self.signer_document or "",
                         "signer_position": self.signer_position or ""})
        self.env["cun.purchase.service.movement"].create(vals)
        return {"type": "ir.actions.client", "tag": "reload"}


class CunServiceMovementWizardLine(models.TransientModel):
    _name = "cun.service.movement.wizard.line"
    _description = "Detalle para recibir o devolver servicio"

    wizard_id = fields.Many2one("cun.service.movement.wizard", required=True, ondelete="cascade")
    purchase_line_id = fields.Many2one("purchase.order.line", required=True, readonly=True)
    qty_ordered = fields.Float(string="Contratado", readonly=True, digits="Product Unit of Measure")
    qty_accepted = fields.Float(string="Aceptado neto", readonly=True, digits="Product Unit of Measure")
    qty_available = fields.Float(string="Disponible", readonly=True, digits="Product Unit of Measure")
    quantity = fields.Float(
        string="Cantidad a registrar", digits="Product Unit of Measure",
        help="Solo números. En recepción no supere el pendiente; en devolución no supere lo ya aceptado.",
    )

    @api.constrains("quantity", "qty_available")
    def _check_qty(self):
        for line in self:
            rounding = line.purchase_line_id.product_uom_id.rounding or 0.01
            if float_compare(line.quantity, 0, precision_rounding=rounding) < 0 or float_compare(
                line.quantity, line.qty_available, precision_rounding=rounding
            ) > 0:
                raise ValidationError(_("La cantidad debe estar entre 0 y el disponible del servicio."))
