from odoo import fields, models
from odoo.exceptions import UserError


class CunErpProviderRejectionWizard(models.TransientModel):
    _name = "cun.erp.provider.rejection.wizard"
    _description = "CUN Provider Rejection Wizard"

    application_id = fields.Many2one(
        "cun.erp.provider.application",
        string="Solicitud",
        required=True,
        readonly=True,
    )
    rejection_reason = fields.Text(
        string="Motivo del rechazo",
        required=True,
    )

    def action_confirm_reject(self):
        self.ensure_one()
        if self.application_id.state != "under_review":
            raise UserError(
                self.env._("Only applications under review can be rejected.")
            )
        self.application_id.action_reject(self.rejection_reason)
        return {"type": "ir.actions.act_window_close"}
