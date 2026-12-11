"""CUN contractual dossier independent from Odoo's supplier agreement object.

A dossier covers an entire approved requisition; each winning supplier gets
its own contract. This module never mistakes a blanket purchase agreement for
an executed legal contract.
"""
import base64
import binascii

from odoo import api, fields, models, _
from ..services.s3_service import CunS3Error, CunS3Service
from odoo.exceptions import UserError, ValidationError


class CunContractDossier(models.Model):
    _name = 'cun.contract.dossier'
    _description = 'Expediente contractual de requisición CUN'
    _inherit = ['mail.thread']
    _order = 'id desc'

    name = fields.Char(required=True, default='Nuevo', readonly=True, copy=False)
    requisition_id = fields.Many2one('approval.request', required=True, ondelete='restrict', index=True)
    company_id = fields.Many2one('res.company', related='requisition_id.company_id', store=True)
    contract_ids = fields.One2many('cun.contract.supplier', 'dossier_id', string='Contratos por proveedor')
    state = fields.Selection([('draft','En preparación'), ('active','En ejecución'), ('done','Finalizado')], default='draft', tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals['name'] == 'Nuevo':
                vals['name'] = 'EXP-%s' % self.env['ir.sequence'].next_by_code('cun.contract.dossier') if self.env['ir.sequence'].search([('code','=','cun.contract.dossier')], limit=1) else 'EXP-%s' % (vals.get('requisition_id') or 'NUEVO')
        return super().create(vals_list)

    @api.constrains('requisition_id')
    def _unique_requisition(self):
        for dossier in self:
            if self.search_count([('requisition_id','=',dossier.requisition_id.id),('id','!=',dossier.id)]):
                raise ValidationError(_('Ya existe un expediente contractual para esta requisición.'))

    def action_activate(self):
        for dossier in self:
            if not dossier.contract_ids:
                raise UserError(_('Cree los contratos individuales por proveedor.'))
            if any(c.state != 'active' for c in dossier.contract_ids):
                raise UserError(_('Todos los contratos individuales deben estar activos antes de iniciar la ejecución del expediente.'))
            dossier.state = 'active'
        return True

    def action_close(self):
        for dossier in self:
            if any(c.state != 'done' for c in dossier.contract_ids):
                raise UserError(_('Todos los contratos deben completar sus obligaciones y Actas Finales CUN antes de cerrar el expediente.'))
            dossier.state = 'done'
        return True


class CunContractSupplier(models.Model):
    _name = 'cun.contract.supplier'
    _description = 'Contrato CUN por proveedor adjudicado'
    _inherit = ['mail.thread']
    _order = 'id'

    name = fields.Char(required=True)
    dossier_id = fields.Many2one('cun.contract.dossier', required=True, ondelete='restrict')
    requisition_id = fields.Many2one('approval.request', related='dossier_id.requisition_id', store=True)
    partner_id = fields.Many2one('res.partner', string='Proveedor aprobado', required=True)
    # A draft contract must not invent legally binding dates. They become
    # mandatory when the buyer activates the contract. The legal Actas CUN are
    # managed by cun.purchase.order.act; they are NOT uploaded as attachments.
    date_start = fields.Date(string='Inicio de vigencia')
    date_end = fields.Date(string='Fin de vigencia')
    contract_amount = fields.Monetary(required=True, currency_field='currency_id')
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.ref('base.COP'))
    # Legacy fields are intentionally kept for database compatibility with
    # 20.34-20.36, but they no longer govern the business flow and are not
    # exposed in the UI. Existing Actas live in cun.purchase.order.act.
    initial_act_attachment_id = fields.Many2one('ir.attachment', string='Acta de inicio (legado)', copy=False)
    final_act_attachment_id = fields.Many2one('ir.attachment', string='Acta de fin (legado)', copy=False)
    order_ids = fields.One2many('purchase.order', 'cun_supplier_contract_id', string='Órdenes ejecutadas')
    act_ids = fields.Many2many(
        'cun.purchase.order.act', string='Actas CUN', compute='_compute_act_ids', readonly=True
    )
    state = fields.Selection([('draft','Borrador'),('active','Activo'),('done','Finalizado')], default='draft', tracking=True)
    amount_ordered = fields.Monetary(compute='_compute_execution', currency_field='currency_id')
    amount_remaining = fields.Monetary(compute='_compute_execution', currency_field='currency_id')

    _sql_constraints = [('unique_supplier_dossier', 'unique(dossier_id,partner_id)', 'Un expediente solo puede tener un contrato por proveedor.')]

    @api.constrains('date_start','date_end','contract_amount')
    def _check_terms(self):
        for rec in self:
            if rec.contract_amount <= 0:
                raise ValidationError(_('El valor del contrato debe ser positivo.'))
            if rec.date_start and rec.date_end and rec.date_end < rec.date_start:
                raise ValidationError(_('La vigencia final no puede anteceder el inicio.'))
            if rec.state in ('active', 'done') and (not rec.date_start or not rec.date_end):
                raise ValidationError(_('Los contratos activos requieren fechas de inicio y fin.'))

    @api.depends('order_ids.amount_total', 'order_ids.state', 'contract_amount')
    def _compute_execution(self):
        for rec in self:
            rec.amount_ordered = sum(rec.order_ids.filtered(lambda o: o.state != 'cancel').mapped('amount_total'))
            rec.amount_remaining = rec.contract_amount - rec.amount_ordered

    @api.depends(
        'order_ids.cun_act_ids', 'order_ids.cun_act_ids.state',
        'order_ids.cun_act_ids.act_type', 'order_ids.cun_act_ids.order_cancelled',
    )
    def _compute_act_ids(self):
        for rec in self:
            rec.act_ids = rec.order_ids.mapped('cun_act_ids')

    def _cun_orders_for_initial_act(self):
        """Orders that receive the contract's initial Act gate.

        The first award PO(s) are the start of contractual execution. Monthly
        or later execution POs reuse the active contract and keep the normal
        final-Act flow, without fabricating a second initial Act.
        """
        self.ensure_one()
        orders = self.order_ids.filtered(lambda po: po.state != 'cancel')
        initial = orders.filtered('cun_is_initial_award_order')
        return initial or orders[:1]

    def _cun_enable_existing_act_flow(self):
        """Enable the already implemented cun.purchase.order.act workflow.

        No PDF is uploaded manually. We only select/prepare the existing Actas
        on the PO so the established CUN -> provider signature flow remains
        authoritative.
        """
        for rec in self:
            for order in rec._cun_orders_for_initial_act():
                vals = {'cun_require_initial_act': True}
                # Restore the historical CUN default: the initial award PO also
                # carries the Final Act unless a previous valid configuration
                # already selected it differently. 20.34-20.36 forced both to
                # False, so this repairs those drafts safely.
                if not order.cun_require_final_act:
                    vals['cun_require_final_act'] = True
                order.with_context(cun_act_selection_system_write=True).write(vals)
                order._cun_ensure_required_acts(generate_draft=False)
        return True

    def action_start(self):
        """Activate the contract and enable the EXISTING Actas CUN flow.

        Contract activation is the legal gate. It never asks the buyer to
        upload an Acta file: Acta Inicial/Final are generated, signed and
        versioned by cun.purchase.order.act exactly as before the contract
        feature was introduced.
        """
        for rec in self:
            import re
            req = rec.requisition_id
            if req.cun_award_mode == 'product':
                winners = req.product_line_ids.mapped('cun_awarded_vendor_id')
            else:
                winners = req.cun_proposed_winner_invitation_id
            vat = re.sub(r'[^0-9a-zA-Z]', '', rec.partner_id.vat or '').upper()
            if not vat or not any(re.sub(r'[^0-9a-zA-Z]', '', v.vat or '').upper() == vat for v in winners):
                raise UserError(_('El proveedor del contrato no fue adjudicado en esta requisición.'))
            if not rec.date_start or not rec.date_end:
                raise UserError(_('Defina y revise la vigencia legal del contrato %s antes de activarlo.') % rec.name)
            if fields.Date.today() < rec.date_start or fields.Date.today() > rec.date_end:
                raise UserError(_('La vigencia del contrato %s no incluye la fecha actual.') % rec.name)
            if not rec.partner_id.cun_is_operational_supplier:
                raise UserError(_('El proveedor del contrato debe estar aprobado en CUN.'))
            if not rec.order_ids.filtered(lambda po: po.state != 'cancel'):
                raise UserError(_('El contrato debe estar vinculado al menos a una OC de la adjudicación.'))
            rec.state = 'active'
            rec._cun_enable_existing_act_flow()
            rec.message_post(
                body=_(
                    'Contrato activado. Las Actas CUN existentes quedaron habilitadas '
                    'en la(s) Orden(es) de compra vinculada(s); no se requieren '
                    'archivos de Acta cargados manualmente.'
                )
            )
        return True

    def action_create_purchase_order(self):
        self.ensure_one()
        if self.state != 'active':
            raise UserError(_('Active primero el contrato individual. Al activarlo se habilita el flujo de Actas CUN.'))
        if fields.Date.today() > self.date_end or fields.Date.today() < self.date_start:
            raise UserError(_('El contrato no está vigente.'))
        if self.amount_remaining <= 0:
            raise UserError(_('El contrato no tiene saldo disponible.'))
        order = self.env['purchase.order'].create({
            'partner_id': self.partner_id.id,
            'company_id': self.dossier_id.company_id.id,
            'currency_id': self.currency_id.id,
            'origin': _('Requisición %s - %s') % (self.requisition_id.name, self.name),
            'cun_requisition_id': self.requisition_id.id,
            'cun_supplier_contract_id': self.id,
            'cun_contract_flow_v2': True,
            'cun_is_initial_award_order': False,
            # Las OC posteriores reutilizan el contrato activo. No crean otra
            # Acta Inicial; conservan el Acta Final del flujo CUN existente.
            'cun_require_initial_act': False,
            'cun_require_final_act': True,
        })
        return {'type':'ir.actions.act_window','res_model':'purchase.order','res_id':order.id,'view_mode':'form','target':'current'}

    def action_finish(self):
        for rec in self:
            if rec.state != 'active':
                raise UserError(_('Solo un contrato activo puede finalizar.'))
            if not rec.order_ids:
                raise UserError(_('No hay OC ejecutadas.'))
            final_acts = rec.act_ids.filtered(
                lambda act: act.act_type == 'final' and act.is_required and not act.order_cancelled
            )
            if not final_acts:
                raise UserError(
                    _('El contrato %s requiere al menos un Acta Final CUN gestionada desde sus Órdenes de compra.')
                    % rec.name
                )
            pending_final = final_acts.filtered(lambda act: act.state != 'signed')
            if pending_final:
                raise UserError(
                    _('Complete la firma CUN y proveedor de las Actas Finales antes de cerrar el contrato: %s')
                    % ', '.join(pending_final.mapped('order_id.name'))
                )
            if any(o.state not in ('purchase','done') or o.invoice_status != 'invoiced' for o in rec.order_ids):
                raise UserError(_('Hay órdenes sin confirmar o con facturación pendiente.'))
            # La recepción en sedes y la firma QR fueron retiradas hasta definir
            # el flujo de distribución. Se conserva el control de recepciones
            # NATIVAS en almacén central y su firma CUN obligatoria.
            incoming = rec.order_ids.mapped('picking_ids').filtered(
                lambda p: p.picking_type_id.code == 'incoming' and p.state != 'cancel'
            )
            if any(p.state != 'done' for p in incoming):
                raise UserError(_('Existen recepciones del almacén central pendientes para este contrato.'))
            if any(p.cun_central_receipt_required and not p.cun_central_receiver_signature for p in incoming):
                raise UserError(_('Las recepciones CUN del almacén central requieren firma antes del cierre contractual.'))
            # El control de entrega y firma de cada sede se reintroducirá
            # únicamente al aprobar el diseño definitivo de distribución.
            rec.state = 'done'
        return True


