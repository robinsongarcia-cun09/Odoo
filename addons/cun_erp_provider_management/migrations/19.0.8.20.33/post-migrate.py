"""Switch future CUN requisitions to RQ without editing historical references.

The numbering continues from the prior CPE sequence, even if Odoo creates a
new sequence for the approval category when its sequence code changes.
"""
import logging
from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)
_KEY = 'cun_erp_provider_management.rq_previous_sequence_id'


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    category = env.ref(
        'cun_erp_provider_management.approval_category_cun_goods_services',
        raise_if_not_found=False,
    )
    if not category:
        return
    conf = env['ir.config_parameter'].sudo()
    old_sequence_id = conf.get_param(_KEY)
    conf.search([('key', '=', _KEY)]).unlink()
    old_sequence = env['ir.sequence'].sudo().browse(int(old_sequence_id)).exists() if old_sequence_id and old_sequence_id.isdigit() else env['ir.sequence']
    if category.sequence_code != 'RQ':
        category.write({'sequence_code': 'RQ'})
    sequence = category.sequence_id.sudo()
    if not sequence:
        _logger.warning('CUN RQ: categoría de aprobaciones sin secuencia asociada.')
        return
    if old_sequence and old_sequence != sequence:
        next_number = max(sequence.number_next_actual, old_sequence.number_next_actual)
        if sequence.number_next_actual < next_number:
            sequence.write({'number_next_actual': next_number})
    if sequence.prefix != 'RQ':
        sequence.write({'prefix': 'RQ'})
    _logger.info('CUN: secuencia de Requisiciones RQ activa, número siguiente %s.', sequence.number_next_actual)
