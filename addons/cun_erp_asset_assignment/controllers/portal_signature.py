"""Portal de firma sin cuenta de Odoo, con URL de alcance único y protección CSRF."""
import base64
import binascii
import logging

from odoo import http, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http import request

_logger = logging.getLogger(__name__)


def _headers():
    return [
        ('Cache-Control', 'no-store, no-cache, private, max-age=0'),
        ('Referrer-Policy', 'no-referrer'),
        ('X-Content-Type-Options', 'nosniff'),
        ('X-Frame-Options', 'SAMEORIGIN'),
    ]


class CunAssetSignaturePortal(http.Controller):
    @http.route('/cun/activos/acta/<int:assignment_id>/<string:phase>/<string:kind>',
                type='http', auth='user', methods=['GET'], sitemap=False)
    def internal_acta_pdf(self, assignment_id, phase, kind, **kwargs):
        if not request.env.user.has_group('cun_erp_asset_assignment.group_cun_asset_user'):
            return request.not_found()
        if phase not in ('delivery', 'return') or kind not in ('preview', 'final'):
            return request.not_found()
        assignment = request.env['cun.asset.assignment'].browse(assignment_id).exists()
        if not assignment:
            return request.not_found()
        try:
            assignment.check_access('read')
            pdf = assignment._acta_pdf_bytes_for_inline_view(phase, final=(kind == 'final'))
        except AccessError:
            return request.not_found()
        except UserError as exc:
            return request.make_response(str(exc), headers=_headers() + [
                ('Content-Type', 'text/plain; charset=utf-8')], status=409)
        return request.make_response(pdf, headers=_headers() + [
            ('Content-Type', 'application/pdf'),
            ('Content-Disposition', 'inline; filename="acta.pdf"'),
        ])

    def _failure(self, message, status=400):
        return request.render('cun_erp_asset_assignment.portal_acta_error_page',
                              {'message': message}, status=status, headers=dict(_headers()))


    @http.route('/cun/activos/firmar/<string:token>', type='http', auth='public',
                website=False, methods=['GET'], sitemap=False)
    def sign_page(self, token, **kwargs):
        invitation = request.env['cun.asset.portal.invitation']._find_valid(token)
        if not invitation:
            return self._failure('El enlace ha vencido, ya fue utilizado o fue reemplazado. Solicite uno nuevo al responsable de activos.', 410)
        record = invitation.assignment_id.sudo()
        if invitation.phase == 'delivery' and (not record.receipt_decided or record.receipt_pending):
            response = request.render('cun_erp_asset_assignment.portal_acta_receipt_page', {
                'assignment':record,'token':token,'csrf_token_value':request.csrf_token(),
            })
            response.headers.update(dict(_headers()))
            return response
        response = request.render('cun_erp_asset_assignment.portal_acta_sign_page', {
            'assignment': record,
            'phase': invitation.phase,
            'token': token,
            'pdf_url': '/cun/activos/firmar/%s/pdf' % token,
            'csrf_token_value': request.csrf_token(),
        })
        response.headers.update(dict(_headers()))
        return response

    @http.route('/cun/activos/firmar/<string:token>/recepcion', type='http', auth='public',
                website=False, methods=['POST'], csrf=True, sitemap=False)
    def receipt_confirm(self, token, **kwargs):
        model = request.env['cun.asset.portal.invitation']
        invitation = model._find_valid(token, phase='delivery')
        if not invitation:
            return self._failure('El enlace ya no está vigente.', 410)
        request.env.cr.execute('SELECT id FROM cun_asset_portal_invitation WHERE id = %s FOR UPDATE', (invitation.id,))
        invitation.invalidate_recordset()
        invitation = model._find_valid(token, phase='delivery')
        if not invitation:
            return self._failure('El enlace ya no está vigente.', 410)
        assignment = invitation.assignment_id.sudo().with_company(invitation.assignment_id.company_id)
        if invitation.expected_employee_id != assignment.employee_id:
            return self._failure('El receptor de la invitación no corresponde.', 403)
        decisions = {line.id:kwargs.get('decision_%s' % line.id) for line in assignment.line_ids}
        try:
            with request.env.cr.savepoint():
                assignment._record_receipt(decisions, kwargs.get('reason'), 'Receptor por enlace privado — %s (invitación %s)' % (assignment.receiver_name, invitation.id))
        except (AccessError, UserError, ValidationError) as exc:
            return self._failure(str(exc), 409)
        return request.redirect('/cun/activos/firmar/%s' % token, code=303)

    @http.route('/cun/activos/firmar/<string:token>/pdf', type='http', auth='public',
                website=False, methods=['GET'], sitemap=False)
    def sign_preview_pdf(self, token, **kwargs):
        invitation = request.env['cun.asset.portal.invitation']._find_valid(token)
        if not invitation:
            return self._failure('El enlace ha vencido, ya fue utilizado o fue reemplazado.', 410)
        try:
            pdf = invitation.assignment_id.sudo()._acta_pdf_bytes_for_inline_view(
                invitation.phase, final=False)
        except Exception:
            _logger.exception('No se pudo renderizar acta de firma CUN')
            return self._failure('No fue posible cargar el acta. Comuníquese con CUN.', 503)
        return request.make_response(pdf, headers=_headers() + [
            ('Content-Type', 'application/pdf'),
            ('Content-Disposition', 'inline; filename="acta_cun_revision.pdf"'),
        ])

    @http.route('/cun/activos/firmar/<string:token>/confirmar', type='http', auth='public',
                website=False, methods=['POST'], csrf=True, sitemap=False)
    def sign_confirm(self, token, signature='', acceptance=None, **kwargs):
        invitation_model = request.env['cun.asset.portal.invitation']
        invitation = invitation_model._find_valid(token)
        if not invitation:
            return self._failure('El enlace ya fue utilizado o ha vencido.', 410)
        if acceptance != 'on':
            return self._failure('Debe leer y aceptar el acta antes de firmar.')
        if not isinstance(signature, str) or not signature.startswith('data:image/png;base64,'):
            return self._failure('Dibuje su firma en el recuadro antes de continuar.')
        if len(signature) > 1500000:
            return self._failure('La imagen de firma supera el límite permitido.', 413)
        try:
            image = base64.b64decode(signature.split(',', 1)[1], validate=True)
        except (binascii.Error, ValueError, TypeError):
            return self._failure('La firma no tiene un formato válido.')
        if len(image) < 120 or len(image) > 1024 * 1024 or not image.startswith(b'\x89PNG\r\n\x1a\n'):
            return self._failure('La firma no tiene el formato esperado.')
        # Bloqueo para evitar la reutilización del enlace con peticiones simultáneas.
        request.env.cr.execute('SELECT id FROM cun_asset_portal_invitation WHERE id = %s FOR UPDATE',
                               (invitation.id,))
        invitation.invalidate_recordset(['used_at', 'revoked_at'])
        invitation = invitation_model._find_valid(token)
        if not invitation:
            return self._failure('La invitación ya no está activa.', 410)
        assignment = invitation.assignment_id.sudo()
        phase = invitation.phase
        assignment.env.cr.execute('SELECT id FROM cun_asset_assignment WHERE id = %s FOR UPDATE',
                                  (assignment.id,))
        assignment.invalidate_recordset(['state', '%s_employee_signature' % phase,
                                         '%s_company_signature' % phase, 'receipt_decided','receipt_revision','receipt_ready','receipt_pending','line_ids'])
        assignment.line_ids.invalidate_recordset(['receipt_status'])
        state = 'awaiting_signature' if phase == 'delivery' else 'return_signature'
        if assignment.state != state or assignment['%s_employee_signature' % phase]:
            return self._failure('Esta acta ya no está pendiente de firma.', 410)
        if phase == 'delivery':
            if not assignment.receipt_ready or str(assignment.receipt_revision) != str(kwargs.get('receipt_revision', '')):
                return self._failure('Confirme primero la recepción y vuelva a abrir el acta actualizada.', 409)
        # Firma de colaborador mediante enlace; nunca suplantar un res.users.
        try:
            with request.env.cr.savepoint():
                assignment.write({
                    '%s_employee_signature' % phase: base64.b64encode(image),
                    '%s_employee_signer_id' % phase: False,
                    '%s_employee_signed_at' % phase: fields.Datetime.now(),
                    '%s_employee_signed_via_portal' % phase: True,
                })
                invitation.write({'used_at': fields.Datetime.now()})
                assignment._audit_note('Firma del colaborador desde enlace seguro', [
                    ('Acta', 'Entrega' if phase == 'delivery' else 'Devolución'),
                    ('Colaborador', assignment.employee_id.name),
                    ('Medio', 'Portal de firma sin usuario interno'),
                    ('Fecha (UTC)', fields.Datetime.to_string(fields.Datetime.now())),
                    ('Invitación', invitation.id),
                ])
                assignment._finish_signature(phase)
        except Exception:
            _logger.exception('No fue posible registrar firma portal CUN del expediente %s', assignment.id)
            return self._failure('No fue posible terminar la firma en este momento. Vuelva a abrir el enlace e inténtelo de nuevo o contacte a CUN.', 503)
        return request.render('cun_erp_asset_assignment.portal_acta_signed_page', {
            'reference': assignment.name,
            'completed': bool(assignment['%s_s3_key' % phase]),
        }, headers=dict(_headers()))
