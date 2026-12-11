import re

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.tools.mail import email_normalize

GROUP = 'cun_erp_budget_management.group_budget_'


def budget_email_address(value):
    """Single address only; reject known reserved/demo domains, not a DNS check."""
    if not value or any(c in value for c in ('\r', '\n')):
        return False
    address = email_normalize(value, strict=True)
    if not address or '@' not in address:
        return False
    local, domain = address.rsplit('@', 1)
    domain = domain.lower().rstrip('.')
    if not local or any(c.isspace() for c in local) or not all(
            re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label)
            for label in domain.split('.')):
        return False
    reserved = ('example.com', 'example.net', 'example.org', 'localhost', 'local', 'test', 'invalid', 'example')
    if '.' not in domain or any(domain == suffix or domain.endswith('.' + suffix) for suffix in reserved):
        return False
    return address


class CunBudgetNotificationConfig(models.Model):
    _name = 'cun.erp.budget.notification.config'
    _description = 'Configuración histórica de notificaciones presupuestales CUN'
    _rec_name = 'company_id'
    _order = 'company_id'

    company_id = fields.Many2one('res.company', string='Compañía', required=True, default=lambda self: self.env.company, ondelete='cascade')
    enabled = fields.Boolean('Notificar por correo al enviar', default=False, help='Desactivado: las solicitudes siguen apareciendo en Mis revisiones, sin correo automático de revisión.')
    recipient_id = fields.Many2one('res.users', string='Responsable de recibir correos', ondelete='restrict', help='Un único Revisor o Administrador presupuestal de la compañía. No cambia los permisos de aprobación de los demás revisores.')
    recipient_email = fields.Char('Correo del responsable', related='recipient_id.email', readonly=True)
    reviewer_group_id = fields.Integer(compute='_compute_reviewer_group_id')
    _one_company = models.Constraint('UNIQUE(company_id)', 'Solo puede existir una configuración de correo por compañía.')

    def _compute_reviewer_group_id(self):
        for rec in self:
            rec.reviewer_group_id = self.env.ref(GROUP + 'reviewer').id

    @api.constrains('company_id', 'recipient_id', 'enabled')
    def _check_recipient(self):
        for rec in self:
            user = rec.recipient_id.sudo()
            if user and (not user.active or user.share or rec.company_id not in user.company_ids or not user.has_group(GROUP + 'reviewer')):
                raise ValidationError(_('Seleccione un Revisor o Administrador activo y habilitado en la compañía.'))
            if rec.enabled and (not user or not budget_email_address(user.email)):
                raise ValidationError(_('Para activar el correo, configure un responsable con una dirección válida que no sea de demostración.'))
