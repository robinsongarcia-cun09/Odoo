from odoo import _, fields, models
from odoo.exceptions import UserError


class CunApprovalRefusalWizard(models.TransientModel):
    _name = "cun.approval.refusal.wizard"
    _description = "Confirmar rechazo de Requisición CUN"

    request_id = fields.Many2one(
        "approval.request",
        string="Requisición",
        required=True,
        readonly=True,
    )
    reason = fields.Text(
        string="Motivo del rechazo",
        required=True,
    )

    def action_confirm(self):
        self.ensure_one()
        reason = (self.reason or "").strip()
        if not reason:
            raise UserError(_("Debe indicar el motivo del rechazo."))
        request = self.request_id.exists()
        if not request or not request.cun_is_cpe_request or request.request_status != "pending":
            raise UserError(_("La requisición CUN ya no está pendiente de aprobación."))
        # The parent action retains native approver permissions and moves state.
        request.with_context(cun_cpe_refusal_reason=reason).action_refuse()
        return {"type": "ir.actions.client", "tag": "reload"}
