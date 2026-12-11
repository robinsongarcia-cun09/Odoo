from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['cun.erp.budget.request'].search([('state', '=', 'finance')])._migrate_legacy_finance()
