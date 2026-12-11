"""Captura de firma manuscrita con identidad del usuario autenticado.

No se equipara automáticamente a firma digital certificada; el acta registra
identidad, momento y huella SHA-256 como evidencia de aceptación interna.
"""
import base64
import binascii

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError


class CunAssetSignatureWizard(models.TransientModel):
    _name = 'cun.asset.signature.wizard'
    _description = 'Firma de acta de custodia CUN'

    assignment_id = fields.Many2one('cun.asset.assignment', required=True,
                                    readonly=True, string='Solicitud')
    phase = fields.Selection([('delivery', 'Entrega'), ('return', 'Devolución')],
                             readonly=True, required=True, string='Acta')
    role = fields.Selection([('company', 'Responsable CUN'), ('employee', 'Receptor / solicitante')],
                            readonly=True, required=True, string='Firmante')
    employee_id = fields.Many2one(
        related='assignment_id.employee_id', readonly=True,
        string='Colaborador que firma',
    )
    receipt_revision = fields.Integer(readonly=True)
    signature = fields.Binary('Firma manuscrita en pantalla', attachment=False)
    preview_filename = fields.Char(
        string='Nombre de acta', compute='_compute_preview_filename', readonly=True,
    )
    preview_url = fields.Char(compute='_compute_preview_url', readonly=True)

    @api.depends('assignment_id', 'phase' )
    def _compute_preview_url(self):
        for wizard in self:
            wizard.preview_url = ('/cun/activos/acta/%s/%s/%s' % (
                wizard.assignment_id.id, wizard.phase, 'preview',
            )) if wizard.assignment_id and wizard.phase else False

    preview_pdf = fields.Binary(
        string='Acta PDF para revisión', compute='_compute_preview_pdf',
        readonly=True, attachment=False,
        help='Vista previa dentro del formulario. No es el documento oficial hasta completar las firmas.',
    )
    acceptance = fields.Boolean(
        'He leído el acta y confirmo que los bienes indicados son correctos',
    )

    @api.depends('assignment_id', 'phase')
    def _compute_preview_filename(self):
        for wizard in self:
            phase = 'entrega' if wizard.phase == 'delivery' else 'devolucion'
            reference = wizard.assignment_id.name or 'solicitud'
            wizard.preview_filename = '%s_%s_revision.pdf' % (reference, phase)

    @api.depends('assignment_id', 'phase')
    def _compute_preview_pdf(self):
        for wizard in self:
            wizard.preview_pdf = False
            if wizard.assignment_id and wizard.phase in ('delivery', 'return'):
                pdf = wizard.assignment_id._acta_pdf_bytes_for_inline_view(
                    wizard.phase, final=False
                )
                wizard.preview_pdf = base64.b64encode(pdf)

    requires_witness = fields.Boolean(
        string='Requiere testigo presencial',
        compute='_compute_requires_witness',
    )

    @api.depends('role', 'employee_id')
    @api.depends_context('uid')
    def _compute_requires_witness(self):
        for wizard in self:
            wizard.requires_witness = bool(
                wizard.role == 'employee'
                and wizard.employee_id
                and wizard.employee_id.sudo().user_id != wizard.env.user
            )

    witnessed_presence = fields.Boolean(
        'Confirmo que el colaborador está presente y realizó personalmente esta firma',
        help='Solo almacén puede registrar una firma presencial cuando el empleado no usa Odoo.',
    )

    def action_confirm(self):
        self.ensure_one()
        self.check_access('write')
        assignment = self.assignment_id
        assignment.check_access('read')
        # Serializa firmas concurrentes de ambos usuarios sin escribir registros por SQL.
        self.env.cr.execute('SELECT id FROM cun_asset_assignment WHERE id = %s FOR UPDATE',
                            (assignment.id,))
        assignment.invalidate_recordset([
            'state', 'delivery_company_signature', 'delivery_employee_signature',
            'return_company_signature', 'return_employee_signature', 'receipt_revision', 'receipt_ready', 'receipt_decided', 'receipt_pending',
        ])
        assignment.line_ids.invalidate_recordset(['receipt_status'])
        if not self.acceptance:
            raise UserError(_('Revise el PDF del acta y confirme su contenido antes de firmar.'))
        if self.phase not in ('delivery', 'return') or self.role not in ('company', 'employee'):
            raise UserError(_('Tipo de acta o de firmante inválido.'))
        if self.phase == 'delivery' and self.receipt_revision != assignment.receipt_revision:
            raise UserError(_('La recepción cambió. Cierre y vuelva a abrir el acta.'))
        assignment._check_signature_permission(self.phase, self.role)  # Usuario real, sin sudo.
        # Validar la evidencia del mismo expediente aun cuando sea la primera firma.
        assignment._acta_preview_url(self.phase)
        is_employee_self = assignment._receiver_is_current_user()
        is_warehouse = any(self.env.user.has_group(g) for g in (
            'cun_erp_asset_assignment.group_cun_asset_manager',
            'cun_erp_asset_assignment.group_cun_asset_admin',
        ))
        if self.role == 'employee':
            if not is_employee_self and not is_warehouse:
                raise AccessError(_('La firma del colaborador debe hacerla él o registrarla Almacén en su presencia.'))
            if not is_employee_self and not self.witnessed_presence:
                raise UserError(_(
                    'Para registrar la firma de otra persona debe confirmar su presencia física '
                    'y que fue el colaborador quien firmó en pantalla.'
                ))
        else:
            assignment._require_group('cun_erp_asset_assignment.group_cun_asset_manager',
                                      'cun_erp_asset_assignment.group_cun_asset_admin')
        try:
            signature_bytes = base64.b64decode(self.signature, validate=True)
        except (binascii.Error, ValueError, TypeError) as exc:
            raise UserError(_('La firma no contiene una imagen válida.')) from exc
        if len(signature_bytes) > 1024 * 1024 or len(signature_bytes) < 60:
            raise UserError(_('La firma excede 1 MB o está vacía.'))
        if not signature_bytes.startswith(b'\x89PNG\r\n\x1a\n'):
            raise UserError(_('La firma debe ser una imagen PNG generada por el panel de firma.'))
        prefix = '%s_%s' % (self.phase, self.role)
        stamp = fields.Datetime.now()
        signature_field = '%s_signature' % prefix
        signer_field = '%s_signer_id' % prefix
        timestamp_field = '%s_signed_at' % prefix
        if assignment[signature_field]:
            raise UserError(_('Esta parte ya firmó el acta; no se permite sobrescribirla.'))
        values = {
            signature_field: self.signature,
            timestamp_field: stamp,
        }
        if self.role == 'employee' and not is_employee_self:
            # No atribuir la autenticación del empleado a quien solo estuvo
            # presente y firmó en la pantalla: se guardan ambos papeles.
            values[signer_field] = False
            values['%s_employee_witness_id' % self.phase] = self.env.uid
        else:
            values[signer_field] = self.env.uid
        assignment.sudo().write(values)
        # Autor y fecha quedan asociados al mensaje nativo de chatter; una
        # firma presencial identifica por separado a colaborador y testigo.
        phase_label = 'entrega' if self.phase == 'delivery' else 'devolución'
        if self.role == 'company':
            signer_details = [('Firmante autenticado', self.env.user.name)]
        elif is_employee_self:
            signer_details = [('Colaborador firmante', assignment.receiver_name),
                              ('Usuario autenticado', self.env.user.name)]
        else:
            signer_details = [('Colaborador firmante presencial', assignment.receiver_name),
                              ('Testigo y usuario autenticado', self.env.user.name)]
        assignment._audit_note('Firma registrada en acta de %s' % phase_label, signer_details + [
            ('Fecha de firma (UTC)', fields.Datetime.to_string(stamp)),
            ('Documento revisado', 'Acta preliminar mostrada dentro de Odoo'),
        ])
        # En caso de error remoto S3, transacción Odoo revierte esta firma y el estado.
        # Ya se verificaron acceso, identidad, fase, firma y evidencia. La
        # formalización interna necesita leer Inventario y mantener custodia/S3.
        # sudo() conserva el uid autenticado; no otorga ACL al solicitante.
        assignment.sudo().with_company(assignment.company_id)._finish_signature(self.phase)
        return {'type': 'ir.actions.act_window_close'}
