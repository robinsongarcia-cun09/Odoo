from odoo import fields, models


class CunAssetNonreturnWizard(models.TransientModel):
    _name = 'cun.asset.nonreturn.wizard'
    _description = 'Constancia de no devolución de activos'

    assignment_id = fields.Many2one('cun.asset.assignment', required=True, readonly=True, string='Operación')
    reason = fields.Text(required=True, string='Motivo / novedad', help='Registre los hechos comprobados: ausencia de respuesta, no entrega u otra novedad. No implica autorización de descuento.')

    def action_confirm(self):
        self.ensure_one()
        self.check_access('write')
        self.assignment_id._record_nonreturn(self.reason)
        return {'type':'ir.actions.act_window_close'}
