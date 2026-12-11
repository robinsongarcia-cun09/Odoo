"""Read-only compatibility for obsolete CUN buttons in stored v71 views.

Odoo validates existing inherited ir.ui.view records while loading the new XML.
This module purposely does NOT expose replacement/return buttons in any XML.
Its false computed flags keep stale buttons hidden until their views are updated.
RPC calls to old actions are rejected explicitly without any stock changes.
"""

from odoo import _, fields, models
from odoo.exceptions import UserError


class PurchaseOrderLegacyCunButtons(models.Model):
    _inherit = "purchase.order"

    cun_has_done_stock_receipts = fields.Boolean(
        string="Compatibilidad CUN: recepciones antiguas",
        compute="_compute_cun_legacy_buttons_hidden", readonly=True,
    )
    cun_has_cun_supplier_returns = fields.Boolean(
        string="Compatibilidad CUN: devoluciones antiguas",
        compute="_compute_cun_legacy_buttons_hidden", readonly=True,
    )

    def _compute_cun_legacy_buttons_hidden(self):
        for order in self:
            order.cun_has_done_stock_receipts = False
            order.cun_has_cun_supplier_returns = False

    def action_cun_open_returnable_receipts(self):
        raise UserError(_(
            "El acceso anterior de CUN fue retirado. "
            "Abra la recepcion de Inventario y utilice la devolucion nativa de Odoo."
        ))

    def action_cun_receive_replacement(self):
        raise UserError(_(
            "El acceso anterior de reemplazo CUN fue retirado. "
            "Utilice las recepciones y devoluciones nativas de Inventario."
        ))


class StockPickingLegacyCunButton(models.Model):
    _inherit = "stock.picking"

    cun_is_supplier_return_for_cun = fields.Boolean(
        string="Compatibilidad CUN: devolucion antigua",
        compute="_compute_cun_legacy_return_button_hidden", readonly=True,
    )

    def _compute_cun_legacy_return_button_hidden(self):
        for picking in self:
            picking.cun_is_supplier_return_for_cun = False

    def action_cun_create_replacement_receipt(self):
        raise UserError(_(
            "Esta accion de reemplazo CUN fue retirada. "
            "Utilice exclusivamente las operaciones nativas de Inventario."
        ))