class CunContractRequest(models.Model):
    _inherit = 'approval.request'
    cun_contract_dossier_id = fields.Many2one('cun.contract.dossier', copy=False, string='Expediente contractual')
    cun_contract_threshold = fields.Float(
        string='Umbral SMMLV aplicado', default=lambda self: self._cun_default_contract_threshold(),
        readonly=True,
        help='Valor del umbral contractual aplicado a la requisición. '
             'Se toma de SMMLV anual CUN antes de validar la adjudicación.'
    )
    cun_minimum_wage_year = fields.Integer(string='Año de referencia SMMLV', default=lambda self: fields.Date.today().year)
    cun_minimum_wage_value = fields.Monetary(
        string='SMMLV de la requisición', currency_field='cun_currency_id',
        default=lambda self: self._cun_default_minimum_wage(), readonly=True,
        help='Snapshot del SMMLV aplicable al crear la requisición. Se conserva para trazabilidad.'
    )

    @api.model
    def _cun_default_minimum_wage(self):
        # During a module upgrade Odoo can evaluate the default while adding
        # the column to approval_request, before creating cun_minimum_wage.
        # Do not query a model whose physical table is not ready yet.
        self.env.cr.execute("SELECT to_regclass('cun_minimum_wage')")
        if not self.env.cr.fetchone()[0]:
            return 0.0
        wage = self.env['cun.minimum.wage'].sudo().search(
            [('year', '=', fields.Date.today().year)], limit=1
        )
        return wage.amount if wage else 0.0

    @api.model
    def _cun_default_contract_threshold(self):
        # Odoo puede evaluar el default mientras crea la tabla durante instalación.
        self.env.cr.execute("SELECT to_regclass('cun_minimum_wage')")
        if not self.env.cr.fetchone()[0]:
            return 45.0
        wage = self.env['cun.minimum.wage'].sudo().search(
            [('year', '=', fields.Date.today().year)], limit=1
        )
        return wage.contract_threshold_smmlv if wage else 45.0

    def action_cun_apply_year_wage(self):
        self.ensure_one()
        wage = self.env['cun.minimum.wage'].sudo().search([('year','=',self.cun_minimum_wage_year)],limit=1)
        if not wage:
            raise UserError(_('No está disponible el salario mínimo oficial para el año %s. Solicite su actualización al administrador.') % self.cun_minimum_wage_year)
        self.sudo().write({'cun_minimum_wage_value': wage.amount, 'cun_contract_threshold': wage.contract_threshold_smmlv})
        return True
    cun_requires_contract = fields.Boolean(string='Requiere contrato', compute='_compute_requires_contract')

    @api.depends('cun_adjudication_total_amount', 'cun_contract_threshold', 'cun_minimum_wage_value')
    def _compute_requires_contract(self):
        """The legal threshold uses the *awarded* quote, never the budget ceiling.

        The comparison is inclusive of awarded taxes, just like the CUN PO.
        An unawarded requisition has no contractual value yet.  The budget is
        still retained separately for the maximum-spend control.
        """
        for rec in self:
            awarded = rec.cun_adjudication_total_amount or 0.0
            threshold = (rec.cun_minimum_wage_value or 0.0) * (rec.cun_contract_threshold or 0.0)
            rec.cun_requires_contract = bool(threshold > 0.0 and awarded > threshold)

    def _cun_validate_adjudication_payload(self):
        self.ensure_one()
        # Automatic payroll threshold refresh; never require a user-facing salary button.
        self.action_cun_apply_year_wage()
        if self.cun_minimum_wage_value <= 0 or self.cun_contract_threshold <= 0:
            raise ValidationError(_('No se puede verificar automáticamente el umbral contractual. Contacte al administrador.'))
        return super()._cun_validate_adjudication_payload()

    def _cun_ensure_contract_dossier_for_orders(self, orders=None):
        """Legacy compatibility hook; no new contract records in 20.38."""
        self.ensure_one()
        return self.env['cun.contract.dossier']

    def _cun_prepare_single_candidate_draft(self, winner):
        return super()._cun_prepare_single_candidate_draft(winner)

    def _cun_generate_rfq(self, automatic=False):
        self.ensure_one()
        return super()._cun_generate_rfq(automatic=automatic)

    def action_cun_create_contract_dossier(self):
        self.ensure_one()
        raise UserError(_(
            'La gestión separada de contratos fue retirada. Abra la Orden de compra CUN: '
            'allí verá el indicador Contrato, podrá adjuntar el PDF y gestionar las Actas.'
        ))


class CunContractPurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    # Legacy links are kept only so databases upgraded from 20.34-20.37 do not
    # lose historical references. They no longer govern the operational flow.
    cun_contract_flow_v2 = fields.Boolean(default=False, copy=False, string='Contrato y actas por expediente')
    cun_is_initial_award_order = fields.Boolean(default=False, copy=False)
    cun_supplier_contract_id = fields.Many2one('cun.contract.supplier', string='Contrato individual CUN', copy=False)
    cun_supplier_contract_state = fields.Selection(
        related='cun_supplier_contract_id.state', string='Estado contrato CUN', readonly=True
    )

    # The requisition threshold is based on the awarded quotation. Orders with
    # an existing contract or contractual Actas retain their original legal
    # obligations even if the threshold calculation changes on module upgrade.
    cun_requisition_contract_required = fields.Boolean(
        string='Contrato', compute='_compute_cun_requisition_contract_required', readonly=True
    )

    @api.depends(
        'cun_requisition_id.cun_requires_contract', 'cun_contract_storage_key',
        'cun_contract_document', 'cun_require_initial_act', 'cun_require_final_act',
    )
    def _compute_cun_requisition_contract_required(self):
        for order in self:
            existing_contract = bool(
                order.cun_contract_storage_key or order.cun_contract_document
                or order.cun_require_initial_act or order.cun_require_final_act
            )
            order.cun_requisition_contract_required = bool(
                order.cun_requisition_id
                and (order.cun_requisition_id.cun_requires_contract or existing_contract)
            )
    cun_contract_document = fields.Binary(
        string='Contrato PDF', attachment=True, copy=False,
        help='Contrato o soporte contractual de la Orden de compra CUN. Se gestiona directamente desde la OC.',
    )
    cun_contract_document_filename = fields.Char(string='Nombre archivo contrato', copy=False)
    # Contratos nuevos: S3 corporativo. El Binary se conserva solo para leer
    # contratos históricos cargados antes de la versión 19.0.8.20.78.
    cun_contract_storage_key = fields.Char(string='Clave S3 del contrato', copy=False, readonly=True)
    cun_contract_storage_bucket = fields.Char(string='Bucket S3 del contrato', copy=False, readonly=True)
    cun_contract_pdf_available = fields.Boolean(
        string='Contrato PDF disponible', compute='_compute_cun_contract_pdf_available'
    )

    @api.depends('cun_contract_storage_key', 'cun_contract_document')
    def _compute_cun_contract_pdf_available(self):
        for order in self:
            order.cun_contract_pdf_available = bool(
                order.cun_contract_storage_key or order.cun_contract_document
            )

    def _cun_get_contract_pdf_bytes(self):
        """Devuelve el PDF original, priorizando S3 y admitiendo el legado Odoo.

        La clave y el bucket nunca se exponen al navegador; este método también
        alimenta el visor autenticado y el adjunto del correo de la OC.
        """
        self.ensure_one()
        self.check_access('read')
        if not self.cun_requisition_id or not self.cun_requisition_contract_required:
            raise UserError(_('Esta orden no tiene un contrato CUN para consultar.'))
        if self.cun_contract_storage_key:
            try:
                data = CunS3Service(self.env).download_bytes(
                    self.cun_contract_storage_key,
                    bucket=self.cun_contract_storage_bucket or None,
                )
            except CunS3Error as exc:
                raise UserError(_('No fue posible consultar el contrato en AWS S3: %s') % str(exc)) from exc
        elif self.cun_contract_document:
            try:
                data = base64.b64decode(self.cun_contract_document, validate=True)
            except (binascii.Error, ValueError, TypeError) as exc:
                raise UserError(_('El contrato histórico de Odoo contiene datos inválidos.')) from exc
        else:
            raise UserError(_('La orden no tiene un contrato PDF adjunto.'))
        if not data.startswith(b'%PDF-'):
            raise UserError(_('El contrato almacenado no corresponde a un PDF válido.'))
        return data

    def action_cun_view_contract_pdf(self):
        self.ensure_one()
        self.check_access('read')
        if not self.cun_contract_pdf_available:
            raise UserError(_('Primero adjunte el contrato PDF.'))
        return {
            'name': _('Contrato CUN - %s') % (self.name or ''),
            'type': 'ir.actions.act_window',
            'res_model': 'cun.requisition.pdf.viewer.wizard',
            'view_mode': 'form',
            'view_id': self.env.ref(
                'cun_erp_provider_management.view_cun_requisition_pdf_viewer_wizard_form'
            ).id,
            'target': 'new',
            'context': {
                'default_purchase_order_contract_id': self.id,
                'active_model': self._name,
                'active_id': self.id,
            },
        }

    def action_cun_download_contract_pdf(self):
        self.ensure_one()
        self.check_access('read')
        if not self.cun_contract_pdf_available:
            raise UserError(_('Primero adjunte el contrato PDF.'))
        return {
            'type': 'ir.actions.act_url',
            'url': '/cun/compras/contrato/%s/pdf?download=1' % self.id,
            'target': 'new',
        }
    cun_act_to_manage = fields.Selection(
        [('initial', 'Acta Inicial'), ('final', 'Acta Final')],
        string='Acta que desea gestionar', default='initial', copy=False,
        help='Seleccione el acta que desea firmar o enviar. La selección no cambia '
             'qué actas son obligatorias para esta OC.'
    )

    @api.model_create_multi
    def create(self, vals_list):
        # No cun.contract.* records are created in 20.38.
        return super().create(vals_list)

    def write(self, vals):
        result = super().write(vals)
        # Upgrade-safe path: a 20.37 order may already be confirmed when the
        # contract PDF is first uploaded. Prepare both existing Actas without
        # asking the user to return the order to draft.
        if (
            (
                vals.get('cun_contract_document')
                or vals.get('cun_contract_storage_key')
            )
            and not self.env.context.get('cun_contract_document_sync')
        ):
            for order in self.filtered(
                lambda po: po.cun_requisition_contract_required
                and po.state in ('purchase', 'done')
                and not po.cun_po_sent_at
            ):
                order.with_context(
                    cun_act_selection_system_write=True,
                    cun_contract_document_sync=True,
                ).write({
                    'cun_require_initial_act': True,
                    'cun_require_final_act': True,
                    'cun_contract_flow_v2': False,
                    'cun_supplier_contract_id': False,
                })
                order._cun_ensure_required_acts(generate_draft=False)
                order._cun_sync_act_flow_activities()
        return result

    def action_cun_open_contract_upload(self):
        """Show the contract uploader at the point where the buyer needs it."""
        self.ensure_one()
        if not self.cun_requisition_id or not self.cun_requisition_contract_required:
            raise UserError(_('Esta Orden de compra CUN no requiere contrato.'))
        if not self.env.user.has_group('purchase.group_purchase_user'):
            raise UserError(_('Solo personal de Compras puede adjuntar contratos CUN.'))
        if self.state == 'cancel' or self.cun_po_sent_at:
            raise UserError(_('La Orden cancelada o enviada no permite sustituir el contrato.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Adjuntar contrato PDF a %s') % self.name,
            'res_model': 'cun.purchase.contract.upload.wizard',
            'view_mode': 'form', 'target': 'new',
            'view_id': self.env.ref(
                'cun_erp_provider_management.view_cun_purchase_contract_upload_wizard_form'
            ).id,
            'context': {'default_order_id': self.id},
        }

    def action_cun_open_supplier_contract(self):
        self.ensure_one()
        raise UserError(_(
            'La gestión separada del contrato fue retirada. Adjunte el contrato y gestione las Actas directamente en esta OC.'
        ))

    def _cun_require_act_selection(self):
        self.ensure_one()
        # Orders below the contractual threshold do not use contractual Actas.
        if not self.cun_requisition_contract_required:
            return True
        # Contract orders always use BOTH Actas; there is no manual selector.
        if not (self.cun_require_initial_act and self.cun_require_final_act):
            raise UserError(_(
                'Esta OC requiere contrato y debe gestionar Acta Inicial y Acta Final. '
                'Vuelva a confirmar la Orden para preparar ambas Actas.'
            ))
        return True

    def _cun_validate_contract_document(self):
        self.ensure_one()
        if not self.cun_requisition_contract_required:
            return True
        if not self.cun_contract_pdf_available:
            raise UserError(_(
                'Esta Orden requiere contrato. Adjunte el PDF del contrato directamente en la OC antes de confirmarla.'
            ))
        filename = (self.cun_contract_document_filename or '').strip().lower()
        if filename and not filename.endswith('.pdf'):
            raise UserError(_('El contrato adjunto debe ser un archivo PDF.'))
        return True

    def button_confirm(self):
        for order in self:
            req = order.cun_requisition_id
            if not req:
                continue
            if order.cun_pending_winner_invitation_id and order.partner_id.cun_is_operational_supplier:
                import re
                declared = re.sub(r'[^0-9a-zA-Z]', '', order.cun_pending_winner_invitation_id.vat or '').upper()
                actual = re.sub(r'[^0-9a-zA-Z]', '', order.partner_id.vat or '').upper()
                if not declared or declared != actual:
                    raise UserError(_('El NIT del proveedor de la OC %s no coincide con el candidato adjudicado.') % order.name)
            if order.cun_pending_winner_invitation_id and not order.partner_id.cun_is_operational_supplier:
                raise UserError(_('La OC %s sigue vinculada a un candidato. Seleccione el proveedor aprobado en Odoo antes de confirmar.') % order.name)
            if not order.partner_id.cun_is_operational_supplier:
                raise UserError(_('La OC %s está bloqueada: proveedor pendiente de aprobación CUN. Las demás OC pueden continuar.') % order.name)

            if order.cun_requisition_contract_required:
                if not order.cun_contract_pdf_available:
                    if len(self) == 1:
                        return order.action_cun_open_contract_upload()
                    raise UserError(_('Las órdenes con contrato requieren PDF antes de confirmar.'))
                order._cun_validate_contract_document()
                order.with_context(cun_act_selection_system_write=True).write({
                    'cun_require_initial_act': True,
                    'cun_require_final_act': True,
                    'cun_contract_flow_v2': False,
                    'cun_supplier_contract_id': False,
                })
            else:
                order.with_context(cun_act_selection_system_write=True).write({
                    'cun_require_initial_act': False,
                    'cun_require_final_act': False,
                    'cun_contract_flow_v2': False,
                    'cun_supplier_contract_id': False,
                })

        result = super().button_confirm()
        for order in self.filtered(
            lambda po: po.cun_requisition_contract_required and po.state in ('purchase', 'done')
        ):
            order._cun_ensure_required_acts(generate_draft=False)
            order._cun_sync_act_flow_activities()
        return result
