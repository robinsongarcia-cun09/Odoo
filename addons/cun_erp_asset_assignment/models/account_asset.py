"""Native accounting stays authoritative for creation and depreciation."""
from odoo import api, models, _
from odoo.exceptions import AccessError, ValidationError


class AccountAsset(models.Model):
    _inherit = 'account.asset'

    @api.model_create_multi
    def create(self, vals_list):
        # This context is set ONLY by the explicit action on a CUN registry.
        registry_id = self.env.context.get('cun_asset_registry_id')
        if not registry_id:
            return super().create(vals_list)
        if (not isinstance(registry_id, int) or isinstance(registry_id, bool)
                or len(vals_list) != 1):
            raise ValidationError(_('La creación guiada debe corresponder a un solo activo CUN.'))
        registry = self.env['cun.asset.registry'].browse(registry_id).exists()
        if not registry:
            raise ValidationError(_('El registro patrimonial de origen ya no existe.'))
        registry._require_accounting_user()
        if registry.account_asset_id:
            raise ValidationError(_('Este registro ya tiene un activo contable vinculado.'))
        assets = super().create(vals_list)
        registry._link_native_asset(assets)
        return assets
