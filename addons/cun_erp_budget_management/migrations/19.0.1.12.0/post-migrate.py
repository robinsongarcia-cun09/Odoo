from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    # Automatic budget notices only, including prior stages and untracked older messages.
    # Do not touch sent mail, manual chatter messages with different subjects, or other modules.
    mails = env['mail.mail'].search([
        ('state', 'in', ('outgoing', 'exception')),
        ('mail_message_id.model', '=', 'cun.erp.budget.request'),
        ('mail_message_id.subject', '=like', 'CUN Presupuesto | %'),
    ])
    if mails:
        mails.cancel()
        env['mail.notification'].search([
            ('mail_mail_id', 'in', mails.ids),
            ('notification_status', 'not in', ('sent', 'canceled')),
        ]).write({'notification_status': 'canceled'})
    # No automatic recipient, no automatic resend, no role changes.
