"""Product selector for CUN comparison wizard. Explicitly registered via wizard/__init__.py."""
from odoo import _, api, fields, models

class CunRequisitionPriceComparisonProductChoice(models.TransientModel):
    _name = "cun.requisition.price.comparison.product.choice"
    _description = "Navegación por producto del comparador CUN"
    _order = "id"

    wizard_id = fields.Many2one(
        "cun.requisition.price.comparison.wizard", required=True,
        ondelete="cascade", index=True,
    )
    request_line_id = fields.Many2one(
        "approval.product.line", required=True, readonly=True,
    )
    product_name = fields.Char(compute="_compute_product_information", string="Producto")
    offer_count = fields.Integer(compute="_compute_product_information", string="Ofertas")
    chosen_supplier = fields.Char(compute="_compute_product_information", string="Ganador")
    is_focused = fields.Boolean(compute="_compute_product_information", string="En revisión")

    @api.depends("request_line_id", "wizard_id.selected_request_line_id",
                 "request_line_id.cun_awarded_vendor_id", "wizard_id.correction_line_ids")
    def _compute_product_information(self):
        for choice in self:
            line = choice.request_line_id
            choice.product_name = (line.cun_external_description or line.description or line.product_id.display_name or _("Producto"))
            choice.offer_count = len(choice.wizard_id.correction_line_ids.filtered(
                lambda offer: offer.request_line_id == line
            ))
            choice.chosen_supplier = line.cun_awarded_vendor_id.display_name or _("Pendiente")
            choice.is_focused = choice.wizard_id.selected_request_line_id == line

    def action_focus_product(self):
        self.ensure_one()
        request = self.wizard_id.request_id
        request._cun_check_can_manage_quotation()
        self.wizard_id.selected_request_line_id = self.request_line_id
        return {
            "type": "ir.actions.act_window",
            "name": _("Comparación de ofertas - %s") % request.name,
            "res_model": "cun.requisition.price.comparison.wizard",
            "view_mode": "form", "res_id": self.wizard_id.id, "target": "new",
        }
