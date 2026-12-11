"""Recepción física de una devolución desde la entrega original."""
from collections import defaultdict
from odoo import api, fields, models, Command, _
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare

MANAGER = 'cun_erp_asset_assignment.group_cun_asset_manager'
ADMIN = 'cun_erp_asset_assignment.group_cun_asset_admin'
CONDITIONS = [('good','Bueno'),('fair','Regular'),('damaged','Dañado')]


class CunAssetReturnReceiveWizard(models.TransientModel):
    _name = 'cun.asset.return.receive.wizard'
    _description = 'Recibir equipos devueltos'

    assignment_id = fields.Many2one('cun.asset.assignment', required=True, readonly=True, string='Operación interna')
    original_id = fields.Many2one('cun.asset.assignment', compute='_compute_original', string='Asignación', readonly=True, help='Asignación original a la que pertenecen los equipos devueltos.')
    item_ids = fields.One2many('cun.asset.return.receive.item', 'wizard_id', string='Equipos recibidos', help='Verifique cada equipo y su serie. Si está en estado regular o dañado, registre la novedad correspondiente.')
    company_id = fields.Many2one(related='assignment_id.company_id', readonly=True)
    receiving_warehouse_id = fields.Many2one('stock.warehouse', string='Sede de recepción', required=True, help='Sede donde Almacén recibe físicamente los equipos. El sistema registra el retorno en sus existencias.')
    receiving_location_id = fields.Many2one('stock.location', string='Ubicación de recepción', compute='_compute_receiving_location', help='Ubicación interna de existencias determinada automáticamente para la sede.')
    route_locked = fields.Boolean(compute='_compute_receiving_location')

    @api.depends('assignment_id','assignment_id.state','assignment_id.return_picking_id','receiving_warehouse_id')
    def _compute_receiving_location(self):
        for wiz in self:
            case = wiz.assignment_id
            wiz.route_locked = bool(case and case.state != 'return_requested' or (case and case.initial_load and not case.delivery_picking_id))
            wiz.receiving_location_id = False
            if case and wiz.receiving_warehouse_id:
                if wiz.route_locked:
                    wiz.receiving_location_id = case._return_destination()
                elif wiz.receiving_warehouse_id.company_id == case.company_id:
                    wiz.receiving_location_id = case._return_destination_for_warehouse(wiz.receiving_warehouse_id)

    confirmed = fields.Boolean(string='Recepción física verificada', help='Marque únicamente después de recibir los equipos y comprobar sus números de serie y estado físico.')

    @api.depends('assignment_id','assignment_id.return_parent_id')
    def _compute_original(self):
        for wiz in self:
            wiz.original_id = wiz.assignment_id.return_parent_id or wiz.assignment_id

    @api.model
    def _check_case(self, case):
        if not case or not (self.env.user.has_group(MANAGER) or self.env.user.has_group(ADMIN)):
            raise AccessError(_('Solo Almacén puede confirmar la recepción de una devolución.'))
        case.check_access('write')
        (case.return_parent_id or case).check_access('read')
        case._require_state('return_requested','return_transfer')

    @api.model
    def _inspection_commands(self, case):
        return [Command.create({
            'assignment_line_id': line.id,
            'condition': line.return_received_condition or case.return_condition or 'good',
            'note': line.return_received_note,
        }) for line in case.line_ids]

    @api.model
    def _open_for_case(self, case):
        self._check_case(case)
        case.line_ids.check_access('read')
        if not case.line_ids:
            raise UserError(_('Esta devolución no tiene equipos para recibir. Revise la asignación original.'))
        return self.create({
            'assignment_id': case.id,
            'receiving_warehouse_id': (case.return_warehouse_id or case.warehouse_id).id,
            'item_ids': self._inspection_commands(case),
            'confirmed': False,
        })

    @api.model
    def default_get(self, names):
        vals = super().default_get(names)
        case = self.env['cun.asset.assignment'].browse(vals.get('assignment_id') or self.env.context.get('default_assignment_id')).exists()
        if case and 'receiving_warehouse_id' in names:
            vals.setdefault('receiving_warehouse_id', (case.return_warehouse_id or case.warehouse_id).id)
        if case and 'item_ids' in names:
            self._check_case(case)
            case.line_ids.check_access('read')
            vals['item_ids'] = self._inspection_commands(case)
        return vals

    def _validate_native_return(self, case):
        """Only validate full, exact native reservations, never alter quants or substitute lots."""
        picking = case.return_picking_id
        if not picking or picking.state == 'cancel':
            raise UserError(_('No hay un traslado de devolución vigente. Almacén debe revisar las reservas de los equipos.'))
        if picking.state != 'done':
            if picking.cun_asset_assignment_id != case or picking.location_id != case._return_source() or picking.location_dest_id != case._return_destination():
                raise UserError(_('El traslado no corresponde a los equipos y ubicaciones de esta devolución.'))
            expected, actual = defaultdict(float), defaultdict(float)
            for line in case.line_ids:
                expected[(line.product_id.id, line.lot_id.id or False)] += line.quantity
            if picking.move_ids and any(move.state != 'assigned' for move in picking.move_ids):
                picking.action_assign()
            if not picking.move_ids or any(move.state != 'assigned' for move in picking.move_ids):
                raise UserError(_('No se pudieron reservar todos los equipos devueltos. Revise las existencias y series con Almacén.'))
            for ml in picking.move_line_ids.filtered(lambda m:m.quantity > 0):
                if ml.location_id != case._return_source() or ml.location_dest_id != case._return_destination():
                    raise UserError(_('Las ubicaciones del traslado no corresponden a la devolución.'))
                # Normalizar cantidades a la unidad del producto.
                actual[(ml.product_id.id, ml.lot_id.id or False)] += ml.product_uom_id._compute_quantity(ml.quantity, ml.product_id.uom_id)
            if set(expected) != set(actual) or any(float_compare(actual[key], qty, precision_rounding=self.env['product.product'].browse(key[0]).uom_id.rounding) != 0 for key,qty in expected.items()):
                raise UserError(_('Las series o cantidades reservadas no coinciden con los equipos devueltos. Revise el traslado.'))
            picking.move_ids.write({'picked':True})
            picking.button_validate()
            picking.invalidate_recordset(['state'])
            if picking.state != 'done':
                raise UserError(_('Inventario no pudo validar la devolución completa. No se registró una recepción parcial del traslado. Revise las reservas.'))
        case._verify_transfer(picking)
        if any(ml.location_dest_id != case._return_destination() for ml in picking.move_line_ids if ml.quantity > 0):
            raise UserError(_('El retorno físico registrado no corresponde a la ubicación de origen.'))

    def action_confirm(self):
        self.ensure_one()
        self.check_access('write')
        case = self.assignment_id
        self._check_case(case)
        # Bloquear primero entrega original, después operación, en orden de IDs.
        ids = sorted((case | case.return_parent_id).ids)
        self.env.cr.execute('SELECT id FROM cun_asset_assignment WHERE id = ANY(%s) ORDER BY id FOR UPDATE', (ids,))
        case.invalidate_recordset(['state','line_ids','return_picking_id','return_condition'])
        self._check_case(case)
        if not self.confirmed:
            raise UserError(_('Confirme que recibió físicamente los equipos.'))
        lines = self.item_ids.assignment_line_id
        lines.check_access('read')
        if set(lines.ids) != set(case.line_ids.ids) or len(self.item_ids) != len(lines) or not lines:
            raise UserError(_('La lista no coincide con los equipos de esta devolución. Vuelva a abrirla.'))
        if case.return_parent_id and any(line.origin_line_id.assignment_id != case.return_parent_id or line.origin_line_id.return_case_id != case for line in lines):
            raise UserError(_('La devolución no está vinculada a las líneas originales correctas.'))
        rank = {'good':0,'fair':1,'damaged':2}
        for item in self.item_ids:
            if item.condition not in rank or (item.condition != 'good' and not (item.note or '').strip()):
                raise UserError(_('Indique una novedad para cada equipo regular o dañado.'))
        for item in self.item_ids:
            item.assignment_line_id.sudo().write({'return_received_condition':item.condition,'return_received_note':(item.note or '').strip()})
        # El estado global se conserva por compatibilidad; cada serie usa su estado propio.
        case.sudo().write({'return_condition':max(self.item_ids.mapped('condition'), key=rank.get)})
        warehouse = self.receiving_warehouse_id
        if not warehouse or warehouse.company_id != case.company_id or not warehouse.active:
            raise UserError(_('Seleccione una sede de recepción activa de la misma compañía.'))
        if case.state != 'return_requested' or (case.initial_load and not case.delivery_picking_id):
            if warehouse != (case.return_warehouse_id or case.warehouse_id):
                raise UserError(_('La sede de recepción ya está fijada para esta operación.'))
        else:
            case.sudo().write({'return_warehouse_id':warehouse.id})
        if case.state == 'return_requested':
            case.action_prepare_return()
        if case.state == 'return_transfer':
            if case.return_picking_id.state == 'cancel':
                case.action_retry_cancelled_return()
            if case.return_no_move:
                case.write({'return_physical_note':_('Recepción física confirmada por %s; la serie ya consta en la ubicación de recepción.') % self.env.user.name})
            else:
                self._validate_native_return(case)
            case.action_confirm_return()
        case._require_state('return_signature')
        summary = case._return_inspection_summary()
        case._audit_note('Recepción física de devolución', [('Verificado por',self.env.user.name),('Sede de recepción',(case.return_warehouse_id or case.warehouse_id).name),('Ubicación de recepción',case._return_destination().display_name),('Inspección por equipo',summary)])
        if case.return_parent_id:
            case.return_parent_id._audit_note('Equipos recibidos en devolución', [('Verificado por',self.env.user.name),('Sede de recepción',(case.return_warehouse_id or case.warehouse_id).name),('Ubicación de recepción',case._return_destination().display_name),('Inspección por equipo',summary),('Siguiente paso','Firmar acta de devolución')])
        return {'type':'ir.actions.act_window_close'}


