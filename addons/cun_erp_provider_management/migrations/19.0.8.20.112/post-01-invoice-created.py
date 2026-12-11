"""Move the default final Purchasing survey to draft-invoice creation.

Only update purchase orders without an activated closing survey, never completed
surveys or historical orders. Preserve other deliberately configured moments.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    Templates = env['cun.supplier.evaluation.template'].sudo().with_context(active_test=False)
    templates = Templates.search([
        ('phase', '=', 'closing'),
        ('trigger_event', 'in', ('legacy', 'order_completed')),
    ])
    if templates:
        templates.write({'trigger_event': 'invoice_created'})

    orders = env['purchase.order'].sudo().search([
        ('cun_requisition_id', '!=', False),
        ('state', '=', 'purchase'),
        ('cun_supplier_eval_config_frozen', '=', True),
    ])
    updated = 0
    activated = 0
    for order in orders:
        if order.cun_supplier_evaluation_ids.filtered(lambda e: e.phase == 'closing'):
            continue
        original = order.cun_supplier_eval_trigger_plan or {}
        if original.get('closing') != 'order_completed':
            continue
        new_plan = dict(original)
        new_plan['closing'] = 'invoice_created'
        order.write({'cun_supplier_eval_trigger_plan': new_plan})
        updated += 1
        if order._cun_eval_event_has_happened('invoice_created'):
            order._cun_try_supplier_eval_sync('invoice_created')
            activated += 1
    _logger.info('CUN invoice-created evaluation migration: templates=%s, '
                 'open orders=%s, already billed=%s', len(templates), updated, activated)
