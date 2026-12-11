"""Habilitacion explicita de productos para custodia."""

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    cun_custody_eligible = fields.Boolean(
        string='Habilitado para custodia CUN',
        tracking=True,
        help='Permite solicitar y cargar este producto en el módulo de custodia.',
    )

    @api.constrains('cun_custody_eligible', 'is_storable')
    def _check_custody_product_is_storable(self):
        for template in self:
            if template.cun_custody_eligible and not template.is_storable:
                raise ValidationError(_(
                    'Solo los productos con seguimiento de existencias pueden habilitarse para custodia.'
                ))


class ProductProduct(models.Model):
    _inherit = 'product.product'

    cun_custody_eligible = fields.Boolean(
        related='product_tmpl_id.cun_custody_eligible', store=True, readonly=True,
    )
