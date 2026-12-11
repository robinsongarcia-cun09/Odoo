"""Explicit recovery for cancelled vendor receipts; delegates to native purchase_stock.

Does not reopen cancelled stock pickings or touch completed pickings, return moves,
quantities received, valuation entries, purchase contracts, final acts or S3.
"""
from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools.float_utils import float_compare


class CunPurchaseOrderReceiptRecovery(models.Model):
    _inherit = 'purchase.order'

    cun_can_regenerate_receipt = fields.Boolean(
        string='Puede crear nueva recepción CUN',
        compute='_compute_cun_can_regenerate_receipt',
    )

    @api.depends('state', 'cun_requisition_id', 'cun_po_sent_at',
                 'picking_ids.state', 'picking_ids.picking_type_code',
                 'picking_ids.return_id', 'picking_ids.move_ids.to_refund',
                 'order_line.product_qty', 'order_line.qty_received')
    def _compute_cun_can_regenerate_receipt(self):
        for order in self:
            cancelled = order.picking_ids.filtered(
                lambda picking: picking.picking_type_code == 'incoming'
                and picking.state == 'cancel' and not picking.return_id)
            returned = order.picking_ids.filtered(
                lambda picking: picking.state == 'done' and picking.return_id
                and picking.location_dest_id.usage == 'supplier'
                and picking.move_ids.filtered(lambda move: move.to_refund))
            # Use only the actual purchase reception type. A return or
            # another kind of transfer must not hide the recovery action.
            open_receipts = order.picking_ids.filtered(
                lambda picking: picking.picking_type_code == 'incoming'
                and picking.location_dest_id.usage != 'supplier'
                and picking.state not in ('done', 'cancel'))
            pending = any(
                line.product_id.type == 'consu' and not line.display_type
                and float_compare(line.product_qty, line.qty_received,
                                  precision_rounding=line.product_uom_id.rounding or 0.01) > 0
                for line in order.order_line)
            order.cun_can_regenerate_receipt = bool(
                order.cun_requisition_id and order.state == 'purchase'
                and order.cun_po_sent_at and (cancelled or returned)
                and not open_receipts and pending)

    def action_cun_regenerate_receipt(self):
        self.ensure_one()
        if not self.env.user.has_group('stock.group_stock_user'):
            raise UserError(_('Solo usuarios autorizados de Inventario pueden recuperar recepciones CUN.'))
        self._cun_require_ready_for_receipt()  # Respeta OC enviada y Acta Inicial
        if not self.cun_can_regenerate_receipt:
            raise UserError(_('No hay una devolución validada o una recepción cancelada '
                              'con cantidades pendientes; o ya existe otra recepción abierta.'))
        # P00091 and other already validated returns predate this fix.
        # Bring their survey cycle into sync on the first explicit re-receipt.
        if not self.cun_supplier_eval_return_reset_at:
            old_returns = self.picking_ids.filtered(
                lambda p: p.state == 'done' and p.return_id
                and p.location_dest_id.usage == 'supplier'
                and p.move_ids.filtered(lambda m: m.to_refund))
            if old_returns:
                self._cun_reset_after_full_supplier_return(old_returns.sorted('date_done')[-1])
        old_ids = set(self.picking_ids.ids)
        # In Odoo 19, _get_qty_procurement() subtracts return moves carrying
        # to_refund. The native method therefore generates ONLY the net demand
        # still pending on the original purchase lines (including replacements).
        self._create_picking()
        self.invalidate_recordset(['picking_ids', 'incoming_picking_count'])
        created = self.picking_ids.filtered(lambda rec: rec.id not in old_ids
                         and rec.picking_type_code == 'incoming' and rec.state != 'cancel')
        if not created:
            raise UserError(_('Odoo no generó movimientos pendientes para esta orden. '
                              'Revise las cantidades de la OC y sus recepciones previas.'))
        picking = created[0]
        self.message_post(body=_('Nueva recepción %(new)s creada desde la OC con '
                                 'el mecanismo nativo de Inventario, para mercancía '
                                 'devuelta o una recepción anterior cancelada. '
                                 'Se conservaron todos los movimientos anteriores.')
                          % {'new': picking.display_name}, subtype_xmlid='mail.mt_note')
        return {'type': 'ir.actions.act_window', 'name': _('Recepción CUN recuperada'),
                'res_model': 'stock.picking', 'view_mode': 'form',
                'res_id': picking.id, 'target': 'current'}
