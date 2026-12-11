"""Carga inicial documental y de custodia; NUNCA modifica existencias de Inventario."""

from collections import defaultdict

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from .asset_registry import PHYSICAL_STATES


class CunAssetInitialImport(models.Model):
    _name = 'cun.asset.initial.import'
    _description = 'Carga inicial de activos CUN'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _check_company_auto = True

    name = fields.Char(string='Número de carga', default='Nuevo', required=True, readonly=True, copy=False, index=True)
    state = fields.Selection([
        ('draft', 'Borrador'),
        ('validated', 'Validado'),
        ('error', 'Con errores'),
        ('done', 'Confirmado'),
    ], string='Estado', default='draft', required=True, readonly=True, tracking=True, copy=False)
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, default=lambda self: self.env.company,
        tracking=True, index=True,
    )
    warehouse_id = fields.Many2one(
        'stock.warehouse', string='Sede / almacén', check_company=True,
        domain="[('company_id', '=', company_id)]", required=False,
        help='Almacén de los bienes inventariados. En custodia histórica indique el colaborador o la ubicación compartida y su responsable de Almacén.',
    )
    location_config_id = fields.Many2one(
        'cun.asset.location.config', string='Configuración interna',
        check_company=True,
        domain="[('company_id', '=', company_id), ('active', '=', True)]",
    )
    counting_date = fields.Date(
        string='Fecha de referencia histórica', required=True, default=fields.Date.context_today,
        help='Fecha documental de la carga. No se ejecutan ajustes de Inventario.',
    )
    line_ids = fields.One2many(
        'cun.asset.initial.import.line', 'import_id', string='Activos a cargar', copy=False,
    )
    validation_summary = fields.Text(string='Resumen de validación', readonly=True, copy=False)
    validation_error_count = fields.Integer(string='Errores encontrados', readonly=True, copy=False)
    validation_warning_count = fields.Integer(string='Advertencias', readonly=True, copy=False)
    confirmed_by_id = fields.Many2one('res.users', string='Confirmado por', readonly=True, copy=False)
    confirmed_at = fields.Datetime(string='Fecha de confirmación', readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            company = self.env['res.company'].browse(
                values.get('company_id') or self.env.company.id
            )
            warehouse_id = values.get('warehouse_id')
            if not warehouse_id and values.get('location_config_id'):
                config = self.env['cun.asset.location.config'].sudo().browse(values['location_config_id'])
                warehouse_id = config.warehouse_id.id
            if not warehouse_id:
                candidates = self.env['stock.warehouse'].sudo().search([
                    ('company_id', '=', company.id)
                ], limit=2)
                if len(candidates) == 1:
                    warehouse_id = candidates.id
            if warehouse_id:
                warehouse = self.env['stock.warehouse'].sudo().browse(warehouse_id)
                if warehouse.company_id != company:
                    raise UserError(_('La sede no corresponde a la compañía de esta carga.'))
                config = self.env['cun.asset.location.config'].sudo().with_company(
                    company
                )._ensure_for_warehouse(warehouse)
                values['warehouse_id'] = warehouse.id
                values['location_config_id'] = config.id
            if not values.get('name') or values['name'] == 'Nuevo':
                values['name'] = (
                    self.env['ir.sequence'].next_by_code('cun.asset.initial.import') or 'Nuevo'
                )
        return super().create(vals_list)

    def write(self, values):
        if not self.env.su and any(batch.state == 'done' for batch in self):
            protected = set(values) - {'message_follower_ids', 'activity_ids'}
            if protected:
                raise AccessError(_('Una carga inicial confirmada es inmutable.'))
        return super().write(values)

    def unlink(self):
        if any(batch.state == 'done' for batch in self):
            raise UserError(_('No se puede eliminar una carga inicial confirmada.'))
        return super().unlink()

    def _require_manager(self):
        if self.env.su:
            return
        if not (
            self.env.user.has_group('cun_erp_asset_assignment.group_cun_asset_manager')
            or self.env.user.has_group('cun_erp_asset_assignment.group_cun_asset_admin')
        ):
            raise AccessError(_('Solo un gestor de activos puede ejecutar la carga inicial.'))

    @api.onchange('company_id')
    def _onchange_company_id(self):
        self.warehouse_id = False
        self.location_config_id = False
        if self.company_id:
            warehouses = self.env['stock.warehouse'].search([
                ('company_id', '=', self.company_id.id),
            ], limit=2)
            if len(warehouses) == 1:
                self.warehouse_id = warehouses

    @api.onchange('warehouse_id')
    def _onchange_warehouse_id(self):
        self.location_config_id = False
        if self.warehouse_id:
            self.location_config_id = self.env['cun.asset.location.config'].sudo().search([
                ('warehouse_id', '=', self.warehouse_id.id),
                ('company_id', '=', self.company_id.id),
            ], limit=1)

    @api.onchange('location_config_id')
    def _onchange_location_config_id(self):
        for line in self.line_ids:
            if line.load_case == 'assigned' and line.environment_id:
                line.location_id = line.environment_id.location_id
                continue
            line.location_id = (
                self.location_config_id.source_location_id
                if line.load_case == 'available'
                else self.location_config_id.custody_location_id
            )

    def _validate_configuration(self):
        self.ensure_one()
        warehouse = self.warehouse_id or self.location_config_id.warehouse_id
        if not warehouse:
            raise UserError(_('Seleccione la sede / almacén para importar los activos.'))
        if warehouse.company_id != self.company_id:
            raise UserError(_('La sede pertenece a otra compañía.'))
        config = self.env['cun.asset.location.config'].sudo().with_company(
            self.company_id
        )._ensure_for_warehouse(warehouse)
        if self.location_config_id != config or self.warehouse_id != warehouse:
            self.sudo().write({'location_config_id': config.id, 'warehouse_id': warehouse.id})
        if not config.source_location_id or not config.custody_location_id:
            raise UserError(_(
                'La configuracion debe tener ubicaciones internas disponible y de custodia.'
            ))
        config._check_locations()

    def _collect_validation(self):
        self.ensure_one()
        errors = []
        warnings = []
        references = set()
        patrimonial_codes = set()
        serial_keys = set()
        inventory_counts = defaultdict(float)
        for line in self.line_ids:
            line_errors, line_warnings = line._validation_messages()
            reference_key = (line.company_id.id, (line.source_reference or '').strip())
            if reference_key in references:
                line_errors.append(_('La referencia de carga esta repetida en este lote.'))
            references.add(reference_key)
            if line.patrimonial_code:
                code_key = (line.company_id.id, line.patrimonial_code.strip())
                if code_key in patrimonial_codes:
                    line_errors.append(_('El codigo patrimonial esta repetido en este lote.'))
                patrimonial_codes.add(code_key)
            if line.serial_number and line.product_id.tracking == 'serial':
                serial_key = (line.product_id.id, line.serial_number.strip())
                if serial_key in serial_keys:
                    line_errors.append(_('El numero de serie individual esta repetido en esta carga.'))
                serial_keys.add(serial_key)
            if line.load_case == 'available' and line.product_id and line.location_id and line.quantity > 0:
                inventory_counts[
                    (line.product_id, line.location_id, (line.serial_number or '').strip())
                ] += line.quantity
            if line.load_case == 'assigned':
                line_warnings.append(_(
                    'Custodia histórica: se registrará sin crear existencias ni traslados. '
                    'Su ubicación física debe conciliarse por separado con Inventario.'
                ))
            status = 'error' if line_errors else ('warning' if line_warnings else 'ok')
            message = '\n'.join(line_errors + line_warnings) or _('Linea validada.')
            line.sudo().write({'validation_status': status, 'validation_message': message})
            errors.extend('%s: %s' % (line.display_name, item) for item in line_errors)
            warnings.extend('%s: %s' % (line.display_name, item) for item in line_warnings)
        return errors, warnings, inventory_counts

    def _inventory_preview(self, inventory_counts):
        rows = []
        Quant = self.env['stock.quant'].sudo()
        Lot = self.env['stock.lot'].sudo()
        for (product, location, serial_number), counted in inventory_counts.items():
            lot = Lot.search([
                ('product_id', '=', product.id),
                ('name', '=', serial_number),
                '|', ('company_id', '=', False), ('company_id', '=', self.company_id.id),
            ], limit=1) if serial_number else Lot.browse()
            current = Quant.with_company(self.company_id)._get_available_quantity(
                product, location, lot_id=lot, strict=False,
            )
            registered_domain = [
                ('company_id', '=', self.company_id.id),
                ('product_id', '=', product.id),
                ('location_id', '=', location.id),
                ('custody_state', 'in', ('available', 'returned')),
            ]
            if lot:
                registered_domain.append(('lot_id', '=', lot.id))
            else:
                registered_domain.append(('lot_id', '=', False))
            registered = sum(self.env['cun.asset.registry'].sudo().search(
                registered_domain
            ).mapped('quantity'))
            rows.append(_(
                '%(product)s | %(location)s | a registrar: %(counted)s | '
                'disponible en Odoo: %(current)s | ya registrado: %(registered)s',
                product=product.display_name,
                location=location.complete_name,
                counted=counted,
                current=current,
                registered=registered,
            ))
        return rows

    def _stock_registration_errors(self, inventory_counts):
        # El lote de carga NO crea ni altera existencias: se limita a registrar
        # bienes que ya aparecen en stock. Se descuentan registros anteriores.
        issues = []
        Quant = self.env['stock.quant'].sudo().with_company(self.company_id)
        Lot = self.env['stock.lot'].sudo().with_company(self.company_id)
        Registry = self.env['cun.asset.registry'].sudo().with_company(self.company_id)
        for (product, location, serial_number), amount in inventory_counts.items():
            lot = Lot.search([
                ('product_id', '=', product.id),
                ('name', '=', serial_number),
                '|', ('company_id', '=', False), ('company_id', '=', self.company_id.id),
            ], limit=1) if serial_number else Lot.browse()
            if serial_number and not lot:
                issues.append(_(
                    '%s: el lote/serie no existe en Inventario; no se puede registrar como disponible.'
                ) % product.display_name)
                continue
            available = Quant._get_available_quantity(
                product, location, lot_id=lot, strict=False,
            )
            domain = [
                ('company_id', '=', self.company_id.id),
                ('product_id', '=', product.id),
                ('location_id', '=', location.id),
                ('custody_state', 'in', ('available', 'returned')),
                ('lot_id', '=', lot.id or False),
            ]
            already_registered = sum(Registry.search(domain).mapped('quantity'))
            from odoo.tools import float_compare
            if float_compare(amount + already_registered, available,
                             precision_rounding=product.uom_id.rounding) > 0:
                issues.append(_(
                    '%s en %s: se intenta registrar %s, ya hay %s registrado(s) '
                    'y Odoo solo muestra %s disponibles. No se alteró Inventario.'
                ) % (product.display_name, location.display_name,
                     amount, already_registered, available))
        return issues

    def action_validate(self):
        self._require_manager()
        for batch in self:
            if batch.state == 'done':
                raise UserError(_('La carga ya fue confirmada.'))
            batch._validate_configuration()
            if not batch.line_ids:
                raise UserError(_('Importe o agregue al menos una linea.'))
            errors, warnings, counts = batch._collect_validation()
            errors.extend(batch._stock_registration_errors(counts))
            preview = batch._inventory_preview(counts)
            sections = [
                _('Lineas: %s') % len(batch.line_ids),
                _('Errores: %s') % len(errors),
                _('Advertencias: %s') % len(warnings),
                '',
                _('Consulta de existencias; esta carga NO crea ni ajusta stock:'),
                *preview,
            ]
            if errors:
                sections.extend(['', _('Detalle de errores:'), *errors])
            if warnings:
                sections.extend(['', _('Detalle de advertencias:'), *warnings])
            batch.sudo().write({
                'state': 'error' if errors else 'validated',
                'validation_summary': '\n'.join(sections),
                'validation_error_count': len(errors),
                'validation_warning_count': len(warnings),
            })
        return True

    def action_reset_validation(self):
        self._require_manager()
        for batch in self:
            if batch.state == 'done':
                raise UserError(_('Una carga confirmada no vuelve a borrador.'))
            batch.line_ids.sudo().write({
                'validation_status': 'pending', 'validation_message': False,
            })
            batch.sudo().write({
                'state': 'draft', 'validation_summary': False,
                'validation_error_count': 0, 'validation_warning_count': 0,
            })
        return True

    def action_open_import_lines(self):
        self.ensure_one()
        if self.state == 'done':
            raise UserError(_('La carga confirmada solo permite consultar sus líneas.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Líneas para importar desde Excel o CSV'),
            'res_model': 'cun.asset.initial.import.line',
            'view_mode': 'list,form',
            'domain': [('import_id', '=', self.id)],
            'context': {
                'default_import_id': self.id,
                'default_company_id': self.company_id.id,
            },
        }

    def _resolve_lots(self):
        self.ensure_one()
        Lot = self.env['stock.lot'].sudo().with_company(self.company_id)
        for line in self.line_ids.filtered('serial_number'):
            lot = Lot.search([
                ('product_id', '=', line.product_id.id),
                ('name', '=', line.serial_number.strip()),
                '|', ('company_id', '=', False), ('company_id', '=', self.company_id.id),
            ], limit=1)
            if not lot and line.load_case == 'available':
                raise UserError(_(
                    'No se puede crear una serie/lote nuevo para un bien disponible: '
                    'debe existir antes en Inventario.'
                ))
            if not lot:
                # Serie histórica documentada; no genera quants ni movimientos.
                lot = Lot.create({
                    'name': line.serial_number.strip(),
                    'product_id': line.product_id.id,
                    'company_id': self.company_id.id,
                })
            line.sudo().write({'lot_id': lot.id})

    def _apply_inventory_count(self):
        # Protección explícita si código externo intenta usar la antigua API.
        raise UserError(_(
            'La carga patrimonial nunca realiza ajustes de inventario. '
            'Realice cualquier regularización física con Inventario nativo y autorización.'
        ))

    def _create_historical_assignments(self):
        self.ensure_one()
        grouped = defaultdict(lambda: self.env['cun.asset.initial.import.line'])
        for line in self.line_ids.filtered(lambda item: item.load_case == 'assigned'):
            grouped[(line.employee_id, line.location_id, line.custody_start, line.assignment_type, line.environment_id, line.warehouse_custodian_id)] |= line
        assignment_line_by_import_line = {}
        Assignment = self.env['cun.asset.assignment'].sudo().with_company(self.company_id)
        for (employee, location, custody_start, assignment_type, environment, custodian), import_lines in grouped.items():
            requester = employee.sudo().user_id or self.env.user
            assignment = Assignment.create({
                'requester_id': requester.id,
                'employee_id': employee.id,
                'assignment_type': assignment_type,
                'legacy_shared_custody': False,
                'destination_warehouse_id': environment.warehouse_id.id if environment else False,
                'environment_id': environment.id or False,
                'environment_snapshot': '%s — %s' % (environment.code, environment.name) if environment else False,
                'representative_snapshot': _('Carga histórica — sin firma de recepción') if assignment_type == 'shared' else False,
                'company_id': self.company_id.id,
                'warehouse_id': self.warehouse_id.id,
                'reason': _('Carga inicial histórica: %s') % self.name,
                'initial_load': True,
                'initial_import_id': self.id,
                'location_config_id': self.location_config_id.id,
                'source_location_id': self.location_config_id.source_location_id.id,
                'custody_location_id': location.id,
                'line_ids': [(0, 0, {
                    'product_id': item.product_id.id,
                    'quantity': item.quantity,
                    'lot_id': item.lot_id.id or False,
                    'patrimonial_code': item.patrimonial_code,
                    'account_asset_id': item.sudo().account_asset_id.id or False,
                    'notes': item.notes,
                    'initial_import_line_id': item.id,
                    'warehouse_custodian_id': custodian.id or False,
                }) for item in import_lines],
            })
            delivered_at = fields.Datetime.to_datetime(
                custody_start or self.counting_date or fields.Date.context_today(self)
            )
            assignment.write({
                'state': 'assigned',
                'approver_id': self.env.uid,
                'approved_at': fields.Datetime.now(),
                'delivered_at': delivered_at,
            })
            for assignment_line in assignment.line_ids:
                assignment_line_by_import_line[
                    assignment_line.initial_import_line_id.id
                ] = assignment_line
                origin = assignment_line._find_purchase_origin()
                if origin:
                    assignment_line.write({'purchase_order_id': origin.id})
                assignment_line._sync_equipment(employee)
        return assignment_line_by_import_line

    def _create_registries(self, assignment_line_by_import_line):
        self.ensure_one()
        Registry = self.env['cun.asset.registry'].sudo().with_company(self.company_id)
        for line in self.line_ids:
            line_sudo = line.sudo()
            assignment_line = assignment_line_by_import_line.get(line.id)
            purchase = (
                assignment_line.purchase_order_id
                if assignment_line else line._find_purchase_origin()
            )
            registry = Registry.create({
                'company_id': self.company_id.id,
                'product_id': line.product_id.id,
                'quantity': line.quantity,
                'lot_id': line.lot_id.id or False,
                'patrimonial_code': line.patrimonial_code,
                'source_reference': line.source_reference.strip(),
                'location_id': line.location_id.id,
                'physical_state': line.physical_state,
                'custody_state': 'assigned' if assignment_line else 'available',
                'employee_id': line.employee_id.id,
                'warehouse_custodian_id': line.warehouse_custodian_id.id,
                'assignment_type': line.assignment_type,
                'environment_id': line.environment_id.id or False,
                'custody_start': line.custody_start,
                'initial_value': line.initial_value,
                'account_asset_id': line_sudo.account_asset_id.id or False,
                'purchase_order_id': purchase.id or False,
                'assignment_line_id': assignment_line.id if assignment_line else False,
                'equipment_id': assignment_line.equipment_id.id if assignment_line else False,
                'inventory_reconciled': not bool(assignment_line),
                'initial_import_line_id': line.id,
                'notes': line.notes,
            })
            if assignment_line:
                assignment_line.write({'registry_id': registry.id})
            line.sudo().write({
                'registry_id': registry.id,
                'assignment_id': assignment_line.assignment_id.id if assignment_line else False,
                'validation_status': 'processed',
                'validation_message': _('Procesado correctamente.'),
            })

    def action_confirm(self):
        self._require_manager()
        for batch in self:
            if batch.state != 'validated':
                raise UserError(_('Valide la carga sin errores antes de confirmarla.'))
            batch._validate_configuration()
            lots = batch.line_ids.filtered(lambda line: line.product_id.tracking == 'serial').mapped(lambda line: line._find_existing_lot())
            if lots:
                batch.env.cr.execute('SELECT id FROM stock_lot WHERE id = ANY(%s) ORDER BY id FOR UPDATE', (lots.ids,))
            errors, _warnings, counts = batch._collect_validation()
            errors.extend(batch._stock_registration_errors(counts))
            if errors:
                raise UserError(_('Los datos cambiaron y la carga ya no es valida. Valide nuevamente.'))
            batch._resolve_lots()
            assignment_lines = batch._create_historical_assignments()
            batch._create_registries(assignment_lines)
            batch.sudo().write({
                'state': 'done',
                'confirmed_by_id': self.env.uid,
                'confirmed_at': fields.Datetime.now(),
            })
            batch.message_post(body=_(
                'Carga inicial patrimonial registrada sin modificar existencias, '
                'compras, facturas ni entregas históricas.'
            ))
        return True


class CunAssetInitialImportLine(models.Model):
    _name = 'cun.asset.initial.import.line'
    _description = 'Linea de carga inicial de activos CUN'
    _order = 'id'
    _check_company_auto = True

    import_id = fields.Many2one(
        'cun.asset.initial.import', string='Carga inicial', required=True, ondelete='cascade', index=True,
    )
    company_id = fields.Many2one(related='import_id.company_id', string='Compañía', store=True, index=True)
    source_reference = fields.Char(
        string='Referencia de origen', required=True,
        help='Clave estable del archivo fuente. Permite detectar reimportaciones.',
    )
    load_case = fields.Selection([
        ('available', 'Disponible en almacén'),
        ('assigned', 'Ya asignado (custodia histórica)'),
    ], required=True, default='available', string='Caso de carga')
    product_id = fields.Many2one(
        'product.product', string='Producto', required=True, check_company=True,
        domain="[('cun_custody_eligible', '=', True), ('is_storable', '=', True)]",
    )
    quantity = fields.Float(string='Cantidad', required=True, default=1.0)
    serial_number = fields.Char(string='Lote / número de serie')
    lot_id = fields.Many2one(
        'stock.lot', string='Lote / serie resuelto', readonly=True, copy=False,
        check_company=True,
    )
    patrimonial_code = fields.Char(string='Código patrimonial')
    location_id = fields.Many2one(
        'stock.location', string='Ubicación', required=True, check_company=True,
        domain="[('usage', '=', 'internal'), '|', ('company_id', '=', False), ('company_id', '=', company_id)]",
    )
    physical_state = fields.Selection(
        PHYSICAL_STATES, string='Estado físico', required=True, default='unknown',
    )
    assignment_type = fields.Selection([('individual','Individual'),('shared','Uso compartido')], string='Tipo de asignación', default='individual', required=True)
    environment_id = fields.Many2one('cun.asset.environment', string='Ubicación compartida', check_company=True, ondelete='restrict')
    warehouse_custodian_id = fields.Many2one('res.users', string='Responsable de almacén histórico',
        help='Responsable real de la custodia histórica. Debe estar autorizado para la sede; no representa una firma.')
    eligible_warehouse_custodian_ids = fields.Many2many('res.users', compute='_compute_eligible_warehouse_custodians')

    def _eligible_warehouse_custodians(self):
        self.ensure_one()
        batch = self.import_id
        config = self.env['cun.asset.location.config'].sudo().search([
            ('warehouse_id', '=', batch.warehouse_id.id), ('company_id', '=', batch.company_id.id), ('active', '=', True),
        ], limit=1) if batch.warehouse_id else self.env['cun.asset.location.config']
        return config._eligible_notification_users() if config else self.env['res.users'].sudo().browse()

    @api.depends('import_id.warehouse_id', 'import_id.company_id')
    def _compute_eligible_warehouse_custodians(self):
        for line in self:
            line.eligible_warehouse_custodian_ids = line._eligible_warehouse_custodians()

    employee_id = fields.Many2one(
        'hr.employee', string='Colaborador custodio', check_company=True,
        domain="[('company_id', '=', company_id), ('active', '=', True)]",
    )
    custody_start = fields.Date(string='Inicio de custodia')
    initial_value = fields.Monetary(string='Valor informado', currency_field='currency_id')
    currency_id = fields.Many2one(related='company_id.currency_id', string='Moneda', readonly=True)
    account_asset_id = fields.Many2one(
        'account.asset', string='Activo contable', check_company=True,
        groups='account.group_account_user',
    )
    notes = fields.Text(string='Observaciones')

    # Campos persistentes de validación y trazabilidad que necesitan tanto
    # las vistas de carga inicial como los métodos de previsualización/confirmación.
    validation_status = fields.Selection([
        ('pending', 'Pendiente'),
        ('ok', 'Correcta'),
        ('warning', 'Con advertencias'),
        ('error', 'Con errores'),
        ('processed', 'Procesada'),
    ], string='Estado de validación', default='pending', readonly=True,
       copy=False, index=True)
    validation_message = fields.Text(
        string='Detalle de validación', readonly=True, copy=False,
    )
    registry_id = fields.Many2one(
        'cun.asset.registry', string='Registro patrimonial creado',
        readonly=True, copy=False, ondelete='set null', check_company=True,
    )
    assignment_id = fields.Many2one(
        'cun.asset.assignment', string='Custodia histórica creada',
        readonly=True, copy=False, ondelete='set null', check_company=True,
    )

    @api.onchange('load_case', 'import_id', 'assignment_type', 'environment_id')
    def _onchange_load_case(self):
        config = self.import_id.location_config_id
        if config:
            self.location_id = (
                config.source_location_id
                if self.load_case == 'available'
                else config.custody_location_id
            )
        if self.load_case == 'available':
            self.assignment_type = 'individual'
            self.environment_id = False
            self.warehouse_custodian_id = False
            self.employee_id = False
            self.custody_start = False
        elif self.assignment_type == 'shared':
            self.employee_id = False
            if self.environment_id:
                self.location_id = self.environment_id.location_id
            users = self._eligible_warehouse_custodians()
            if self.warehouse_custodian_id not in users:
                self.warehouse_custodian_id = users if len(users) == 1 else False
        else:
            if self.environment_id:
                self.location_id = self.environment_id.location_id
            self.warehouse_custodian_id = False

    @api.constrains('quantity')
    def _check_positive_quantity(self):
        for line in self:
            if line.product_id and line.product_id.uom_id.compare(line.quantity, 0.0) <= 0:
                raise ValidationError(_('La cantidad debe ser mayor que cero.'))

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            batch = self.env['cun.asset.initial.import'].browse(values.get('import_id'))
            if batch and batch.state not in ('draft', 'error'):
                raise AccessError(_('Solo se agregan lineas a una carga no confirmada.'))
            if batch and not values.get('location_id') and values.get('load_case') == 'assigned' and values.get('environment_id'):
                environment = self.env['cun.asset.environment'].browse(values['environment_id']).exists()
                if environment:
                    environment.check_access('read')
                    values['location_id'] = environment.location_id.id
            if batch and not values.get('location_id') and batch.location_config_id:
                values['location_id'] = (
                    batch.location_config_id.custody_location_id.id
                    if values.get('load_case') == 'assigned'
                    else batch.location_config_id.source_location_id.id
                )
        return super().create(vals_list)

    def write(self, values):
        if not self.env.su and any(line.import_id.state == 'done' for line in self):
            raise AccessError(_('No se modifica una linea de carga confirmada.'))
        return super().write(values)

    def unlink(self):
        if any(line.import_id.state == 'done' for line in self):
            raise AccessError(_('No se elimina una linea de carga confirmada.'))
        return super().unlink()

    def _find_existing_lot(self):
        self.ensure_one()
        if not self.serial_number or not self.product_id:
            return self.env['stock.lot']
        return self.env['stock.lot'].sudo().search([
            ('product_id', '=', self.product_id.id),
            ('name', '=', self.serial_number.strip()),
            '|', ('company_id', '=', False), ('company_id', '=', self.company_id.id),
        ], limit=1)

    def _find_purchase_origin(self):
        self.ensure_one()
        lot = self.lot_id or self._find_existing_lot()
        if not lot:
            return self.env['purchase.order']
        move_line = self.env['stock.move.line'].sudo().search([
            ('lot_id', '=', lot.id),
            ('picking_id.state', '=', 'done'),
            ('picking_id.picking_type_code', '=', 'incoming'),
            ('move_id.purchase_line_id', '!=', False),
        ], order='date asc, id asc', limit=1)
        return move_line.move_id.purchase_line_id.order_id if move_line else self.env['purchase.order']

    def _validation_messages(self):
        self.ensure_one()
        errors = []
        warnings = []
        product = self.product_id
        account_asset = self.sudo().account_asset_id
        if not self.source_reference or not self.source_reference.strip():
            errors.append(_('Indique una referencia de origen estable.'))
        elif self.env['cun.asset.registry'].sudo().search_count([
            ('company_id', '=', self.company_id.id),
            ('source_reference', '=', self.source_reference.strip()),
        ]):
            errors.append(_('La referencia de origen ya fue procesada.'))
        if not product:
            errors.append(_('Indique el producto.'))
        else:
            if not product.is_storable:
                errors.append(_('El producto no está configurado como almacenable en Inventario.'))
            if product.company_id and product.company_id != self.company_id:
                errors.append(_('El producto pertenece a otra compania.'))
            if product.uom_id.compare(self.quantity, 0.0) <= 0:
                errors.append(_('La cantidad debe ser mayor que cero.'))
            serial = (self.serial_number or '').strip()
            if product.tracking in ('serial', 'lot') and not serial:
                errors.append(_('El seguimiento del producto exige lote o serie.'))
            if product.tracking == 'none' and serial:
                errors.append(_('El producto no usa lote ni serie.'))
            if product.tracking == 'serial' and product.uom_id.compare(self.quantity, 1.0) != 0:
                errors.append(_('Cada numero de serie debe tener cantidad uno.'))
        if not self.location_id:
            errors.append(_('Indique la sede o ubicacion interna.'))
        else:
            if self.location_id.usage != 'internal':
                errors.append(_('La ubicacion debe ser interna.'))
            if self.location_id.company_id and self.location_id.company_id != self.company_id:
                errors.append(_('La ubicacion pertenece a otra compania.'))
        if self.load_case == 'assigned':
            if self.assignment_type == 'shared':
                env = self.environment_id
                if not env or not env.active or env.warehouse_id != self.import_id.warehouse_id or env.company_id != self.company_id or env.location_id != self.location_id:
                    errors.append(_('La ubicación compartida debe corresponder a la sede y ubicación histórica.'))
                else:
                    try:
                        env._check_location()
                    except ValidationError as exc:
                        errors.append(str(exc))
                if self.employee_id:
                    errors.append(_('En uso compartido no informe colaborador custodio.'))
                if not self.warehouse_custodian_id or self.warehouse_custodian_id not in self._eligible_warehouse_custodians():
                    errors.append(_('Indique un responsable real de Almacén autorizado para esta sede.'))
                if product.tracking != 'serial' or not self.serial_number:
                    errors.append(_('La custodia histórica compartida requiere serie.'))
            else:
                if not self.employee_id:
                    errors.append(_('El caso individual ya asignado requiere empleado custodio.'))
                elif self.employee_id.company_id != self.company_id:
                    errors.append(_('El empleado pertenece a otra compania.'))
                if self.warehouse_custodian_id:
                    errors.append(_('Una custodia individual no admite responsable de Almacén como custodio.'))
                if self.environment_id:
                    env = self.environment_id
                    if not env.active or env.company_id != self.company_id or env.warehouse_id != self.import_id.warehouse_id or env.location_id != self.location_id or not env._is_valid_warehouse_location():
                        errors.append(_('La ubicación seleccionada debe corresponder a la sede y ubicación histórica.'))
                if not self.environment_id and self.location_id == self.import_id.location_config_id.source_location_id:
                    errors.append(_('La ubicacion de un activo asignado debe diferir del disponible.'))
            if not self.custody_start:
                warnings.append(_('No se informo la fecha historica de inicio de custodia.'))
        elif self.employee_id or self.environment_id or self.warehouse_custodian_id or self.assignment_type == 'shared':
            errors.append(_('Un activo disponible no debe tener custodio ni ambiente.'))
        if account_asset and account_asset.company_id != self.company_id:
            errors.append(_('El activo contable pertenece a otra compania.'))
        if self.patrimonial_code and self.env['cun.asset.registry'].sudo().search_count([
            ('company_id', '=', self.company_id.id),
            ('patrimonial_code', '=', self.patrimonial_code.strip()),
        ]):
            errors.append(_('El codigo patrimonial ya esta registrado.'))
        lot = self._find_existing_lot()
        if lot and product.tracking == 'serial' and self.env['cun.asset.registry'].sudo().search_count([('lot_id', '=', lot.id)]):
            errors.append(_('El numero de serie ya esta registrado como activo CUN.'))
        if lot and product.tracking == 'serial' and self.env['cun.asset.assignment.line'].sudo().search_count([
            ('lot_id', '=', lot.id),
            ('receipt_status', '!=', 'rejected'),
            ('assignment_id.state', 'in', (
                'draft', 'submitted', 'approved', 'preparing', 'awaiting_signature', 'assigned', 'return_requested',
                'return_transfer', 'return_signature',
            )),
        ]):
            errors.append(_('El lote o serie ya tiene una custodia activa.'))
        if self.initial_value and not account_asset:
            warnings.append(_(
                'Se informo un valor sin activo contable; la carga no creara uno automaticamente.'
            ))
        return errors, warnings
