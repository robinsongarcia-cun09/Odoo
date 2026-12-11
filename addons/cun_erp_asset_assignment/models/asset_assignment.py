"""Flujo de custodia CUN. Sin asientos de depreciación ni escrituras directas en quants."""
import hashlib
import logging
import uuid
import secrets
import re
from datetime import timedelta
from urllib.parse import urlsplit
from collections import defaultdict

from markupsafe import Markup, escape

from .asset_mail_marker import CUN_ASSET_MAIL_COPY_DESCRIPTION
from odoo import Command, api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import float_compare
from odoo.addons.cun_erp_provider_management.services import CunS3Error, CunS3Service


_logger = logging.getLogger(__name__)


_STAFF = (
    'cun_erp_asset_assignment.group_cun_asset_manager',
    'cun_erp_asset_assignment.group_cun_asset_admin',
)
_WAREHOUSE = (
    'cun_erp_asset_assignment.group_cun_asset_manager',
    'cun_erp_asset_assignment.group_cun_asset_admin',
)


# Una serie con solicitud abierta, incluso borrador, no se ofrece a otro proceso.
# Rechazo, cancelación y devolución finalizada liberan la unidad para un nuevo ciclo.
ACTIVE_CUSTODY_STATES = (
    'draft', 'submitted', 'approved', 'preparing', 'awaiting_signature',
    'assigned', 'return_requested', 'return_transfer', 'return_signature',
)


PENDING_REQUEST_STATES = (
    'submitted', 'approved', 'preparing', 'awaiting_signature',
    'return_requested', 'return_transfer', 'return_signature',
)


