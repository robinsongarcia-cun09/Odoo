"""Registro patrimonial operativo independiente de la existencia de una compra."""

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, AccessError
from markupsafe import Markup, escape


PHYSICAL_STATES = [
    ('good', 'Bueno'),
    ('fair', 'Regular'),
    ('damaged', 'Deteriorado'),
    ('repair', 'En reparacion'),
    ('unknown', 'Sin evaluar'),
]


class CunAssetRegistry(models.Model):
    _name = 'cun.asset.registry'
    _description = 'Registro de activo bajo control CUN'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _check_company_auto = True

    name = fields.Char(string='Registro patrimonial', default='Nuevo', required=True, readonly=True, copy=False, index=True)
    active = fields.Boolean(string='Activo', default=True)
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, default=lambda self: self.env.company,
        tracking=True, index=True,
    )
    product_id = fields.Many2one(
        'product.product', string='Producto', required=True, check_company=True, tracking=True,
        domain="[('is_storable', '=', True)]",
    )
    quantity = fields.Float(string='Cantidad', default=1.0, required=True, tracking=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unidad de medida', readonly=True)
    lot_id = fields.Many2one(
        'stock.lot', string='Lote / serie', check_company=True, tracking=True,
        domain="[('product_id', '=', product_id)]",
    )
    patrimonial_code = fields.Char(string='Código patrimonial', tracking=True, index=True)
    source_reference = fields.Char(
        string='Referencia de carga', index=True, copy=False,
        help='Identificador estable de la fuente para impedir cargas duplicadas.',
    )
    origin_registry_id = fields.Many2one(
        'cun.asset.registry', string='Registro patrimonial de origen',
        readonly=True, copy=False, ondelete='restrict', check_company=True,
        help='Si un grupo de unidades se divide al asignar, conserva la referencia del inventario inicial.',
    )
    location_id = fields.Many2one(
        'stock.location', string='Ubicación física', required=True, check_company=True, tracking=True,
        domain="[('usage', '=', 'internal'), '|', ('company_id', '=', False), ('company_id', '=', company_id)]",
    )
    physical_state = fields.Selection(
        PHYSICAL_STATES, string='Estado físico', default='unknown', required=True,
        tracking=True,
    )
    custody_state = fields.Selection([
        ('available', 'Disponible'),
        ('assigned', 'Asignado'),
        ('returned', 'Devuelto'),
    ], string='Estado de custodia', default='available', required=True, tracking=True, index=True)
    employee_id = fields.Many2one(
        'hr.employee', string='Colaborador custodio', check_company=True, tracking=True,
    )
    warehouse_custodian_id = fields.Many2one('res.users', string='Responsable de Almacén', readonly=True, copy=False, tracking=True)
    environment_id = fields.Many2one('cun.asset.environment', string='Ubicación compartida', check_company=True, ondelete='restrict', tracking=True)
    assignment_type = fields.Selection([('individual','Individual'),('shared','Uso compartido')], default='individual', required=True, index=True)
    custody_start = fields.Date(string='Fecha de inicio de custodia', tracking=True)
    initial_value = fields.Monetary(string='Valor informado', currency_field='currency_id')
    currency_id = fields.Many2one(related='company_id.currency_id', string='Moneda', readonly=True)
    account_asset_id = fields.Many2one(
        'account.asset', string='Activo contable', check_company=True,
        groups='account.group_account_user', tracking=True,
    )
    can_manage_accounting = fields.Boolean(
        compute='_compute_can_manage_accounting',
        string='Puede gestionar el vínculo contable',
    )

    @api.depends_context('uid')
    def _compute_can_manage_accounting(self):
        user = self.env.user
        permitted = user.has_group('account.group_account_user')
        for rec in self:
            rec.can_manage_accounting = permitted
    purchase_order_id = fields.Many2one(
        'purchase.order', string='Compra origen', check_company=True, readonly=True,
        tracking=True,
    )
    assignment_line_id = fields.Many2one(
        'cun.asset.assignment.line', string='Línea de custodia actual',
        readonly=True, copy=False,
    )
    equipment_id = fields.Many2one(
        'maintenance.equipment', string='Equipo de Mantenimiento',
        readonly=True, copy=False, ondelete='set null',
        help='Permite reutilizar el mismo equipo al reasignar el activo, incluso sin serie.',
    )
    inventory_reconciled = fields.Boolean(
        string='Conciliado con existencias', default=False, readonly=True, copy=False,
        help='Una custodia histórica sin traslado no implica que los quants estén conciliados.',
    )
    initial_import_line_id = fields.Many2one(
        'cun.asset.initial.import.line', string='Linea de carga inicial',
        readonly=True, copy=False, ondelete='restrict',
    )
    notes = fields.Text(string='Observaciones')
    _source_reference_unique = models.Constraint(
        'unique(company_id, source_reference)',
        'La referencia de carga ya existe para esta compania.',
    )
    _patrimonial_code_unique = models.Constraint(
        'unique(company_id, patrimonial_code)',
        'El codigo patrimonial ya existe para esta compania.',
    )
    # Un lote puede contener múltiples unidades y custodios. Únicamente la
    # serie individual debe ser única en el registro patrimonial.
    @api.constrains('lot_id', 'product_id')
    def _check_serial_unique(self):
        for rec in self:
            if rec.lot_id and rec.product_id.tracking == 'serial':
                if self.sudo().search_count([
                    ('id', '!=', rec.id), ('lot_id', '=', rec.lot_id.id),
                ]):
                    raise ValidationError(_(
                        'El número de serie ya está registrado en otro activo CUN.'
                    ))

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if not self.env.su and ('warehouse_custodian_id' in values or 'default_warehouse_custodian_id' in self.env.context):
                raise AccessError(_('El responsable de Almacén solo se establece mediante la custodia o su cambio autorizado.'))
            if not values.get('name') or values['name'] == 'Nuevo':
                values['name'] = (
                    self.env['ir.sequence'].next_by_code('cun.asset.registry') or 'Nuevo'
                )
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and set(vals) & {
            'company_id', 'product_id', 'quantity', 'lot_id',
            'custody_state', 'employee_id', 'warehouse_custodian_id', 'environment_id', 'assignment_type', 'location_id', 'custody_start',
            'assignment_line_id', 'equipment_id', 'inventory_reconciled',
            'initial_import_line_id', 'source_reference', 'purchase_order_id',
            'origin_registry_id',
        }:
            raise AccessError(_(
                'El estado de custodia, empleado y movimientos solo cambia mediante '
                'entrega, devolución o carga inicial autorizada.'
            ))
        return super().write(vals)

    @api.constrains(
        'product_id', 'quantity', 'lot_id', 'company_id', 'location_id',
        'custody_state', 'employee_id', 'warehouse_custodian_id', 'environment_id', 'assignment_type',
    )
    def _check_registry_consistency(self):
        for registry in self:
            product = registry.product_id
            if not product.is_storable:
                raise ValidationError(_('Seleccione un producto almacenado en Inventario.'))
            if product.uom_id.compare(registry.quantity, 0.0) <= 0:
                raise ValidationError(_('La cantidad debe ser mayor que cero.'))
            if product.tracking in ('serial', 'lot') and not registry.lot_id:
                raise ValidationError(_('Los productos con seguimiento requieren lote o serie.'))
            if product.tracking == 'none' and registry.lot_id:
                raise ValidationError(_('Un producto sin seguimiento no debe tener lote o serie.'))
            if product.tracking == 'serial' and product.uom_id.compare(
                registry.quantity, 1.0
            ) != 0:
                raise ValidationError(_('Un numero de serie representa exactamente una unidad.'))
            if registry.lot_id and registry.lot_id.product_id != product:
                raise ValidationError(_('El lote o serie pertenece a otro producto.'))
            if registry.location_id.usage != 'internal':
                raise ValidationError(_('La ubicacion del activo debe ser interna.'))
            if registry.location_id.company_id and registry.location_id.company_id != registry.company_id:
                raise ValidationError(_('La ubicacion pertenece a otra compania.'))
            if registry.custody_state == 'assigned' and registry.assignment_type == 'shared':
                if not registry.environment_id or not (registry.employee_id or registry.warehouse_custodian_id) or registry.environment_id.company_id != registry.company_id:
                    raise ValidationError(_('La custodia compartida requiere una ubicación y un responsable válido.'))
            if registry.custody_state == 'assigned' and registry.assignment_type == 'individual' and not registry.employee_id:
                raise ValidationError(_('Un activo asignado requiere empleado custodio.'))
            if registry.environment_id and registry.environment_id.company_id != registry.company_id:
                raise ValidationError(_('La ubicación configurada pertenece a otra compañía.'))
            if registry.warehouse_custodian_id and (registry.assignment_type != 'shared' or registry.company_id not in registry.warehouse_custodian_id.sudo().company_ids):
                raise ValidationError(_('El responsable de Almacén debe pertenecer a la compañía y a una custodia compartida.'))
            if registry.employee_id and registry.employee_id.company_id != registry.company_id:
                raise ValidationError(_('El empleado custodio pertenece a otra compania.'))

    def _require_accounting_user(self):
        """Only a CUN manager with native Accounting rights can link assets."""
        if not self.env.user.has_group('cun_erp_asset_assignment.group_cun_asset_manager'):
            raise AccessError(_('Necesita el rol Gestor o Administrador de activos CUN.'))
        if not self.env.user.has_group('account.group_account_user'):
            raise AccessError(_('Necesita permisos de Contabilidad de Odoo para gestionar activos contables.'))
        for rec in self:
            if rec.company_id not in self.env.companies:
                raise AccessError(_('El activo pertenece a una compañía no autorizada.'))

    def _link_native_asset(self, asset):
        """Link only; depreciation and entries always belong to native Accounting."""
        self.ensure_one()
        self._require_accounting_user()
        if not asset.exists() or asset.company_id != self.company_id:
            raise ValidationError(_('Seleccione un activo contable de la misma compañía.'))
        previous = self.sudo().account_asset_id
        if previous == asset:
            return
        self.sudo().write({'account_asset_id': asset.id})
        if self.assignment_line_id:
            self.assignment_line_id.sudo().write({'account_asset_id': asset.id})
        self.sudo().message_post(body=Markup('Activo contable vinculado: %s.') % escape(asset.display_name))

    def action_link_account_asset(self):
        self.ensure_one()
        self._require_accounting_user()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Vincular activo contable'),
            'res_model': 'cun.asset.account.link.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_registry_id': self.id},
        }

    def action_create_account_asset(self):
        """Open native editor; link automatically on save via scoped context."""
        self.ensure_one()
        self._require_accounting_user()
        if self.account_asset_id:
            return self.action_open_account_asset()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Crear activo en Contabilidad'),
            'res_model': 'account.asset',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
            'context': {
                'default_name': self.product_id.display_name,
                'default_company_id': self.company_id.id,
                'cun_asset_registry_id': self.id,
            },
        }

    def action_open_account_asset(self):
        self.ensure_one()
        self._require_accounting_user()
        if not self.account_asset_id:
            raise ValidationError(_('Este bien aún no tiene activo contable vinculado.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Depreciación en Contabilidad'),
            'res_model': 'account.asset',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'res_id': self.account_asset_id.id,
            'target': 'current',
        }

    def mark_assigned(self, assignment_line):
        self.ensure_one()
        assignment = assignment_line.assignment_id
        assignment_line_sudo = assignment_line.sudo()
        self.write({
            'custody_state': 'assigned',
            'employee_id': assignment.employee_id.id,
            'warehouse_custodian_id': assignment_line.warehouse_custodian_id.id,
            'environment_id': assignment.environment_id.id or False,
            'assignment_type': assignment.assignment_type,
            'custody_start': fields.Date.to_date(assignment.delivered_at or fields.Datetime.now()),
            'location_id': assignment.custody_location_id.id,
            'assignment_line_id': assignment_line.id,
            'purchase_order_id': assignment_line.purchase_order_id.id or self.purchase_order_id.id or False,
            'account_asset_id': assignment_line_sudo.account_asset_id.id or self.sudo().account_asset_id.id or False,
        })

    def mark_returned(self, source_location):
        self.ensure_one()
        self.write({
            'custody_state': 'returned',
            'employee_id': False,
            'warehouse_custodian_id': False,
            'environment_id': False,
            'assignment_type': 'individual',
            'location_id': source_location.id,
            'assignment_line_id': False,
            # Los bienes históricos no crean stock: requieren recepción formal en
            # Inventario antes de volverse a asignar mediante una entrega normal.
            'inventory_reconciled': bool(self.inventory_reconciled),
        })
