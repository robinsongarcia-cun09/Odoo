"""Enlaces de firma CUN de alcance limitado, sin dependencia de res.users.

El token en claro solo viaja en el correo. En PostgreSQL se conserva su SHA-256.
La posesión de la URL es la prueba de acceso; no equivale a identidad certificada.
"""
import hashlib
import re
import hmac
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class CunAssetPortalInvitation(models.Model):
    _name = 'cun.asset.portal.invitation'
    _description = 'Invitación privada de firma de activos CUN'
    _order = 'create_date desc'
    _check_company_auto = True

    assignment_id = fields.Many2one('cun.asset.assignment', string='Solicitud', required=True, index=True,
                                    ondelete='cascade', check_company=True)
    company_id = fields.Many2one(related='assignment_id.company_id', string='Compañía', store=True, readonly=True)
    expected_employee_id = fields.Many2one('hr.employee', readonly=True, copy=False, ondelete='restrict')
    phase = fields.Selection([('delivery', 'Entrega'), ('return', 'Devolución')], string='Tipo de acta', required=True)
    token_hash = fields.Char(string='Huella de seguridad del enlace', required=True, index=True, copy=False, readonly=True)
    expires_at = fields.Datetime(string='Vencimiento del enlace', required=True, readonly=True)
    used_at = fields.Datetime(string='Fecha de uso', readonly=True, copy=False)
    revoked_at = fields.Datetime(string='Fecha de revocación', readonly=True, copy=False)

    @api.model
    def _find_valid(self, token, phase=None):
        if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}', token):
            return self.browse()
        digest = hashlib.sha256(token.encode('ascii', errors='ignore')).hexdigest()
        invitation = self.sudo().search([('token_hash', '=', digest)], limit=1)
        if not invitation or not hmac.compare_digest(invitation.token_hash or '', digest):
            return self.browse()
        if phase and invitation.phase != phase:
            return self.browse()
        if invitation.used_at or invitation.revoked_at or invitation.expires_at <= fields.Datetime.now():
            return self.browse()
        assignment = invitation.assignment_id
        expected_state = 'awaiting_signature' if invitation.phase == 'delivery' else 'return_signature'
        if not assignment.exists() or assignment.state != expected_state:
            return self.browse()
        if assignment['%s_employee_signature' % invitation.phase]:
            return self.browse()
        if assignment.warehouse_shared:
            return self.browse()
        if assignment.assignment_type == 'shared':
            if invitation.expected_employee_id != assignment.employee_id:
                return self.browse()
            try:
                assignment._validate_shared(check_active=False)
            except (ValidationError, UserError):
                return self.browse()
        return invitation

    def unlink(self):
        if not self.env.su and not self.env.user.has_group('cun_erp_asset_assignment.group_cun_asset_admin'):
            raise AccessError(_('Solo el administrador puede administrar invitaciones.'))
        return super().unlink()
