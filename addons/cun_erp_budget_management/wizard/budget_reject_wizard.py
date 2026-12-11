from odoo import fields, models, _
from odoo.exceptions import AccessError


class CunBudgetRejectWizard(models.TransientModel):
    _name = 'cun.erp.budget.reject.wizard'
    _description = 'Motivo de rechazo de solicitud presupuestal CUN'

    request_id = fields.Many2one('cun.erp.budget.request', string='Solicitud', required=True, readonly=True, ondelete='cascade')
    reason = fields.Text(string='Motivo del rechazo', required=True)

    def action_confirm_rejection(self):
        self.ensure_one()
        self.check_access('read')
        if not (self.env.user.has_group('cun_erp_budget_management.group_budget_reviewer') or self.env.user.has_group('cun_erp_budget_management.group_budget_manager')):
            raise AccessError(_('No tiene permiso para rechazar solicitudes presupuestales.'))
        # No sudo: the request method enforces ACLs, company, role, state,
        # beneficiary self-decision prevention and concurrency even for crafted RPC calls.
        self.request_id._reject_with_reason(self.reason)
        return {'type': 'ir.actions.act_window_close'}
