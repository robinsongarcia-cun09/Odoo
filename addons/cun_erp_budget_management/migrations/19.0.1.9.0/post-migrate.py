from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    # Preserve radicados, HR snapshots and previously sent mail. No automatic resend.
    requests = env['cun.erp.budget.request'].search([
        ('state', '=', 'review'), ('last_notice_stage', '=', 'review'),
    ])
    for request in requests:
        request._cancel_obsolete_review_mails()
