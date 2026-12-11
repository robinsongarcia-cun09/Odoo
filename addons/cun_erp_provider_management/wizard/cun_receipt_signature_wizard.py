"""Sign CUN service or native Inventory receipt in-place, without navigation."""
import base64
import binascii
import re

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class CunReceiptSignatureWizard(models.TransientModel):
    _name = 'cun.receipt.signature.wizard'
    _description = 'Firma inmediata del recibido CUN'

    picking_id = fields.Many2one('stock.picking', string='Recepción nativa', readonly=True)
    service_receipt_id = fields.Many2one('cun.purchase.service.receipt', string='Servicio CUN', readonly=True)
    order_id = fields.Many2one('purchase.order', compute='_compute_order', string='Orden de compra')
    requires_contract = fields.Boolean(compute='_compute_signature_context')
    can_sign_final = fields.Boolean(compute='_compute_signature_context')

    @api.depends('picking_id', 'service_receipt_id')
    def _compute_signature_context(self):
        authorized = any(self.env.user.has_group(group) for group in (
            'cun_erp_provider_management.group_cun_act_signer',
            'cun_erp_provider_management.group_cun_integral_flow_manager',
            'base.group_system',
        ))
        for wizard in self:
            wizard.requires_contract = bool(
                wizard.order_id and wizard.order_id.cun_requisition_contract_required
            )
            wizard.can_sign_final = authorized

    signature = fields.Binary(string='Firma del responsable CUN', required=True, attachment=False)
    observations = fields.Text(string='Observaciones del recibido', help='Máximo 1.000 caracteres. Indique incidencias o particularidades de la entrega.')
    signer_name = fields.Char(string='Nombre del firmante', required=True, help='Nombre completo. Máximo 120 caracteres.')
    signer_document = fields.Char(string='Documento del firmante', help='Si lo diligencia, solo números sin puntos, espacios ni guiones. Máximo 20 dígitos.')
    signer_position = fields.Char(string='Cargo del firmante', help='Cargo o función del responsable. Máximo 100 caracteres.')

    @api.depends('picking_id', 'service_receipt_id')
    def _compute_order(self):
        for wizard in self:
            if wizard.service_receipt_id:
                wizard.order_id = wizard.service_receipt_id.order_id
            elif wizard.picking_id:
                wizard.order_id = wizard.picking_id.move_ids.mapped('purchase_line_id.order_id')[:1]
            else:
                wizard.order_id = False

    @api.model
    def default_get(self, names):
        values = super().default_get(names)
        receipt = self.env['cun.purchase.service.receipt'].browse(
            self.env.context.get('default_service_receipt_id') or 0
        ).exists()
        picking = self.env['stock.picking'].browse(
            self.env.context.get('default_picking_id') or 0
        ).exists()
        if bool(receipt) == bool(picking):
            raise UserError(_('Debe seleccionar exactamente un tipo de recibido.'))
        order = receipt.order_id if receipt else picking.move_ids.mapped('purchase_line_id.order_id')[:1]
        if not order or not order.cun_requisition_id:
            raise UserError(_('La firma solo aplica a recepciones vinculadas a CUN.'))
        values['signer_name'] = self.env.user.display_name
        if receipt:
            values['service_receipt_id'] = receipt.id
            values['observations'] = receipt.observations or ''
        else:
            values['picking_id'] = picking.id
            values['observations'] = picking.cun_central_receipt_observations or ''
        if order.cun_requisition_contract_required and order.cun_require_final_act:
            final = order.sudo()._cun_ensure_act('final', generate_draft=False)
            defaults = final.sudo()._cun_default_internal_signer_values()
            values['signer_name'] = defaults['name']
            document = (defaults.get('document') or '').strip()
            values['signer_document'] = document if re.fullmatch(r'[0-9]{1,20}', document) else ''
            values['signer_position'] = defaults['position']
        return values

    def _validate_signature(self):
        self.ensure_one()
        try:
            image = base64.b64decode(self.signature or b'', validate=True)
        except (ValueError, binascii.Error, TypeError) as exc:
            raise ValidationError(_('Dibuje una firma válida en el recuadro.')) from exc
        if not image.startswith(b'\x89PNG\r\n\x1a\n') or len(image) > 2 * 1024 * 1024:
            raise ValidationError(_('La firma debe ser PNG y tener máximo 2 MB.'))
        name = (self.signer_name or '').strip()
        document = (self.signer_document or '').strip()
        position = (self.signer_position or '').strip()
        if not name:
            raise ValidationError(_('Indique el nombre del firmante.'))
        if len(name) > 120:
            raise ValidationError(_('El nombre del firmante no puede superar 120 caracteres.'))
        if document and not re.fullmatch(r'[0-9]{1,20}', document):
            raise ValidationError(_(
                'El documento del firmante debe contener solo números (máximo 20 dígitos, sin puntos ni guiones).'
            ))
        if len(position) > 100:
            raise ValidationError(_('El cargo del firmante no puede superar 100 caracteres.'))
        if len(self.observations or '') > 1000:
            raise ValidationError(_('Las observaciones no pueden superar 1.000 caracteres.'))
        return True

    def action_confirm(self):
        self.ensure_one()
        self._validate_signature()
        if bool(self.service_receipt_id) == bool(self.picking_id):
            raise ValidationError(_('Debe firmar exactamente un recibido.'))
        if self.service_receipt_id:
            receipt = self.service_receipt_id.exists()
            if not receipt or receipt.state != 'draft':
                raise UserError(_('El recibido ya fue firmado o no está disponible.'))
            if not self.env.user.has_group('purchase.group_purchase_user'):
                raise AccessError(_('Se requieren permisos de Compras.'))
            receipt.check_access('write')
            receipt.write({
                'receiver_signature': self.signature,
                'observations': self.observations or '',
            })
            receipt.with_context(
                cun_final_signature_name=self.signer_name,
                cun_final_signature_document=self.signer_document,
                cun_final_signature_position=self.signer_position,
            ).action_sign_receipt()
            return {'type': 'ir.actions.client', 'tag': 'reload'}

        picking = self.picking_id.exists()
        if not picking or picking.state in ('done', 'cancel') or not picking.cun_central_receipt_required:
            raise UserError(_('Esta recepción no está pendiente de firma CUN.'))
        if not self.env.user.has_group('stock.group_stock_user'):
            raise AccessError(_('Solo un usuario de Inventario puede firmar una recepción nativa.'))
        picking.check_access('write')
        if picking.cun_central_receiver_signature:
            raise UserError(_('La recepción ya contiene una firma; evite duplicarla.'))
        orders = picking.move_ids.mapped('purchase_line_id.order_id').filtered('cun_requisition_id')
        for order in orders:
            order._cun_require_ready_for_receipt()
        # Do not store a signature if the native receipt lacks serials.
        picking._cun_require_serials_for_receipt()
        picking.write({
            'cun_central_receiver_signature': self.signature,
            'cun_central_receipt_observations': self.observations or '',
            'cun_central_receiver_user_id': self.env.user.id,
            'cun_central_receiver_name': self.signer_name,
            'cun_central_receiver_document': self.signer_document or False,
            'cun_central_receiver_position': self.signer_position or False,
            'cun_central_received_at': False,
        })
        # Odoo still handles quantities, lots, immediate transfer and backorders.
        # If it opens a native wizard, return that action rather than closing it.
        result = picking.button_validate()
        if isinstance(result, dict) and result.get('type') == 'ir.actions.act_window':
            return result
        return {'type': 'ir.actions.client', 'tag': 'reload'}
