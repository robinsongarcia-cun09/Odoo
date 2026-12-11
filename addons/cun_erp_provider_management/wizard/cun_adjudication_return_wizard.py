from odoo import _, fields, models
from odoo.exceptions import UserError


class CunAdjudicationReturnWizard(models.TransientModel):
    _name = "cun.adjudication.return.wizard"
    _description = "Devolver adjudicación al Cotizador CUN"

    request_id = fields.Many2one(
        "approval.request",
        string="Requisición",
        required=True,
        readonly=True,
    )
    reason = fields.Text(
        string="Motivo de devolución",
        required=True,
        help=(
            "Explique qué debe corregir el Cotizador antes de volver a enviar "
            "la adjudicación a validación."
        ),
    )

    def action_confirm(self):
        self.ensure_one()
        if not self.request_id:
            raise UserError(_("No se encontró la Requisición."))
        self.request_id._cun_return_adjudication(self.reason)
        return {"type": "ir.actions.client", "tag": "reload"}
