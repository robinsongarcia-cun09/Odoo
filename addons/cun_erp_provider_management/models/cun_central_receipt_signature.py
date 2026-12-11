"""Obligatory signed evidence for native CUN vendor receipts."""
from markupsafe import Markup, escape

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools import float_compare

class CunStockMoveSerialStatus(models.Model):
    """Indicator per native Inventory line; serial entry remains native to Odoo."""
    _inherit = 'stock.move'

    cun_serial_status = fields.Selection([
        ('not_required', 'No requerido'),
        ('missing', 'REQUERIDO'),
        ('complete', 'Completo'),
    ], string='Estado de serial', compute='_compute_cun_serial_status',
       help='En recepciones CUN, abra Detalles y registre el lote o un serial '
            'por unidad recibida, según el seguimiento del producto.')

    cun_serial_display = fields.Char(
        string='Números de serie/lote', compute='_compute_cun_serial_display',
        help='Muestra etiquetas ordenadas a partir de lot_id o lot_name, '
             'incluso antes de finalizar la recepción. El indicador REQUERIDO '
             'se presenta por separado en la misma celda.')

    @api.depends(
        'state', 'quantity', 'product_id.tracking', 'picking_id',
        'picking_id.picking_type_id.code', 'picking_id.cun_central_receipt_required',
        'purchase_line_id.order_id.cun_requisition_id',
        'move_line_ids.quantity', 'move_line_ids.lot_id', 'move_line_ids.lot_name',
    )
    def _compute_cun_serial_status(self):
        for move in self:
            status = 'not_required'
            if (move.picking_id and move.picking_id.cun_central_receipt_required
                    and move.state != 'cancel'
                    and move.product_id.tracking in ('serial', 'lot')):
                rounding = move.product_uom.rounding or 0.01
                if float_compare(move.quantity, 0, precision_rounding=rounding) > 0:
                    covered = 0.0
                    covered_serial_names = set()
                    for line in move.move_line_ids:
                        if float_compare(line.quantity, 0, precision_rounding=rounding) <= 0:
                            continue
                        lot_name = (line.lot_id.name or line.lot_name or '').strip()
                        if not lot_name:
                            continue
                        if move.product_id.tracking == 'serial':
                            # One distinct serial per received unit; do not count
                            # a duplicated serial twice even if the native detail
                            # contains more than one line with the same name.
                            if (float_compare(line.quantity, 1, precision_rounding=rounding) > 0
                                    or lot_name in covered_serial_names):
                                continue
                            covered_serial_names.add(lot_name)
                        covered += line.quantity
                    status = ('complete' if float_compare(covered, move.quantity,
                                precision_rounding=rounding) >= 0 else (
                                    'not_required' if move.state == 'done' else 'missing'))
            move.cun_serial_status = status

    @api.depends(
        'cun_serial_status', 'quantity', 'move_line_ids.quantity',
        'move_line_ids.lot_id', 'move_line_ids.lot_id.name',
        'move_line_ids.lot_name',
    )
    def _compute_cun_serial_display(self):
        for move in self:
            # A new incoming lot is often held in stock.move.line.lot_name
            # until Inventory validates the picking. stock.move.lot_ids only
            # includes an existing lot_id and therefore misses this case.
            names = set()
            for line in move.move_line_ids:
                if line.quantity > 0:
                    name = (line.lot_id.name or line.lot_name or '').strip()
                    if name:
                        names.add(name)
            # One tag per real serial/lot; stable ordering after save/reload.
            move.cun_serial_display = '\n'.join(sorted(names, key=str.casefold))


