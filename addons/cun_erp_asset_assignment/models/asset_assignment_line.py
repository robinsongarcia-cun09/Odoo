"""Un bien solicitado por línea; el seguimiento por lote/serie depende de Inventario."""
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError, UserError


class CunAssetAssignmentLine(models.Model):
    _name = 'cun.asset.assignment.line'
    _description = 'Equipo solicitado y asignado CUN'
    _order = 'id'
    _check_company_auto = True

    assignment_id = fields.Many2one('cun.asset.assignment', string='Solicitud', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='assignment_id.company_id', string='Compañía', store=True)
    product_id = fields.Many2one(
        'product.product', string='Producto', required=True, check_company=True,
        domain="[('is_storable', '=', True), ('tracking', '=', 'serial')]",
    )
    quantity = fields.Float(string='Cantidad', required=True, default=1.0)
    lot_id = fields.Many2one('stock.lot', string='Número de serie único', check_company=True, copy=False,
                             domain="[('product_id', '=', product_id)]")
    patrimonial_code = fields.Char(string='Código patrimonial', copy=False)
    equipment_id = fields.Many2one('maintenance.equipment', string='Equipo en Mantenimiento', readonly=True, copy=False)
    account_asset_id = fields.Many2one('account.asset', string='Activo contable (enlace)', copy=False,
                                       groups='account.group_account_user')
    purchase_order_id = fields.Many2one(
        'purchase.order', string='Compra origen', readonly=True, copy=False,
        check_company=True,
    )
    registry_id = fields.Many2one(
        'cun.asset.registry', string='Registro de activo', readonly=True, copy=False,
        check_company=True,
    )
    initial_import_line_id = fields.Many2one(
        'cun.asset.initial.import.line', string='Línea de carga inicial', readonly=True, copy=False, ondelete='restrict',
    )
    return_case_id = fields.Many2one('cun.asset.assignment', string='Expediente de devolución', readonly=True, copy=False, index=True, ondelete='restrict', check_company=True)
    return_received_condition = fields.Selection([('good','Bueno'),('fair','Regular'),('damaged','Dañado')], string='Estado al devolver', readonly=True, copy=False)
    return_received_note = fields.Text(string='Novedad de devolución', readonly=True, copy=False)
    origin_line_id = fields.Many2one('cun.asset.assignment.line', string='Línea original', readonly=True, copy=False, ondelete='restrict')
    warehouse_custodian_id = fields.Many2one('res.users', string='Responsable de Almacén', readonly=True, copy=False)
    requested_custodian_id = fields.Many2one('res.users', string='Nuevo responsable solicitado', readonly=True, copy=False)
    custodian_change_reason = fields.Text(readonly=True, copy=False)
    custodian_change_requested_by = fields.Many2one('res.users', readonly=True, copy=False)
    receipt_status = fields.Selection([('accepted','Recibido'),('reject_pending','No recibido: retorno pendiente'),('rejected','No recibido')], default='accepted', required=True, readonly=True, copy=False, index=True, string='Recepción')
    receipt_damaged = fields.Boolean(string='Rechazado por daño', readonly=True, copy=False)
    return_line_status = fields.Selection([('active','En custodia'),('pending','Devolución pendiente'),('nonreturn','No devuelto'),('returned','Devuelto'),('not_received','No recibido')], compute='_compute_return_line_status', string='Devolución')

    @api.depends('return_case_id.state','assignment_id.state','receipt_status','return_case_id.nonreturn_at','assignment_id.nonreturn_at')
    def _compute_return_line_status(self):
        for line in self:
            state = line.return_case_id.state or line.assignment_id.state
            line.return_line_status = 'not_received' if line.receipt_status != 'accepted' else 'returned' if state == 'returned' else 'nonreturn' if state == 'return_requested' and (line.return_case_id or line.assignment_id).nonreturn_at else ('pending' if state in ('return_requested','return_transfer','return_signature') else 'active')

    return_result_line_ids = fields.One2many('cun.asset.assignment.line','origin_line_id', string='Inspecciones vinculadas')
    return_inspection_display = fields.Char(string='Estado al devolver / novedad', compute='_compute_return_inspection_display')

    @api.depends('return_received_condition','return_received_note','return_result_line_ids.return_received_condition','return_result_line_ids.return_received_note','return_case_id.return_condition','assignment_id.return_condition')
    def _compute_return_inspection_display(self):
        labels = dict(self._fields['return_received_condition'].selection)
        for line in self:
            inspection = line.return_result_line_ids.filtered(lambda l:l.assignment_id == line.return_case_id)[:1] if line.return_case_id else line
            condition = inspection.return_received_condition or line.return_case_id.return_condition or (line.assignment_id.return_condition if not line.return_result_line_ids and line.assignment_id.state in ('return_requested','return_transfer','return_signature','returned') and not line.assignment_id.return_child_ids else False)
            line.return_inspection_display = (labels.get(condition, '') + (' — ' + inspection.return_received_note if inspection.return_received_note else '')) if condition else False

    notes = fields.Char(string='Observaciones de entrega')

    def _check_custodian_change_access(self, approve=False):
        self.ensure_one()
        self.check_access('read')
        parent = self.assignment_id
        # Mismo orden de bloqueo que la selección de devolución.
        self.env.cr.execute('SELECT id FROM cun_asset_assignment WHERE id = %s FOR UPDATE', (parent.id,))
        self.env.cr.execute('SELECT id FROM cun_asset_assignment_line WHERE id = %s FOR UPDATE', (self.id,))
        parent.invalidate_recordset(['state'])
        self.invalidate_recordset(['return_case_id','warehouse_custodian_id','requested_custodian_id'])
        if not parent.warehouse_shared or parent.state != 'assigned' or self.return_case_id or not self.warehouse_custodian_id:
            raise UserError(_('El cambio solo aplica a un bien compartido activo bajo custodia de Almacén.'))
        if approve:
            if not self.env.user.has_group('cun_erp_asset_assignment.group_cun_asset_manager') or self.env.user not in parent._warehouse_notification_users():
                raise AccessError(_('Solo un responsable configurado de Almacén puede resolver el cambio.'))
        elif parent.requester_id != self.env.user and not self.env.user.has_group('cun_erp_asset_assignment.group_cun_asset_manager'):
            raise AccessError(_('Solo el solicitante o Almacén puede solicitar el cambio.'))

    def action_open_custodian_change(self):
        self.check_access('read')
        raise UserError(_('Utilice el botón Solicitud del expediente. El cambio directo sin acta está deshabilitado.'))

    def _custodian_change_activity_summary(self):
        self.ensure_one()
        return 'CUN: cambio responsable de bien #%s' % self.id

    def _close_custodian_change_activities(self):
        self.ensure_one()
        activities = self.env['mail.activity'].sudo().search([
            ('res_model','=','cun.asset.assignment'), ('res_id','=',self.assignment_id.id),
            ('summary','=',self._custodian_change_activity_summary()),
        ])
        if activities:
            activities.action_feedback(feedback=_('Cambio de responsable resuelto desde la línea del bien.'))

    def action_approve_custodian_change(self):
        self.check_access('read')
        raise UserError(_('No se permite cambiar la custodia sin actas. Cancele la propuesta anterior y utilice Solicitud.'))

    def action_reject_custodian_change(self):
        self._check_custodian_change_access(approve=True)
        if not self.requested_custodian_id:
            raise UserError(_('No hay un cambio pendiente.'))
        self.assignment_id._audit_note('Cambio de responsable rechazado', [('Serie',self.lot_id.name),('Propuesto',self.requested_custodian_id.name),('Motivo solicitado',self.custodian_change_reason),('Rechazó',self.env.user.name)])
        self._close_custodian_change_activities()
        self.sudo().write({'requested_custodian_id':False,'custodian_change_requested_by':False,'custodian_change_reason':False})
        return True

    @api.model
    def _available_serials_for_product(self, assignment, product, excluded_ids=None):
        """Series realmente disponibles en la sede/ubicación, sin compromisos activos.

        No reserva stock ni inventa identificadores. Es el mismo criterio usado
        por el panel y por la validación definitiva antes de enviar la solicitud.
        """
        Lot = self.env['stock.lot']
        if (not assignment or not product or product.tracking != 'serial'
                or not product.is_storable or not assignment.company_id
                or not assignment.warehouse_id
                or assignment.warehouse_id.company_id != assignment.company_id):
            return Lot
        root = assignment.warehouse_id.lot_stock_id
        source = assignment.source_location_id or root
        if (not source or source.usage != 'internal' or
                (source.id != root.id and not (source.parent_path or '').startswith(
                    root.parent_path or '***'))):
            return Lot
        quants = self.env['stock.quant'].sudo().with_company(assignment.company_id).search([
            ('company_id', '=', assignment.company_id.id),
            ('product_id', '=', product.id),
            ('location_id', 'child_of', source.id),
            ('location_id.usage', '=', 'internal'),
            ('lot_id', '!=', False),
            ('quantity', '>', 0),
        ])
        from odoo.tools import float_compare
        candidates = quants.filtered(lambda q: float_compare(
            q.quantity - q.reserved_quantity, 1.0,
            precision_rounding=product.uom_id.rounding,
        ) >= 0).mapped('lot_id')
        if not candidates:
            return Lot
        # Una solicitud aprobada o en custodia compromete la serie incluso si
        # el traslado ya dejó de reservarla físicamente.
        busy = self.env['cun.asset.assignment.line'].sudo().search([
            ('lot_id', 'in', candidates.ids), ('return_case_id', '=', False), ('receipt_status', '!=', 'rejected'),
            ('assignment_id.state', 'in', [
                'draft', 'submitted', 'approved', 'preparing', 'awaiting_signature',
                'assigned', 'return_requested', 'return_transfer', 'return_signature',
            ]),
            ('assignment_id', '!=', assignment._origin.id or 0),
        ]).mapped('lot_id')
        excluded = set(excluded_ids or ()) | set(busy.ids) | assignment._unavailable_condition_lots(candidates.ids)
        # Prefetch de los nombres en un solo recordset, sin browse por cada serie.
        ordered = candidates.filtered(lambda lot: lot.id not in excluded and lot.product_id == product)
        ids = ordered.sorted(lambda lot: ((lot.name or '').casefold(), lot.id)).ids
        return Lot.browse(ids)

    def _autoselect_serial(self, product=None):
        """Elige una serie libre y distinta a las demás líneas del formulario."""
        self.ensure_one()
        product = product or self.product_id
        assignment = self.assignment_id
        if not assignment or not product:
            return self.env['stock.lot']
        siblings = assignment.line_ids.filtered(lambda row: row != self)
        occupied = siblings.mapped('lot_id').ids
        return self._available_serials_for_product(
            assignment, product, excluded_ids=occupied,
        )[:1]

    @api.onchange('product_id')
    def _onchange_product_id_select_serial(self):
        """Actualiza automáticamente el serial al agregar/cambiar la variante."""
        for line in self:
            if not line.product_id or line.product_id.tracking != 'serial':
                line.lot_id = False
                continue
            line.quantity = 1.0
            # Un bien elegido en el dashboard ya trae su serie exacta; no se
            # reemplaza por otra cuando el formulario se abre.
            if line.lot_id and line.lot_id.product_id == line.product_id:
                valid = line._available_serials_for_product(
                    line.assignment_id, line.product_id,
                )
                other_lots = line.assignment_id.line_ids.filtered(
                    lambda other: other != line
                ).mapped('lot_id')
                if line.lot_id not in other_lots and (
                    not line.assignment_id.warehouse_id or line.lot_id in valid
                ):
                    continue
            line.lot_id = line._autoselect_serial() or False

    def action_open_product(self):
        """Abrir la ficha nativa de la variante, con los ACL de Inventario."""
        self.ensure_one()
        self.check_access('read')
        if not self.env.user.has_group('cun_erp_asset_assignment.group_cun_asset_admin'):
            raise AccessError(_('La ficha de producto solo está disponible para el administrador de activos.'))
        if not self.product_id:
            raise ValidationError(_('Seleccione primero un producto.'))
        # No sudo: Odoo verifica los permisos de acceso al producto.
        return {
            'type': 'ir.actions.act_window',
            'name': _('Ficha del producto'),
            'res_model': 'product.product',
            'res_id': self.product_id.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
        }

    @api.constrains('product_id', 'quantity', 'lot_id')
    def _check_serial(self):
        for rec in self:
            if not rec.product_id.is_storable:
                raise ValidationError(_('Seleccione un producto almacenado en Inventario.'))
            if rec.product_id.uom_id.compare(rec.quantity, 0.0) <= 0:
                raise ValidationError(_('La cantidad debe ser mayor que cero.'))
            if rec.lot_id and rec.lot_id.product_id != rec.product_id:
                raise ValidationError(_('El lote o número de serie seleccionado pertenece a otro producto.'))
            if rec.lot_id and rec.product_id.tracking == 'none':
                raise ValidationError(_(
                    'Este producto no utiliza lotes ni series en Inventario. Deje ese campo vacío.'
                ))
            if rec.product_id.tracking == 'serial' and rec.product_id.uom_id.compare(
                rec.quantity, 1.0
            ) != 0:
                raise ValidationError(_('Cada número de serie representa exactamente una unidad.'))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            if self.env.context.get('default_receipt_status') not in (None,False,'accepted') or self.env.context.get('default_receipt_damaged'):
                raise AccessError(_('La decisión de recepción solo se establece en servidor.'))
            safe = []
            for vals in vals_list:
                if vals.get('receipt_status') not in (None,False,'accepted') or vals.get('receipt_damaged'):
                    raise AccessError(_('La decisión de recepción solo se establece en servidor.'))
                safe.append({k:v for k,v in vals.items() if k not in ('receipt_status','receipt_damaged')})
            vals_list = safe
        protected_custody = {'return_result_line_ids','return_received_condition','return_received_note','return_case_id','origin_line_id','warehouse_custodian_id','requested_custodian_id','custodian_change_reason','custodian_change_requested_by'}
        if not self.env.su and (any(set(vals) & protected_custody for vals in vals_list) or any('default_' + key in self.env.context for key in protected_custody)):
            raise AccessError(_('Los datos de custodia se establecen mediante acciones de servidor.'))
        for vals in vals_list:
            assignment = self.env['cun.asset.assignment'].browse(vals.get('assignment_id'))
            if not self.env.su and assignment.custody_change_from_id:
                raise AccessError(_('No se agregan bienes a un cambio de custodia vinculado.'))
            internal_split = self.env.su and self.env.context.get('cun_asset_internal_split')
            internal_return = self.env.su and self.env.context.get('cun_asset_internal_return') and assignment.return_parent_id and assignment.state == 'return_requested'
            if not assignment or (assignment.state != 'draft' and not (
                (internal_split and assignment.state == 'approved') or internal_return
            )):
                raise AccessError(_('Solo se pueden agregar productos en una solicitud en borrador.'))
            if not self.env.su and not self.env.user.has_group('cun_erp_asset_assignment.group_cun_asset_manager'):
                if assignment.requester_id != self.env.user:
                    raise AccessError(_('Solo puede agregar líneas a su solicitud.'))
                if any(k in vals for k in (
                    'equipment_id', 'account_asset_id', 'purchase_order_id',
                    'registry_id', 'initial_import_line_id', 'patrimonial_code',
                )):
                    raise AccessError(_('Los datos patrimoniales los completa Almacén.'))
        # En un guardado desde una lista editable, el navegador puede omitir
        # el onchange. Completar la serie antes del INSERT si hay stock real.
        chosen_in_batch = set()
        for vals in vals_list:
            if vals.get('lot_id'):
                chosen_in_batch.add(vals['lot_id'])
            if vals.get('lot_id') or not vals.get('product_id'):
                continue
            assignment = self.env['cun.asset.assignment'].browse(vals.get('assignment_id'))
            product = self.env['product.product'].browse(vals['product_id'])
            if assignment and assignment.state == 'draft' and product.tracking == 'serial':
                occupied = set(assignment.line_ids.mapped('lot_id').ids)
                # Evitar reutilizar la misma serie si se crean varias líneas
                # simultáneamente con comandos (0, 0, {...}).
                occupied.update(chosen_in_batch)
                serials = self._available_serials_for_product(
                    assignment, product, excluded_ids=occupied,
                )
                if serials:
                    vals['lot_id'] = serials[0].id
                    chosen_in_batch.add(serials[0].id)
                    vals.setdefault('quantity', 1.0)
        records = super().create(vals_list)
        for assignment in records.mapped('assignment_id'):
            if not self.env.su:
                assignment._check_draft_serial_origin(records)
            assignment._check_duplicate_active_serials()
        return records

    def write(self, vals):
        if not self.env.su and {'product_id','quantity','lot_id','assignment_id','registry_id','patrimonial_code'}.intersection(vals) and (any(line.assignment_id.custody_change_from_id for line in self) or (vals.get('assignment_id') and self.env['cun.asset.assignment'].browse(vals['assignment_id']).custody_change_from_id)):
            raise AccessError(_('No se modifican las series de un cambio de custodia vinculado.'))
        if not self.env.su and set(vals) & {'return_result_line_ids','return_received_condition','return_received_note','receipt_status','receipt_damaged','return_case_id','origin_line_id','warehouse_custodian_id','requested_custodian_id','custodian_change_reason','custodian_change_requested_by'}:
            raise AccessError(_('Los datos de devolución y cambio de responsable se gestionan mediante acciones.'))
        # Si cambia el producto por edición RPC se debe limpiar la serie
        # anterior y obtener una compatible; nunca dejar la serie del producto
        # anterior asociada a la nueva variante.
        if 'product_id' in vals and 'lot_id' not in vals and len(self) == 1:
            vals = dict(vals)
            product = self.env['product.product'].browse(vals['product_id'])
            serial = self._autoselect_serial(product) if product.tracking == 'serial' else False
            vals['lot_id'] = serial.id if serial else False
            if product.tracking == 'serial' and serial:
                vals.setdefault('quantity', 1.0)
        if not self.env.su:
            if set(vals) & {'product_id', 'quantity', 'assignment_id'} and any(
                rec.assignment_id.state != 'draft' for rec in self
            ):
                raise AccessError(_('No se cambian bienes ni cantidades después de enviar la solicitud.'))
            if set(vals) & {'lot_id', 'registry_id', 'patrimonial_code'} and any(
                rec.assignment_id.state not in ('draft', 'approved') for rec in self
            ):
                raise AccessError(_('La identidad física del bien se define antes de reservarlo.'))
        if not self.env.su and set(vals) - {'account_asset_id'}:
            if any(rec.assignment_id.state not in ('draft', 'approved', 'preparing') for rec in self):
                raise AccessError(_('No puede alterar una línea entregada o firmada.'))
        user = self.env.user
        if not self.env.su and not user.has_group('cun_erp_asset_assignment.group_cun_asset_manager'):
            if user.has_group('account.group_account_user') and set(vals) <= {'account_asset_id'}:
                # El usuario con Contabilidad + Solicitante conserva la edición
                # de sus borradores; solo el vínculo contable requiere el grupo nativo.
                allowed = {'account_asset_id'}
            else:
                if not user.has_group('cun_erp_asset_assignment.group_cun_asset_user'):
                    raise AccessError(_('Necesita el rol de Solicitante para modificar esta línea.'))
                allowed = {'product_id', 'quantity', 'notes', 'lot_id'}
                if any(rec.assignment_id.state != 'draft' or rec.assignment_id.requester_id != user for rec in self):
                    raise AccessError(_('Solo se editan líneas propias en borrador.'))
            if set(vals) - allowed:
                raise AccessError(_('No tiene permiso para editar esos campos.'))
        result = super().write(vals)
        if set(vals) & {'lot_id', 'product_id', 'assignment_id'}:
            for assignment in self.mapped('assignment_id'):
                if not self.env.su:
                    assignment._check_draft_serial_origin(self)
                assignment._check_duplicate_active_serials()
        return result

    def unlink(self):
        if any(line.assignment_id.custody_change_from_id for line in self):
            raise AccessError(_('Conserve las líneas del cambio de custodia.'))
        if any(line.assignment_id.state != 'draft' for line in self):
            raise AccessError(_('No se eliminan líneas después de enviar la solicitud.'))
        if not self.env.su and not self.env.user.has_group('cun_erp_asset_assignment.group_cun_asset_manager'):
            if any(line.assignment_id.requester_id != self.env.user for line in self):
                raise AccessError(_('Solo puede retirar bienes de su propio borrador.'))
        return super().unlink()

    def _find_purchase_origin(self):
        """Recupera una OC real desde recepción validada del serial, si existe."""
        self.ensure_one()
        if not self.lot_id:
            return False
        receipt_line = self.env['stock.move.line'].sudo().search([
            ('lot_id', '=', self.lot_id.id),
            ('picking_id.state', '=', 'done'),
            ('picking_id.picking_type_code', '=', 'incoming'),
            ('move_id.purchase_line_id', '!=', False),
        ], order='date asc, id asc', limit=1)
        return receipt_line.move_id.purchase_line_id.order_id if receipt_line else False

    def _sync_equipment(self, employee):
        """Asocia el custodio al botón Equipo nativo, con o sin número de serie.

        Si el producto no tiene seguimiento, se crea un equipo operativo por
        línea de custodia. No se inventa un serial físico para ese producto.
        """
        self.ensure_one()
        if not employee and not self.assignment_id.warehouse_shared:
            raise ValidationError(_('No se puede vincular un equipo sin empleado custodio.'))
        Equipment = self.env['maintenance.equipment'].sudo().with_company(self.company_id)
        eq = self.equipment_id or self.registry_id.equipment_id
        if not eq and self.lot_id and self.product_id.tracking == 'serial':
            eq = Equipment.search([('cun_custody_lot_id', '=', self.lot_id.id)], limit=1)
            if not eq:
                candidates = Equipment.search([('serial_no', '=', self.lot_id.name)], limit=2)
                if len(candidates) > 1:
                    raise ValidationError(_(
                        'Existen varios equipos en Mantenimiento con el mismo número de serie.'
                    ))
                eq = candidates[:1]
        if eq and eq.company_id and eq.company_id != self.company_id:
            raise ValidationError(_('El equipo pertenece a otra compañía.'))
        if eq and eq.employee_id and eq.employee_id != employee:
            raise ValidationError(_('El equipo ya está asociado a otro empleado en Mantenimiento.'))
        vals = {
            'employee_id': employee.id,
            'cun_custody_quantity': self.quantity,
        }
        if self.lot_id:
            vals.update({'cun_custody_lot_id': self.lot_id.id,
                         'serial_no': self.lot_id.name})
        if eq:
            eq.write(vals)
        else:
            vals.update({'name': self.product_id.display_name,
                         'company_id': self.company_id.id})
            eq = Equipment.create(vals)
        self.sudo().write({'equipment_id': eq.id})
        if self.registry_id:
            self.registry_id.sudo().write({'equipment_id': eq.id})
            self.registry_id.sudo().mark_assigned(self)

    def _ensure_registry(self):
        """Vincula o distribuye unidades patrimoniales sin duplicar cantidades.

        Si una carga inicial agrupó 10 bienes sin serie y se entrega uno, el
        registro original queda con 9 y se crea una unidad derivada asignada.
        No altera stock.quant; el traslado físico ya fue confirmado.
        """
        self.ensure_one()
        Registry = self.env['cun.asset.registry'].sudo().with_company(self.company_id)
        base_domain = [
            ('company_id', '=', self.company_id.id),
            ('product_id', '=', self.product_id.id),
            ('custody_state', 'in', ('available', 'returned')),
            ('location_id', '=', self.assignment_id.source_location_id.id),
            '|', ('initial_import_line_id', '=', False), ('inventory_reconciled', '=', True),
        ]
        registry = self.registry_id.sudo()
        if not registry:
            domain = list(base_domain)
            if self.lot_id and self.product_id.tracking == 'serial':
                domain.append(('lot_id', '=', self.lot_id.id))
                registry = Registry.search(domain, limit=1)
            elif self.patrimonial_code:
                domain.append(('patrimonial_code', '=', self.patrimonial_code))
                registry = Registry.search(domain, limit=1)
            else:
                domain.append(('lot_id', '=', self.lot_id.id or False))
                # Reutilizar un registro explícitamente disponible y suficiente.
                # Preferir unidades sin equipo asociado para no adjudicar un
                # equipo operativo ajeno. Si no existe una opción inequívoca,
                # registrar una nueva unidad a partir del traslado real.
                candidates = Registry.search(domain, order='id asc', limit=25)
                suitable = candidates.filtered(lambda r: (
                    self.product_id.uom_id.compare(r.quantity, self.quantity) >= 0
                    and not r.equipment_id
                ))
                if suitable:
                    registry = suitable[:1]
                elif len(candidates) == 1 and self.product_id.uom_id.compare(
                    candidates.quantity, self.quantity
                ) >= 0:
                    registry = candidates
                elif candidates:
                    raise ValidationError(_(
                        'El producto tiene registros patrimoniales disponibles, pero ninguno '
                        'permite identificar de forma segura esta cantidad. '
                        'Almacén debe seleccionar el registro patrimonial correspondiente '
                        'o dividir la entrega en líneas más pequeñas.'
                    ))
        if registry:
            # Evitar que dos entregas simultáneas asignen la misma cantidad
            # patrimonial durante la distribución de un grupo importado.
            self.env.cr.execute(
                'SELECT id FROM cun_asset_registry WHERE id = %s FOR UPDATE',
                (registry.id,),
            )
            registry.invalidate_recordset([
                'quantity', 'custody_state', 'employee_id', 'location_id',
                'assignment_line_id',
            ])
            if (registry.company_id != self.company_id
                    or registry.product_id != self.product_id
                    or registry.custody_state not in ('available', 'returned')
                    or (registry.initial_import_line_id and not registry.inventory_reconciled)
                    or registry.location_id != self.assignment_id.source_location_id
                    or (registry.lot_id and registry.lot_id != self.lot_id)
                    or self.product_id.uom_id.compare(registry.quantity, self.quantity) < 0):
                raise ValidationError(_(
                    'El registro patrimonial no coincide con el bien, ubicación o cantidad disponible.'
                ))
            if registry.assignment_line_id and not registry.assignment_line_id.return_case_id and registry.assignment_line_id.assignment_id.state in (
                'awaiting_signature', 'assigned', 'return_requested', 'return_transfer',
                'return_signature',
            ):
                raise ValidationError(_('El registro ya tiene una custodia vigente.'))
            if self.product_id.uom_id.compare(registry.quantity, self.quantity) > 0:
                # La fuente permanece como saldo disponible y la unidad derivada
                # hereda la referencia patrimonial por relación, no duplicando
                # el código único ni la referencia de carga.
                derived = Registry.create({
                    'company_id': self.company_id.id,
                    'product_id': self.product_id.id,
                    'quantity': self.quantity,
                    'lot_id': self.lot_id.id or False,
                    'origin_registry_id': registry.id,
                    'location_id': self.assignment_id.custody_location_id.id,
                    'custody_state': 'assigned',
                    'employee_id': self.assignment_id.employee_id.id,
                    'warehouse_custodian_id': self.warehouse_custodian_id.id,
                    'assignment_type': self.assignment_id.assignment_type,
                    'environment_id': self.assignment_id.environment_id.id or False,
                    'custody_start': fields.Date.context_today(self),
                    'physical_state': registry.physical_state,
                    'inventory_reconciled': True,
                    'purchase_order_id': registry.purchase_order_id.id or self.purchase_order_id.id or False,
                    'account_asset_id': registry.sudo().account_asset_id.id or False,
                    'assignment_line_id': self.id,
                    'notes': registry.notes,
                })
                registry.write({'quantity': registry.quantity - self.quantity})
                registry = derived
        if not registry:
            # Sin identificación individual y sin fuente clara: registrar lo
            # efectivamente entregado, pero nunca duplicar stock.
            registry = Registry.create({
                'company_id': self.company_id.id,
                'product_id': self.product_id.id,
                'quantity': self.quantity,
                'lot_id': self.lot_id.id or False,
                'patrimonial_code': self.patrimonial_code,
                'location_id': self.assignment_id.custody_location_id.id,
                'custody_state': 'assigned',
                'employee_id': self.assignment_id.employee_id.id,
                    'warehouse_custodian_id': self.warehouse_custodian_id.id,
                    'assignment_type': self.assignment_id.assignment_type,
                    'environment_id': self.assignment_id.environment_id.id or False,
                'custody_start': fields.Date.context_today(self),
                'account_asset_id': self.sudo().account_asset_id.id or False,
                'purchase_order_id': self.purchase_order_id.id or False,
                'assignment_line_id': self.id,
                'inventory_reconciled': True,
            })
        self.sudo().write({'registry_id': registry.id})
        return registry

    def _clear_equipment(self):
        self.ensure_one()
        if self.equipment_id and self.equipment_id.employee_id == self.assignment_id.employee_id:
            self.equipment_id.sudo().write({'employee_id': False})
        if self.registry_id:
            self.registry_id.sudo().mark_returned(self.assignment_id._return_destination())
            condition = self.return_received_condition or self.assignment_id.return_condition
            if condition:
                self.registry_id.sudo().write({'physical_state': condition})


