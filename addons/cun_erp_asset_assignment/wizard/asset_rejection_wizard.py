"""Ventana de rechazo para RR. HH. / gestor CUN. No altera inventario."""
from odoo import fields, models, _
from odoo.exceptions import UserError


class CunAssetRejectionWizard(models.TransientModel):
    _name = 'cun.asset.rejection.wizard'
    _description = 'Confirmación de rechazo de solicitud CUN'

    assignment_id = fields.Many2one(
        'cun.asset.assignment', string='Solicitud', required=True, readonly=True,
        ondelete='cascade',
    )
    reason = fields.Text(
        string='Motivo del rechazo', required=True,
        help='El motivo debe ser concreto y quedará registrado en el historial de la solicitud.',
    )

    def action_confirm(self):
        self.ensure_one()
        reason = (self.reason or '').strip()
        if not reason:
            raise UserError(_('Debe escribir el motivo del rechazo.'))
        self.assignment_id.action_reject(reason=reason)
        return {'type': 'ir.actions.act_window_close'}
