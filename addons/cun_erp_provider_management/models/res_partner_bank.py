from odoo import fields, models


class ResPartnerBank(models.Model):
    _inherit = "res.partner.bank"

    cun_account_type = fields.Selection(
        [
            ("Ahorros", "Ahorros"),
            ("Corriente", "Corriente"),
        ],
        string="Tipo de cuenta CUN",
    )
    cun_source_application_id = fields.Many2one(
        "cun.erp.provider.application",
        string="Solicitud de proveedor CUN",
        copy=False,
        index=True,
    )