class CunAssetReturnReceiveItem(models.TransientModel):
    _name = 'cun.asset.return.receive.item'
    _description = 'Estado físico de equipo devuelto'

    wizard_id = fields.Many2one('cun.asset.return.receive.wizard', required=True, ondelete='cascade')
    assignment_line_id = fields.Many2one('cun.asset.assignment.line', string='Equipo de la devolución', required=True, readonly=True)
    product_id = fields.Many2one(related='assignment_line_id.product_id', readonly=True, compute_sudo=False)
    lot_id = fields.Many2one(related='assignment_line_id.lot_id', readonly=True, compute_sudo=False)
    quantity = fields.Float(related='assignment_line_id.quantity', readonly=True, compute_sudo=False)
    condition = fields.Selection(CONDITIONS, required=True, default='good', string='Estado recibido', help='Bueno: sin novedades obligatorias. Regular o Dañado: debe registrar la novedad.')
    note = fields.Text(string='Novedad', help='Describa desgaste, daño u otra novedad del equipo. Se conserva en el historial y el acta de devolución.')

    @api.constrains('wizard_id','assignment_line_id')
    def _check_line(self):
        for item in self:
            item.assignment_line_id.check_access('read')
            if item.assignment_line_id.assignment_id != item.wizard_id.assignment_id:
                raise AccessError(_('El equipo no pertenece a esta devolución.'))