class CunCentralReceiptSignature(models.Model):
    _inherit = 'stock.picking'

    cun_has_service_receipt_overview = fields.Boolean(
        string='La OC incluye servicios CUN',
        compute='_compute_cun_service_receipt_overview', compute_sudo=True,
    )
    cun_service_receipt_overview = fields.Html(
        string='Servicios recibidos de esta OC', readonly=True,
        compute='_compute_cun_service_receipt_overview', compute_sudo=True,
        sanitize=True,
        help='Resumen informativo. Las recepciones físicas permanecen en Inventario; '
             'los servicios conservan sus constancias CUN independientes.',
    )

    @api.depends('picking_type_id.code', 'move_ids.purchase_line_id.order_id',
                 'move_ids.purchase_line_id.order_id.cun_service_movement_ids.operation',
                 'move_ids.purchase_line_id.order_id.cun_service_movement_ids.signed_at',
                 'move_ids.purchase_line_id.order_id.cun_service_movement_ids.line_ids.quantity',
                 'move_ids.purchase_line_id.order_id.cun_service_receipt_ids.state',
                 'move_ids.purchase_line_id.order_id.order_line.product_qty')
    def _compute_cun_service_receipt_overview(self):
        """Read-only services on a *native* goods picking; no inventory writes.

        Odoo deliberately has no stock picking for services. We display their
        signed CUN ledger here without inventing stock moves or changing
        qty_received, billing, S3 evidence, or permissions on documents.
        """
        for picking in self:
            picking.cun_has_service_receipt_overview = False
            picking.cun_service_receipt_overview = False
            if picking.picking_type_id.code != 'incoming':
                continue
            orders = picking.move_ids.purchase_line_id.order_id.filtered(
                'cun_requisition_id')
            orders = orders.filtered(lambda order: bool(order._cun_service_receipt_lines()))
            if not orders:
                continue
            picking.cun_has_service_receipt_overview = True
            fragments = []
            for order in orders:
                fragments.append('<h5 class="mt-2">OC {}</h5>'.format(escape(order.name)))
                fragments.append(
                    '<table class="table table-sm table-striped">'
                    '<thead><tr><th>Servicio</th><th>Solicitado</th>'
                    '<th>Recibido CUN</th><th>Pendiente</th></tr></thead><tbody>')
                for line in order._cun_service_receipt_lines():
                    requested = line.product_qty or 0.0
                    accepted = order._cun_service_accepted_quantity(line)
                    remaining = max(0.0, requested - accepted)
                    def formatted(qty):
                        return ('%.2f' % qty).replace('.', ',')
                    fragments.append('<tr><td>{}</td><td>{} {}</td><td>{} {}</td>'
                                     '<td>{} {}</td></tr>'.format(
                        escape(line.product_id.display_name), formatted(requested),
                        escape(line.product_uom_id.name or ''), formatted(accepted),
                        escape(line.product_uom_id.name or ''), formatted(remaining),
                        escape(line.product_uom_id.name or '')))
                fragments.append('</tbody></table>')
                movements = order.cun_service_movement_ids.sudo().sorted('id', reverse=True)
                legacy = order.cun_service_receipt_ids.sudo().filtered(
                    lambda r: r.state == 'signed')
                if not movements and not legacy:
                    fragments.append('<p class="text-muted small">'
                                     'No hay constancias firmadas de servicios.</p>')
                    continue
                fragments.append('<h6>Constancias registradas</h6>'
                                 '<table class="table table-sm"><thead><tr>'
                                 '<th>Referencia</th><th>Movimiento</th>'
                                 '<th>Cantidad</th><th>Registrado</th></tr></thead><tbody>')
                operations = {'receive': 'Recibido firmado', 'return': 'Devolución',
                              'revalidate': 'Confirmación documental'}
                for movement in movements:
                    quantity = ', '.join('%s: %s' % (
                        item.purchase_line_id.product_id.display_name,
                        ('%.2f' % item.quantity).replace('.', ','))
                        for item in movement.line_ids)
                    date = (fields.Datetime.context_timestamp(picking, movement.signed_at)
                            .strftime('%d/%m/%Y %H:%M') if movement.signed_at else '—')
                    fragments.append('<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>'.format(
                        escape(movement.name), operations.get(movement.operation, 'Movimiento'),
                        escape(quantity or '—'), date))
                for receipt in legacy:
                    quantity = ', '.join('%s: %s' % (
                        item.purchase_line_id.product_id.display_name,
                        ('%.2f' % item.qty_ordered).replace('.', ','))
                        for item in receipt.line_ids)
                    fragments.append('<tr><td>{}</td><td>Recibido histórico firmado</td>'
                                     '<td>{}</td><td>—</td></tr>'.format(
                        escape(receipt.display_name), escape(quantity or '—')))
                fragments.append('</tbody></table>')
            picking.cun_service_receipt_overview = Markup(''.join(fragments))

    cun_central_receipt_required = fields.Boolean(string='Firma central CUN requerida', compute='_compute_cun_central_receipt_required')
    cun_central_receiver_signature = fields.Binary(string='Firma del receptor', attachment=True, copy=False)
    cun_central_receiver_name = fields.Char(string='Nombre de quien recibe', readonly=True, copy=False)
    cun_central_receiver_document = fields.Char(string='Documento firmante', readonly=True, copy=False)
    cun_central_receiver_position = fields.Char(string='Cargo firmante', readonly=True, copy=False)
    cun_central_receiver_user_id = fields.Many2one('res.users', string='Recibido por', readonly=True, copy=False)
    cun_central_received_at = fields.Datetime(string='Fecha de firma', readonly=True, copy=False)
    cun_central_receipt_observations = fields.Text(string='Observaciones de recepción CUN', copy=False)
    cun_can_offer_replacement_receipt = fields.Boolean(
        string='Puede recibir nuevamente desde este movimiento CUN',
        compute='_compute_cun_can_offer_replacement_receipt')

    @api.depends('state', 'return_id', 'move_ids.purchase_line_id.order_id',
                 'move_ids.purchase_line_id.order_id.cun_can_regenerate_receipt')
    def _compute_cun_can_offer_replacement_receipt(self):
        for picking in self:
            original = picking.return_id if (
                picking.state == 'done' and picking.return_id
                and picking.location_dest_id.usage == 'supplier') else picking
            qualifying = (
                picking.state == 'cancel' and picking.cun_central_receipt_required
                or picking.state == 'done' and picking.return_id
                and picking.location_dest_id.usage == 'supplier')
            order = original.move_ids.mapped('purchase_line_id.order_id').filtered(
                'cun_requisition_id') if qualifying else self.env['purchase.order']
            picking.cun_can_offer_replacement_receipt = bool(
                len(order) == 1 and order.cun_can_regenerate_receipt)

    cun_missing_serials = fields.Boolean(
        string='Faltan números de serie',
        compute='_compute_cun_missing_serials',
        help='Indica si hay unidades con seguimiento por número de serie pendientes de identificar.'
    )

    def _cun_missing_serial_product_names(self):
        """Identify CUN serial-tracked items that cannot yet be validated.

        Do not enforce tracking on untracked goods, services, returns, or
        stock operations outside the CUN requisition workflow. For serial
        tracking require one serial per unit; for lot tracking require the lot
        covering the received quantity.
        Native Inventory remains responsible for creating lots and moving stock.
        """
        self.ensure_one()
        if (not self.cun_central_receipt_required
                or self.state in ('done', 'cancel')):
            return []
        missing = [move.product_id.display_name for move in self.move_ids
                   if move.cun_serial_status == 'missing']
        return sorted(set(missing))

    @api.depends(
        'state', 'picking_type_id.code', 'move_ids.quantity',
        'move_ids.product_id.tracking', 'move_ids.move_line_ids.quantity',
        'move_ids.move_line_ids.lot_id', 'move_ids.move_line_ids.lot_name',
    )
    def _compute_cun_missing_serials(self):
        for picking in self:
            picking.cun_missing_serials = bool(picking._cun_missing_serial_product_names())

    def _cun_require_serials_for_receipt(self):
        for picking in self:
            missing = picking._cun_missing_serial_product_names()
            if missing:
                raise UserError(_(
                    'No puede validar la recepción %s. Número de serie o lote obligatorio '
                    'para los productos: %s. En Operaciones, pulse Detalles '
                    'y registre el número de lote o un serial por unidad, '
                    'según el seguimiento del producto.'
                ) % (picking.display_name, ', '.join(missing)))

    @api.depends('picking_type_id.code', 'move_ids.purchase_line_id.order_id.cun_requisition_id')
    def _compute_cun_central_receipt_required(self):
        for picking in self:
            picking.cun_central_receipt_required = (
                picking.picking_type_id.code == 'incoming'
                and any(move.purchase_line_id.order_id.cun_requisition_id for move in picking.move_ids)
            )

    def _cun_verify_signed_central_receipt(self):
        for picking in self:
            if not picking.cun_central_receipt_required or picking.state in ('done','cancel'):
                continue
            if not picking.cun_central_receiver_signature:
                raise UserError(_('Antes de validar la recepción %s, el responsable del almacén central debe dibujar su firma en la pestaña Recepción CUN.') % picking.display_name)
            if not self.env.user.has_group('stock.group_stock_user'):
                raise UserError(_('Solo un usuario autorizado de Inventario puede validar recepciones CUN.'))
            if not picking.cun_central_receiver_user_id:
                picking.write({'cun_central_receiver_user_id': self.env.user.id, 'cun_central_received_at': fields.Datetime.now()})

    def button_validate(self):
        # Validate the required serials before requesting/storing the CUN signature.
        self._cun_require_serials_for_receipt()
        for picking in self:
            if (
                picking.cun_central_receipt_required
                and picking.state not in ('done', 'cancel')
                and not picking.cun_central_receiver_signature
            ):
                if len(self) != 1:
                    raise UserError(_(
                        'Valide las recepciones CUN una a una para registrar la firma individual.'
                    ))
                if not picking.return_id:
                    for order in picking.move_ids.mapped('purchase_line_id.order_id').filtered('cun_requisition_id'):
                        order._cun_require_ready_for_receipt()
                # Existing native picking is preserved. The wizard merely asks
                # for the signature before returning to Inventory's action.
                return {
                    'name': _('Firmar recepción CUN'),
                    'type': 'ir.actions.act_window',
                    'res_model': 'cun.receipt.signature.wizard',
                    'view_mode': 'form', 'target': 'new',
                    'view_id': self.env.ref(
                        'cun_erp_provider_management.view_cun_receipt_signature_wizard_form'
                    ).id,
                    'context': {'default_picking_id': picking.id},
                }
        self._cun_verify_signed_central_receipt()
        return super().button_validate()

    def action_cun_generate_new_receipt(self):
        """Open a new native receipt from a cancelled receipt or completed return."""
        self.ensure_one()
        if not self.cun_can_offer_replacement_receipt:
            raise UserError(_('No hay cantidades pendientes para recibir nuevamente.'))
        original = self.return_id if self.return_id else self
        orders = original.move_ids.mapped('purchase_line_id.order_id').filtered(
            'cun_requisition_id')
        if len(orders) != 1:
            raise UserError(_('No se identificó una única OC CUN para esta operación.'))
        return orders.action_cun_regenerate_receipt()

    def _action_done(self):
        # Covers native backorder/immediate-transfer paths too.
        self._cun_require_serials_for_receipt()
        self._cun_verify_signed_central_receipt()
        result = super()._action_done()
        for picking in self:
            if picking.state != 'done' or not picking.cun_central_receipt_required:
                continue
            if not picking.cun_central_received_at:
                picking.write({'cun_central_received_at': fields.Datetime.now()})
            orders = picking.move_ids.mapped('purchase_line_id.order_id').filtered('cun_requisition_id')
            for order in orders:
                order.order_line.invalidate_recordset(['qty_received'])
                order.invalidate_recordset(['cun_stock_receipt_complete'])
                if picking.cun_central_receiver_user_id != self.env.user:
                    # A subsequent user may complete a native backorder wizard.
                    # Never sign an Act under somebody else's user identity.
                    continue
                order._cun_sign_final_act_on_acceptance(
                    picking.cun_central_receiver_signature,
                    name=picking.cun_central_receiver_name,
                    document=picking.cun_central_receiver_document,
                    position=picking.cun_central_receiver_position,
                )
        return result
