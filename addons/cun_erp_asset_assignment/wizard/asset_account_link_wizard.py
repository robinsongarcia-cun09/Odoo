"""Short accounting-only linking assistant."""
from odoo import fields, models, _
from odoo.exceptions import AccessError, ValidationError


class CunAssetAccountLinkWizard(models.TransientModel):
    _name = 'cun.asset.account.link.wizard'
    _description = 'Vincular registro patrimonial CUN con activo contable nativo'
    registry_id = fields.Many2one('cun.asset.registry', string='Registro patrimonial', required=True, readonly=True)
    company_id = fields.Many2one(related='registry_id.company_id', string='Compañía', readonly=True)
    account_asset_id = fields.Many2one(
        'account.asset', string='Activo contable existente', required=True,
        domain="[('company_id', '=', company_id)]",
    )

    def action_confirm(self):
        self.ensure_one()
        if not self.env.user.has_group('cun_erp_asset_assignment.group_cun_asset_manager'):
            raise AccessError(_('Necesita el rol Gestor o Administrador de activos CUN.'))
        if not self.env.user.has_group('account.group_account_user'):
            raise AccessError(_('Solo Contabilidad puede vincular un activo contable.'))
        if self.registry_id.company_id != self.account_asset_id.company_id:
            raise ValidationError(_('El activo contable debe pertenecer a la misma compañía.'))
        self.registry_id._link_native_asset(self.account_asset_id)
        return {'type': 'ir.actions.act_window_close'}
