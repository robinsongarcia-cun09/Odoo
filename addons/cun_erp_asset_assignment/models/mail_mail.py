"""Trazabilidad de correos transaccionales en el chatter del expediente.

No crea un historial paralelo. Se utiliza la cola nativa `mail.mail`.
El evento se registra solo al CAMBIAR el estado del correo.
"""
import logging

from odoo import fields, models

from .asset_mail_marker import CUN_ASSET_MAIL_COPY_DESCRIPTION

_logger = logging.getLogger(__name__)


class MailMail(models.Model):
    _inherit = 'mail.mail'

    cun_asset_assignment_id = fields.Many2one(
        'cun.asset.assignment', string='Solicitud CUN vinculada al correo',
        index=True, ondelete='set null', copy=False,
    )
    cun_asset_event = fields.Selection([
        ('submitted', 'Solicitud enviada'),
        ('rejected', 'Rechazo'),
        ('ready_to_sign', 'Acta lista para firma'),
        ('delivered', 'Entrega completada'),
        ('return_requested', 'Devolución solicitada'),
        ('returned', 'Devolución completada'),
        ('receipt_rejected', 'Bienes no recibidos'),
        ('receipt_cancelled', 'Cancelación por no recepción'),
        ('portal_sign_invite', 'Invitación a firma externa'),
        ('portal_signed_copy', 'Copia del acta firmada al colaborador'),
    ], string='Evento de activos CUN', copy=False, index=True)

    def write(self, vals):
        # No generar mensajes adicionales cuando se actualicen otros campos
        # del correo ni registrar dos veces un estado sin cambio real.
        previous = {m.id: m.state for m in self} if 'state' in vals else {}
        result = super().write(vals)
        if 'state' not in vals:
            return result
        status_labels = {
            'sent': 'Enviado al servidor de correo (no confirma lectura)',
            'exception': 'Error de envío; revisar cola de correo',
            'cancel': 'Cancelado',
            'outgoing': 'En cola / pendiente de reintento',
        }
        for mail in self:
            old = previous.get(mail.id)
            new = mail.state
            if old == new or new not in status_labels or not mail.cun_asset_assignment_id:
                continue
            try:
                with self.env.cr.savepoint():
                    # Es un proceso técnico de Odoo, potencialmente ejecutado
                    # por el cron. El chatter mantiene el usuario del sistema.
                    mail.cun_asset_assignment_id.sudo()._audit_note(
                        'Actualización de estado de correo', [
                            ('Evento', dict(mail._fields['cun_asset_event'].selection).get(mail.cun_asset_event, 'Notificación CUN')),
                            ('Destinatario', mail.email_to or 'No informado'),
                            ('Correo Odoo', mail.id),
                            ('Estado anterior', old),
                            ('Resultado', status_labels[new]),
                        ],
                    )
            except Exception:
                # La auditoría del mail nunca debe impedir que Odoo complete
                # su operación SMTP ni alterar el resultado del envío.
                _logger.exception('No fue posible anotar el estado del correo CUN %s', mail.id)
        # El PDF oficial permanece en S3. El adjunto de correo se elimina del
        # filestore cuando TODAS las copias de ese mismo documento hayan salido
        # o se hayan cancelado. No borrar un adjunto usado por un correo pendiente.
        if vals.get('state') in ('sent', 'cancel'):
            attachments = self.sudo().mapped('attachment_ids').filtered(
                lambda a: a.description == CUN_ASSET_MAIL_COPY_DESCRIPTION
                and a.res_model == 'cun.asset.assignment'
                and bool(a.res_id)
            )
            for attachment in attachments:
                waiting = self.env['mail.mail'].sudo().search([
                    ('attachment_ids', 'in', attachment.id),
                    ('state', 'not in', ('sent', 'cancel')),
                ], limit=1)
                if not waiting:
                    try:
                        with self.env.cr.savepoint():
                            attachment.unlink()
                    except Exception:
                        _logger.exception('No se pudo liberar la copia temporal CUN %s', attachment.id)
        return result

