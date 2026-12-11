from odoo import fields, models


class HrWorkLocation(models.Model):
    _inherit = "hr.work.location"

    # Campo legado conservado únicamente para compatibilidad con bases que
    # instalaron v146-v150. Desde v151 NO controla la selección de sedes CUN.
    cun_purchase_site = fields.Boolean(
        string="Sede CUN (legado)",
        default=False,
        help=(
            "Campo legado. Desde v151 las Requisiciones usan directamente las "
            "Ubicaciones de trabajo estándar de Odoo."
        ),
    )
