from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    # Cancel queued/failed automatic notices of unresolved requests only.
    requests = env['cun.erp.budget.request'].search([('state', 'in', ('review', 'finance'))])
    mails = env['mail.mail'].search([
        ('state', 'in', ('outgoing', 'exception')),
        ('mail_message_id.model', '=', 'cun.erp.budget.request'),
        ('mail_message_id.res_id', 'in', requests.ids),
        ('mail_message_id.subject', '=like', 'CUN Presupuesto | %'),
    ])
    if mails:
        mails.cancel()
        env['mail.notification'].search([
            ('mail_mail_id', 'in', mails.ids),
            ('notification_status', 'not in', ('sent', 'canceled')),
        ]).write({'notification_status': 'canceled'})
    # Preserve V13 settings as inert historical data. No new notifications or roles.