class CunAssetAssignment(models.Model):
    _name = 'cun.asset.assignment'
    _description = 'Solicitud, entrega y custodia de activos CUN'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _check_company_auto = True

    name = fields.Char(string='Número de solicitud', default='Nuevo', readonly=True, required=True, copy=False, tracking=True)
    requester_id = fields.Many2one('res.users', string='Solicitante', default=lambda self: self.env.user,
                                   required=True, tracking=True, index=True)
    employee_id = fields.Many2one(
        'hr.employee', string='Colaborador que recibirá el activo', tracking=True,
        check_company=True,
        domain="[('company_id', '=', company_id)]",
        help='Seleccione al colaborador que recibirá el equipo. Puede ser distinto de quien crea la solicitud.',
    )
    assignment_type = fields.Selection([('individual','Individual'),('shared','Uso compartido')], string='Tipo de asignación', default='individual', required=True, tracking=True, index=True)
    environment_id = fields.Many2one('cun.asset.environment', string='Ubicación compartida', check_company=True, ondelete='restrict', tracking=True,
        help='Destino físico del bien. En Individual el colaborador conserva la custodia; en Uso compartido corresponde a Almacén.')
    legacy_shared_custody = fields.Boolean(default=False, readonly=True, copy=False)
    warehouse_shared = fields.Boolean(compute='_compute_warehouse_shared')
    return_parent_id = fields.Many2one('cun.asset.assignment', string='Asignación original', readonly=True, copy=False, index=True, ondelete='restrict', check_company=True)
    return_child_ids = fields.One2many('cun.asset.assignment', 'return_parent_id', string='Devoluciones vinculadas')
    operation_label = fields.Char(string='Operación', compute='_compute_operation_label')

    @api.depends('return_parent_id', 'change_target_type', 'custody_change_from_id', 'state')
    def _compute_operation_label(self):
        for rec in self:
            if rec.return_parent_id or rec.state in ('return_requested','return_transfer','return_signature'):
                rec.operation_label = _('Devolución por cambio de custodia') if rec.change_target_type else _('Devolución')
            else:
                rec.operation_label = _('Asignación por cambio de custodia') if rec.custody_change_from_id else _('Asignación')

    def action_open_return_origin(self):
        self.ensure_one()
        self.check_access('read')
        parent = self.return_parent_id
        if not parent:
            raise UserError(_('Esta operación no tiene una asignación original vinculada.'))
        parent.check_access('read')
        return {'type':'ir.actions.act_window','name':_('Asignación original: %s') % parent.name,
                'res_model':self._name,'res_id':parent.id,'view_mode':'form','target':'current'}

    def action_open_linked_return(self):
        self.ensure_one()
        self.check_access('read')
        if not self.return_parent_id:
            raise UserError(_('Esta operación no es una devolución vinculada.'))
        self.return_parent_id.check_access('read')
        return {'type':'ir.actions.act_window','name':_('Devolución de %s') % self.return_parent_id.name,
                'res_model':self._name,'res_id':self.return_parent_id.id,'view_mode':'form','target':'current'}

    return_receive_count = fields.Integer(compute='_compute_pending_return_count')
    pending_return_count = fields.Integer(string='Devoluciones pendientes', compute='_compute_pending_return_count')

    @api.depends('return_child_ids.state')
    def _compute_pending_return_count(self):
        for rec in self:
            rec.pending_return_count = len(rec.return_child_ids.filtered(lambda r: r.state in ('return_requested','return_transfer','return_signature')))
            rec.return_receive_count = len(rec.return_child_ids.filtered(lambda r: r.state in ('return_requested','return_transfer')))

    def action_receive_return(self):
        """Start from the original assignment or its linked operation; never open another full form."""
        self.ensure_one()
        self.check_access('read')
        self._require_group(*_WAREHOUSE)
        case = self
        if not self.return_parent_id and self.state not in ('return_requested','return_transfer'):
            cases = self.return_child_ids.filtered(lambda r: r.state in ('return_requested','return_transfer'))
            if len(cases) != 1:
                raise UserError(_('Seleccione la devolución que desea recibir en Actas e historial, sección Devoluciones.'))
            case = cases
        case.check_access('write')
        case._require_state('return_requested','return_transfer')
        # Persistir el asistente y sus líneas con el usuario real antes de abrirlo.
        # El cliente no tiene que serializar un Many2one obligatorio oculto/readonly.
        wizard = self.env['cun.asset.return.receive.wizard']._open_for_case(case)
        return {'type':'ir.actions.act_window','name':_('Recibir devolución'),
                'res_model':wizard._name,'res_id':wizard.id,'view_mode':'form','target':'new',
                'views':[(self.env.ref('cun_erp_asset_assignment.view_cun_asset_return_receive_wizard_form').id,'form')]}

    def action_return_document_from_history(self):
        self.ensure_one()
        self.check_access('read')
        return self.action_open_return_acta() if self.return_s3_key else self.action_preview_return_acta()

    change_target_type = fields.Selection([('individual','Individual'),('shared','Uso compartido')], string='Nuevo tipo de asignación', readonly=True, copy=False)
    change_target_employee_id = fields.Many2one('hr.employee', string='Nuevo colaborador', readonly=True, copy=False, check_company=True, ondelete='restrict')
    change_target_environment_id = fields.Many2one('cun.asset.environment', string='Nueva ubicación compartida', readonly=True, copy=False, check_company=True, ondelete='restrict')
    change_target_user_id = fields.Many2one('res.users', string='Responsable de Almacén previsto', readonly=True, copy=False, ondelete='restrict')
    change_target_label = fields.Char(string='Destino previsto', readonly=True, copy=False)
    custody_change_from_id = fields.Many2one('cun.asset.assignment', string='Devolución de origen', readonly=True, copy=False, check_company=True, index=True, ondelete='restrict')
    custody_change_next_id = fields.Many2one('cun.asset.assignment', string='Nueva asignación vinculada', readonly=True, copy=False, check_company=True, ondelete='restrict')
    pending_custodian_change = fields.Boolean(compute='_compute_pending_custodian_change', store=True)
    has_returnable_lines = fields.Boolean(compute='_compute_has_returnable_lines')
    receiver_name = fields.Char(compute='_compute_warehouse_shared', string='Firmante receptor')
    authorized_employee_ids = fields.Many2many(related='environment_id.authorized_employee_ids')
    destination_warehouse_id = fields.Many2one('stock.warehouse', string='Sede de destino registrada',
        check_company=True, readonly=True, copy=False, ondelete='restrict')
    environment_warehouse_id = fields.Many2one('stock.warehouse', string='Sede de destino', compute='_compute_environment_destination')
    environment_location_id = fields.Many2one('stock.location', string='Ubicación de destino', compute='_compute_environment_destination')

    @api.depends('assignment_type', 'state', 'warehouse_id', 'environment_id.warehouse_id',
                 'environment_id.location_id', 'destination_warehouse_id', 'custody_location_id')
    def _compute_environment_destination(self):
        for rec in self:
            rec.environment_warehouse_id = rec._custody_warehouse() if rec.environment_id else False
            rec.environment_location_id = (rec.environment_id.location_id if rec.state == 'draft'
                else rec.custody_location_id or rec.environment_id.location_id) if rec.environment_id else False

    def _custody_warehouse(self):
        """Sede de la custodia, no la sede de donde se retiró la serie.

        Expedientes anteriores a 1.6.3 solo admitían la misma sede. No inferir
        un destino histórico diferente si el catálogo se edita posteriormente.
        """
        self.ensure_one()
        if self.environment_id or self.assignment_type == 'shared':
            if self.state == 'draft':
                return self.environment_id.warehouse_id
            return self.destination_warehouse_id or self.warehouse_id
        return self.warehouse_id
    environment_snapshot = fields.Char(readonly=True, copy=False)
    representative_snapshot = fields.Char(readonly=True, copy=False)
    delivery_no_move = fields.Boolean(readonly=True, copy=False)
    return_no_move = fields.Boolean(readonly=True, copy=False)
    delivery_physical_note = fields.Text(string='Verificación física sin traslado', copy=False)
    return_physical_note = fields.Text(string='Recepción física sin traslado', copy=False)
    delivery_verified_by = fields.Many2one('res.users', readonly=True, copy=False)
    return_verified_by = fields.Many2one('res.users', readonly=True, copy=False)
    delivery_verified_at = fields.Datetime(readonly=True, copy=False)
    return_verified_at = fields.Datetime(readonly=True, copy=False)

    @api.depends('line_ids.requested_custodian_id')
    def _compute_pending_custodian_change(self):
        for rec in self:
            rec.pending_custodian_change = any(rec.line_ids.mapped('requested_custodian_id'))

    @api.depends('state','requester_id','line_ids.return_case_id','line_ids.requested_custodian_id','line_ids.receipt_status','return_parent_id')
    @api.depends_context('uid')
    def _compute_has_returnable_lines(self):
        staff = any(self.env.user.has_group(group) for group in _STAFF)
        for rec in self:
            rec.has_returnable_lines = (staff or rec.requester_id == self.env.user) and rec.state == 'assigned' and not rec.return_parent_id and any(not line.return_case_id and not line.requested_custodian_id for line in rec._received_lines())

    @api.depends('assignment_type', 'legacy_shared_custody', 'requester_id.name', 'employee_id.name', 'representative_snapshot')
    def _compute_warehouse_shared(self):
        for rec in self:
            rec.warehouse_shared = rec.assignment_type == 'shared' and not rec.legacy_shared_custody
            rec.receiver_name = (rec.representative_snapshot or rec.requester_id.name) if rec.warehouse_shared else rec.employee_id.sudo().name

    def _receiver_is_current_user(self):
        self.ensure_one()
        return self.requester_id == self.env.user if self.warehouse_shared else self.employee_id.sudo().user_id == self.env.user

    def _validate_shared(self, check_active=True):
        self.ensure_one()
        # En individual el ambiente es un destino físico opcional, no un custodio.
        if self.assignment_type == 'individual' and not self.environment_id:
            return
        env = self.environment_id
        if not env or env.company_id != self.company_id or env.warehouse_id.company_id != self.company_id:
            raise ValidationError(_('Seleccione una ubicación compartida de la misma compañía.'))
        if self.legacy_shared_custody and env.warehouse_id != self.warehouse_id:
            raise ValidationError(_('La custodia compartida histórica conserva su sede original.'))
        if check_active and not env.active:
            raise ValidationError(_('El ambiente está desactivado.'))
        if check_active:
            env._check_location()
            if self.state != 'draft' and (self._custody_warehouse() != env.warehouse_id or (self.custody_location_id and self.custody_location_id != env.location_id)):
                raise ValidationError(_('La ubicación del ambiente cambió después del envío; revise la solicitud antes de continuar.'))
        if self.assignment_type == 'individual':
            return
        if self.warehouse_shared:
            if self.employee_id and self.state != 'draft':
                raise ValidationError(_('La custodia compartida de Almacén no admite un empleado custodio.'))
            return False
        return env._authorization(self.employee_id)

    @api.constrains('assignment_type','environment_id','employee_id','warehouse_id','company_id')
    def _check_shared_fields(self):
        for rec in self:
            if rec.environment_id and rec.state == 'draft' and (rec.assignment_type == 'individual' or rec.warehouse_shared or rec.employee_id):
                rec._validate_shared()

    @api.onchange('assignment_type', 'warehouse_id', 'company_id')
    def _onchange_shared_destination(self):
        if self.environment_id and (self.environment_id.company_id != self.company_id or (self.assignment_type == 'shared' and self.legacy_shared_custody and self.environment_id.warehouse_id != self.warehouse_id)):
            self.environment_id = False
        if self.assignment_type == 'shared' and not self.legacy_shared_custody:
            self.employee_id = False

    @api.onchange('environment_id')
    def _onchange_environment(self):
        if self.warehouse_shared:
            self.employee_id = False

    def _verify_shared_position(self, location, lines=None):
        self.ensure_one()
        self._check_duplicate_active_serials()
        if not location or location.usage != 'internal':
            raise UserError(_('La ubicación logística no es válida.'))
        for line in (self._received_lines() if lines is None else lines):
            if not line.lot_id or line.product_id.tracking != 'serial' or line.quantity != 1:
                raise UserError(_('La custodia compartida requiere una serie por unidad.'))
            qs = self.env['stock.quant'].sudo().search([('lot_id','=',line.lot_id.id),('company_id','=',self.company_id.id),('location_id.usage','=','internal'),('quantity','>',0)])
            if len(qs) != 1 or qs.location_id != location or qs.quantity != 1 or qs.owner_id or qs.reserved_quantity:
                raise UserError(_('La serie %s debe estar físicamente disponible en la ubicación prevista, sin reservas ni propietario tercero.') % line.lot_id.name)

    def _verify_delivery_evidence(self):
        self.ensure_one()
        if self.environment_id or self.assignment_type == 'shared':
            self._validate_shared(check_active=False)
        if self.delivery_no_move:
            if not self.environment_id or self.delivery_picking_id or self.source_location_id != self.custody_location_id or not self.delivery_verified_at:
                raise UserError(_('No existe verificación física válida.'))
            self._verify_shared_position(self.custody_location_id)
        else:
            self._verify_transfer(self.delivery_picking_id)
            if self.environment_id or self.assignment_type == 'shared' or (self.receipt_decided and self.line_ids.filtered(lambda l:l.receipt_status == 'rejected')):
                self._verify_shared_position(self.custody_location_id)

    def _verify_return_evidence(self):
        self.ensure_one()
        if self.assignment_type == 'shared':
            self._validate_shared(check_active=False)
        if self.return_no_move:
            if self.return_picking_id or self._return_destination() != self._return_source() or not self.return_verified_at or (self.assignment_type != 'shared' and not self.return_destination_location_id):
                raise UserError(_('No existe recepción física válida.'))
            self._verify_shared_position(self._return_destination())
        elif not (self.initial_load and not self.delivery_picking_id):
            self._verify_transfer(self.return_picking_id)
            if self.assignment_type == 'shared' or (self.return_destination_location_id and all(l.lot_id and l.product_id.tracking == 'serial' for l in self.line_ids)):
                self._verify_shared_position(self._return_destination())

    warehouse_id = fields.Many2one(
        'stock.warehouse', string='Sede / almacén de entrega', tracking=True,
        check_company=True, domain="[('company_id', '=', company_id)]",
        help='Seleccione la sede que tiene el bien. No es necesario configurar ubicaciones técnicas.',
    )
    company_id = fields.Many2one('res.company', string='Compañía', required=True, default=lambda self: self.env.company,
                                 tracking=True, index=True)
    department_id = fields.Many2one(related='employee_id.department_id', string='Área del colaborador', readonly=True)
    reason = fields.Text(
        string='Motivo de entrega / solicitud', required=True, tracking=True,
        help='Indique brevemente por qué el colaborador necesita el bien.',
    )
    return_reason = fields.Selection([
        ('custody_change', 'Cambio de custodia'),
        ('equipment_change', 'Cambio de equipo'),
        ('employee_exit', 'Retiro o salida del colaborador'),
        ('damage', 'Daño o falla'),
        ('replacement', 'Reposición de equipo'),
        ('other', 'Otro motivo'),
    ], string='Motivo de devolución', tracking=True, copy=False,
        help='Elija la causa de devolución: cambio, retiro, daño o reposición.',
    )
    return_notes = fields.Text(
        string='Detalle de la devolución', tracking=True, copy=False,
        help='Registre novedades relevantes para el acta de devolución.',
    )
    return_condition = fields.Selection([
        ('good', 'Bueno'), ('fair', 'Regular'), ('damaged', 'Dañado'),
    ], string='Estado del bien al devolverlo', tracking=True, copy=False, help='Condición física registrada por Almacén al recibir el bien. Regular o Dañado requiere documentar la novedad.')
    line_ids = fields.One2many('cun.asset.assignment.line', 'assignment_id', string='Bienes solicitados')
    acta_history_ids = fields.Many2many(
        'cun.asset.acta.history', compute='_compute_acta_history_ids',
        string='Actas firmadas e historial del bien',
        help='Entrega y devolución de esta solicitud y ciclos anteriores del mismo número de serie.',
    )

    @api.depends('line_ids.lot_id', 'delivery_s3_key', 'return_s3_key', 'company_id', 'return_child_ids.return_s3_key', 'return_parent_id.return_s3_key')
    def _compute_acta_history_ids(self):
        History = self.env['cun.asset.acta.history']
        Line = self.env['cun.asset.assignment.line']
        for rec in self:
            if not isinstance(rec.id, int):
                rec.acta_history_ids = History.browse()
                continue
            assignment_ids = [rec.id] + rec.return_child_ids.ids + rec.return_parent_id.ids
            lot_ids = rec.line_ids.mapped('lot_id').ids
            if lot_ids:
                # Historial por unidad física, nunca por nombre de producto:
                # evita mezclar series diferentes del mismo modelo.
                related = Line.search([
                    ('lot_id', 'in', lot_ids),
                    ('company_id', '=', rec.company_id.id),
                ])
                assignment_ids = list(set(assignment_ids + related.mapped('assignment_id').ids))
            rec.acta_history_ids = History.search([
                ('assignment_id', 'in', assignment_ids),
            ])

    state = fields.Selection([
        ('draft', 'Borrador'), ('submitted', 'Enviada (histórica)'), ('approved', 'Pendiente de entrega'),
        ('preparing', 'En preparación'), ('awaiting_signature', 'Pendiente de acta'),
        ('assigned', 'Bajo custodia'), ('return_requested', 'Devolución solicitada'),
        ('return_transfer', 'Devolución en almacén'),
        ('return_signature', 'Acta de devolución pendiente'), ('returned', 'Devuelto'),
        ('rejected', 'Rechazada'), ('cancelled', 'Cancelada'),
    ], string='Estado', default='draft', required=True, tracking=True, copy=False, index=True)
    approver_id = fields.Many2one('res.users', string='Aprobador', readonly=True, copy=False)
    approved_at = fields.Datetime(string='Fecha de aprobación', readonly=True, copy=False)
    rejection_reason = fields.Text(string='Motivo del rechazo', copy=False)
    location_config_id = fields.Many2one(
        'cun.asset.location.config', string='Configuración de ubicaciones',
        check_company=True,
        domain="[('company_id', '=', company_id), ('active', '=', True)]",
        help='Configuración administrada por el administrador CUN; los colaboradores no eligen ubicaciones.',
    )
    source_location_id = fields.Many2one('stock.location', string='Almacén origen', check_company=True,
                                         domain="[('usage', '=', 'internal')]")
    custody_location_id = fields.Many2one('stock.location', string='Ubicación de custodia', check_company=True,
                                          domain="[('usage', '=', 'internal')]")
    # Opciones obtenidas en tiempo real de existencias serializadas del almacén.
    # No guarda una copia del inventario ni expone ubicaciones de otras compañías.
    available_location_ids = fields.Many2many(
        'stock.location', compute='_compute_available_choices', string='Ubicaciones disponibles',
    )
    available_product_ids = fields.Many2many(
        'product.product', compute='_compute_available_choices', string='Bienes disponibles',
    )
    available_lot_ids = fields.Many2many(
        'stock.lot', compute='_compute_available_choices', string='Series disponibles',
    )

    receipt_decided = fields.Boolean(string='Recepción registrada', readonly=True, copy=False)
    receipt_decided_at = fields.Datetime(readonly=True, copy=False)
    receipt_decided_by = fields.Many2one('res.users', readonly=True, copy=False)
    receipt_reason = fields.Text(string='Motivo de no recepción', readonly=True, copy=False)
    receipt_revision = fields.Integer(readonly=True, copy=False)
    receipt_pending = fields.Boolean(compute='_compute_receipt_status')
    receipt_ready = fields.Boolean(compute='_compute_receipt_status')
    receipt_return_prepared = fields.Boolean(compute='_compute_receipt_status')
    receipt_reject_picking_id = fields.Many2one('stock.picking', string='Retorno por no recepción', readonly=True, copy=False, check_company=True)
    # Una firma preliminar anterior al cambio no se pierde ni se reutiliza.
    receipt_previous_company_signature = fields.Binary(attachment=False, readonly=True, copy=False, groups='cun_erp_asset_assignment.group_cun_asset_manager')
    receipt_previous_company_signer_id = fields.Many2one('res.users', readonly=True, copy=False, groups='cun_erp_asset_assignment.group_cun_asset_manager')
    receipt_previous_company_signed_at = fields.Datetime(readonly=True, copy=False, groups='cun_erp_asset_assignment.group_cun_asset_manager')

    delivery_picking_id = fields.Many2one('stock.picking', string='Transferencia de entrega', readonly=True, copy=False)
    return_picking_id = fields.Many2one('stock.picking', string='Transferencia de devolución', readonly=True, copy=False)
    return_warehouse_id = fields.Many2one('stock.warehouse', string='Sede de recepción', readonly=True, copy=False, check_company=True, help='Sede que recibió físicamente el equipo; no modifica la entrega original.')
    return_source_location_id = fields.Many2one('stock.location', string='Origen real de devolución', readonly=True, copy=False, check_company=True)
    return_destination_location_id = fields.Many2one('stock.location', string='Ubicación de recepción', readonly=True, copy=False, check_company=True)

    def _return_destination(self):
        self.ensure_one()
        return self.return_destination_location_id or self.source_location_id

    def _return_source(self):
        self.ensure_one()
        return self.return_source_location_id or self.custody_location_id

    def _return_destination_for_warehouse(self, warehouse):
        self.ensure_one()
        warehouse = warehouse.sudo().exists()
        if not warehouse or not warehouse.active or warehouse.company_id != self.company_id:
            raise UserError(_('Seleccione una sede activa de la misma compañía.'))
        root = warehouse.lot_stock_id
        if not root or not root.active or root.usage != 'internal' or (root.company_id and root.company_id != self.company_id):
            raise UserError(_('La sede de recepción no tiene una ubicación interna de existencias válida.'))
        config = self.env['cun.asset.location.config'].sudo().search([
            ('company_id','=',self.company_id.id), ('warehouse_id','=',warehouse.id), ('active','=',True)], limit=1)
        chosen = self.source_location_id if warehouse == self.warehouse_id else config.source_location_id
        if chosen and chosen.active and chosen.usage == 'internal' and (not chosen.company_id or chosen.company_id == self.company_id) and (chosen.parent_path or '').startswith(root.parent_path or '***'):
            return chosen
        return root

    def _locate_return_serials(self):
        """Locate exact serials, never invent stock or release third-party reservations."""
        self.ensure_one()
        if not self.line_ids or any(not line.lot_id or line.product_id.tracking != 'serial' or line.product_id.uom_id.compare(line.quantity, 1.0) != 0 for line in self.line_ids):
            # Legacy non-serial returns retain the recorded origin and native stock checks.
            return self.custody_location_id
        lots = self.line_ids.lot_id
        if len(lots) != len(self.line_ids):
            raise UserError(_('La devolución contiene series duplicadas.'))
        self.env.cr.execute('SELECT id FROM stock_lot WHERE id = ANY(%s) ORDER BY id FOR UPDATE', (lots.ids,))
        Quant = self.env['stock.quant'].sudo().with_company(self.company_id)
        quants = Quant.search([('lot_id','in',lots.ids),('company_id','=',self.company_id.id),('location_id.usage','=','internal'),('quantity','!=',0)])
        locations = self.env['stock.location'].sudo()
        for line in self.line_ids:
            serial = line.lot_id
            matches = quants.filtered(lambda q: q.lot_id == serial)
            if len(matches) != 1 or matches.product_id != line.product_id or matches.owner_id or line.product_id.uom_id.compare(matches.quantity,1.0) != 0:
                raise UserError(_('No se encontró una unidad interna inequívoca de la serie %s. No se registró la devolución: Almacén debe conciliar esa serie en Inventario.') % serial.name)
            if not matches.location_id.active:
                raise UserError(_('La serie %s está en una ubicación archivada. Revise su ubicación real.') % serial.name)
            if line.product_id.uom_id.compare(matches.reserved_quantity,0.0) != 0:
                raise UserError(_('La serie %s está reservada en otro movimiento de Inventario. No se liberará esa reserva automáticamente.') % serial.name)
            locations |= matches.location_id
        if len(locations) != 1:
            raise UserError(_('Los equipos de esta devolución figuran en distintas ubicaciones de Inventario. Almacén debe conciliarlos antes de confirmar esta operación conjunta.'))
        return locations

    def _set_return_route(self, warehouse=None):
        self.ensure_one()
        warehouse = warehouse or self.return_warehouse_id or self.warehouse_id
        destination = self.return_destination_location_id or self._return_destination_for_warehouse(warehouse)
        source = self._locate_return_serials()
        if not source:
            raise UserError(_('No se pudo determinar la ubicación de los equipos devueltos.'))
        self.sudo().write({'return_warehouse_id':warehouse.id,'return_source_location_id':source.id,'return_destination_location_id':destination.id})
        return source, destination

    delivery_company_signature = fields.Binary('Firma entrega CUN', attachment=False, readonly=True, copy=False)
    delivery_company_signer_id = fields.Many2one('res.users', string='Entregado por', readonly=True, copy=False)
    delivery_company_signed_at = fields.Datetime(string='Fecha de firma del responsable CUN', readonly=True, copy=False)
    delivery_employee_signature = fields.Binary('Firma de recibido del colaborador', attachment=False, readonly=True, copy=False)
    delivery_employee_signed_via_portal = fields.Boolean(string='Firma de entrega por portal', readonly=True, copy=False)
    portal_contact_email = fields.Char(
        string='Correo alternativo para firma', copy=False,
        groups='cun_erp_asset_assignment.group_cun_asset_manager',
        help='Úselo si el colaborador ya no tiene correo institucional o fue desvinculado. Solo gestores.',
    )
    delivery_employee_signer_id = fields.Many2one('res.users', string='Recibido por', readonly=True, copy=False)
    delivery_employee_signed_at = fields.Datetime(string='Fecha de firma del colaborador', readonly=True, copy=False)
    delivery_employee_witness_id = fields.Many2one('res.users', string='Testigo de firma en sitio', readonly=True, copy=False)
    can_sign_as_employee = fields.Boolean(string='Puede registrar firma presencial', compute='_compute_can_sign_as_employee')
    # Solo mostrar el siguiente paso al finalizar el traslado en Inventario.
    delivery_transfer_done = fields.Boolean(
        string='Traslado de entrega validado', compute='_compute_transfer_done',
        compute_sudo=True,
    )
    delivery_transfer_cancelled = fields.Boolean(
        string='Traslado de entrega cancelado', compute='_compute_transfer_done', compute_sudo=True,
    )
    return_transfer_cancelled = fields.Boolean(
        string='Traslado de devolución cancelado', compute='_compute_transfer_done', compute_sudo=True,
    )
    return_transfer_done = fields.Boolean(
        string='Traslado de devolución validado', compute='_compute_transfer_done',
        compute_sudo=True,
    )

    @api.depends('delivery_picking_id.state', 'return_picking_id.state')
    def _compute_transfer_done(self):
        for rec in self:
            rec.delivery_transfer_done = bool(
                rec.delivery_picking_id and rec.delivery_picking_id.state == 'done'
            )
            rec.return_transfer_done = bool(
                rec.return_picking_id and rec.return_picking_id.state == 'done'
            )
            rec.delivery_transfer_cancelled = bool(
                rec.delivery_picking_id and rec.delivery_picking_id.state == 'cancel'
            )
            rec.return_transfer_cancelled = bool(
                rec.return_picking_id and rec.return_picking_id.state == 'cancel'
            )
    return_company_signature = fields.Binary('Firma recepción almacén', attachment=False, readonly=True, copy=False)
    return_company_signer_id = fields.Many2one('res.users', string='Recibido por CUN', readonly=True, copy=False)
    return_company_signed_at = fields.Datetime(string='Fecha de firma de recepción CUN', readonly=True, copy=False)
    return_employee_signature = fields.Binary('Firma de devolución del colaborador', attachment=False, readonly=True, copy=False)
    return_employee_signed_via_portal = fields.Boolean(string='Firma de devolución por portal', readonly=True, copy=False)
    return_employee_signer_id = fields.Many2one('res.users', string='Colaborador que devuelve', readonly=True, copy=False)
    return_employee_signed_at = fields.Datetime(string='Fecha de firma de devolución del colaborador', readonly=True, copy=False)
    return_employee_witness_id = fields.Many2one('res.users', string='Testigo devolución en sitio', readonly=True, copy=False)
    delivery_s3_key = fields.Char(readonly=True, copy=False)
    delivery_s3_bucket = fields.Char(readonly=True, copy=False)
    delivery_pdf_sha256 = fields.Char(readonly=True, copy=False)
    return_s3_key = fields.Char(readonly=True, copy=False)
    return_s3_bucket = fields.Char(readonly=True, copy=False)
    return_pdf_sha256 = fields.Char(readonly=True, copy=False)
    delivered_at = fields.Datetime(string='Fecha de entrega', readonly=True, copy=False)
    returned_at = fields.Datetime(string='Fecha de devolución', readonly=True, copy=False)
    initial_load = fields.Boolean(
        string='Custodia histórica de carga inicial', readonly=True, copy=False,
    )
    initial_import_id = fields.Many2one(
        'cun.asset.initial.import', string='Carga inicial', readonly=True,
        copy=False, ondelete='restrict',
    )

    @api.depends('employee_id', 'state', 'requester_id', 'warehouse_shared')
    @api.depends_context('uid')
    def _compute_can_sign_as_employee(self):
        is_staff = any(self.env.user.has_group(group) for group in _WAREHOUSE)
        for rec in self:
            rec.can_sign_as_employee = bool(rec._receiver_is_current_user() or (is_staff and not rec.warehouse_shared))

    @api.model
    def _requester_draft_create_values(self, vals):
        """Aceptar valores iniciales inocuos del cliente, nunca datos operativos.

        El statusbar y los campos invisibles pueden enviar draft/False al
        guardar un formulario nuevo. Los valores técnicos reales se fijan
        exclusivamente mediante las acciones de servidor. Validar también
        default_* para que el contexto RPC no evite esta protección.
        """
        internal = {
            'delivery_picking_id', 'return_picking_id', 'location_config_id',
            'custody_location_id', 'approver_id', 'initial_load',
            'initial_import_id', 'delivery_no_move', 'return_no_move',
        }
        safe = dict(vals)
        if (safe.get('state', 'draft') != 'draft'
                or self.env.context.get('default_state', 'draft') != 'draft'
                or any(safe.get(key) or self.env.context.get('default_' + key)
                       for key in internal)):
            raise AccessError(_('Los datos de inventario son exclusivos del proceso interno.'))
        for key in internal | {'state'}:
            safe.pop(key, None)
        return safe

    def _custody_change_protected_fields(self):
        return {'change_target_type','change_target_employee_id','change_target_environment_id',
                'change_target_user_id','change_target_label','custody_change_from_id','custody_change_next_id',
                'return_warehouse_id','return_source_location_id','return_destination_location_id'}

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            # El cliente puede enviar campos readonly vacíos en un borrador.
            if any(k.startswith('default_receipt_') and v for k, v in self.env.context.items()):
                raise AccessError(_('La recepción se registra mediante sus acciones.'))
            cleaned = []
            for vals in vals_list:
                if any(k.startswith('receipt_') and v for k, v in vals.items()):
                    raise AccessError(_('La recepción se registra mediante sus acciones.'))
                cleaned.append({k:v for k,v in vals.items() if not k.startswith('receipt_')})
            vals_list = cleaned
        if not self.env.su and (any(self._custody_change_protected_fields().intersection(vals) for vals in vals_list)
                or any('default_' + key in self.env.context for key in self._custody_change_protected_fields())):
            raise AccessError(_('La trazabilidad de cambios de custodia se genera en servidor.'))
        requester_only = not self.env.su and not any(self.env.user.has_group(g) for g in _STAFF)
        if requester_only:
            vals_list = [self._requester_draft_create_values(vals) for vals in vals_list]
        for vals in vals_list:
            if not self.env.su and (set(vals) & {'legacy_shared_custody','return_parent_id','return_child_ids','destination_warehouse_id'} or any('default_' + key in self.env.context for key in ('legacy_shared_custody','return_parent_id','return_child_ids','destination_warehouse_id'))):
                raise AccessError(_('Los datos de custodia histórica y devolución se establecen en servidor.'))
            if (vals.get('assignment_type') or self.env.context.get('default_assignment_type')) == 'shared':
                if self.env.su and vals.get('initial_load'):
                    vals.setdefault('legacy_shared_custody', True)
                if not vals.get('legacy_shared_custody'):
                    vals['employee_id'] = False
            if not self.env.su and (vals.get('assignment_type') or self.env.context.get('default_assignment_type')) == 'shared' and (vals.get('state','draft') != 'draft' or set(vals) & {'delivery_picking_id','return_picking_id','custody_location_id','initial_load','initial_import_id'}):
                raise AccessError(_('Cree la solicitud compartida en borrador y utilice sus acciones.'))
            if not self.env.su and set(vals) & {'delivery_no_move','return_no_move','environment_snapshot','representative_snapshot','delivery_verified_at','return_verified_at','delivery_verified_by','return_verified_by'}:
                raise AccessError(_('Las evidencias solo se establecen mediante acciones de servidor.'))
            company_id = vals.get('company_id') or self.env.company.id
            if company_id not in self.env.companies.ids and not self.env.su:
                raise AccessError(_('La compañía indicada no está habilitada para su usuario.'))
            company = self.env['res.company'].browse(company_id)
            warehouse = self.env['stock.warehouse'].sudo().with_company(company).browse(
                vals['warehouse_id']
            ) if vals.get('warehouse_id') else self.env['stock.warehouse'].sudo().search([
                ('company_id', '=', company_id)
            ], limit=2)
            if not vals.get('warehouse_id') and len(warehouse) == 1:
                vals['warehouse_id'] = warehouse.id
            elif not vals.get('warehouse_id'):
                warehouse = self.env['stock.warehouse']
            if warehouse and warehouse.company_id != company:
                raise UserError(_('La sede seleccionada no corresponde a la compañía.'))
            if vals.get('employee_id'):
                employee = self.env['hr.employee'].sudo().browse(vals['employee_id'])
                if not employee.exists() or employee.company_id != company:
                    raise UserError(_('El colaborador debe pertenecer a la compañía de la solicitud.'))
            if not self.env.su and not any(self.env.user.has_group(g) for g in _STAFF):
                if vals.get('requester_id', self.env.uid) != self.env.uid:
                    raise AccessError(_('Solo puede registrar sus propias solicitudes.'))
            if vals.get('source_location_id'):
                location = self.env['stock.location'].sudo().browse(vals['source_location_id'])
                wh = warehouse if len(warehouse) == 1 else False
                root = wh.lot_stock_id if wh else False
                if not root or location.usage != 'internal' or (
                    location.id != root.id and not (location.parent_path or '').startswith(root.parent_path or '***')
                ):
                    raise UserError(_('Seleccione una ubicación de origen perteneciente al almacén.'))
            if not vals.get('name') or vals['name'] == 'Nuevo':
                vals['name'] = self.env['ir.sequence'].next_by_code('cun.asset.assignment') or 'Nuevo'
            if requester_only:
                # No permitir que ir.default u otros defaults de creación
                # introduzcan datos internos después de validar el payload.
                vals.update({
                    'state': 'draft', 'delivery_picking_id': False,
                    'return_picking_id': False, 'location_config_id': False,
                    'custody_location_id': False, 'approver_id': False,
                    'initial_load': False, 'initial_import_id': False,
                    'delivery_no_move': False, 'return_no_move': False,
                })
        records = super().create(vals_list)
        for record in records:
            if not self.env.su:
                record._check_draft_serial_origin()
            if record.assignment_type == 'individual' and record.environment_id:
                record._validate_shared(check_active=record.state == 'draft')
            if record.assignment_type == 'shared' and (record.state != 'draft' or (record.environment_id and record.employee_id)):
                record._validate_shared(check_active=not bool(record.return_parent_id))
            # Trazabilidad inicial en el chatter del expediente, no en un
            # historial paralelo; no confundir creación con entrega física.
            record._audit_note('Solicitud registrada', [
                ('Estado', 'Borrador' if record.state == 'draft' else record.state),
                ('Solicitante', record.requester_id.name),
                ('Receptor / solicitante', record.receiver_name or 'Por seleccionar'),
                ('Sede', record.warehouse_id.name if record.warehouse_id else 'Por seleccionar'),
            ])
        return records

    def _audit_note(self, title, details=()):
        """Nota interna estructurada; todos los datos dinámicos se escapan.

        mail.thread es la única fuente de historial de este expediente.
        El chatter aporta el autor autenticado y la fecha del evento.
        """
        self.ensure_one()
        body = Markup('<p><strong>%s</strong></p>') % escape(title)
        items = Markup('').join(
            Markup('<li><strong>%s:</strong> %s</li>') %
            (escape(str(label)), escape(str(value if value is not None else '')))
            for label, value in details if value not in (False, None, '')
        )
        if items:
            body += Markup('<ul>%s</ul>') % items
        return self.with_context(
            mail_notify_noemail=True, mail_post_autofollow=False,
        ).message_post(
            body=body, message_type='comment', subtype_xmlid='mail.mt_note',
        )

    def _asset_summary(self):
        self.ensure_one()
        return '; '.join('%s × %s%s' % (
            line.product_id.display_name,
            ('%g' % line.quantity),
            ' [%s]' % line.lot_id.name if line.lot_id else '',
        ) for line in (self._received_lines() if self.receipt_decided else self.line_ids))

    def write(self, vals):
        if not self.env.su and any(k.startswith('receipt_') for k in vals):
            raise AccessError(_('La recepción se registra mediante sus acciones.'))
        if not self.env.su:
            if self._custody_change_protected_fields().intersection(vals):
                raise AccessError(_('La trazabilidad de cambios de custodia no se modifica manualmente.'))
            if {'return_reason','return_notes'}.intersection(vals) and any(r.change_target_type for r in self):
                raise AccessError(_('El destino y motivo del cambio de custodia ya están registrados.'))
            if {'assignment_type','environment_id','employee_id','warehouse_id','source_location_id','company_id','requester_id','line_ids','reason'}.intersection(vals) and any(r.custody_change_from_id for r in self):
                raise AccessError(_('La nueva asignación conserva el destino y las series del cambio solicitado.'))
        if not self.env.su and set(vals) & {'legacy_shared_custody','return_parent_id','return_child_ids','destination_warehouse_id'}:
            raise AccessError(_('Los datos de custodia histórica y devolución se establecen en servidor.'))
        # Los estados solo cambian desde botones que validan autorizaciones y condiciones.
        if not self.env.su:
            if set(vals) & {'delivery_no_move','return_no_move','environment_snapshot','representative_snapshot','delivery_verified_at','return_verified_at','delivery_verified_by','return_verified_by'}:
                raise AccessError(_('Las evidencias solo se establecen mediante acciones de servidor.'))
            if set(vals) & {'assignment_type','environment_id'} and any(r.state != 'draft' for r in self):
                raise AccessError(_('El tipo y ambiente no cambian después del envío.'))
            if set(vals) & {'delivery_physical_note','return_physical_note'}:
                self._require_group(*_WAREHOUSE)
                if any(('delivery_physical_note' in vals and r.state != 'preparing') or ('return_physical_note' in vals and r.state != 'return_transfer') for r in self):
                    raise AccessError(_('La evidencia física solo se edita durante la recepción correspondiente.'))
        if 'state' in vals and not self.env.su:
            raise AccessError(_('Cambie los estados únicamente mediante acciones CUN autorizadas.'))
        immutable_after_delivery = {'requester_id', 'employee_id', 'company_id', 'location_config_id',
                                    'source_location_id', 'custody_location_id',
                                    'warehouse_id', 'line_ids', 'delivery_picking_id', 'return_picking_id'}
        if not self.env.su and set(vals) & immutable_after_delivery:
            if any(rec.state in ('awaiting_signature', 'assigned', 'return_requested',
                                 'return_transfer', 'return_signature', 'returned') for rec in self):
                raise AccessError(_('No se modifican datos de custodia tras verificar la entrega.'))
        # Evita que un usuario modifique firmas/histórico desde RPC o importe datos firmados.
        protected = {
            'delivery_company_signature', 'delivery_company_signer_id', 'delivery_company_signed_at',
            'delivery_employee_signature', 'delivery_employee_signer_id', 'delivery_employee_signed_at',
            'delivery_employee_witness_id', 'delivery_employee_signed_via_portal',
            'return_company_signature', 'return_company_signer_id', 'return_company_signed_at',
            'return_employee_signature', 'return_employee_signer_id', 'return_employee_signed_at',
            'return_employee_witness_id', 'return_employee_signed_via_portal',
            'delivery_s3_key', 'delivery_s3_bucket', 'delivery_pdf_sha256', 'return_s3_key',
            'return_s3_bucket', 'return_pdf_sha256', 'delivered_at', 'returned_at',
            'rejection_reason',
            'approver_id', 'approved_at', 'name', 'delivery_picking_id',
            'return_picking_id',
            'custody_location_id', 'initial_load', 'initial_import_id',
        }
        # La escritura protegida solo se invoca desde las acciones de servidor del módulo;
        # el contexto no se usa como autorización para usuarios externos.
        if set(vals) & protected and not self.env.su:
            raise AccessError(_('Las firmas y las actas solo se escriben desde las acciones firmadas del servidor.'))
        if not self.env.su and 'return_condition' in vals:
            self._require_group(*_WAREHOUSE)
        if not self.env.su and set(vals) & {'return_reason', 'return_notes', 'return_condition'}:
            if any(r.state not in ('assigned', 'return_requested') for r in self):
                raise AccessError(_('La información de devolución se cierra después de la recepción física.'))
        if not self.env.su and vals.get('portal_contact_email') and any(r.assignment_type == 'shared' for r in self):
            raise AccessError(_('Para uso compartido utilice el correo del representante autorizado.'))
        if not self.env.su and 'portal_contact_email' in vals and not any(
                self.env.user.has_group(g) for g in _STAFF):
            raise AccessError(_('Solo un gestor puede registrar el correo alternativo de firma.'))
        if not self.env.su and 'reason' in vals and any(r.state != 'draft' for r in self):
            raise AccessError(_('El motivo de la solicitud no se modifica después del envío.'))
        if not self.env.su and 'employee_id' in vals:
            if any(rec.state != 'draft' for rec in self):
                raise AccessError(_('El colaborador no se cambia después de enviar la solicitud.'))
            for rec in self:
                if vals['employee_id']:
                    employee = self.env['hr.employee'].sudo().browse(vals['employee_id'])
                    if employee.company_id != rec.company_id:
                        raise UserError(_('El colaborador no pertenece a la compañía de la solicitud.'))
        # Un cambio de sede en borrador es una nueva selección de existencias.
        # No conservar líneas de la sede anterior por un write RPC sin comandos.
        origin_changed = False
        if not self.env.su and 'warehouse_id' in vals:
            if any(rec.state != 'draft' for rec in self):
                raise AccessError(_('La sede no se cambia después de enviar la solicitud.'))
            if len(self) > 1:
                return all(rec.write(dict(vals)) for rec in self)
            if self and (vals['warehouse_id'] or False) != (self.warehouse_id.id or False):
                self.check_access('write')
                origin_changed = True
                vals = dict(vals)
                warehouse = self.env['stock.warehouse'].sudo().browse(vals['warehouse_id']).exists()
                if vals['warehouse_id'] and not warehouse:
                    raise UserError(_('Seleccione una sede de origen válida.'))
                if not vals.get('source_location_id'):
                    vals['source_location_id'] = warehouse.lot_stock_id.id or False
                vals.setdefault('line_ids', [Command.clear()])
        if not self.env.su and 'source_location_id' in vals:
            if not origin_changed and 'line_ids' not in vals and any(
                    rec.state == 'draft' and rec.line_ids and
                    vals['source_location_id'] != rec.source_location_id.id for rec in self):
                raise AccessError(_(
                    'La ubicación de origen se determina por la serie seleccionada. '
                    'Quite primero las líneas para elegir otra sede.'
                ))
            if any(rec.state != 'draft' for rec in self):
                raise AccessError(_('La ubicación de origen solo se modifica en borrador.'))
            for rec in self:
                source = self.env['stock.location'].sudo().browse(vals['source_location_id']) if vals['source_location_id'] else False
                wh = self.env['stock.warehouse'].sudo().browse(vals['warehouse_id']) if 'warehouse_id' in vals else rec.warehouse_id
                root = wh.lot_stock_id
                if source and (source.usage != 'internal' or not root or (
                    source.id != root.id and not (source.parent_path or '').startswith(root.parent_path or '***')
                )):
                    raise UserError(_('La ubicación debe pertenecer a las existencias del almacén.'))
        if not self.env.su and 'warehouse_id' in vals:
            if any(rec.state != 'draft' for rec in self):
                raise AccessError(_('La sede no se cambia después de enviar la solicitud.'))
            for rec in self:
                if vals['warehouse_id'] and self.env['stock.warehouse'].sudo().browse(vals['warehouse_id']).company_id != rec.company_id:
                    raise UserError(_('El almacén debe pertenecer a la compañía seleccionada.'))
        if not self.env.su and set(vals) & {'requester_id', 'company_id'}:
            if any(rec.state != 'draft' for rec in self):
                raise AccessError(_('El solicitante y la compañía no cambian después del envío.'))
        if not self.env.su and 'location_config_id' in vals:
            if not any(self.env.user.has_group(g) for g in _WAREHOUSE):
                raise AccessError(_('Solo Almacén selecciona una configuración previamente administrada.'))
            if any(rec.state not in ('draft', 'approved') for rec in self):
                raise AccessError(_('La configuración solo cambia antes de preparar la entrega.'))
        if not self.env.su and not any(self.env.user.has_group(g) for g in _STAFF):
            allowed_draft = {'reason', 'line_ids', 'employee_id', 'warehouse_id', 'source_location_id', 'assignment_type', 'environment_id'}
            allowed_return = {'return_reason', 'return_notes', 'return_condition'}
            if set(vals) <= allowed_return and all(r.state in ('assigned', 'return_requested') for r in self):
                if all(r.requester_id == self.env.user for r in self):
                    return super().write(vals)
            if not all(r.requester_id == self.env.user for r in self):
                raise AccessError(_('No puede modificar solicitudes de otro usuario.'))
            if set(vals) <= allowed_draft and all(r.state == 'draft' for r in self):
                result = super().write(vals)
                self._finish_draft_origin_write(vals, origin_changed)
                return result
            raise AccessError(_('Solo puede editar una solicitud propia en borrador.'))
        result = super().write(vals)
        if not self.env.su:
            self._finish_draft_origin_write(vals, origin_changed)
        if set(vals) & {'assignment_type','environment_id','employee_id','warehouse_id','company_id'}:
            for rec in self:
                if rec.assignment_type == 'individual' and rec.environment_id:
                    rec._validate_shared(check_active=rec.state == 'draft')
                if rec.assignment_type == 'shared' and rec.environment_id and (rec.warehouse_shared or rec.employee_id):
                    rec._validate_shared()
        return result

    def unlink(self):
        """Depuración segura de solicitudes sin operación patrimonial.

        - Solicitante: únicamente borradores propios.
        - Gestor/Administrador: borradores y expedientes sin entrega en estados
          enviada, rechazada o cancelada (útil para pruebas descartadas).
        - Nunca borra una solicitud con transferencias, firmas, actas S3,
          equipos vinculados o activos contables, aunque se altere el estado.

        El permiso ORM de borrado y las reglas multicompañía siguen vigentes.
        No se borra ningún picking, documento S3, equipo ni activo contable.
        """
        is_manager = (
            self.env.su
            or self.env.user.has_group('cun_erp_asset_assignment.group_cun_asset_manager')
            or self.env.user.has_group('cun_erp_asset_assignment.group_cun_asset_admin')
        )
        for rec in self:
            if rec.custody_change_from_id or rec.custody_change_next_id or rec.change_target_type:
                raise UserError(_('Conserve el expediente vinculado al cambio de custodia.'))
            if rec.state not in ('draft', 'submitted', 'rejected', 'cancelled'):
                raise UserError(_(
                    'No se puede eliminar %s porque su proceso ya avanzó. '
                    'Las solicitudes aprobadas, entregadas o en custodia '
                    'deben conservar su historial.'
                ) % rec.name)
            if rec.state != 'draft' and not is_manager:
                raise AccessError(_(
                    'Solo el Gestor o Administrador CUN puede depurar '
                    'solicitudes enviadas, rechazadas o canceladas.'
                ))
            if rec.requester_id != self.env.user and not is_manager:
                raise AccessError(_(
                    'Únicamente puede eliminar sus propios borradores.'
                ))
            if rec.receipt_decided or rec.delivery_picking_id or rec.return_picking_id:
                raise UserError(_(
                    'No se puede eliminar %s porque tiene una transferencia '
                    'de Inventario vinculada. Conserve su trazabilidad.'
                ) % rec.name)
            # Protección redundante: evita borrado incluso si un picking histórico
            # fue desvinculado del expediente mediante una operación administrativa.
            if self.env['stock.picking'].sudo().search_count([
                ('company_id', '=', rec.company_id.id),
                ('origin', 'in', [
                    '%s / entrega' % rec.name,
                    '%s / devolucion' % rec.name,
                ]),
            ]):
                raise UserError(_(
                    'No se puede eliminar %s: existen transferencias históricas '
                    'de Inventario con esta referencia.'
                ) % rec.name)
            if any([
                rec.delivery_company_signature, rec.delivery_employee_signature,
                rec.return_company_signature, rec.return_employee_signature,
                rec.delivery_company_signed_at, rec.delivery_employee_signed_at,
                rec.return_company_signed_at, rec.return_employee_signed_at,
                rec.delivery_s3_key, rec.return_s3_key,
                rec.delivery_s3_bucket, rec.return_s3_bucket,
                rec.delivery_pdf_sha256, rec.return_pdf_sha256,
                rec.delivered_at, rec.returned_at,
            ]):
                raise UserError(_(
                    'No se puede eliminar %s porque ya registra firmas, '
                    'actas o fechas oficiales. Conserve el expediente.'
                ) % rec.name)
            if any(line.equipment_id or line.account_asset_id or line.purchase_order_id
                   for line in rec.line_ids.sudo()):
                raise UserError(_(
                    'No se puede eliminar %s: contiene vínculos con equipos, '
                    'activos contables u órdenes de compra.'
                ) % rec.name)
        return super().unlink()

    def _require_group(self, *groups):
        if not any(self.env.user.has_group(group) for group in groups):
            raise AccessError(_('Su rol no permite esta operación.'))

    def _require_state(self, *states):
        self.ensure_one()
        if self.state not in states:
            raise UserError(_('La solicitud debe estar en el estado correcto para esta operación.'))

    def _unavailable_condition_lots(self, lot_ids):
        self.ensure_one()
        if not lot_ids:
            return set()
        return set(self.env['cun.asset.registry'].sudo().with_context(active_test=False).search([
            ('company_id', '=', self.company_id.id), ('lot_id', 'in', list(lot_ids)),
            ('physical_state', 'in', ('damaged', 'repair')),
        ]).lot_id.ids)

    def _available_quants(self, warehouse=None, location=None):
        """Existencias serializadas libres del almacén/sublocalización elegida.

        No es el dato definitivo de reserva: la disponibilidad se vuelve a
        validar transaccionalmente al enviar y preparar la transferencia.
        """
        self.ensure_one()
        warehouse = warehouse or self.warehouse_id
        if not warehouse or not self.company_id or warehouse.company_id != self.company_id:
            return self.env['stock.quant']
        root = warehouse.lot_stock_id
        location = location or root
        if not location or location.usage != 'internal' or not location.id:
            return self.env['stock.quant']
        if location.id != root.id and not (location.parent_path or '').startswith(root.parent_path or '***'):
            return self.env['stock.quant']
        # No incluir una ubicación de custodia como existencia disponible.
        domain = [
            ('company_id', '=', self.company_id.id),
            ('location_id', 'child_of', location.id),
            ('location_id.usage', '=', 'internal'),
            ('product_id.is_storable', '=', True),
            ('product_id.tracking', '=', 'serial'),
            ('lot_id', '!=', False),
            ('quantity', '>', 0),
        ]
        return self.env['stock.quant'].sudo().with_company(self.company_id).search(domain, limit=15000)

    @api.depends('warehouse_id', 'source_location_id', 'company_id', 'state')
    def _compute_available_choices(self):
        for rec in self:
            locations = self.env['stock.location']
            products = self.env['product.product']
            lots = self.env['stock.lot']
            warehouse = rec.warehouse_id
            if rec.state == 'draft' and warehouse and rec.company_id and warehouse.company_id == rec.company_id:
                root = warehouse.lot_stock_id
                locations |= root
                # Una ubicación concreta solo aparece si tiene al menos un bien
                # libre; la raíz sirve para buscar en todas sus sububicaciones.
                quants = rec._available_quants(warehouse, root)
                qualifying = quants.filtered(lambda q: q.quantity - q.reserved_quantity >= 0.999999)
                locations |= self.env['stock.location'].browse(qualifying.mapped('location_id').ids)
                source = rec.source_location_id or root
                if source.id == root.id:
                    candidates = qualifying
                else:
                    path = source.parent_path or ''
                    candidates = qualifying.filtered(
                        lambda q: (q.location_id.parent_path or '').startswith(path)
                    )
                # Excluir series ya comprometidas en solicitudes en curso (aunque
                # todavía no tengan reserva física por tratarse de una solicitud).
                lot_ids = candidates.mapped('lot_id').ids
                active = rec.env['cun.asset.assignment.line'].sudo().search([
                    ('lot_id', 'in', lot_ids or [0]),
                    ('assignment_id.state', 'in', ACTIVE_CUSTODY_STATES), ('return_case_id', '=', False), ('receipt_status', '!=', 'rejected'),
                    ('assignment_id', '!=', rec._origin.id or 0),
                ]) if lot_ids else rec.env['cun.asset.assignment.line']
                active_lots = set(active.mapped('lot_id').ids) | rec._unavailable_condition_lots(lot_ids)
                candidates = candidates.filtered(lambda q: q.lot_id.id not in active_lots)
                products = self.env['product.product'].browse(candidates.mapped('product_id').ids)
                lots = self.env['stock.lot'].browse(candidates.mapped('lot_id').ids)
            rec.available_location_ids = locations
            rec.available_product_ids = products
            rec.available_lot_ids = lots

    def _draft_lines_outside_warehouse(self, lines=None):
        """Series elegidas cuya existencia física no pertenece a la sede de origen."""
        self.ensure_one()
        lines = (self.line_ids if lines is None else lines).filtered(
            lambda line: line.lot_id and line.product_id.tracking == 'serial')
        if not lines:
            return lines
        warehouse = self.warehouse_id
        if not warehouse or warehouse.company_id != self.company_id or not warehouse.lot_stock_id:
            return lines
        quants = self.env['stock.quant'].sudo().with_company(self.company_id).search([
            ('company_id', '=', self.company_id.id),
            ('location_id', 'child_of', warehouse.lot_stock_id.id),
            ('location_id.usage', '=', 'internal'),
            ('lot_id', 'in', lines.lot_id.ids), ('quantity', '>', 0),
        ])
        present = {(q.product_id.id, q.lot_id.id) for q in quants}
        return lines.filtered(lambda line: (line.product_id.id, line.lot_id.id) not in present)

    def _check_draft_serial_origin(self, lines=None):
        # La disponibilidad completa y la ubicación exacta se revalidan al enviar.
        for rec in self.filtered(lambda r: r.state == 'draft'):
            selected = None if lines is None else lines.filtered(lambda l: l.assignment_id == rec)
            if rec._draft_lines_outside_warehouse(selected):
                raise UserError(_('Hay bienes que no pertenecen a la sede de origen seleccionada. '
                                  'Seleccione nuevamente los productos y números de serie de esa sede.'))

    def _finish_draft_origin_write(self, vals, origin_changed):
        if {'warehouse_id', 'source_location_id', 'company_id', 'line_ids'} & set(vals):
            self._check_draft_serial_origin()
        if origin_changed:
            # La configuración de entrega se vuelve a resolver al preparar;
            # no reutilizar los datos técnicos del almacén anterior.
            self.sudo().write({'location_config_id': False, 'custody_location_id': False})

    def _validate_origin(self):
        """Evita localizaciones de otra sede incluso por llamadas RPC directas."""
        self.ensure_one()
        if not self.warehouse_id or self.warehouse_id.company_id != self.company_id:
            raise UserError(_('Seleccione una sede válida para la compañía.'))
        root = self.warehouse_id.lot_stock_id
        source = self.source_location_id or root
        if not source or source.usage != 'internal' or not source.id or (
            source.id != root.id and not (source.parent_path or '').startswith(root.parent_path or '***')
        ):
            raise UserError(_('La ubicación de origen debe pertenecer a las existencias de la sede seleccionada.'))
        if source.company_id and source.company_id != self.company_id:
            raise UserError(_('La ubicación pertenece a otra compañía.'))
        return source

    @api.onchange('line_ids')
    def _onchange_source_from_selected_serials(self):
        """La ubicación procede del inventario de las series, nunca del usuario."""
        for rec in self:
            if rec.state != 'draft' or not rec.warehouse_id:
                continue
            lines = rec.line_ids.filtered(lambda row: row.lot_id and row.product_id)
            if not lines:
                continue
            locations = self.env['stock.location']
            for line in lines:
                quants = self.env['stock.quant'].sudo().search([
                    ('product_id', '=', line.product_id.id),
                    ('lot_id', '=', line.lot_id.id),
                    ('company_id', '=', rec.company_id.id),
                    ('location_id', 'child_of', rec.warehouse_id.lot_stock_id.id),
                    ('location_id.usage', '=', 'internal'),
                    ('quantity', '>', 0),
                ])
                locations |= quants.mapped('location_id')
            if len(locations) == 1:
                rec.source_location_id = locations

    def _check_duplicate_active_serials(self):
        """No permitir dos solicitudes abiertas para la misma unidad física."""
        self.ensure_one()
        if self.state not in ACTIVE_CUSTODY_STATES:
            return
        seen = set()
        if self.line_ids.lot_id:
            self.env.cr.execute('SELECT id FROM stock_lot WHERE id = ANY(%s) ORDER BY id FOR UPDATE', (self.line_ids.lot_id.ids,))
        for line in self.line_ids.filtered(lambda l: l.receipt_status != 'rejected'):
            if not line.lot_id:
                continue
            if line.lot_id.id in seen:
                raise UserError(_('La serie %s se repite dentro de esta solicitud.') % line.lot_id.name)
            seen.add(line.lot_id.id)
            # Bloqueo de lectura serializa verificaciones concurrentes durante
            # guardado y envío, sin tocar cantidades ni movimientos nativos.
            collision = self.env['cun.asset.assignment.line'].sudo().search([
                ('lot_id', '=', line.lot_id.id),
                ('assignment_id', '!=', self.id),
                ('assignment_id.state', 'in', ACTIVE_CUSTODY_STATES), ('return_case_id', '=', False), ('receipt_status', '!=', 'rejected'),
            ], limit=1)
            if collision:
                raise UserError(_(
                    'La serie %(serial)s ya figura en la solicitud %(request)s (%(state)s). '
                    'Abra esa solicitud antes de crear una nueva.'
                ) % {
                    'serial': line.lot_id.name,
                    'request': collision.assignment_id.name,
                    'state': dict(self._fields['state'].selection).get(
                        collision.assignment_id.state, collision.assignment_id.state),
                })

    def _check_selected_serials_available(self):
        """Comprueba bien, sede, ubicación y serie antes de enviar la solicitud."""
        self.ensure_one()
        source = self._validate_origin()
        used = set()
        blocked_lots = self._unavailable_condition_lots(self.line_ids.lot_id.ids)
        for line in self.line_ids:
            if line.product_id.tracking != 'serial' or not line.lot_id:
                raise UserError(_(
                    'Seleccione un bien con número de serie disponible. '
                    'Puede elegirlo desde el Panel de activos o buscarlo por sede y ubicación.'
                ))
            if line.lot_id.id in blocked_lots:
                raise UserError(_('La serie %s está deteriorada o en reparación.') % line.lot_id.name)
            if line.lot_id.id in used:
                raise UserError(_('El número de serie %s aparece repetido.') % line.lot_id.name)
            used.add(line.lot_id.id)
            if line.lot_id.product_id != line.product_id:
                raise UserError(_('La serie elegida no corresponde al producto.'))
            # strict=True: solo esta ubicación exacta, no sububicaciones hijas.
            # Es la identidad física de origen que se fijará en stock.picking.
            available = self.env['stock.quant'].sudo().with_company(self.company_id)._get_available_quantity(
                line.product_id, source, lot_id=line.lot_id, strict=True,
            )
            if float_compare(available, line.quantity, precision_rounding=line.product_id.uom_id.rounding) < 0:
                raise UserError(_(
                    'La serie %(serial)s no está disponible en la ubicación de origen %(location)s. '
                    'Seleccione el bien desde el Panel de activos o ubique todas las series '
                    'de esta solicitud en su misma ubicación física antes de continuar.'
                ) % {'serial': line.lot_id.name, 'location': source.display_name})
            already = self.env['cun.asset.assignment.line'].sudo().search([
                ('lot_id', '=', line.lot_id.id),
                ('assignment_id', '!=', self.id),
                ('assignment_id.state', 'in', ACTIVE_CUSTODY_STATES), ('return_case_id', '=', False), ('receipt_status', '!=', 'rejected'),
            ], limit=1)
            if already:
                raise UserError(_('La serie %s ya está comprometida en otra solicitud.') % line.lot_id.name)

    @api.onchange('company_id')
    def _onchange_company_warehouse(self):
        # Conservar selección del dashboard si pertenece a esta compañía.
        if self.warehouse_id and self.warehouse_id.company_id == self.company_id:
            return
        if self.state == 'draft' and not self.custody_change_from_id and self.line_ids:
            self.line_ids = [Command.clear()]
        self.warehouse_id = False
        self.location_config_id = False
        self.source_location_id = False
        self.custody_location_id = False
        if self.company_id:
            warehouses = self.env['stock.warehouse'].search([
                ('company_id', '=', self.company_id.id),
            ], limit=2)
            if len(warehouses) == 1:
                self.warehouse_id = warehouses
                self.source_location_id = warehouses.lot_stock_id

    @api.onchange('warehouse_id')
    def _onchange_warehouse_id(self):
        if self.state != 'draft' or self.custody_change_from_id:
            return
        root = self.warehouse_id.lot_stock_id
        source = self.source_location_id
        compatible = bool(root and source and source.usage == 'internal' and (
            source.id == root.id or (source.parent_path or '').startswith(root.parent_path or '***')
        ))
        # El Panel abre un borrador con ubicación y serie exactas. Conservarlas
        # al inicializar el formulario; limpiar solo al cambiar realmente el origen
        # o cuando las series no corresponden a la sede elegida.
        changed = bool(self._origin.id and self._origin.warehouse_id != self.warehouse_id)
        reset_lines = bool(self.line_ids and (not root or changed or (source and not compatible)
                                             or self._draft_lines_outside_warehouse()))
        if reset_lines:
            self.line_ids = [Command.clear()]
        if not compatible or reset_lines:
            self.source_location_id = root or False
        # Configuración técnica exclusivamente de servidor; no precargar
        # campos restringidos al solicitante ni al gestor durante el borrador.
        self.location_config_id = False
        self.custody_location_id = False
        if reset_lines:
            return {'warning': {'title': _('Sede de origen actualizada'),
                                'message': _('Se retiraron los bienes seleccionados. Elija los disponibles de la nueva sede.'),
                                'type': 'notification'}}

    @api.onchange('location_config_id')
    def _onchange_location_config_id(self):
        # Compatible con configuración técnica existente, no visible a RR. HH.
        if self.location_config_id:
            warehouse = self.location_config_id.warehouse_id
            if self.warehouse_id != warehouse:
                self.warehouse_id = warehouse
            root = warehouse.lot_stock_id
            # No borrar la ubicación exacta recibida del Panel de activos.
            if not self.source_location_id or (self.source_location_id.id != root.id and not (
                self.source_location_id.parent_path or ''
            ).startswith(root.parent_path or '***')):
                self.source_location_id = self.location_config_id.source_location_id
            self.custody_location_id = self.location_config_id.custody_location_id

    def _configured_locations(self):
        """Resuelve las ubicaciones internas de la sede sin intervención de RR. HH."""
        self.ensure_one()
        warehouse = self.warehouse_id or self.location_config_id.warehouse_id
        if not warehouse:
            warehouses = self.env['stock.warehouse'].sudo().search([
                ('company_id', '=', self.company_id.id)
            ], limit=2)
            if len(warehouses) == 1:
                warehouse = warehouses
        if not warehouse:
            raise UserError(_(
                'Seleccione la sede o almacén de entrega en la solicitud. '
                'Si la sede no aparece, el administrador debe registrarla en Inventario.'
            ))
        if warehouse.company_id != self.company_id:
            raise UserError(_('La sede seleccionada pertenece a otra compañía.'))
        config = self.env['cun.asset.location.config'].sudo().with_company(
            self.company_id
        )._ensure_for_warehouse(warehouse)
        config._check_locations()
        chosen_source = self._validate_origin()
        if self.environment_id or self.assignment_type == 'shared':
            self._validate_shared()
            custody = self.custody_location_id or self.environment_id.location_id
        else:
            custody = config.custody_location_id
        if not self.environment_id and self.assignment_type != 'shared' and chosen_source == custody:
            raise UserError(_('La ubicación de salida no puede ser la ubicación técnica de bienes entregados.'))
        self.sudo().write({
            'warehouse_id': warehouse.id,
            'location_config_id': config.id,
            'source_location_id': chosen_source.id,
            'custody_location_id': custody.id,
        })
        return chosen_source, custody

    # La configuración por sede es la única fuente de destinatarios de Almacén.
    def _notification_users_for_warehouse(self, warehouse):
        self.ensure_one()
        config = self.env['cun.asset.location.config'].sudo().search([
            ('warehouse_id', '=', warehouse.id),
            ('company_id', '=', self.company_id.id),
            ('active', '=', True),
        ], limit=1) if warehouse else False
        return config._eligible_notification_users() if config else self.env['res.users'].sudo()

    def _warehouse_notification_users(self):
        self.ensure_one()
        return self._notification_users_for_warehouse(self._custody_warehouse())

    def _require_users_for_warehouse(self, warehouse):
        self.ensure_one()
        users = self._notification_users_for_warehouse(warehouse)
        if not users:
            raise UserError(_(
                'No se puede enviar la solicitud a Almacén: la sede %s no tiene '
                'responsables de correo válidos configurados. Solicite al administrador '
                'de activos CUN que revise Configuración > Responsables de almacén.'
            ) % (warehouse.display_name or _('Sin sede')))
        return users

    def _require_warehouse_notification_users(self):
        self.ensure_one()
        return self._require_users_for_warehouse(self._custody_warehouse())

    def _transfer_notification_users(self):
        """Avisar a ambas sedes implicadas, sin duplicar usuarios.

        La autorización de firma y cambio de custodio sigue siendo exclusiva
        de los responsables de la sede de destino.
        """
        self.ensure_one()
        users = self._require_warehouse_notification_users()
        if self.warehouse_id != self._custody_warehouse():
            users |= self._require_users_for_warehouse(self.warehouse_id)
        return users

    def _notification_url(self, warehouse=False):
        """Enlace interno del expediente, no URL pública ni enlace S3."""
        self.ensure_one()
        action = self.env.ref(
            'cun_erp_asset_assignment.action_cun_asset_pending'
            if warehouse else 'cun_erp_asset_assignment.action_cun_asset_my_assignments'
        )
        return '%s/odoo/action-%s/%s' % (
            self.get_base_url().rstrip('/'), action.id, (self.return_parent_id or self).id,
        )

    def _return_reason_label(self):
        self.ensure_one()
        return dict(self._fields['return_reason'].selection).get(self.return_reason, '')

    def _queue_notification(self, event, users):
        """Crear y vincular correos antes de solicitar su envío inmediato poscommit.

        El estado SMTP real se registra mediante la extensión `mail.mail.write`.
        No guardar adjuntos S3 ni direcciones fijas en código.
        """
        self.ensure_one()
        templates = {
            'submitted': 'mail_template_cun_asset_submitted',
            'rejected': 'mail_template_cun_asset_rejected',
            'ready_to_sign': 'mail_template_cun_asset_ready_to_sign',
            'delivered': 'mail_template_cun_asset_delivered',
            'return_requested': 'mail_template_cun_asset_return_requested',
            'returned': 'mail_template_cun_asset_returned',
            'receipt_rejected': 'mail_template_cun_asset_receipt_rejected',
            'receipt_cancelled': 'mail_template_cun_asset_receipt_cancelled',
        }
        descriptions = {
            'submitted': 'Solicitud enviada a Almacén',
            'rejected': 'Rechazo notificado al solicitante',
            'ready_to_sign': 'Acta lista para firma',
            'delivered': 'Entrega completada',
            'return_requested': 'Devolución solicitada a Almacén',
            'returned': 'Devolución completada',
            'receipt_rejected': 'Bienes no recibidos: regularización pendiente',
            'receipt_cancelled': 'Asignación cancelada por no recepción',
        }
        if event not in templates:
            raise UserError(_('Evento de notificación no reconocido.'))
        template = self.env.ref(
            'cun_erp_asset_assignment.%s' % templates[event],
            raise_if_not_found=False,
        )
        if not template:
            _logger.warning('Plantilla de correo CUN no disponible: %s', event)
            self._audit_note('No se generó la notificación', [
                ('Evento', descriptions[event]), ('Causa', 'Plantilla no disponible'),
            ])
            return 0
        seen = set()
        queued = []
        skipped = []
        for user in users.sudo():
            if not user.active or user.share or self.company_id not in user.company_ids:
                continue
            address = (user.partner_id.email or user.email or '').strip()
            if event in ('submitted', 'return_requested', 'receipt_rejected'):
                address = self.env['cun.asset.location.config']._notification_address(user)
            if not address or '@' not in address:
                skipped.append(user.name)
                continue
            if address.lower() in seen:
                continue
            seen.add(address.lower())
            try:
                with self.env.cr.savepoint():
                    email_values = {'email_to': address, 'auto_delete': False}
                    if event in ('submitted', 'return_requested', 'receipt_rejected', 'receipt_cancelled'):
                        # Las plantillas editables no pueden añadir otros destinatarios.
                        email_values.update({'email_cc': False, 'recipient_ids': [(5, 0, 0)]})
                    mail_id = template.sudo().with_company(self.company_id).send_mail(
                        self.id, force_send=False, raise_exception=False,
                        email_values=email_values,
                    )
                    mail = self.env['mail.mail'].sudo().browse(mail_id).exists() if mail_id else False
                    if mail:
                        # Enlazar a la solicitud sin un modelo de bitácora adicional.
                        mail.write({
                            'cun_asset_assignment_id': self.id,
                            'cun_asset_event': event,
                        })
                        queued.append((user.name, address, mail.id))
            except Exception:
                _logger.exception('No fue posible encolar correo CUN: evento %s, solicitud %s', event, self.name)
                self._audit_note('Fallo al crear correo de notificación', [
                    ('Evento', descriptions[event]),
                    ('Destinatario', user.name),
                    ('Correo', address),
                    ('Resultado', 'No encolado. Revisar registros técnicos de Odoo.'),
                ])
        if queued:
            self._audit_note('Correos en cola de Odoo', [
                ('Evento', descriptions[event]),
                ('Estado', 'Registrado; envío inmediato al confirmar la transacción'),
                ('Destinatarios', '; '.join('%s <%s> (correo #%s)' % item for item in queued)),
                ('Usuarios sin dirección válida', ', '.join(skipped) if skipped else 'Ninguno'),
            ])
        elif skipped:
            self._audit_note('No se pudieron generar algunos correos', [
                ('Evento', descriptions[event]),
                ('Usuarios sin dirección válida', ', '.join(skipped)),
            ])
        if queued:
            self._send_asset_mails_after_commit([item[2] for item in queued])
        return len(queued)

    def _notify_warehouse(self, event, users=None):
        self.ensure_one()
        if users is None:
            users = self._transfer_notification_users()
        queued = self._queue_notification(event, users)
        if not queued:
            self._audit_note('Notificación a Almacén pendiente', [
                ('Sede', self.warehouse_id.display_name if self.warehouse_id else 'Sin sede'),
                ('Resultado', 'No se generaron correos; revisar los responsables configurados, '
                              'sus direcciones, roles y el servidor de correo.'),
            ])

    def _notify_requester(self, event):
        self.ensure_one()
        queued = self._queue_notification(event, self.requester_id)
        if not queued:
            self._audit_note('Notificación al solicitante pendiente', [
                ('Resultado', 'No se generaron correos; verificar usuario, correo y configuración.'),
            ])

    def action_submit(self):
        """RR. HH. solicita directamente al almacén; no añade una aprobación redundante."""
        for rec in self:
            rec._require_state('draft')
            rec._validate_custody_successor_target()
            if rec.requester_id != self.env.user and not any(self.env.user.has_group(g) for g in _STAFF):
                raise AccessError(_('Solo la persona responsable puede enviar su solicitud.'))
            if not rec.employee_id and not rec.warehouse_shared:
                raise UserError(_('Seleccione al colaborador que recibirá el bien.'))
            if rec.employee_id and rec.employee_id.company_id != rec.company_id:
                raise UserError(_('El colaborador debe pertenecer a la compañía seleccionada.'))
            if not rec.warehouse_id:
                raise UserError(_('Seleccione la sede donde se entregará el bien.'))
            if rec.warehouse_id.company_id != rec.company_id:
                raise UserError(_('La sede seleccionada pertenece a otra compañía.'))
            if not rec.line_ids:
                raise UserError(_('Agregue al menos un bien para el colaborador.'))
            for line in rec.line_ids:
                # Política actual CUN: nuevas solicitudes de bienes individualizados
                # solo para productos con serie única real en Inventario.
                # La serie concreta se tomará de la reserva nativa al preparar
                # la entrega; RR. HH. no tiene que seleccionar stock.lot.
                if line.product_id.tracking != 'serial':
                    raise UserError(_(
                        'Para solicitar %s, configure primero el producto en Inventario '
                        'con seguimiento «Por número de serie único» y registre '
                        'sus existencias serializadas. No se puede entregar un activo '
                        'sin identidad individual.'
                    ) % line.product_id.display_name)
                if line.product_id.uom_id.compare(line.quantity, 1.0) != 0:
                    raise UserError(_(
                        'Cada activo con serie única se solicita en una línea de una unidad. '
                        'Agregue otra línea para un segundo equipo.'
                    ))
                if not line.product_id.is_storable:
                    raise UserError(_('%s no es un producto almacenado en Inventario.') % line.product_id.display_name)
                if line.product_id.company_id and line.product_id.company_id != rec.company_id:
                    raise UserError(_('El producto pertenece a otra compañía.'))
            if rec.warehouse_shared and rec.employee_id:
                rec.sudo().write({'employee_id': False})
            authorization = rec._validate_shared()
            rec._check_duplicate_active_serials()
            rec._check_selected_serials_available()
            if rec.environment_id or rec.assignment_type == 'shared':
                rec._verify_shared_position(rec._validate_origin())
                destination_vals = {'environment_snapshot': '%s — %s' % (rec.environment_id.code, rec.environment_id.name),
                    'custody_location_id': rec.environment_id.location_id.id, 'destination_warehouse_id': rec.environment_id.warehouse_id.id}
                if rec.assignment_type == 'shared':
                    destination_vals['representative_snapshot'] = rec.requester_id.name if rec.warehouse_shared else '%s — %s' % (rec.employee_id.name, authorization.role)
                rec.sudo().write(destination_vals)
            notification_users = rec._transfer_notification_users()
            rec.sudo().write({'state': 'approved'})
            rec._audit_note('Solicitud enviada a Almacén', [('Receptor / solicitante', rec.receiver_name), ('Solicitante', rec.requester_id.name), ('Sede de origen', rec.warehouse_id.name), ('Sede de destino', rec._custody_warehouse().name), ('Bienes', rec._asset_summary())])
            rec._notify_warehouse('submitted', notification_users)
        return True

    def action_approve(self):
        """Compatibilidad con solicitudes antiguas que quedaron en estado Enviada."""
        self._require_group('cun_erp_asset_assignment.group_cun_asset_manager',
                            'cun_erp_asset_assignment.group_cun_asset_admin')
        for rec in self:
            rec._require_state('submitted')
            if not rec.employee_id:
                raise UserError(_(
                    'Esta solicitud antigua no tiene colaborador. Registre el '
                    'destinatario antes de continuar; no se asignará automáticamente al solicitante.'
                ))
            rec.sudo().write({'approver_id': self.env.uid,
                              'approved_at': fields.Datetime.now(), 'state': 'approved'})
            rec._audit_note('Solicitud histórica habilitada para entrega', [('Receptor / solicitante', rec.receiver_name), ('Responsable', self.env.user.name)])
        return True

    def _check_rejection_allowed(self):
        """Validaciones compartidas por el botón y la confirmación del asistente."""
        self._require_group(
            'cun_erp_asset_assignment.group_cun_asset_manager',
            'cun_erp_asset_assignment.group_cun_asset_admin',
        )
        for rec in self:
            rec._require_state('submitted', 'approved')
            if rec.delivery_picking_id or rec.return_picking_id:
                raise UserError(_(
                    'Esta solicitud ya tiene movimientos de Inventario. No puede rechazarse '
                    'desde este formulario; solicite la revisión al responsable de Almacén.'
                ))

    def action_open_rejection_wizard(self):
        """El usuario debe ver el campo de motivo ANTES de rechazar."""
        self.ensure_one()
        self._check_rejection_allowed()
        view = self.env.ref(
            'cun_erp_asset_assignment.view_cun_asset_rejection_wizard_form'
        )
        return {
            'type': 'ir.actions.act_window',
            'name': _('Rechazar solicitud'),
            'res_model': 'cun.asset.rejection.wizard',
            'view_mode': 'form',
            'views': [(view.id, 'form')],
            'target': 'new',
            'context': {'default_assignment_id': self.id},
        }

    def action_reject(self, reason=None):
        """Rechazo atómico desde asistente; siempre exige un motivo explícito."""
        self._check_rejection_allowed()
        clean_reason = (reason or '').strip()
        if not clean_reason:
            raise UserError(_('Escriba el motivo del rechazo para continuar.'))
        for rec in self:
            # No reutilizar un campo antiguo ni confiar en textos enviados por RPC.
            rec.sudo().write({'rejection_reason': clean_reason, 'state': 'rejected'})
            rec._audit_note('Solicitud rechazada', [('Responsable', self.env.user.name), ('Motivo', clean_reason)])
            rec._notify_requester('rejected')
        return True

    def _check_serials_and_stock(self, location, require_eligible=True, lines=None):
        """Valida existencia física por producto y lote, nunca exige serial si no aplica.

        Para productos controlados por lotes/series se respeta la configuración
        nativa de Inventario. Para bienes no serializados se acumula la cantidad
        de todas las líneas, evitando confirmar dos unidades si solo hay una.
        """
        self.ensure_one()
        lines = self.line_ids if lines is None else lines
        if not lines:
            raise UserError(_('La solicitud no tiene productos.'))
        required = defaultdict(float)
        used_serial_ids = set()
        blocked_lots = self._unavailable_condition_lots(lines.lot_id.ids) if require_eligible else set()
        for line in lines:
            product, lot = line.product_id, line.lot_id
            if not product.is_storable:
                raise UserError(_(
                    'El producto %s no se gestiona como producto almacenado en Inventario.'
                ) % product.display_name)
            # El solicitante no selecciona identificadores de Inventario. Si la línea
            # no contiene lote/serie, se toma de la reserva nativa de Odoo
            # DESPUÉS de confirmar que hay unidades trazables disponibles.
            if lot and lot.product_id != product:
                raise UserError(_('La serie/lote no corresponde con el producto solicitado.'))
            if lot and product.tracking == 'none':
                raise UserError(_(
                    'El producto %s no utiliza número de serie. Deje ese campo vacío.'
                ) % product.display_name)
            if lot and product.tracking == 'serial':
                if lot.id in blocked_lots:
                    raise UserError(_('La serie %s está deteriorada o en reparación.') % lot.name)
                if lot.id in used_serial_ids:
                    raise UserError(_('No puede asignar dos veces el mismo número de serie.'))
                used_serial_ids.add(lot.id)
                # Bloqueo para impedir dos custodias simultáneas del mismo serial.
                self.env.cr.execute('SELECT id FROM stock_lot WHERE id = %s FOR UPDATE', (lot.id,))
                collision = self.env['cun.asset.assignment.line'].sudo().search([
                    ('lot_id', '=', lot.id), ('assignment_id', '!=', self.id),
                    ('assignment_id.state', 'in', ACTIVE_CUSTODY_STATES), ('return_case_id', '=', False), ('receipt_status', '!=', 'rejected'),
                ], limit=1)
                if collision:
                    raise UserError(_(
                        'Serie %s: ya existe otra custodia o transferencia activa.'
                    ) % lot.name)
            required[(product.id, lot.id if lot else False)] += line.quantity
        for (product_id, lot_id), amount in required.items():
            product = self.env['product.product'].browse(product_id)
            lot = self.env['stock.lot'].browse(lot_id) if lot_id else False
            # Sin identificador elegido, consultar existencia disponible de
            # todos los lotes: no pasar lot_id=False como filtro del stock.
            quant_args = {'strict': False}
            if lot:
                quant_args['lot_id'] = lot
            available = self.env['stock.quant'].sudo().with_company(self.company_id)._get_available_quantity(
                product, location, **quant_args,
            )
            if float_compare(available, amount, precision_rounding=product.uom_id.rounding) < 0:
                identifier = lot.name if lot else product.display_name
                raise UserError(_(
                    'Existencia insuficiente de %s en %s: se necesitan %s unidades y hay %s disponibles. '
                    'Revise la recepción y las existencias nativas de Inventario.'
                ) % (identifier, location.display_name, amount, available))

    def _auto_apply_reserved_lots(self, picking):
        """Atribuye a la solicitud los lotes realmente reservados por Odoo.

        No inventa series ni modifica stock.quant. En una línea controlada por
        lotes que abarque varios lotes, distribuye internamente las cantidades
        entre líneas para conservar la identidad en el acta y la devolución.
        El método se ejecuta únicamente después de reservar completamente el
        traslado nativo, en la misma transacción que crea el picking.
        """
        self.ensure_one()
        pools = defaultdict(list)
        for reserved in picking.move_line_ids.sorted('id'):
            product = reserved.product_id
            if product.tracking == 'none' or float_compare(
                reserved.quantity, 0, precision_rounding=product.uom_id.rounding
            ) <= 0:
                continue
            if not reserved.lot_id:
                raise UserError(_(
                    'El producto %s tiene existencias antiguas sin lote o número de serie en '
                    'Inventario. Almacén debe regularizar una sola vez la trazabilidad '
                    'de esas unidades antes de asignarlas. El sistema no inventará '
                    'números de serie ni modificará cantidades automáticamente.'
                ) % product.display_name)
            existing = next((item for item in pools[product.id]
                             if item['lot'] == reserved.lot_id), None)
            if existing:
                existing['available'] += reserved.quantity
            else:
                pools[product.id].append({
                    'lot': reserved.lot_id,
                    'available': reserved.quantity,
                })

        used_serial_ids = set()
        for line in self.line_ids.sorted('id'):
            product = line.product_id
            if product.tracking == 'none':
                continue
            rounding = product.uom_id.rounding
            outstanding = line.quantity
            chunks = []
            items = pools[product.id]
            # Si el gestor ya indicó una identificación real, no se sustituye
            # arbitrariamente por otra; tiene que coincidir con lo reservado.
            for item in items:
                if line.lot_id and item['lot'] != line.lot_id:
                    continue
                if float_compare(outstanding, 0, precision_rounding=rounding) <= 0:
                    break
                if float_compare(item['available'], 0, precision_rounding=rounding) <= 0:
                    continue
                take = min(outstanding, item['available'])
                if product.tracking == 'serial':
                    # Cada serial identifica exactamente una unidad física.
                    take = min(take, 1.0)
                item['available'] -= take
                outstanding -= take
                chunks.append((item['lot'], take))

            if float_compare(outstanding, 0, precision_rounding=rounding) > 0:
                raise UserError(_(
                    'No se pudo identificar automáticamente el lote o número de serie '
                    'realmente reservado para %s. Revise la trazabilidad de las existencias '
                    'de la sede en Inventario. No se modificó ningún movimiento.'
                ) % product.display_name)

            # La referencia contable está protegida por el grupo de Contabilidad;
            # este chequeo interno no debe exigir dicho grupo a Almacén.
            secured_line = line.sudo()
            if len(chunks) > 1 and any((
                secured_line.registry_id, secured_line.patrimonial_code,
                secured_line.equipment_id, secured_line.account_asset_id,
                secured_line.initial_import_line_id,
            )):
                raise UserError(_(
                    'El bien %s ya tiene un registro patrimonial individual y fue reservado '
                    'en varios lotes. Almacén debe verificar esa identificación antes de '
                    'continuar; no se fragmentará un registro patrimonial existente.'
                ) % product.display_name)

            for lot, _qty in chunks:
                if product.tracking == 'serial':
                    if lot.id in used_serial_ids:
                        raise UserError(_(
                            'La serie %s aparece más de una vez en la reserva. '
                            'Almacén debe revisar las cantidades individuales en Inventario.'
                        ) % lot.name)
                    used_serial_ids.add(lot.id)
                    self.env.cr.execute(
                        'SELECT id FROM stock_lot WHERE id = %s FOR UPDATE', (lot.id,)
                    )
                    collision = self.env['cun.asset.assignment.line'].sudo().search([
                        ('lot_id', '=', lot.id), ('assignment_id', '!=', self.id),
                        ('assignment_id.state', 'in', (
                            'preparing', 'awaiting_signature', 'assigned',
                            'return_requested', 'return_transfer', 'return_signature',
                        )),
                    ], limit=1)
                    if collision:
                        raise UserError(_(
                            'La serie %s ya figura en otra custodia activa. '
                            'Revise su registro en Inventario.'
                        ) % lot.name)

            first_lot, first_qty = chunks[0]
            # No cambiar la identidad solicitada durante el borrador: se
            # completa en preparación y únicamente con lotes ya reservados.
            line.sudo().write({'lot_id': first_lot.id, 'quantity': first_qty})
            for lot, qty in chunks[1:]:
                self.env['cun.asset.assignment.line'].sudo().with_context(
                    cun_asset_internal_split=True
                ).create({
                    'assignment_id': self.id,
                    'product_id': product.id,
                    'quantity': qty,
                    'lot_id': lot.id,
                    'notes': line.notes,
                })

    def _create_transfer(self, source, destination, kind, lines=None):
        self.ensure_one()
        if not source or not destination:
            raise UserError(_(
                'La configuración de custodia no tiene ambas ubicaciones. '
                'Un gestor debe completarla desde Configuración.'
            ))
        if source == destination:
            raise UserError(_(
                'La configuración seleccionada usa la misma ubicación como disponible y custodia. '
                'Corríjala desde Configuración antes de preparar la entrega.'
            ))
        if source.usage != 'internal' or destination.usage != 'internal':
            raise UserError(_('Ambas ubicaciones deben ser internas para mantener el patrimonio CUN.'))
        # En devolución, el traslado sale de la sede que tiene la custodia.
        lines = self.line_ids if lines is None else lines
        operation_warehouse = self._custody_warehouse() if kind in ('devolucion','rechazo_recepcion') and (self.environment_id or self.assignment_type == 'shared') else self.location_config_id.sudo().warehouse_id
        if kind == 'devolucion':
            candidates = self.env['stock.warehouse'].sudo().search([('company_id','=',self.company_id.id)])
            actual_warehouses = candidates.filtered(lambda w: (source.parent_path or '').startswith(w.view_location_id.parent_path or '***'))
            if actual_warehouses:
                operation_warehouse = actual_warehouses.sorted(lambda w: len(w.view_location_id.parent_path or ''), reverse=True)[:1]
            elif self.return_warehouse_id:
                operation_warehouse = self.return_warehouse_id
        operation = operation_warehouse.int_type_id
        if not operation:
            operation = self.env['stock.picking.type'].search([
                ('code', '=', 'internal'), ('company_id', '=', self.company_id.id)
            ], limit=1)
        if not operation:
            raise UserError(_('No hay un tipo de transferencia interna configurado para la compañía.'))
        if kind == 'entrega':
            self._check_selected_serials_available()
        self._check_serials_and_stock(source, require_eligible=(kind == 'entrega'), lines=lines)
        picking = self.env['stock.picking'].with_company(self.company_id).create({
            'cun_asset_assignment_id': self.id,
            'cun_asset_origin_location_id': source.id,
            'picking_type_id': operation.id, 'location_id': source.id,
            'location_dest_id': destination.id, 'company_id': self.company_id.id,
            'origin': '%s / %s' % (self.name, kind),
        })
        moves_for_lines = []
        for line in lines:
            # Odoo 19 no define `name` en stock.move. La descripción visible
            # se deriva del producto mediante description_picking; el origen
            # de la solicitud ya está indicado en stock.picking.origin.
            move = self.env['stock.move'].with_company(self.company_id).create({
                'product_id': line.product_id.id,
                'product_uom_qty': line.quantity,
                'product_uom': line.product_id.uom_id.id,
                'location_id': source.id, 'location_dest_id': destination.id,
                'picking_id': picking.id, 'company_id': self.company_id.id,
            })
            moves_for_lines.append((move, line))
        # Una línea por unidad: no fusionar movimientos del mismo producto.
        picking.move_ids.filtered(lambda m: m.state == 'draft')._action_confirm(merge=False)
        picking.action_confirm()
        # Reserva Odoo estándar; operador confirma los seriales en las operaciones detalladas.
        picking.action_assign()
        # Odoo 19 dispone de un campo nativo `lot_ids` con inversa que ajusta
        # las reservas hacia las series seleccionadas. Evita sustituir una serie
        # solicitada por cualquier otra del mismo producto.
        # Liberar primero las reservas incorrectas del propio traslado, para
        # permitir intercambiar series entre dos movimientos del mismo producto.
        for move, line in moves_for_lines:
            if line.lot_id and line.product_id.tracking == 'serial':
                actual = move.move_line_ids.filtered(lambda ml: ml.quantity > 0).mapped('lot_id')
                if actual != line.lot_id:
                    move._do_unreserve()
        for move, line in moves_for_lines:
            if line.lot_id and line.product_id.tracking == 'serial':
                move.write({'lot_ids': [(6, 0, [line.lot_id.id])]})
                move.invalidate_recordset(['move_line_ids', 'state'])
                actual_lots = move.move_line_ids.filtered(lambda ml: ml.quantity > 0).mapped('lot_id')
                if actual_lots != line.lot_id:
                    raise UserError(_(
                        'La serie %(serial)s ya no está disponible en la ubicación elegida. '
                        'Vuelva a seleccionar una unidad disponible desde el Panel de activos.'
                    ) % {'serial': line.lot_id.name})
        if any(move.state != 'assigned' for move in picking.move_ids):
            # La transacción revierte el picking; nunca dejar una reserva parcial
            # y aparentar que la entrega está lista.
            raise UserError(_(
                'No se consiguió reservar la cantidad completa. Revise reservas, '
                'existencias y lotes en Inventario antes de preparar esta entrega.'
            ))
        if kind == 'entrega':
            self._auto_apply_reserved_lots(picking)
        else:
            # La devolución nunca puede cambiar de identificador: validar
            # que la reserva corresponda al bien previamente entregado.
            expected = defaultdict(float)
            actual = defaultdict(float)
            for line in lines:
                if line.product_id.tracking != 'none':
                    expected[(line.product_id.id, line.lot_id.id)] += line.quantity
            for move_line in picking.move_line_ids:
                if move_line.product_id.tracking != 'none' and move_line.quantity > 0:
                    actual[(move_line.product_id.id, move_line.lot_id.id)] += move_line.quantity
            if set(expected) != set(actual) or any(
                float_compare(actual[key], qty,
                              precision_rounding=self.env['product.product'].browse(key[0]).uom_id.rounding) != 0
                for key, qty in expected.items()
            ):
                raise UserError(_(
                    'La devolución reservó lotes o series distintos de los entregados. '
                    'Almacén debe revisar el movimiento y las existencias antes de continuar.'
                ))
        return picking

    def action_prepare_delivery(self):
        self._require_group(*_WAREHOUSE)
        for rec in self:
            rec._require_state('approved')
            if not rec.employee_id and not rec.warehouse_shared:
                raise UserError(_('Seleccione al colaborador que recibirá el equipo.'))
            rec._validate_shared()
            rec._check_duplicate_active_serials()
            source, custody = rec._configured_locations()
            if rec.environment_id or rec.assignment_type == 'shared':
                rec._verify_shared_position(source)
                if source == custody:
                    rec.sudo().write({'delivery_no_move':True,'state':'preparing'})
                    rec._audit_note('Entrega sin traslado preparada', [('Ubicación', source.display_name)])
                    continue
            picking = rec._create_transfer(source, custody, 'entrega')
            rec.sudo().write({'delivery_picking_id': picking.id, 'state': 'preparing'})
            rec._audit_note('Transferencia de entrega preparada', [('Referencia de Inventario', picking.name), ('Bienes', rec._asset_summary()), ('Siguiente acción', 'Validar traslado en Inventario')])
        return True

    def action_retry_cancelled_delivery(self):
        """Recupera una entrega sin modificar el traslado cancelado de Inventario."""
        self._require_group(*_WAREHOUSE)
        for rec in self:
            rec._require_state('preparing')
            old = rec.delivery_picking_id
            if not old or old.state != 'cancel':
                raise UserError(_('Solo puede recrear una entrega cuyo traslado esté cancelado.'))
            # La ubicación de la serie se conserva; nunca se toma una ubicación
            # distinta de la elegida en la solicitud original.
            source, custody = rec._configured_locations()
            rec._check_selected_serials_available()
            replacement = rec._create_transfer(source, custody, 'entrega')
            # La actualización procede de versiones donde el picking antiguo
            # todavía no tenía el enlace técnico CUN. Mantener ambos visibles.
            if not old.cun_asset_assignment_id:
                old.sudo().write({
                    'cun_asset_assignment_id': rec.id,
                    'cun_asset_origin_location_id': old.location_id.id,
                })
            rec.sudo().write({'delivery_picking_id': replacement.id})
            rec._audit_note('Traslado de entrega sustituido', [
                ('Traslado cancelado', old.name),
                ('Nuevo traslado', replacement.name),
                ('Ubicación de origen', source.complete_name),
                ('Responsable', self.env.user.name),
            ])
        return True

    def action_retry_cancelled_return(self):
        """Recupera una devolución; mantiene intacta la entrega ya firmada."""
        self._require_group(*_WAREHOUSE)
        for rec in self:
            rec.check_access('write')
            rec._require_state('return_transfer')
            old = rec.return_picking_id
            if not old or old.state != 'cancel':
                raise UserError(_('Solo puede recrear una devolución cuyo traslado esté cancelado.'))
            source, destination = rec._set_return_route()
            if rec.warehouse_shared and not (rec._require_users_for_warehouse(rec.return_warehouse_id) - rec.requester_id.sudo()):
                raise UserError(_('La sede de recepción debe tener un responsable de Almacén distinto del solicitante para firmar el acta.'))
            if source == destination and all(l.lot_id and l.product_id.tracking == 'serial' for l in rec.line_ids):
                rec._verify_shared_position(destination)
                rec.sudo().write({'return_picking_id':False,'return_no_move':True})
                rec._audit_note('Retorno ya registrado en Inventario', [('Traslado cancelado',old.name),('Ubicación',destination.display_name)])
                continue
            replacement = rec._create_transfer(source, destination, 'devolucion')
            if not old.cun_asset_assignment_id:
                old.sudo().write({
                    'cun_asset_assignment_id': rec.id,
                    'cun_asset_origin_location_id': old.location_id.id,
                })
            rec.sudo().write({'return_picking_id': replacement.id})
            rec._audit_note('Traslado de devolución sustituido', [
                ('Traslado cancelado', old.name),
                ('Nuevo traslado', replacement.name),
                ('Responsable', self.env.user.name),
            ])
        return True

    def _verify_transfer(self, picking, lines=None):
        """Verifica exactamente lo efectivamente movido, con o sin serial.

        El picking debe estar validado por Inventario. Se agregan las cantidades
        por producto+serie/lote porque Odoo puede agrupar movimientos iguales.
        """
        self.ensure_one()
        if not picking or picking.state != 'done':
            raise UserError(_('Primero valide el movimiento de Inventario en Odoo.'))
        expected = defaultdict(float)
        for line in (self.line_ids if lines is None else lines):
            expected[(line.product_id.id, line.lot_id.id or False)] += line.quantity
        actual = defaultdict(float)
        expected_source = (picking.cun_asset_origin_location_id or picking.location_id)
        expected_dest = (self.custody_location_id if picking == self.delivery_picking_id else self._return_destination() if picking == self.return_picking_id else self.source_location_id)
        for move_line in picking.move_line_ids:
            if move_line.quantity > 0:
                if (self.environment_id or self.assignment_type == 'shared' or picking == self.receipt_reject_picking_id or (picking == self.return_picking_id and self.return_destination_location_id)) and move_line.location_dest_id != expected_dest:
                    raise UserError(_('El destino físico no coincide con el expediente.'))
                # Las operaciones nativas fuera de Activos CUN no se modifican.
                # Aquí exigimos que la serie de esta solicitud haya salido del
                # origen registrado y no de otro lugar alterado manualmente.
                if (picking.cun_asset_assignment_id and
                        move_line.location_id != expected_source):
                    raise UserError(_(
                        'La serie fue movida desde una ubicación distinta de la solicitud CUN. '
                        'Revise la transferencia con el responsable de Inventario.'
                    ))
                actual[(move_line.product_id.id, move_line.lot_id.id or False)] += move_line.quantity
        if set(expected) != set(actual):
            raise UserError(_(
                'Los productos y lotes/series ejecutados no corresponden con los solicitados.'
            ))
        for (product_id, _lot_id), amount in expected.items():
            product = self.env['product.product'].browse(product_id)
            if float_compare(actual[(product_id, _lot_id)], amount,
                             precision_rounding=product.uom_id.rounding) != 0:
                raise UserError(_(
                    'La cantidad entregada o devuelta de %s no coincide con la solicitud.'
                ) % product.display_name)

    def action_confirm_delivery(self):
        self._require_group(*_WAREHOUSE)
        for rec in self:
            rec._require_state('preparing')
            rec._validate_shared()
            if rec.delivery_no_move:
                if not (rec.delivery_physical_note or '').strip():
                    raise UserError(_('Registre la verificación física y motivo de entrega sin traslado.'))
                rec._verify_shared_position(rec.custody_location_id)
                rec.sudo().write({'delivery_verified_by':self.env.uid,'delivery_verified_at':fields.Datetime.now()})
                rec._audit_note('Entrega física sin traslado', [('Motivo',rec.delivery_physical_note),('Ubicación',rec.custody_location_id.display_name)])
            rec._verify_delivery_evidence()
            for line in rec.line_ids:
                origin = line._find_purchase_origin()
                if origin:
                    line.sudo().write({'purchase_order_id': origin.id})
            rec.sudo().write({'state': 'awaiting_signature'})
            rec._audit_note('Entrega física validada en Inventario', [('Transferencia', rec.delivery_picking_id.name), ('Receptor / solicitante', rec.receiver_name), ('Pendiente', 'Confirmación de bienes recibidos y firmas de CUN y receptor')])
            rec._notify_requester('ready_to_sign')
            rec._send_portal_invitation('delivery')
        return True

    def _received_lines(self):
        """Histórico por defecto aceptado; jamás incluye una serie rechazada."""
        self.ensure_one()
        return self.line_ids.filtered(lambda l: l.receipt_status == 'accepted')

    @api.depends('receipt_decided','delivery_employee_signature','line_ids.receipt_status','receipt_reject_picking_id')
    def _compute_receipt_status(self):
        for rec in self:
            rec.receipt_pending = any(l.receipt_status == 'reject_pending' for l in rec.line_ids)
            rec.receipt_ready = bool((rec.receipt_decided or rec.delivery_employee_signature) and not rec.receipt_pending and rec._received_lines())
            rec.receipt_return_prepared = bool(rec.sudo().receipt_reject_picking_id)

    def _check_receipt_actor(self):
        self.ensure_one()
        self.check_access('read')
        self._require_group('cun_erp_asset_assignment.group_cun_asset_user', *_STAFF)
        if not self._receiver_is_current_user() and not any(self.env.user.has_group(g) for g in _WAREHOUSE):
            raise AccessError(_('Solo el receptor o Almacén puede registrar la recepción física.'))
        self._require_state('awaiting_signature')
        if self.receipt_decided or self.delivery_employee_signature:
            raise UserError(_('La recepción ya fue registrada o firmada.'))

    def action_open_receipt_wizard(self):
        self.ensure_one()
        self._check_receipt_actor()
        wizard = self.env['cun.asset.receipt.wizard'].create({
            'assignment_id': self.id,
            'item_ids': [(0,0,{'assignment_line_id':line.id,'decision':'pending'}) for line in self.line_ids],
        })
        return {'type':'ir.actions.act_window','name':_('Confirmar recepción'),
                'res_model':'cun.asset.receipt.wizard','res_id':wizard.id,'view_mode':'form','target':'new',
                'views':[(self.env.ref('cun_erp_asset_assignment.view_cun_asset_receipt_wizard_form').id,'form')]}

    def _record_receipt(self, decisions, reason, actor_label, actor_id=False):
        """Punto privado: autorizado por el asistente o token portal. No toca stock."""
        self.ensure_one()
        if not self.env.su:
            raise AccessError(_('La recepción debe registrarse por una acción autorizada.'))
        self.env.cr.execute('SELECT id FROM cun_asset_assignment WHERE id = %s FOR UPDATE', (self.id,))
        self.invalidate_recordset()
        self.line_ids.invalidate_recordset()
        self._require_state('awaiting_signature')
        if self.receipt_decided or self.delivery_employee_signature:
            raise UserError(_('La recepción ya fue registrada o firmada.'))
        if self.delivery_s3_key or self.return_parent_id:
            raise UserError(_('No se puede modificar una custodia formalizada.'))
        if set(decisions) != set(self.line_ids.ids) or not decisions or any(v not in ('accepted','rejected','damaged') for v in decisions.values()):
            raise UserError(_('Revise todos los bienes del expediente.'))
        rejected = self.line_ids.filtered(lambda l: decisions[l.id] != 'accepted')
        reason = (reason or '').strip()
        if rejected and not reason:
            raise UserError(_('Indique el motivo por el cual no recibe los bienes.'))
        self._verify_delivery_evidence()
        if rejected and any(l.product_id.tracking != 'serial' or not l.lot_id or l.quantity != 1 for l in rejected):
            raise UserError(_('La recepción parcial requiere una serie única por unidad. Revise el expediente histórico con Almacén.'))
        vals = {'receipt_decided':True, 'receipt_decided_by':actor_id,
                'receipt_decided_at':fields.Datetime.now(), 'receipt_reason':reason,
                'receipt_revision':self.receipt_revision + 1}
        if rejected and self.delivery_company_signature:
            vals.update({'receipt_previous_company_signature':self.delivery_company_signature,
                         'receipt_previous_company_signer_id':self.delivery_company_signer_id.id,
                         'receipt_previous_company_signed_at':self.delivery_company_signed_at,
                         'delivery_company_signature':False,'delivery_company_signer_id':False,
                         'delivery_company_signed_at':False})
            self._audit_note('Firma preliminar sustituida por no recepción', [('Motivo',reason),('Firmante anterior',self.delivery_company_signer_id.name),('Fecha anterior',self.delivery_company_signed_at)])
        for line in rejected:
            line.write({'receipt_status':'reject_pending','receipt_damaged':decisions[line.id] == 'damaged'})
        self.write(vals)
        self._audit_note('Recepción registrada', [('Registró',actor_label),('Aceptados', '; '.join(self._received_lines().mapped('lot_id.name')) or 'Ninguno'),('No recibidos','; '.join(rejected.mapped('lot_id.name')) or 'Ninguno'),('Motivo',reason or 'Recepción completa'),('Acción','Almacén debe regularizar los bienes no recibidos antes de firmar' if rejected else 'Continuar con firmas')])
        if rejected:
            users = self._warehouse_notification_users() | self._notification_users_for_warehouse(self.warehouse_id)
            self._queue_notification('receipt_rejected', users)
        return True

    def _lock_receipt_review(self):
        self.ensure_one()
        self.check_access('read')
        self._require_group(*_WAREHOUSE)
        self.env.cr.execute('SELECT id FROM cun_asset_assignment WHERE id = %s FOR UPDATE', (self.id,))
        rec = self.sudo().with_company(self.company_id)
        rec.invalidate_recordset()
        rec.line_ids.invalidate_recordset()
        rec._require_state('awaiting_signature')
        if not rec.receipt_pending or rec.delivery_employee_signature or rec.delivery_s3_key:
            raise UserError(_('No hay bienes pendientes de regularización.'))
        return rec

    def action_prepare_receipt_rejection(self):
        rec = self._lock_receipt_review()
        if rec.delivery_no_move:
            raise UserError(_('No se requiere traslado; confirme la verificación física.'))
        picking = rec.receipt_reject_picking_id
        if not picking or picking.state == 'cancel':
            rejected = rec.line_ids.filtered(lambda l:l.receipt_status == 'reject_pending')
            picking = rec._create_transfer(rec.custody_location_id, rec.source_location_id, 'rechazo_recepcion', lines=rejected)
            rec.write({'receipt_reject_picking_id':picking.id})
            rec._audit_note('Retorno por no recepción preparado', [('Transferencia',picking.name)])
        return {'type':'ir.actions.act_window','res_model':'stock.picking','view_mode':'form','res_id':picking.id,'target':'current'}

    def action_confirm_receipt_rejection(self):
        rec = self._lock_receipt_review()
        rejected = rec.line_ids.filtered(lambda l:l.receipt_status == 'reject_pending')
        if not rec.delivery_no_move:
            rec._verify_transfer(rec.receipt_reject_picking_id, lines=rejected)
        # No liberar una serie hasta verificar su ubicación, cantidad, propiedad y reservas.
        rec._verify_shared_position(rec.source_location_id, lines=rejected)
        if rec._received_lines():
            rec._verify_shared_position(rec.custody_location_id, lines=rec._received_lines())
        Registry = rec.env['cun.asset.registry'].with_context(active_test=False)
        for line in rejected:
            registry = Registry.search([('company_id','=',rec.company_id.id),('lot_id','=',line.lot_id.id)], limit=2)
            if len(registry) > 1 or (registry and registry.custody_state == 'assigned'):
                raise UserError(_('La serie %s tiene un registro patrimonial incompatible.') % line.lot_id.name)
            if line.receipt_damaged:
                if registry:
                    registry.write({'physical_state':'damaged','location_id':rec.source_location_id.id})
                else:
                    Registry.create({'company_id':rec.company_id.id,'product_id':line.product_id.id,'quantity':1,'lot_id':line.lot_id.id,'location_id':rec.source_location_id.id,'physical_state':'damaged','custody_state':'available'})
        rejected.write({'receipt_status':'rejected'})
        if not rec._received_lines():
            rec.write({'state':'cancelled','rejection_reason':rec.receipt_reason})
            rec._audit_note('Asignación cancelada por no recepción total', [('Motivo',rec.receipt_reason),('Regularizó',self.env.user.name),('Retorno',rec.receipt_reject_picking_id.name or 'Sin traslado; verificación física')])
            rec._queue_notification('receipt_cancelled',rec.requester_id | rec._warehouse_notification_users() | rec._notification_users_for_warehouse(rec.warehouse_id))
        else:
            rec._audit_note('Recepción parcial: bienes no recibidos regularizados', [('Series','; '.join(rejected.mapped('lot_id.name'))),('Regularizó',self.env.user.name),('Retorno',rec.receipt_reject_picking_id.name or 'Sin traslado; verificación física')])
            rec._notify_requester('ready_to_sign')
        return True

    def _check_return_request_actor(self):
        """RR. HH. solicita; no se exige que sea el colaborador destinatario."""
        self.ensure_one()
        self.check_access('read')
        self._require_group('cun_erp_asset_assignment.group_cun_asset_user', *_STAFF)
        if self.requester_id != self.env.user and not any(self.env.user.has_group(g) for g in _STAFF):
            raise AccessError(_('Solo quien creó la solicitud, Almacén o el administrador CUN puede solicitar la devolución.'))
        self._require_state('assigned')
        if self.return_parent_id:
            raise UserError(_('Solicite la devolución desde la asignación original.'))

    def action_open_return_wizard(self):
        self.ensure_one()
        self._check_return_request_actor()
        lines = self._received_lines().filtered(lambda line: not line.return_case_id and not line.requested_custodian_id)
        if self.return_parent_id or not lines:
            raise UserError(_('No hay bienes disponibles para una nueva solicitud.'))
        return {'type':'ir.actions.act_window','name':_('Solicitud'),
                'res_model':'cun.asset.return.select.wizard','view_mode':'form','target':'new',
                'context':{'default_assignment_id':self.id}}

    def action_cancel_legacy_custodian_changes(self):
        self.ensure_one()
        self.check_access('read')
        self._require_group(*_WAREHOUSE)
        self._require_state('assigned')
        pending = self.line_ids.filtered('requested_custodian_id')
        if not pending:
            raise UserError(_('No hay propuestas anteriores pendientes.'))
        for line in pending.sorted('id'):
            line.action_reject_custodian_change()
        return True

    def action_request_return(self):
        for rec in self:
            rec.check_access('read')
            self.env.cr.execute('SELECT id FROM cun_asset_assignment WHERE id = %s FOR UPDATE', (rec.id,))
            rec.invalidate_recordset(['state','line_ids'])
            rec.line_ids.invalidate_recordset(['return_case_id','requested_custodian_id'])
            rec._require_state('assigned')
            if rec.return_parent_id or rec.line_ids.filtered(lambda l: l.receipt_status != 'accepted') or rec.line_ids.filtered('return_case_id') or rec.line_ids.filtered('requested_custodian_id'):
                raise UserError(_('Seleccione los bienes pendientes mediante Solicitud.'))
            if rec.requester_id != self.env.user and not any(self.env.user.has_group(g) for g in _STAFF):
                raise AccessError(_('La devolución la inicia quien creó la solicitud o el responsable de almacén.'))
            if not rec.return_reason:
                raise UserError(_('Seleccione el motivo de devolución: cambio, retiro, daño u otro.'))
            if rec.return_reason in ('other', 'custody_change') and not (rec.return_notes or '').strip():
                raise UserError(_('Describa el motivo de devolución en el campo de detalle.'))
            notification_users = rec._transfer_notification_users()
            rec.sudo().write({'state': 'return_requested'})
            rec._audit_note('Devolución solicitada', [('Receptor / solicitante', rec.receiver_name), ('Motivo', rec._return_reason_label()), ('Detalle', rec.return_notes or 'Sin observaciones'), ('Responsable', self.env.user.name)])
            rec._notify_warehouse('return_requested', notification_users)
        return True

    def _return_inspection_summary(self):
        self.ensure_one()
        labels = dict(self.line_ids._fields['return_received_condition'].selection)
        return '\n'.join('%s / %s: %s%s' % (line.product_id.display_name, line.lot_id.name or '-', labels.get(line.return_received_condition, ''), (' — ' + line.return_received_note) if line.return_received_note else '') for line in self.line_ids if line.return_received_condition)

    def action_prepare_return(self):
        self._require_group(*_WAREHOUSE)
        for rec in self:
            rec.check_access('write')
            rec._require_state('return_requested')
            if not rec.return_condition:
                raise UserError(_('Pulse Recibir devolución y confirme el estado de los equipos.'))
            if rec.initial_load and not rec.delivery_picking_id:
                # Custodia histórica documentada: el bien se devuelve con acta,
                # sin fingir una transferencia que nunca fue registrada en stock.
                rec.sudo().write({'state': 'return_signature'})
                rec._audit_note('Devolución de custodia histórica', [
                    ('Receptor / solicitante', rec.receiver_name),
                    ('Motivo', rec._return_reason_label()),
                    ('Estado físico', dict(rec._fields['return_condition'].selection).get(rec.return_condition, 'No informado')),
                    ('Inventario', 'Sin traslado histórico; regularizar existencias antes de reasignar'),
                    ('Pendiente', 'Acta y firmas de devolución'),
                ])
                rec._send_portal_invitation('return')
                continue
            rec._validate_shared(check_active=False)
            source, destination = rec._set_return_route()
            if rec.warehouse_shared and not (rec._require_users_for_warehouse(rec.return_warehouse_id) - rec.requester_id.sudo()):
                raise UserError(_('La sede de recepción debe tener un responsable de Almacén distinto del solicitante para firmar el acta.'))
            if source == destination and all(l.lot_id and l.product_id.tracking == 'serial' for l in rec.line_ids):
                rec._verify_shared_position(destination)
                rec.sudo().write({'return_no_move':True,'state':'return_transfer'})
                continue
            picking = rec._create_transfer(source, destination, 'devolucion')
            rec.sudo().write({'return_picking_id': picking.id, 'state': 'return_transfer'})
            rec._audit_note('Transferencia de devolución preparada', [('Referencia de Inventario', picking.name), ('Siguiente acción', 'Confirmar recepción desde la asignación')])
        return True

    def action_confirm_return(self):
        self._require_group(*_WAREHOUSE)
        for rec in self:
            rec.check_access('write')
            rec._require_state('return_transfer')
            if rec.return_no_move:
                if not (rec.return_physical_note or '').strip():
                    raise UserError(_('Registre la recepción física y motivo de devolución sin traslado.'))
                rec._verify_shared_position(rec._return_destination())
                rec.sudo().write({'return_verified_by':self.env.uid,'return_verified_at':fields.Datetime.now()})
                rec._audit_note('Devolución física sin traslado',[('Motivo',rec.return_physical_note)])
            rec._verify_return_evidence()
            rec.sudo().write({'state': 'return_signature'})
            rec._audit_note('Devolución física validada', [('Transferencia', rec.return_picking_id.name or 'Sin traslado'), ('Sede de recepción', (rec.return_warehouse_id or rec.warehouse_id).name), ('Ubicación de recepción', rec._return_destination().display_name), ('Estado físico', dict(rec._fields['return_condition'].selection).get(rec.return_condition, 'No informado')), ('Pendiente', 'Firmas del acta de devolución')])
            if rec.warehouse_shared:
                rec._notify_requester('ready_to_sign')
            rec._send_portal_invitation('return')
        return True

    def _employee_contact_addresses(self):
        """Correos reales del destinatario, no del solicitante de la asignación.

        El colaborador puede tener correo SOLO en el usuario vinculado, en su
        contacto de trabajo o en datos privados de RR. HH. Si está archivado no
        se reutiliza su dirección corporativa: podría haber sido desactivada o
        reasignada. El correo alternativo autorizado cubre la firma tras baja.
        """
        self.ensure_one()
        if self.warehouse_shared:
            address = (self.requester_id.sudo().email or '').strip()
            return [address] if re.fullmatch(r'[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+', address) else []
        employee = self.employee_id.sudo().exists()
        if not employee:
            return []
        sources = []
        active_employee = bool(employee.active)
        if active_employee:
            if 'work_email' in employee._fields:
                sources.append(employee.work_email)
            # En instalaciones CUN el correo del colaborador puede existir
            # únicamente en Ajustes > Usuarios; no depende de work_email.
            user = employee.user_id.sudo().exists() if 'user_id' in employee._fields else False
            if user and user.active:
                sources.append(user.email)
                if user.partner_id:
                    sources.append(user.partner_id.email)
                # login se admite SOLO si realmente tiene formato de correo.
                sources.append(user.login)
            contact = (employee.work_contact_id.sudo().exists()
                       if 'work_contact_id' in employee._fields else False)
            if contact:
                sources.append(contact.email)
        if 'private_email' in employee._fields:
            sources.append(employee.private_email)
        # Versiones/implantaciones con contacto personal independiente.
        home = (employee.address_home_id.sudo().exists()
                if 'address_home_id' in employee._fields else False)
        if home:
            sources.append(home.email)
        if self.assignment_type == 'individual':
            sources.append(self.sudo().portal_contact_email)
        result, seen = [], set()
        for address in sources:
            email = (address or '').strip()
            if (re.fullmatch(r'[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+', email)
                    and email.casefold() not in seen):
                seen.add(email.casefold())
                result.append(email)
        return result

    def _send_asset_mails_after_commit(self, mail_ids):
        """Enviar solo los correos recién creados de este expediente al confirmar.

        El método nativo de Odoo 19 abre otro cursor después del commit.
        Conservar el registro técnico y la auditoría; no vaciar la cola general.
        """
        self.ensure_one()
        mails = self.env['mail.mail'].sudo().browse(mail_ids).exists().filtered(
            lambda mail: mail.state == 'outgoing'
            and mail.cun_asset_assignment_id.id == self.id
            and bool(mail.cun_asset_event)
        )
        if not mails:
            return False
        try:
            with self.env.cr.savepoint():
                mails.send_after_commit()
            return True
        except Exception:
            _logger.exception('No fue posible solicitar el envío inmediato de correo CUN %s', self.id)
            self._audit_note('Envío inmediato no programado', [
                ('Correos Odoo', ', '.join(map(str, mails.ids))),
                ('Resultado', 'Revisar la cola de salida y el registro técnico de Odoo.'),
            ])
            return False

    def _portal_sign_base_url(self):
        self.ensure_one()
        base = (self.env['ir.config_parameter'].sudo().get_param('web.base.url') or '').rstrip('/')
        parsed = urlsplit(base)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.username or parsed.password:
            raise UserError(_('Configure una URL pública válida en el parámetro web.base.url de Odoo.'))
        if parsed.scheme != 'https' and parsed.hostname not in ('localhost', '127.0.0.1', '::1'):
            raise UserError(_('El portal de firmas exige HTTPS fuera de localhost.'))
        return '%s://%s' % (parsed.scheme, parsed.netloc)

    def _portal_send_mail(self, event, email, subject, html_body, attachment=False):
        """Correo nativo, sin envío SMTP síncrono ni exposición del token en chatter."""
        self.ensure_one()
        template = self.env.ref('cun_erp_asset_assignment.mail_template_cun_asset_portal_generic')
        company = self.company_id.sudo()
        # Los colores son los mismos que emplea el layout de correo nativo.
        background = company.email_secondary_color or '#875A7B'
        foreground = company.email_primary_color or '#FFFFFF'
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', background):
            background = '#875A7B'
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', foreground):
            foreground = '#FFFFFF'
        # html_body se construye exclusivamente en métodos internos con datos escapados.
        body = Markup(html_body)
        if event == 'portal_sign_invite':
            body = body.replace(Markup('<a href='), Markup(
                '<a style="background:%s;color:%s;padding:10px 16px;'
                'display:inline-block;text-decoration:none;border-radius:4px" href='
            ) % (background, foreground))
        values = {
            'email_to': email, 'subject': subject, 'email_cc': False,
            'recipient_ids': [(5, 0, 0)], 'auto_delete': False,
            'body_html': Markup('<div style="font-family:Arial,sans-serif;line-height:1.5">'
                                '<h2 style="color:%s">%s</h2>%s'
                                '<p>Cordialmente,<br/><b>Gestión de Activos Institucionales</b></p>'
                                '</div>') % (background, subject, body),
        }
        if attachment:
            values['attachment_ids'] = [(4, attachment.id)]
        mid = template.sudo().with_company(self.company_id).send_mail(
            self.id, force_send=False, raise_exception=True, email_values=values,
        )
        mail = self.env['mail.mail'].sudo().browse(mid).exists()
        if mail:
            mail.write({'cun_asset_assignment_id': self.id, 'cun_asset_event': event})
        return mail

    def _send_portal_invitation(self, phase, resend=False):
        """Enlace aleatorio de 256 bits, hash en BD, caducidad y revocación al reenviar."""
        self.ensure_one()
        if self.warehouse_shared:
            if resend:
                raise UserError(_('El solicitante debe firmar desde su sesión de Odoo.'))
            return False
        expected = 'awaiting_signature' if phase == 'delivery' else 'return_signature'
        if self.state != expected or self['%s_employee_signature' % phase]:
            raise UserError(_('Esta acta no está pendiente de la firma del colaborador.'))
        recipients = self._employee_contact_addresses()
        if not recipients:
            if resend:
                raise UserError(_(
                    'El colaborador %s no tiene un correo válido. Revise el correo de su '
                    'usuario vinculado, el correo laboral, el personal o el alternativo '
                    'de la solicitud.'
                ) % self.employee_id.name)
            self._audit_note('Firma externa pendiente de contacto', [
                ('Receptor / solicitante', self.receiver_name),
                ('Acción necesaria', 'Registrar correo del usuario, laboral, personal o alternativo del colaborador.'),
            ])
            return False
        try:
            base = self._portal_sign_base_url()
        except UserError as exc:
            if resend:
                raise
            self._audit_note('Invitación de firma no emitida', [('Motivo', str(exc))])
            return False
        token = secrets.token_urlsafe(32)
        invite_model = self.env['cun.asset.portal.invitation'].sudo()
        existing = invite_model.search([
            ('assignment_id', '=', self.id), ('phase', '=', phase),
            ('used_at', '=', False), ('revoked_at', '=', False),
        ])
        now = fields.Datetime.now()
        invite = invite_model.create({
            'assignment_id': self.id, 'phase': phase,
            'expected_employee_id': self.employee_id.id,
            'token_hash': hashlib.sha256(token.encode('ascii')).hexdigest(),
            'expires_at': now + timedelta(days=7),
        })
        url = '%s/cun/activos/firmar/%s' % (base, token)
        from markupsafe import escape as html_escape
        phase_name = 'entrega' if phase == 'delivery' else 'devolución'
        body = ("<p>Buen día, %s.</p><p>Tiene pendiente la firma del acta de <b>%s</b> "
                "correspondiente a la solicitud <b>%s</b>.</p>"
                "<p><a href=\"%s\">Revisar acta y firmar de forma segura</a></p>"
                "<p>Podrá leer el PDF y dibujar su firma en la misma pantalla, sin crear usuario en Odoo. "
                "El enlace vence en siete días y solo puede utilizarse una vez. "
                "Si ya no trabaja en CUN, podrá firmar con este enlace siempre que esté vigente.</p>"
                "<p>Si no reconoce esta solicitud, no utilice el enlace y comuníquese con CUN.</p>") % (
                    html_escape(self.employee_id.name), html_escape(phase_name),
                    html_escape(self.name), html_escape(url),
                )
        queued = []
        for email in recipients:
            try:
                with self.env.cr.savepoint():
                    mail = self._portal_send_mail(
                        'portal_sign_invite', email,
                        'CUN — Firma pendiente del acta de %s (%s)' % (phase_name, self.name), body,
                    )
                    if mail:
                        queued.append((email, mail.id))
            except Exception:
                _logger.exception('No se pudo encolar invitación portal %s de %s', phase, self.id)
                self._audit_note('Error al generar invitación de firma', [
                    ('Acta', phase_name), ('Receptor / solicitante', self.receiver_name),
                    ('Correo destinatario', email),
                    ('Resultado', 'No se pudo poner en cola; revisar registro técnico'),
                ])
        if not queued:
            invite.unlink()
            if resend:
                raise UserError(_(
                    'No se pudo generar el correo de firma para %s. Revise la configuración '
                    'del correo saliente y los registros del servidor Odoo.'
                ) % self.employee_id.name)
            self._audit_note('No fue posible encolar la invitación de firma', [('Acta', phase_name)])
            return False
        if existing:
            existing.write({'revoked_at': now})
        self._audit_note('Enlace privado de firma encolado', [
            ('Acta', phase_name), ('Receptor / solicitante', self.receiver_name),
            ('Destinatarios y correos Odoo', '; '.join(
                '%s (correo #%s)' % (address, ident) for address, ident in queued)),
            ('Vencimiento (UTC)', fields.Datetime.to_string(invite.expires_at)),
            ('Reenvío', 'Sí' if resend else 'No'),
            ('Estado', 'Registrado; envío inmediato al confirmar la transacción'),
        ])
        self._send_asset_mails_after_commit([ident for address, ident in queued])
        return True

    def action_resend_delivery_signed_copy(self):
        self._require_group(*_WAREHOUSE)
        for rec in self:
            if rec.state not in ('assigned', 'return_requested', 'return_transfer',
                                  'return_signature', 'returned') or not rec.delivery_s3_key:
                raise UserError(_('El acta de entrega todavía no está completada.'))
            rec._send_signed_copy_to_employee('delivery')
        return True

    def action_resend_return_signed_copy(self):
        self._require_group(*_WAREHOUSE)
        for rec in self:
            if rec.state != 'returned' or not rec.return_s3_key:
                raise UserError(_('El acta de devolución todavía no está completada.'))
            rec._send_signed_copy_to_employee('return')
        return True

    def action_resend_delivery_portal_invitation(self):
        self._require_group(*_WAREHOUSE)
        for rec in self:
            rec._send_portal_invitation('delivery', resend=True)
        return True

    def action_resend_return_portal_invitation(self):
        self._require_group(*_WAREHOUSE)
        for rec in self:
            rec._send_portal_invitation('return', resend=True)
        return True

    def _send_signed_copy_to_employee(self, phase):
        """Solo tras 2 firmas y S3 verificado. PDF adjunto es copia exacta de S3."""
        self.ensure_one()
        if not self['%s_employee_signature' % phase] or not self['%s_company_signature' % phase]:
            return 0
        if not self['%s_s3_key' % phase]:
            return 0
        recipients = self._employee_contact_addresses()
        if not recipients:
            self._audit_note('Copia de acta no enviada', [
                ('Motivo', 'Colaborador sin correos laboral, personal o alternativo.'),
            ])
            return 0
        try:
            pdf = self._acta_pdf_bytes_for_inline_view(phase, final=True)
        except Exception as exc:
            _logger.exception('No se pudo recuperar copia desde S3 de acta %s', self.id)
            self._audit_note('No fue posible preparar las copias del acta', [('Motivo', str(exc))])
            return 0
        import base64
        phase_name = 'entrega' if phase == 'delivery' else 'devolución'
        # Se almacena una copia TÉCNICA del archivo de correo en la cola Odoo;
        # el archivo oficial y su huella permanecen exclusivamente en S3.
        attachment = self.env['ir.attachment'].sudo().create({
            'name': '%s_acta_%s_firmada.pdf' % (self.name, phase_name),
            'type': 'binary', 'datas': base64.b64encode(pdf),
            'mimetype': 'application/pdf',
            'res_model': 'cun.asset.assignment', 'res_id': self.id,
            'description': CUN_ASSET_MAIL_COPY_DESCRIPTION,
        })
        sent = []
        body = ('<p>Su acta de %s <b>%s</b> ya cuenta con la firma del colaborador y '
                'del responsable CUN.</p><p>Se adjunta una copia idéntica del PDF '
                'oficial conservado en AWS S3. Guarde este documento para su archivo.</p>') % (
                    phase_name, escape(self.name),
                )
        for address in recipients:
            try:
                with self.env.cr.savepoint():
                    mail = self._portal_send_mail(
                        'portal_signed_copy', address,
                        'CUN — Copia del acta de %s firmada (%s)' % (phase_name, self.name),
                        body, attachment=attachment,
                    )
                    if mail:
                        sent.append((address, mail.id))
            except Exception:
                _logger.exception('Fallo al encolar copia del acta firmada a %s', address)
        if not sent:
            attachment.unlink()
        self._audit_note('Copias del acta definitiva', [
            ('Acta', phase_name), ('Destinatarios y correos Odoo', '; '.join(
                '%s (correo #%s)' % (address, ident) for address, ident in sent) or 'Ninguno'),
            ('Fuente', 'PDF firmado recuperado de S3 con SHA-256 verificado'),
            ('Estado', 'Registrado para envío inmediato; SMTP aún no confirmado' if sent else 'Sin correos generados'),
        ])
        if sent:
            self._send_asset_mails_after_commit([ident for address, ident in sent])
        return len(sent)

    def _check_signature_permission(self, phase, role):
        """Reglas de negocio puras: ni escritura ni creación de asistentes."""
        self.ensure_one()
        self.check_access('read')
        if self.assignment_type == 'shared':
            self._validate_shared(check_active=False)
        if phase == 'delivery':
            self._require_state('awaiting_signature')
            if not self.receipt_ready:
                raise UserError(_('Confirme la recepción y regularice los bienes no recibidos antes de firmar.'))
        elif phase == 'return':
            self._require_state('return_signature')
        else:
            raise UserError(_('Tipo de acta no válido.'))
        if role == 'company':
            self._require_group(*_WAREHOUSE)
            if phase == 'delivery' and self.custody_change_from_id.sudo().change_target_user_id and self.env.uid != self.custody_change_from_id.sudo().change_target_user_id.id:
                raise AccessError(_('Debe firmar el responsable de Almacén indicado en el cambio de custodia.'))
            if self.warehouse_shared:
                signing_warehouse = (self.return_warehouse_id or self._custody_warehouse()) if phase == 'return' else self._custody_warehouse()
                if self.env.user not in self._require_users_for_warehouse(signing_warehouse) or self.env.user == self.requester_id:
                    raise AccessError(_('Debe firmar un responsable configurado de Almacén de la sede correspondiente, distinto del solicitante.'))
        elif role == 'employee':
            if self.warehouse_shared and not self._receiver_is_current_user():
                raise AccessError(_('Solo el solicitante autenticado puede firmar esta acta compartida.'))
            if not self._receiver_is_current_user() and not any(
                self.env.user.has_group(group) for group in _WAREHOUSE
            ):
                raise AccessError(_(
                    'Solo el colaborador autenticado puede firmar, o Almacén puede capturar '
                    'la firma presencial del colaborador como testigo.'
                ))
        else:
            raise UserError(_('Tipo de firmante no válido.'))

    def _open_signature_wizard(self, phase, role):
        self.ensure_one()
        self._check_signature_permission(phase, role)
        # Un registro transitorio guardado permite al widget PDF nativo recuperar
        # los bytes sin salir de este mismo diálogo. No se persiste el PDF.
        wizard = self.env['cun.asset.signature.wizard'].create({
            'assignment_id': self.id,
            'phase': phase,
            'role': role, 'receipt_revision': self.receipt_revision,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Revisar y firmar acta'),
            'res_model': 'cun.asset.signature.wizard',
            'view_mode': 'form', 'res_id': wizard.id, 'target': 'new',
            'views': [(self.env.ref(
                'cun_erp_asset_assignment.view_cun_asset_signature_wizard_form'
            ).id, 'form')],
        }

    def _acta_preview_url(self, phase):
        """URL al PDF preliminar nativo, sin subir un borrador a S3.

        El PDF definitivo se genera después de las dos firmas. Los enlaces son
        internos de Odoo y requieren sesión autenticada y lectura del expediente.
        """
        self.ensure_one()
        self.check_access('read')
        # Las reglas del expediente se comprueban con el usuario real.
        # Solo la comprobación técnica de su movimiento requiere acceso interno.
        evidence = self.sudo().with_company(self.company_id)
        if phase == 'delivery':
            self._require_state('awaiting_signature')
            if self.receipt_pending:
                raise UserError(_('El retorno de los bienes no recibidos está pendiente de Almacén.'))
            evidence._verify_delivery_evidence()
            report_name = 'cun_erp_asset_assignment.report_acta_delivery_document'
        elif phase == 'return':
            self._require_state('return_signature')
            evidence._verify_return_evidence()
            report_name = 'cun_erp_asset_assignment.report_acta_return_document'
        else:
            raise UserError(_('Tipo de acta no válido.'))
        return '/report/pdf/%s/%d' % (report_name, self.id)

    def _acta_pdf_bytes_for_inline_view(self, phase, final=False):
        """Recupera el PDF para visor interno; nunca lo guarda como adjunto.

        El permiso se comprueba ANTES de usar sudo para el render QWeb/S3.
        """
        self.ensure_one()
        self.check_access('read')
        if phase not in ('delivery', 'return'):
            raise UserError(_('Tipo de acta no válido.'))
        if final:
            key = self['%s_s3_key' % phase]
            bucket = self['%s_s3_bucket' % phase]
            if not key:
                raise UserError(_('El acta definitiva todavía no existe.'))
            try:
                content = CunS3Service(self.sudo().env).download_bytes(key, bucket=bucket)
            except CunS3Error as exc:
                raise UserError(_('No fue posible recuperar el acta S3: %s') % exc) from exc
            expected_hash = self['%s_pdf_sha256' % phase]
            if expected_hash and hashlib.sha256(content).hexdigest() != expected_hash:
                raise UserError(_('El acta recuperada no coincide con su huella de integridad.'))
        else:
            self._acta_preview_url(phase)  # Revalida estado y traslado nativo.
            action_id = (
                'cun_erp_asset_assignment.action_report_acta_delivery'
                if phase == 'delivery'
                else 'cun_erp_asset_assignment.action_report_acta_return'
            )
            content, _mime = self.env['ir.actions.report'].sudo()._render_qweb_pdf(
                action_id, res_ids=self.ids
            )
        if not isinstance(content, bytes) or not content.startswith(b'%PDF'):
            raise UserError(_('El documento no contiene un PDF válido.'))
        if len(content) > 12 * 1024 * 1024:
            raise UserError(_('El acta supera el límite de 12 MB para visualización interna.'))
        return content

    def _open_inline_acta(self, phase, final=False):
        """El PDF se muestra dentro del modal de Odoo, sin target externo."""
        self.ensure_one()
        self.check_access('read')
        if final:
            if not self['%s_s3_key' % phase]:
                raise UserError(_('El acta definitiva todavía no está disponible.'))
        else:
            self._acta_preview_url(phase)
        wizard = self.env['cun.asset.document.preview.wizard'].create({
            'assignment_id': self.id, 'phase': phase, 'final_document': final,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Acta de %s') % (_('entrega') if phase == 'delivery' else _('devolución')),
            'res_model': 'cun.asset.document.preview.wizard',
            'view_mode': 'form', 'res_id': wizard.id, 'target': 'new',
            'views': [(self.env.ref(
                'cun_erp_asset_assignment.view_cun_asset_document_preview_wizard_form'
            ).id, 'form')],
        }

    def action_preview_delivery_acta(self):
        return self._open_inline_acta('delivery', final=False)

    def action_preview_return_acta(self):
        return self._open_inline_acta('return', final=False)

    def action_sign_delivery_company(self):
        return self._open_signature_wizard('delivery', 'company')

    def action_sign_delivery_employee(self):
        self.ensure_one()
        self.check_access('read')
        if not self.receipt_decided and not self.delivery_employee_signature:
            return self.action_open_receipt_wizard()
        return self._open_signature_wizard('delivery', 'employee')

    def action_sign_return_company(self):
        return self._open_signature_wizard('return', 'company')

    def action_sign_return_employee(self):
        return self._open_signature_wizard('return', 'employee')

    def _store_acta_in_s3(self, phase):
        """Sin PDFs persistidos en ir.attachment. Versiones/keys en el modelo de negocio."""
        self.ensure_one()
        action_id = ('cun_erp_asset_assignment.action_report_acta_delivery'
                     if phase == 'delivery' else 'cun_erp_asset_assignment.action_report_acta_return')
        content, _content_type = self.env['ir.actions.report'].sudo()._render_qweb_pdf(action_id, res_ids=self.ids)
        if not content.startswith(b'%PDF'):
            raise UserError(_('El documento QWeb no produjo un PDF válido.'))
        service = CunS3Service(self.sudo().env)
        key = service.build_cun_object_key(
            entity_id=service.opaque_entity_id('entidad', 'res.company', self.company_id.id),
            role='activos', module_code='cun_erp_asset_assignment',
            request_id=self.name.replace('-', '_').lower(),
            object_name='%s_%s.pdf' % (phase, uuid.uuid4().hex[:12]),
        )
        try:
            result = service.upload_bytes(key=key, content=content, content_type='application/pdf',
                                          metadata={'source': 'cun.asset.assignment', 'phase': phase})
        except CunS3Error as exc:
            raise UserError(_('Falló el almacenamiento S3 del acta: %s') % exc) from exc
        return {'%s_s3_key' % phase: result['fileName'],
                '%s_s3_bucket' % phase: result['bucket'],
                '%s_pdf_sha256' % phase: hashlib.sha256(content).hexdigest()}

    def _finish_signature(self, phase):
        self.ensure_one()
        if phase == 'delivery':
            if not (self.delivery_company_signature and self.delivery_employee_signature):
                return
            self._require_state('awaiting_signature')
            self._validate_custody_successor_target()
            expected = self.custody_change_from_id.sudo().change_target_user_id
            if expected and self.delivery_company_signer_id != expected:
                raise UserError(_('La firma de Almacén no corresponde al responsable previsto.'))
            self._verify_delivery_evidence()
            self._check_duplicate_active_serials()
            # Registrar custodia en la misma transacción Odoo ANTES del envío remoto.
            # Si el registro falla, no queda un PDF huérfano en S3. Si S3 falla,
            # las escrituras de esta transacción Odoo se revierten.
            if self.receipt_pending or not self._received_lines():
                raise UserError(_('La recepción no está confirmada.'))
            for line in self._received_lines():
                if self.warehouse_shared:
                    if not self.delivery_company_signer_id:
                        raise UserError(_('Falta la firma del responsable de Almacén.'))
                    line.sudo().write({'warehouse_custodian_id': self.delivery_company_signer_id.id})
                line._ensure_registry()
                line._sync_equipment(self.employee_id)
            s3_values = self._store_acta_in_s3('delivery')
            self.sudo().write({**s3_values, 'state': 'assigned', 'delivered_at': fields.Datetime.now()})
            self._audit_note('Acta de entrega archivada en S3 y custodia activa', [('Receptor / solicitante', self.receiver_name), ('Bienes', self._asset_summary()), ('Transferencia', self.delivery_picking_id.name), ('Integridad PDF (SHA-256)', self.delivery_pdf_sha256), ('Documento', 'Acta de entrega disponible en esta solicitud')])
            self._notify_requester('delivered')
            self._send_signed_copy_to_employee('delivery')
        else:
            if not (self.return_company_signature and self.return_employee_signature):
                return
            self._require_state('return_signature')
            self._verify_return_evidence()
            for line in self.line_ids:
                line._clear_equipment()
            s3_values = self._store_acta_in_s3('return')
            self.sudo().write({**s3_values, 'state': 'returned', 'returned_at': fields.Datetime.now()})
            if self.return_parent_id:
                parent = self.return_parent_id.sudo()
                self.env.cr.execute('SELECT id FROM cun_asset_assignment WHERE id = %s FOR UPDATE', (parent.id,))
                parent.invalidate_recordset(['state', 'line_ids'])
                parent.line_ids.invalidate_recordset(['return_case_id'])
                parent.line_ids.return_case_id.invalidate_recordset(['state'])
                if all(line.return_case_id and line.return_case_id.state == 'returned' for line in parent._received_lines()):
                    parent.write({'state':'returned','returned_at':fields.Datetime.now()})
                parent._audit_note('Devolución finalizada', [('Operación interna', self.name), ('Colaborador / solicitante', self.receiver_name), ('Bienes', self._asset_summary()), ('Inspección', self._return_inspection_summary() or self.return_condition), ('Novedades', self.return_notes or 'Sin novedades')])
            self._audit_note('Acta de devolución archivada en S3 y custodia finalizada', [('Receptor / solicitante', self.receiver_name), ('Motivo de devolución', self._return_reason_label()), ('Estado físico', dict(self._fields['return_condition'].selection).get(self.return_condition, 'No informado')), ('Transferencia', self.return_picking_id.name if self.return_picking_id else 'Carga histórica'), ('Integridad PDF (SHA-256)', self.return_pdf_sha256), ('Documento', 'Acta de devolución disponible en esta solicitud')])
            if self.change_target_type:
                try:
                    with self.env.cr.savepoint():
                        self._create_custody_successor()
                except (UserError, ValidationError, AccessError) as exc:
                    # No deshacer una devolución firmada por falta de stock o
                    # configuración del destino. El gestor puede reintentar.
                    self._audit_note('Cambio de custodia: nueva asignación pendiente', [('Motivo', str(exc)), ('Acción', 'Reintentar desde este expediente')])
            self._notify_requester('returned')
            self._send_signed_copy_to_employee('return')

    def _validate_custody_successor_target(self):
        self.ensure_one()
        change = self.custody_change_from_id.sudo()
        if not change:
            return
        if (change.state != 'returned' or change.custody_change_next_id != self
                or change.company_id != self.company_id or change.change_target_type != self.assignment_type
                or change.change_target_employee_id != self.employee_id
                or change.change_target_environment_id != self.environment_id):
            raise UserError(_('La nueva asignación no coincide con el cambio de custodia formalizado.'))
        if self.assignment_type == 'individual' and not self.employee_id.sudo().active:
            raise UserError(_('El colaborador de destino está inactivo.'))
        if self.environment_id or self.assignment_type == 'shared':
            self._validate_shared()
        if self.assignment_type == 'shared':
            expected = change.change_target_user_id
            eligible = self._require_warehouse_notification_users() - self.requester_id.sudo()
            if not eligible or (expected and expected.id not in eligible.ids):
                raise UserError(_('Revise los responsables autorizados de la sede de destino, distintos del solicitante.'))
        if set(self.line_ids.lot_id.ids) != set(change.line_ids.lot_id.ids) or len(self.line_ids) != len(change.line_ids):
            raise UserError(_('Las series deben coincidir con la devolución vinculada.'))

    def _create_custody_successor(self):
        """Prepara un nuevo ciclo con las series devueltas, no mueve quants.

        Sólo se invoca tras la devolución formalizada o mediante reintento
        autorizado. El bloqueo del expediente impide duplicar borradores.
        """
        self.ensure_one()
        self = self.sudo().with_company(self.company_id)
        self.env.cr.execute('SELECT id FROM cun_asset_assignment WHERE id = %s FOR UPDATE', (self.id,))
        self.invalidate_recordset(['state','custody_change_next_id'])
        if self.custody_change_next_id:
            return self.custody_change_next_id
        if not self.return_parent_id or not self.change_target_type or self.state != 'returned' or not self.return_s3_key:
            raise UserError(_('Primero finalice y archive el acta de devolución.'))
        employee = self.change_target_employee_id
        environment = self.change_target_environment_id
        if self.change_target_type == 'individual' and (not employee or not employee.active or employee.company_id != self.company_id):
            raise UserError(_('El colaborador de destino ya no está disponible.'))
        if environment or self.change_target_type == 'shared':
            if not environment or not environment.active or environment.company_id != self.company_id:
                raise UserError(_('La ubicación compartida de destino ya no está disponible.'))
            environment._check_location()
        if self.change_target_type == 'shared':
            users = self._require_users_for_warehouse(environment.warehouse_id) - self.return_parent_id.requester_id
            if not users or (self.change_target_user_id and self.change_target_user_id not in users):
                raise UserError(_('Revise los responsables de Almacén del destino.'))
        if not self.line_ids or any(not l.lot_id or l.product_id.tracking != 'serial' or l.product_id.uom_id.compare(l.quantity,1.0) != 0 for l in self.line_ids):
            raise UserError(_('No se puede crear una reasignación sin series únicas.'))
        self.env.cr.execute('SELECT id FROM stock_lot WHERE id = ANY(%s) ORDER BY id FOR UPDATE', (self.line_ids.lot_id.ids,))
        for line in self.line_ids:
            if not line.registry_id or not line.registry_id.active or line.registry_id.custody_state != 'returned' or not line.registry_id.inventory_reconciled:
                raise UserError(_('El registro patrimonial debe estar devuelto y conciliado con Inventario.'))
            if line.registry_id.physical_state in ('damaged', 'repair'):
                raise UserError(_('Los equipos dañados requieren regularización antes de una nueva custodia.'))
        if not self.return_parent_id.requester_id.active:
            raise UserError(_('El solicitante original está inactivo; Almacén debe revisar este cambio.'))
        clean_context = {key: value for key, value in self.env.context.items() if not key.startswith('default_')}
        successor = self.env['cun.asset.assignment'].with_context(clean_context).create({
            'company_id': self.company_id.id, 'requester_id': self.return_parent_id.requester_id.id,
            'warehouse_id': (self.return_warehouse_id or self.warehouse_id).id, 'source_location_id': self._return_destination().id,
            'assignment_type': self.change_target_type, 'employee_id': employee.id or False,
            'environment_id': environment.id or False, 'custody_change_from_id': self.id,
            'reason': _('Cambio de custodia — %s — %s') % (self.name, self.change_target_label),
        })
        self.env['cun.asset.assignment.line'].with_context(clean_context).create([
            {'assignment_id': successor.id, 'origin_line_id': line.id, 'product_id': line.product_id.id,
             'quantity': line.quantity, 'lot_id': line.lot_id.id, 'registry_id': line.registry_id.id,
             'patrimonial_code': line.patrimonial_code, 'equipment_id': line.equipment_id.id,
             'account_asset_id': line.account_asset_id.id, 'purchase_order_id': line.purchase_order_id.id,
             'notes': line.notes} for line in self.line_ids])
        successor._check_selected_serials_available()
        self.write({'custody_change_next_id': successor.id})
        successor._validate_custody_successor_target()
        details = [('Entrega original', self.return_parent_id.name), ('Devolución', self.name),
                   ('Nueva asignación', successor.name), ('Destino previsto', self.change_target_label),
                   ('Bienes', successor._asset_summary())]
        self._audit_note('Nueva asignación preparada para cambio de custodia', details)
        self.return_parent_id._audit_note('Cambio de custodia: nueva asignación vinculada', details)
        successor._audit_note('Solicitud de nueva custodia vinculada', details)
        return successor

    def action_prepare_custody_successor(self):
        self.ensure_one()
        self.check_access('read')
        self._require_group(*_WAREHOUSE)
        successor = self._create_custody_successor().with_user(self.env.user).sudo(False)
        successor.check_access('read')
        return {'type':'ir.actions.act_window','res_model':self._name,'res_id':successor.id,
                'view_mode':'form','target':'current'}

    def _open_s3(self, phase):
        """Acta oficial guardada en S3, visualizada en Odoo sin pestaña nueva."""
        return self._open_inline_acta(phase, final=True)

    def action_open_delivery_acta(self):
        return self._open_s3('delivery')

    def action_open_return_acta(self):
        return self._open_s3('return')

    def action_open_delivery_picking(self):
        self.ensure_one()
        self._require_group(*_WAREHOUSE)
        if not self.delivery_picking_id:
            raise UserError(_('Aún no existe transferencia de entrega.'))
        return {'type': 'ir.actions.act_window', 'res_model': 'stock.picking', 'view_mode': 'form',
                'res_id': self.delivery_picking_id.id}

    def action_open_return_picking(self):
        self.ensure_one()
        self._require_group(*_WAREHOUSE)
        if not self.return_picking_id:
            raise UserError(_('Aún no existe transferencia de devolución.'))
        return {'type': 'ir.actions.act_window', 'res_model': 'stock.picking', 'view_mode': 'form',
                'res_id': self.return_picking_id.id}

    def action_open_inventory_transfers(self):
        """Abrir los movimientos nativos de entrega y devolución relacionados."""
        self.ensure_one()
        self._require_group(*_WAREHOUSE)
        self.check_access('read')
        operations = self | self.return_child_ids
        pickings = self.env['stock.picking'].search([
            ('cun_asset_assignment_id', 'in', operations.ids),
        ]) | operations.delivery_picking_id | operations.return_picking_id
        if not pickings:
            raise UserError(_('Esta solicitud aún no tiene traslados de Inventario.'))
        action = {
            'type': 'ir.actions.act_window',
            'name': _('Traslados de Inventario'),
            'res_model': 'stock.picking',
            'target': 'current',
        }
        if len(pickings) == 1:
            action.update({'view_mode': 'form', 'views': [(False, 'form')],
                           'res_id': pickings.id})
        else:
            action.update({'view_mode': 'list,form',
                           'views': [(False, 'list'), (False, 'form')],
                           'domain': [('id', 'in', pickings.ids)]})
        return action
