"""Repair missing CUN draft contracts for existing linked purchase orders.

No legal dates, signatures or active contract states are invented. The repair
is idempotent and never links a PO to a requisition by guessing its origin.
"""
import logging

from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    PurchaseOrder = env['purchase.order'].sudo()
    requests = PurchaseOrder.search([
        ('cun_requisition_id', '!=', False),
        ('state', '!=', 'cancel'),
    ]).mapped('cun_requisition_id')
    repaired = 0
    skipped = 0
    for request in requests:
        if (not request.cun_is_cpe_request or request.request_status != 'approved'
                or not request.cun_requires_contract):
            skipped += 1
            continue
        try:
            with cr.savepoint():
                request.with_context(
                    cun_contract_auto_sync=True
                )._cun_ensure_contract_dossier_for_orders()
                repaired += 1
        except Exception:
            # A corrupt legacy contract must not block the entire module
            # upgrade. Leave its records unchanged and report the ID in logs.
            _logger.exception(
                'CUN contract backfill failed for requisition id=%s (%s)',
                request.id, request.name,
            )
    _logger.info(
        'CUN contract backfill: checked=%s synced=%s skipped=%s',
        len(requests), repaired, skipped,
    )
