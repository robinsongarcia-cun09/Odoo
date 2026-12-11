"""Independent OC dispatch and invoice/payment indicators for CUN requisitions.

These do NOT replace the existing purchase and accounting workflow states.
"""
from odoo import api, fields, models


class CunRequisitionOcDashboard(models.Model):
    _inherit = 'approval.request'

    cun_oc_dispatch_state = fields.Selection([
        ('none', 'Sin OC'),
        ('ready', 'OC listas para envío'),
        ('partial', 'OC parcialmente enviadas'),
        ('sent', 'OC enviadas'),
    ], string='Envío de OC', compute='_compute_cun_oc_dashboard', compute_sudo=True)
    cun_oc_sent_count = fields.Integer(string='OC enviadas', compute='_compute_cun_oc_dashboard', compute_sudo=True)
    cun_oc_dispatch_total = fields.Integer(string='OC activas', compute='_compute_cun_oc_dashboard', compute_sudo=True)
    cun_bill_registered_count = fields.Integer(string='Facturas registradas', compute='_compute_cun_oc_dashboard', compute_sudo=True)
    cun_bill_paid_count = fields.Integer(string='Facturas pagadas', compute='_compute_cun_oc_dashboard', compute_sudo=True)
    cun_bill_status = fields.Selection([
        ('none', 'Sin facturas'),
        ('draft', 'Facturas en borrador'),
        ('partial', 'Facturación parcial'),
        ('invoiced', 'Facturas contabilizadas'),
        ('paying', 'Pagos parciales / en proceso'),
        ('paid', 'Facturas pagadas'),
        ('credited', 'Facturación revertida con nota crédito'),
    ], string='Estado de facturas de compra', compute='_compute_cun_oc_dashboard', compute_sudo=True)
    cun_bill_posted_count = fields.Integer(string='Facturas contabilizadas', compute='_compute_cun_oc_dashboard', compute_sudo=True)
    cun_bill_pending_count = fields.Integer(string='Facturas pendientes de pago', compute='_compute_cun_oc_dashboard', compute_sudo=True)
    cun_bill_total_count = fields.Integer(string='Facturas de origen', compute='_compute_cun_oc_dashboard', compute_sudo=True)
    cun_bill_partial_count = fields.Integer(string='Facturas con pago parcial', compute='_compute_cun_oc_dashboard', compute_sudo=True)
    cun_vendor_credit_note_count = fields.Integer(string='Notas crédito de proveedores', compute='_compute_cun_oc_dashboard', compute_sudo=True)
    cun_bill_document_label = fields.Char(string='Resumen facturas y notas crédito', compute='_compute_cun_oc_dashboard', compute_sudo=True)
    cun_oc_dispatch_label = fields.Char(string='Texto resumen OC', compute='_compute_cun_oc_dashboard', compute_sudo=True)
    cun_bill_status_label = fields.Char(string='Texto resumen facturas', compute='_compute_cun_oc_dashboard', compute_sudo=True)
    cun_payment_status_label = fields.Char(string='Texto resumen pagos', compute='_compute_cun_oc_dashboard', compute_sudo=True)

    def _cun_get_vendor_documents(self):
        """Obtener facturas de las OC y sus notas crédito, sin alterar contabilidad.

        Odoo vincula directamente la factura a purchase.order.invoice_ids.
        Una NC creada mediante *Revertir* puede NO conservar esa relación;
        entonces se recupera desde account.move.reversal_move_ids.
        """
        self.ensure_one()
        orders = self.cun_purchase_order_ids.filtered(lambda po: po.state != 'cancel')
        direct = orders.mapped('invoice_ids').filtered(lambda move: move.state != 'cancel')
        bills = direct.filtered(lambda move: move.move_type == 'in_invoice')
        refunds = direct.filtered(lambda move: move.move_type == 'in_refund')
        refunds |= bills.mapped('reversal_move_ids').filtered(
            lambda move: move.move_type == 'in_refund' and move.state != 'cancel'
        )
        return orders, bills, refunds

    def _cun_get_fully_credited_bills(self, bills, refunds):
        """No confundir conciliación de factura+NC con desembolso real.

        Solo se considera completamente revertida la factura cuando las notas
        crédito contabilizadas, vinculadas mediante reversed_entry_id, cubren
        todo su importe en la misma moneda. Una NC en borrador no revierte el
        importe aún. Una NC parcial deja el resto de la factura vigente.
        """
        totals_by_bill = {}
        bill_ids = set(bills.ids)
        for credit in refunds:
            original = credit.reversed_entry_id
            if (credit.state != 'posted' or not original or original.id not in bill_ids
                    or credit.currency_id != original.currency_id):
                continue
            totals_by_bill[original.id] = totals_by_bill.get(original.id, 0.0) + abs(credit.amount_total)
        return bills.filtered(
            lambda bill: bill.state == 'posted'
            and bill.id in totals_by_bill
            and (totals_by_bill[bill.id] >= abs(bill.amount_total)
                 or bill.currency_id.is_zero(abs(bill.amount_total) - totals_by_bill[bill.id]))
        )

    @api.depends(
        'cun_purchase_order_ids.state',
        'cun_purchase_order_ids.cun_po_sent_at',
        'cun_purchase_order_ids.invoice_status',
        'cun_purchase_order_ids.cun_billing_state',
        'cun_purchase_order_ids.invoice_ids.state',
        'cun_purchase_order_ids.invoice_ids.payment_state',
        'cun_purchase_order_ids.invoice_ids.reversal_move_ids.state',
        'cun_purchase_order_ids.invoice_ids.reversal_move_ids.amount_total',
        'cun_purchase_order_ids.invoice_ids.reversal_move_ids.reversed_entry_id',
    )
    def _compute_cun_oc_dashboard(self):
        for request in self:
            orders, bills, refunds = request._cun_get_vendor_documents()
            sent = orders.filtered(lambda po: bool(po.cun_po_sent_at))
            credited = request._cun_get_fully_credited_bills(bills, refunds)
            effective_bills = bills - credited
            posted = effective_bills.filtered(lambda bill: bill.state == 'posted')
            paid = posted.filtered(lambda bill: bill.payment_state == 'paid')

            request.cun_oc_dispatch_total = len(orders)
            request.cun_oc_sent_count = len(sent)
            # Cantidad de facturas históricas: una factura revertida sigue
            # existiendo y se debe poder consultar junto con su nota crédito.
            request.cun_bill_registered_count = len(bills)
            request.cun_bill_total_count = len(bills)
            request.cun_vendor_credit_note_count = len(refunds)
            request.cun_bill_paid_count = len(paid)
            request.cun_bill_partial_count = len(posted.filtered(
                lambda bill: bill.payment_state in ('partial', 'in_payment')))
            request.cun_bill_posted_count = len(bills.filtered(lambda bill: bill.state == 'posted'))
            request.cun_bill_pending_count = len(effective_bills.filtered(
                lambda bill: bill.state != 'posted' or bill.payment_state != 'paid'))
            request.cun_bill_document_label = (
                ('%s nota%s crédito' % (len(refunds), 's' if len(refunds) != 1 else ''))
                if refunds else 'recibidas'
            )

            if not orders:
                request.cun_oc_dispatch_label = 'Sin OC'
            elif len(sent) == len(orders):
                request.cun_oc_dispatch_label = 'OC enviadas'
            elif sent:
                request.cun_oc_dispatch_label = 'OC parcialmente enviadas'
            else:
                request.cun_oc_dispatch_label = 'OC listas para envío'

            if not bills:
                request.cun_bill_status = 'none'
                request.cun_bill_status_label = 'Sin facturas'
                request.cun_payment_status_label = 'Sin pagos registrados'
            elif not effective_bills and credited:
                request.cun_bill_status = 'credited'
                request.cun_bill_status_label = 'Factura revertida por nota crédito'
                request.cun_payment_status_label = 'Compensada por nota crédito'
            elif not posted:
                request.cun_bill_status = 'draft'
                request.cun_bill_status_label = 'Facturas en borrador'
                request.cun_payment_status_label = 'Pendientes de contabilizar'
            elif (len(posted) == len(effective_bills) == len(bills)
                  and all(bill.payment_state == 'paid' for bill in posted)
                  and all(po.cun_billing_state == 'invoiced' for po in orders.filtered(
                      lambda po: po.state in ('purchase', 'done')))):
                request.cun_bill_status = 'paid'
                request.cun_bill_status_label = 'Facturas contabilizadas'
                request.cun_payment_status_label = 'Facturas pagadas'
            elif paid or any(bill.payment_state in ('partial', 'in_payment') for bill in posted):
                request.cun_bill_status = 'paying'
                request.cun_bill_status_label = 'Facturas contabilizadas'
                request.cun_payment_status_label = 'Pagos parciales / en proceso'
            elif len(posted) < len(effective_bills) or len(effective_bills) < len(orders):
                request.cun_bill_status = 'partial'
                request.cun_bill_status_label = 'Facturación parcial'
                request.cun_payment_status_label = 'Pendientes de contabilizar / pagar'
            else:
                request.cun_bill_status = 'invoiced'
                request.cun_bill_status_label = 'Facturas contabilizadas'
                request.cun_payment_status_label = 'Pendientes de pago'

            if refunds and request.cun_bill_status != 'credited':
                request.cun_bill_status_label = 'Facturación con notas crédito'
                if not paid:
                    request.cun_payment_status_label = 'Revisar notas crédito / pagos'

            request.cun_oc_dispatch_state = (
                'none' if not orders else 'sent' if len(sent) == len(orders)
                else 'partial' if sent else 'ready'
            )

    def _cun_vendor_document_action(self, documents, title):
        self.ensure_one()
        list_view = self.env.ref(
            'cun_erp_provider_management.cun_requisition_vendor_document_list',
            raise_if_not_found=False,
        )
        search_view = self.env.ref(
            'cun_erp_provider_management.cun_requisition_vendor_document_search',
            raise_if_not_found=False,
        )
        return {
            'type': 'ir.actions.act_window',
            'name': title,
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'views': [(list_view.id if list_view else False, 'list'), (False, 'form')],
            'search_view_id': search_view.id if search_view else False,
            'domain': [('id', 'in', documents.ids)],
            'context': {
                'create': False,
                'search_default_cun_supplier_group': 1,
            },
        }

    def action_cun_open_related_vendor_bills(self):
        self.ensure_one()
        _orders, invoices, credit_notes = self._cun_get_vendor_documents()
        return self._cun_vendor_document_action(
            invoices | credit_notes, 'Facturas y notas crédito de compra CUN'
        )

    def action_cun_open_paid_vendor_bills(self):
        self.ensure_one()
        _orders, bills, refunds = self._cun_get_vendor_documents()
        credited = self._cun_get_fully_credited_bills(bills, refunds)
        paid = (bills - credited).filtered(
            lambda bill: bill.state == 'posted' and bill.payment_state == 'paid'
        )
        return self._cun_vendor_document_action(paid, 'Facturas de compra pagadas CUN')


class CunOrderDispatchBadge(models.Model):
    _inherit = 'purchase.order'

    cun_po_dispatch_badge = fields.Selection([
        ('ready', 'Lista para envío'),
        ('sent', 'OC enviada'),
        ('cancel', 'Cancelada'),
        ('blocked', 'Sin confirmar'),
    ], string='Envío CUN', compute='_compute_cun_po_dispatch_badge')

    @api.depends('state', 'cun_po_sent_at')
    def _compute_cun_po_dispatch_badge(self):
        for order in self:
            order.cun_po_dispatch_badge = (
                'cancel' if order.state == 'cancel' else
                'sent' if order.cun_po_sent_at else
                'ready' if order.state in ('purchase', 'done') else 'blocked'
            )
