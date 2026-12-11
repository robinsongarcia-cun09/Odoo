from odoo import _, fields, models
from odoo.exceptions import UserError


class CunRequisitionCancelWizard(models.TransientModel):
    _name = "cun.requisition.cancel.wizard"
    _description = "Cancelar Requisición de compras CUN"

    request_id = fields.Many2one(
        "approval.request",
        string="Requisición",
        required=True,
        readonly=True,
    )
    reason = fields.Text(
        string="Motivo de cancelación",
        required=True,
        help=(
            "Explique por qué la Requisición debe detenerse durante la "
            "Gestión de cotización."
        ),
    )

    def action_confirm(self):
        self.ensure_one()
        if not self.request_id:
            raise UserError(_("No se encontró la Requisición."))

        self.request_id._cun_cancel_quotation(self.reason)
        return {"type": "ir.actions.client", "tag": "reload"}
