from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResPartnerCategory(models.Model):
    _inherit = "res.partner.category"

    cun_external_id = fields.Integer(
        string="ID externo",
        index=True,
        help="Identificador externo opcional usado por integraciones/migraciones.",
    )
    cun_external_code = fields.Char(
        string="Código externo",
        index=True,
        help="Código externo opcional. Normalmente se usa en categorías principales.",
    )
    cun_is_provider_category = fields.Boolean(
        string="Categoría de proveedor CUN",
        default=False,
        index=True,
    )
    cun_provider_category_type = fields.Selection(
        [
            ("category", "Categoría"),
            ("subcategory", "Subcategoría"),
        ],
        string="Tipo",
        compute="_compute_cun_provider_category_type",
    )

    @api.depends("parent_id")
    def _compute_cun_provider_category_type(self):
        for category in self:
            category.cun_provider_category_type = (
                "subcategory" if category.parent_id else "category"
            )

    @api.constrains("cun_is_provider_category", "parent_id")
    def _check_cun_provider_category_hierarchy(self):
        for category in self:
            if not category.cun_is_provider_category or not category.parent_id:
                continue
            if not category.parent_id.cun_is_provider_category:
                raise ValidationError(
                    _(
                        "La Categoría padre debe pertenecer al catálogo de proveedores CUN."
                    )
                )
            if category.parent_id.parent_id:
                raise ValidationError(
                    _(
                        "El catálogo de proveedores CUN admite únicamente dos niveles: "
                        "Categoría y Subcategoría."
                    )
                )
