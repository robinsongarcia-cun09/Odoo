from odoo import fields, models
from odoo.exceptions import ValidationError


class CunErpProviderChangeRejectionWizard(models.TransientModel):
    _name = "cun.erp.provider.change.rejection.wizard"
    _description = "Reject CUN Provider Change Request"

    change_request_id = fields.Many2one(
        "cun.erp.provider.change.request",
        required=True,
        readonly=True,
    )
    rejection_reason = fields.Text(
        string="Motivo de rechazo",
        required=True,
    )

    def action_confirm_rejection(self):
        self.ensure_one()
        reason = (self.rejection_reason or "").strip()
        if not reason:
            raise ValidationError("El motivo de rechazo es obligatorio.")
        self.change_request_id.action_reject(reason)
        return {"type": "ir.actions.act_window_close"}