class MaintenanceEquipment(models.Model):
    _inherit = 'maintenance.equipment'

    cun_custody_lot_id = fields.Many2one('stock.lot', string='Serie en inventario CUN', readonly=True,
                                         copy=False, index=True)
    cun_custody_quantity = fields.Float(
        string='Cantidad bajo custodia CUN', readonly=True, copy=False, default=1.0,
    )

    def write(self, vals):
        # Evita que arrastrar tarjetas en el kanban nativo de Mantenimiento altere
        # una custodia firmada sin solicitud/devolución CUN.
        protected = {
            'employee_id', 'serial_no', 'cun_custody_lot_id', 'cun_custody_quantity',
        }
        if not self.env.su and protected.intersection(vals):
            for equipment in self:
                active = self.env['cun.asset.assignment.line'].sudo().search([
                    ('equipment_id', '=', equipment.id),
                    ('assignment_id.state', 'in',
                     ('assigned', 'return_requested', 'return_transfer', 'return_signature')),
                ], limit=1)
                if active:
                    raise ValidationError(_(
                        'Este equipo tiene custodia CUN activa. La reasignación y la devolución '
                        'se hacen desde Custodia de Activos CUN, no desde la edición directa de Equipo.'
                    ))
        return super().write(vals)

class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    cun_custody_count = fields.Integer(string='Custodias CUN', compute='_compute_cun_custody_count')

    def _compute_cun_custody_count(self):
        assignments = self.env['cun.asset.assignment'].sudo()
        for employee in self:
            employee.cun_custody_count = assignments.search_count([
                ('employee_id', '=', employee.id), ('state', '=', 'assigned'),
                ('company_id', '=', employee.company_id.id),
            ])

    def action_cun_custody_assignments(self):
        self.ensure_one()
        # La ficha Empleados la consulta RRHH; el acceso real a las solicitudes sigue con sus ACL/reglas.
        return {
            'type': 'ir.actions.act_window', 'name': _('Custodia CUN'),
            'res_model': 'cun.asset.assignment', 'view_mode': 'list,form',
            'domain': [('employee_id', '=', self.id), ('return_parent_id', '=', False)],
            'context': {'default_company_id': self.company_id.id},
        }
