"""Explicit CUN contract upload at purchase confirmation/dispatch."""
import base64
import binascii
import uuid

from odoo import _, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..services.s3_service import CunS3Error, CunS3Service


class CunPurchaseContractUploadWizard(models.TransientModel):
    _name = 'cun.purchase.contract.upload.wizard'
    _description = 'Adjuntar contrato PDF de Orden de compra CUN'

    order_id = fields.Many2one('purchase.order', string='Orden de compra', required=True, readonly=True)
    contract_file = fields.Binary(string='Contrato PDF', required=True, attachment=False)
    contract_filename = fields.Char(string='Nombre del archivo', required=True)

    def action_attach(self):
        self.ensure_one()
        order = self.order_id.exists()
        if not order or not order.cun_requisition_id or not order.cun_requisition_contract_required:
            raise UserError(_('La Orden seleccionada no requiere contrato CUN.'))
        if not self.env.user.has_group('purchase.group_purchase_user'):
            raise AccessError(_('Solo el personal de Compras puede subir contratos CUN.'))
        order.check_access('write')
        if order.state == 'cancel' or order.cun_po_sent_at:
            raise UserError(_('El contrato no se puede sustituir una vez enviada o cancelada la Orden.'))
        filename = (self.contract_filename or '').strip()
        if not filename.lower().endswith('.pdf'):
            raise ValidationError(_('Seleccione un archivo PDF para el contrato.'))
        try:
            payload = base64.b64decode(self.contract_file, validate=True)
        except (ValueError, binascii.Error, TypeError) as exc:
            raise ValidationError(_('El PDF cargado no contiene datos válidos.')) from exc
        if not payload.startswith(b'%PDF-') or len(payload) > 20 * 1024 * 1024:
            raise ValidationError(_('El contrato debe ser un PDF válido de máximo 20 MB.'))
        # No se replica en PostgreSQL/filestore: se utiliza el servicio S3
        # corporativo ya configurado para los documentos del módulo.
        try:
            s3 = CunS3Service(self.env)
            key = s3.build_cun_object_key(
                entity_id=s3.opaque_entity_id('empresa', 'res.company', order.company_id.id),
                role='compras',
                module_code='cun_erp_provider_management',
                request_id=s3.opaque_entity_id('oc', 'purchase.order', order.id),
                object_name='contrato_%s.pdf' % uuid.uuid4().hex,
            )
            uploaded = s3.upload_bytes(
                key,
                payload,
                content_type='application/pdf',
                metadata={'document-type': 'cun-purchase-contract'},
            )
        except CunS3Error as exc:
            raise UserError(_('No fue posible guardar el contrato en AWS S3: %s') % str(exc)) from exc
        # El Binary anterior se limpia solo al sustituir el documento antes
        # del envío; una OC con contrato histórico se sigue leyendo sin migrar.
        order.write({
            'cun_contract_storage_key': uploaded['fileName'],
            'cun_contract_storage_bucket': uploaded['bucket'],
            'cun_contract_document_filename': filename,
            'cun_contract_document': False,
        })
        return {'type': 'ir.actions.client', 'tag': 'reload'}
