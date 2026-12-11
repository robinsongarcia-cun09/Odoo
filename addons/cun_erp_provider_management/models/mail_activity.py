from odoo import fields, models


class MailActivity(models.Model):
    _inherit = "mail.activity"

    # Technical marker used only by the CUN requisition/provider workflows.
    # It lets the module complete its own activities automatically without
    # ever touching manual activities created by users in the chatter.
    cun_flow_code = fields.Char(
        string="Código de flujo CUN",
        index=True,
        copy=False,
    )
