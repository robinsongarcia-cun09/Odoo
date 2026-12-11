from odoo import _, fields, models
from odoo.exceptions import UserError


class CunApprovalCorrectionWizard(models.TransientModel):
    _name = "cun.approval.correction.wizard"
    _description = "Devolver CPE-FO02 para corrección"

    request_id = fields.Many2one(
        "approval.request",
        string="Requerimiento",
        required=True,
        readonly=True,
    )
    reason = fields.Text(
        string="Motivo de la corrección",
        required=True,
    )

    def action_confirm(self):
        self.ensure_one()
        reason = (self.reason or "").strip()
        if not reason:
            raise UserError(_("Debe indicar el motivo de la corrección."))

        self.request_id._cun_return_for_correction(reason)
        return {"type": "ir.actions.act_window_close"}
