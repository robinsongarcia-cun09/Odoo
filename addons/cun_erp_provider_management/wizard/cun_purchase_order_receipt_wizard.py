from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.float_utils import float_compare, float_is_zero


class CunPurchaseOrderReceiptWizard(models.TransientModel):
    _name = "cun.purchase.order.receipt.wizard"
    _description = "Registrar recepción manual CUN"

    order_id = fields.Many2one(
        "purchase.order",
        string="Orden de compra",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    line_ids = fields.One2many(
        "cun.purchase.order.receipt.wizard.line",
        "wizard_id",
        string="Cantidades a recibir",
    )

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        order = self.env["purchase.order"].browse(
            self.env.context.get("default_order_id") or self.env.context.get("active_id")
        ).exists()
        if not order:
            return values

        order._cun_require_ready_for_receipt()
        pending = order._cun_manual_receipt_lines(pending_only=True)
        if not pending:
            raise UserError(
                _(
                    "Esta Orden no tiene líneas de recepción manual pendientes. "
                    "Si el producto genera movimientos de inventario, use la Recepción estándar de Odoo."
                )
            )

        values["order_id"] = order.id
        values["line_ids"] = [
            (
                0,
                0,
                {
                    "purchase_line_id": line.id,
                    "qty_to_receive": max((line.product_qty or 0.0) - (line.qty_received or 0.0), 0.0),
                },
            )
            for line in pending
        ]
        return values

    def action_confirm(self):
        self.ensure_one()
        order = self.order_id
        order._cun_require_ready_for_receipt()

        received_rows = []
        for wizard_line in self.line_ids:
            purchase_line = wizard_line.purchase_line_id.exists()
            if not purchase_line or purchase_line.order_id != order:
                raise ValidationError(_("La línea de recepción no pertenece a esta Orden de compra."))
            if purchase_line.qty_received_method != "manual":
                raise ValidationError(
                    _(
                        "El producto '%s' usa recepción de inventario y no puede recibirse manualmente desde este asistente."
                    )
                    % (purchase_line.product_id.display_name or purchase_line.name)
                )

            rounding = purchase_line.product_uom_id.rounding or 0.01
            qty = wizard_line.qty_to_receive or 0.0
            if float_compare(qty, 0.0, precision_rounding=rounding) < 0:
                raise ValidationError(_("La cantidad a recibir no puede ser negativa."))
            if float_is_zero(qty, precision_rounding=rounding):
                continue

            remaining = max(
                (purchase_line.product_qty or 0.0) - (purchase_line.qty_received or 0.0),
                0.0,
            )
            if float_compare(qty, remaining, precision_rounding=rounding) > 0:
                raise ValidationError(
                    _(
                        "La cantidad a recibir de '%(product)s' (%(qty)s) supera la cantidad pendiente (%(remaining)s)."
                    )
                    % {
                        "product": purchase_line.product_id.display_name or purchase_line.name,
                        "qty": qty,
                        "remaining": remaining,
                    }
                )

            purchase_line.write({"qty_received": (purchase_line.qty_received or 0.0) + qty})
            received_rows.append(
                "%s: %s %s"
                % (
                    purchase_line.product_id.display_name or purchase_line.name,
                    qty,
                    purchase_line.product_uom_id.display_name or "",
                )
            )

        if not received_rows:
            raise UserError(_("Indique al menos una cantidad a recibir."))

        order.order_line.invalidate_recordset(["qty_received"])
        order.invalidate_recordset(["order_line"])
        if order.cun_requisition_id:
            order.cun_requisition_id.sudo()._cun_sync_post_purchase_flow()

        order.message_post(
            body=Markup(
                "<p><strong>Recepción manual CUN registrada.</strong></p>"
                "<p>{}</p>"
            ).format(escape(" · ".join(received_rows))),
            subtype_xmlid="mail.mt_note",
        )
        return {"type": "ir.actions.client", "tag": "reload"}


class CunPurchaseOrderReceiptWizardLine(models.TransientModel):
    _name = "cun.purchase.order.receipt.wizard.line"
    _description = "Línea de recepción manual CUN"

    wizard_id = fields.Many2one(
        "cun.purchase.order.receipt.wizard",
        required=True,
        ondelete="cascade",
    )
    purchase_line_id = fields.Many2one(
        "purchase.order.line",
        string="Línea de Orden",
        required=True,
        readonly=True,
    )
    product_id = fields.Many2one(
        related="purchase_line_id.product_id",
        string="Producto / servicio",
        readonly=True,
    )
    product_uom_id = fields.Many2one(
        related="purchase_line_id.product_uom_id",
        string="Unidad",
        readonly=True,
    )
    ordered_qty = fields.Float(
        related="purchase_line_id.product_qty",
        string="Pedido",
        readonly=True,
        digits="Product Unit of Measure",
    )
    received_qty = fields.Float(
        related="purchase_line_id.qty_received",
        string="Ya recibido",
        readonly=True,
        digits="Product Unit of Measure",
    )
    remaining_qty = fields.Float(
        string="Pendiente",
        compute="_compute_remaining_qty",
        digits="Product Unit of Measure",
    )
    qty_to_receive = fields.Float(
        string="Recibir ahora",
        digits="Product Unit of Measure",
    )

    @api.depends("ordered_qty", "received_qty")
    def _compute_remaining_qty(self):
        for line in self:
            line.remaining_qty = max((line.ordered_qty or 0.0) - (line.received_qty or 0.0), 0.0)
