from odoo import api, fields, models


class StockPickingCunRequisition(models.Model):
    _inherit = "stock.picking"

    def _cun_linked_requisitions(self):
        # Supplier returns and exchange receipts may not have purchase_id set,
        # although their moves still belong to the original purchase lines.
        orders = (
            self.mapped("purchase_id")
            | self.mapped("return_id.purchase_id")
            | self.mapped("move_ids.purchase_line_id.order_id")
        ).filtered("cun_requisition_id")
        return orders.mapped("cun_requisition_id").sudo()

    def _action_done(self):
        requests = self._cun_linked_requisitions()
        result = super()._action_done()
        for request in requests:
            request._cun_sync_post_purchase_flow()
        return result

    def action_cancel(self):
        requests = self._cun_linked_requisitions()
        result = super().action_cancel()
        for request in requests:
            request._cun_sync_post_purchase_flow()
        return result


class AccountMoveCunRequisition(models.Model):
    _inherit = "account.move"

    cun_purchase_order_references = fields.Char(
        string="Referencia OC",
        compute="_compute_cun_purchase_order_references",
        readonly=True,
        help=(
            "Órdenes de compra asociadas a las líneas de esta factura. "
            "En notas crédito se consultan también las órdenes de la factura revertida."
        ),
    )

    @api.depends(
        "move_type",
        "invoice_line_ids.purchase_line_id.order_id.name",
        "reversed_entry_id",
        "reversed_entry_id.invoice_line_ids.purchase_line_id.order_id.name",
    )
    def _compute_cun_purchase_order_references(self):
        """Mostrar las OC reales sin alterar los movimientos contables.

        Una factura puede agrupar varias OC. Una nota crédito creada desde
        Revertir puede perder el vínculo purchase_line_id, por lo que se
        recupera desde la factura original usando reversed_entry_id.
        El campo no se almacena, de modo que también funciona con facturas
        y notas crédito históricas sin migraciones de datos.
        """
        for move in self:
            orders = move.invoice_line_ids.mapped("purchase_line_id.order_id")
            if move.move_type == "in_refund" and move.reversed_entry_id:
                orders |= move.reversed_entry_id.invoice_line_ids.mapped(
                    "purchase_line_id.order_id"
                )
            move.cun_purchase_order_references = ", ".join(
                sorted({name for name in orders.mapped("name") if name})
            ) or False

    def _cun_linked_requisitions(self):
        bills = self.filtered(lambda move: move.move_type == "in_invoice")
        orders = bills.invoice_line_ids.purchase_line_id.order_id.filtered(
            "cun_requisition_id"
        )
        return orders.mapped("cun_requisition_id").sudo()

    def action_post(self):
        # Covers draft bills linked to CUN POs even if they were created from
        # Accounting instead of the PO's Crear factura button. Refunds and
        # normal Odoo/non-contract supplier bills are deliberately excluded.
        contract_orders = self.filtered(
            lambda move: move.move_type == "in_invoice" and move.state == "draft"
        ).invoice_line_ids.purchase_line_id.order_id.filtered(
            lambda order: order.cun_requisition_id and order.cun_requisition_contract_required
        )
        for order in contract_orders:
            order._cun_require_signed_final_act_before_invoice()
        requests = self._cun_linked_requisitions()
        result = super().action_post()
        for request in requests:
            request._cun_sync_post_purchase_flow()
        return result

    def button_draft(self):
        requests = self._cun_linked_requisitions()
        result = super().button_draft()
        for request in requests:
            request._cun_sync_post_purchase_flow()
        return result

    def button_cancel(self):
        requests = self._cun_linked_requisitions()
        result = super().button_cancel()
        for request in requests:
            request._cun_sync_post_purchase_flow()
        return result


class AccountPartialReconcileCunRequisition(models.Model):
    _inherit = "account.partial.reconcile"

    def _cun_vendor_bills_from_partials(self):
        moves = (
            self.mapped("debit_move_id.move_id")
            | self.mapped("credit_move_id.move_id")
        )
        return moves.filtered(lambda move: move.move_type == "in_invoice")

    @api.model_create_multi
    def create(self, vals_list):
        partials = super().create(vals_list)
        bills = partials._cun_vendor_bills_from_partials()
        # Reading the stored payment fields after the reconciliation forces any
        # pending dependency recomputation before mirroring the CPE milestone.
        if bills:
            bills.invalidate_recordset(["payment_state", "amount_residual"])
            for request in bills._cun_linked_requisitions():
                request._cun_sync_post_purchase_flow()
        return partials

    def unlink(self):
        bills = self._cun_vendor_bills_from_partials()
        result = super().unlink()
        if bills:
            bills.invalidate_recordset(["payment_state", "amount_residual"])
            for request in bills._cun_linked_requisitions():
                request._cun_sync_post_purchase_flow()
        return result
