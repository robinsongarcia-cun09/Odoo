"""Remember CUN's existing approval sequence before changing its code.

Approval categories may generate a fresh ir.sequence on code changes. Keep the
previous sequence identity so post-migrate can continue its counter safely.
"""
from odoo import api, SUPERUSER_ID


_KEY = 'cun_erp_provider_management.rq_previous_sequence_id'


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    category = env.ref(
        'cun_erp_provider_management.approval_category_cun_goods_services',
        raise_if_not_found=False,
    )
    if category and category.sequence_id:
        env['ir.config_parameter'].sudo().set_param(_KEY, str(category.sequence_id.id))
