import logging
import re

from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.float_utils import float_compare


_logger = logging.getLogger(__name__)


_CUN_PURCHASE_LOCK_STATES = (
    "rfq_created",
    "purchase_order",
    "oc_cancelled_reaward",
    "receipt_partial",
    "receipt_completed",
    "vendor_bill_draft",
    "vendor_bill_posted",
    "payment_in_process",
    "payment_partial",
    "paid",
)


class ApprovalRequestPurchaseCun(models.Model):
    _inherit = "approval.request"

    cun_purchase_order_ids = fields.One2many(
        "purchase.order",
        "cun_requisition_id",
        string="Órdenes de compra CUN",
        readonly=True,
        copy=False,
    )
    cun_purchase_order_count = fields.Integer(
        string="OC",
        compute="_compute_cun_purchase_order_tracking",
    )
    cun_active_purchase_order_id = fields.Many2one(
        "purchase.order",
        string="Orden de compra actual",
        compute="_compute_cun_purchase_order_tracking",
    )
    cun_has_only_cancelled_purchase_orders = fields.Boolean(
        string="Solo tiene OC canceladas",
        compute="_compute_cun_can_recover_cancelled_purchase_order",
        compute_sudo=True,
    )
    cun_can_recover_cancelled_purchase_order = fields.Boolean(
        string="Puede preparar nueva OC por cancelación",
        compute="_compute_cun_can_recover_cancelled_purchase_order",
        compute_sudo=True,
    )
    cun_purchase_operational_step = fields.Selection(
        [
            ("confirm", "Confirmar OC"),
            ("send_po", "Pendiente de envío"),
            ("acts", "Actas contractuales"),
            ("receipt", "Recepción pendiente"),
            ("invoice", "Factura pendiente"),
            ("bill_draft", "Factura en borrador"),
            ("bill_cancelled", "Factura cancelada"),
            ("completed", "Completado"),
            ("cancel", "Cancelada"),
        ],
        string="Etapa OC",
        compute="_compute_cun_purchase_operational_step",
    )

    @api.depends(
        "cun_purchase_order_ids.state",
        "cun_purchase_order_ids.cun_po_sent_at",
        "cun_purchase_order_ids.order_line.qty_received",
        "cun_purchase_order_ids.order_line.product_id.type",
        "cun_purchase_order_ids.cun_requires_stock_receipt",
        "cun_purchase_order_ids.cun_stock_receipt_complete",
        "cun_purchase_order_ids.cun_has_service_lines",
        "cun_purchase_order_ids.cun_service_receipt_signed",
        "cun_purchase_order_ids.invoice_status",
        "cun_purchase_order_ids.cun_billing_state",
        "cun_purchase_order_ids.cun_act_ids.state",
        "cun_purchase_order_ids.cun_require_initial_act",
        "cun_purchase_order_ids.cun_require_final_act",
    )
    def _compute_cun_purchase_operational_step(self):
        for request in self:
            active = request.cun_active_purchase_order_id
            request.cun_purchase_operational_step = (
                active.cun_operational_step if active else False
            )

    # IMPORTANT: do not expose a direct One2many to provider applications here.
    # Most CPE users (requesters, approvers, quoters, validators) intentionally
    # do not have ACLs on cun.erp.provider.application. Reading a One2many from
    # the CPE form would therefore break the requisition flow with AccessError.
    # The provider shortcut is only an operational exception for users who
    # actually hold the Provider Approver role while the CPE is waiting for
    # provider onboarding.
    cun_provider_application_count = fields.Integer(
        string="Solicitudes de proveedor",
        compute="_compute_cun_provider_application_count",
        compute_sudo=True,
    )

    def _compute_cun_provider_application_count(self):
        """Count only applications explicitly born from each CPE.

        The computation runs with sudo so ordinary requesters never need ACLs on
        ``cun.erp.provider.application`` just to open a requisition.  Unlike the
        original waiting-only shortcut, the count is preserved after approval or
        rejection so the onboarding history remains reachable from the CPE.
        """
        for request in self:
            request.cun_provider_application_count = 0

        candidates = self.filtered("cun_is_cpe_request")
        if not candidates:
            return

        applications = self.env["cun.erp.provider.application"].sudo().search(
            [("cun_adjudication_request_id", "in", candidates.ids)]
        )
        counts = {}
        for application in applications:
            request_id = application.cun_adjudication_request_id.id
            if request_id:
                counts[request_id] = counts.get(request_id, 0) + 1
        for request in candidates:
            request.cun_provider_application_count = counts.get(request.id, 0)

    def _cun_check_provider_shortcut_access(self):
        self.ensure_one()
        user = self.env.user
        if not (
            user.has_group(
                "cun_erp_provider_management.group_cun_integral_flow_manager"
            )
            or user.has_group("cun_erp_provider_management.group_cun_erp_provider_approver")
            or user.has_group("base.group_system")
        ):
            raise AccessError(
                _("Solo un Aprobador de proveedores CUN puede consultar el registro del proveedor desde la Requisición.")
            )
        return True

    def _cun_open_provider_application_action(self, applications):
        self.ensure_one()
        applications = applications.sudo()
        action = self.env.ref(
            "cun_erp_provider_management.cun_erp_provider_application_action"
        ).sudo().read()[0]
        action["domain"] = [("id", "in", applications.ids)]
        action["context"] = {"create": False}
        if len(applications) == 1:
            action.update({
                "view_mode": "form",
                "views": [(False, "form")],
                "res_id": applications.id,
            })
        return action

    def action_cun_open_provider_applications(self):
        """Open the real CUN-PROV record born from this requisition.

        This is intentionally a UI shortcut, not a parallel approval flow.  ACLs
        of the provider application still apply to the user who opens the form.
        """
        self.ensure_one()
        self._cun_check_provider_shortcut_access()

        applications = self.env["cun.erp.provider.application"].sudo().search(
            [("cun_adjudication_request_id", "=", self.id)],
            order="id desc",
        )
        if not applications:
            raise UserError(_("Esta Requisición todavía no tiene una solicitud de proveedor vinculada."))
        return self._cun_open_provider_application_action(applications)

    def _cun_find_winner_provider_application(self):
        """Find the approved CUN-PROV history for an already-approved winner.

        Internal/existing winners do not create a new onboarding.  We therefore
        resolve their existing approved provider application first by the explicit
        ``approved_partner_id`` and only fall back to normalized VAT for legacy or
        migrated records.
        """
        self.ensure_one()
        partner = self.cun_winner_partner_id.sudo()
        if not partner:
            return self.env["cun.erp.provider.application"]

        Application = self.env["cun.erp.provider.application"].sudo()
        application = Application.search(
            [
                ("state", "=", "approved"),
                ("approved_partner_id", "=", partner.id),
                ("company_id", "=", self.company_id.id),
            ],
            order="id desc",
            limit=1,
        )
        if application:
            return application

        normalized_vat = "".join((partner.vat or "").replace(".", "").split()).upper()
        if not normalized_vat:
            return application
        candidates = Application.search(
            [
                ("state", "=", "approved"),
                ("company_id", "=", self.company_id.id),
                ("vat", "!=", False),
            ],
            order="id desc",
        )
        return candidates.filtered(
            lambda candidate: "".join(
                (candidate.vat or "").replace(".", "").split()
            ).upper() == normalized_vat
        )[:1]

    def action_cun_open_winner_provider_record(self):
        """Open the existing provider registry for an internal CUN winner."""
        self.ensure_one()
        self._cun_check_provider_shortcut_access()

        partner = self.cun_winner_partner_id
        if not partner:
            raise UserError(_("La Requisición todavía no tiene un proveedor ganador CUN vinculado."))

        application = self._cun_find_winner_provider_application()
        if application:
            return self._cun_open_provider_application_action(application)

        # Some migrated/historical approved suppliers may predate CUN-PROV. In
        # that case keep the shortcut useful by opening the standard Odoo vendor.
        return {
            "type": "ir.actions.act_window",
            "name": _("Proveedor CUN"),
            "res_model": "res.partner",
            "res_id": partner.id,
            "view_mode": "form",
            "target": "current",
        }

    @api.depends("cun_purchase_order_ids", "cun_purchase_order_ids.state")
    def _compute_cun_purchase_order_tracking(self):
        """Track linked purchase orders without depending on user record rules.

        Some historical CPEs were left in a post-OC state after the related OC
        was cancelled by an administrator.  Reading the One2many through the
        current user's environment can hide/carry a stale relation and makes the
        recovery button disappear.  Resolve the authoritative relation directly
        from purchase.order with sudo so the CPE always knows whether an active
        document still exists.
        """
        PurchaseOrder = self.env["purchase.order"].sudo()
        for request in self:
            if not request.id:
                request.cun_purchase_order_count = 0
                request.cun_active_purchase_order_id = False
                continue
            orders = PurchaseOrder.search(
                [("cun_requisition_id", "=", request.id)],
                order="id desc",
            )
            request.cun_purchase_order_count = len(orders)
            active = orders.filtered(lambda order: order.state != "cancel")
            request.cun_active_purchase_order_id = active[:1]

    def _compute_cun_can_recover_cancelled_purchase_order(self):
        """Expose recovery only when every linked OC is cancelled and safe.

        This also repairs historical CPEs cancelled before the automatic return
        rule existed. A cancelled OC with a completed receipt or an active
        vendor bill must never silently restart the purchasing cycle.
        """
        for request in self:
            request.cun_has_only_cancelled_purchase_orders = False
            request.cun_can_recover_cancelled_purchase_order = False
            if not request.cun_is_cpe_request:
                continue
            orders = self.env["purchase.order"].sudo().search(
                [("cun_requisition_id", "=", request.id)],
                order="id desc",
            )
            if not orders or orders.filtered(lambda order: order.state != "cancel"):
                continue
            cancelled = orders.filtered(lambda order: order.state == "cancel")
            if not cancelled:
                continue
            request.cun_has_only_cancelled_purchase_orders = True
            safe = True
            for order in cancelled:
                receipts, bills = order._cun_get_cancel_reissue_blockers()
                if receipts or bills or order._cun_has_signed_service_history():
                    safe = False
                    break
            request.cun_can_recover_cancelled_purchase_order = safe

    def _cun_validate_reopen_after_po_cancel(self):
        self.ensure_one()
        self._cun_check_can_generate_rfq()
        orders = self.env["purchase.order"].sudo().search(
            [("cun_requisition_id", "=", self.id)], order="id desc"
        )
        active = orders.filtered(lambda order: order.state != "cancel")
        if active:
            raise UserError(
                _("La Requisición todavía tiene una Orden activa: %s.")
                % ", ".join(active.mapped("name"))
            )
        if not orders:
            raise UserError(_("La Requisición no tiene Órdenes canceladas para reabrir."))

        blockers = []
        for order in orders:
            receipts, bills = order._cun_get_cancel_reissue_blockers()
            if receipts:
                blockers.append(
                    _("%s → recepción(es) completada(s): %s")
                    % (order.name, ", ".join(receipts.mapped("name")))
                )
            if bills:
                blockers.append(
                    _("%s → factura(s) activa(s): %s")
                    % (order.name, ", ".join(bills.mapped("display_name")))
                )
            if order._cun_has_signed_service_history():
                blockers.append(_("%s → recibidos/devoluciones de servicio CUN firmados") % order.name)
        if blockers:
            raise UserError(
                _(
                    "No se puede reabrir la adjudicación mientras existan movimientos "
                    "logísticos o contables vigentes. Reviértalos primero:\n- %s"
                ) % "\n- ".join(blockers)
            )
        if not self.cun_quotation_vendor_ids:
            raise UserError(_("La Requisición no tiene proveedores de cotización para reabrir."))
        return orders

    def action_cun_reopen_after_po_cancel(self):
        """Ask explicitly which suppliers must be reopened after a cancelled PO."""
        self.ensure_one()
        self._cun_validate_reopen_after_po_cancel()
        return {
            "type": "ir.actions.act_window",
            "name": _("Reabrir adjudicación selectivamente"),
            "res_model": "cun.requisition.quotation.reopen.wizard",
            "view_mode": "form",
            "view_id": self.env.ref(
                "cun_erp_provider_management.view_cun_requisition_quotation_reopen_wizard_form"
            ).id,
            "target": "new",
            "context": {
                **self.env.context,
                "default_request_id": self.id,
                "default_reopen_mode": "after_po_cancel",
            },
        }

    def action_cun_recover_cancelled_purchase_order(self):
        """Compatibility alias kept for older views/bookmarks."""
        return self.action_cun_reopen_after_po_cancel()

    def _cun_get_linked_purchase_orders(self):
        """Include the explicit CUN relation while preserving legacy discovery."""
        self.ensure_one()
        orders = super()._cun_get_linked_purchase_orders()
        return orders | self.cun_purchase_order_ids.sudo()

    def _cun_check_can_generate_rfq(self):
        self.ensure_one()
        user = self.env.user
        allowed = bool(
            user.has_group(
                "cun_erp_provider_management.group_cun_integral_flow_manager"
            )
            or user.has_group("base.group_system")
            or user.has_group("purchase.group_purchase_manager")
            or (
                self.cun_quoting_user_id == user
                and user.has_group(
                    "cun_erp_provider_management.group_cun_requisition_quoting_user"
                )
            )
        )
        if not allowed:
            raise AccessError(
                _(
                    "Solo el Cotizador CUN asignado o un Gerente de Compras "
                    "puede preparar la Orden de compra para esta Requisición."
                )
            )
        return True

    def _cun_validate_before_rfq(self):
        self.ensure_one()

        if not self.cun_is_cpe_request:
            raise UserError(
                _("La preparación de la Orden de compra solo aplica a Requisiciones de compras CUN.")
            )
        if self.request_status != "approved":
            raise UserError(_("La Requisición debe estar completamente aprobada."))
        if self.cun_procurement_state != "ready_for_rfq":
            raise UserError(
                _("La Requisición debe estar en estado 'Lista para compra'.")
            )
        if self.cun_adjudication_state != "approved":
            raise UserError(_("La adjudicación debe estar aprobada antes de preparar la Orden de compra."))
        if not self.cun_quoting_user_id:
            raise UserError(_("La Requisición no tiene Cotizador CUN asignado."))

        partner = self.cun_winner_partner_id
        if not partner:
            raise ValidationError(_("No existe un proveedor ganador CUN vinculado."))
        if not partner.cun_is_operational_supplier:
            raise ValidationError(
                _(
                    "El proveedor ganador debe estar activo en el maestro nativo "
                    "de proveedores de Odoo."
                )
            )
        if partner.company_id and partner.company_id != self.company_id:
            raise ValidationError(
                _("El proveedor ganador pertenece a una compañía diferente.")
            )

        winner = self.cun_proposed_winner_invitation_id
        if not winner or winner.proposal_state != "winner":
            raise ValidationError(
                _("La adjudicación no conserva una propuesta ganadora válida.")
            )
        if winner.partner_id and winner.partner_id != partner:
            raise ValidationError(
                _("El proveedor ganador de la propuesta no coincide con el proveedor adjudicado.")
            )

        if not self.product_line_ids:
            raise ValidationError(_("La Requisición no tiene líneas para preparar la Orden de compra."))
        if self.cun_total_approved_budget <= 0:
            raise ValidationError(_("El presupuesto aprobado debe ser mayor que cero."))
        if self.cun_adjudication_total_amount <= 0:
            raise ValidationError(_("El total adjudicado debe ser mayor que cero."))
        if self.cun_adjudication_total_amount > self.cun_total_approved_budget:
            raise ValidationError(
                _("El total adjudicado supera el presupuesto aprobado de la Requisición.")
            )

        for index, line in enumerate(self.product_line_ids, start=1):
            if not line.product_id:
                raise ValidationError(
                    _("La línea %s no tiene Producto/Servicio definido.") % index
                )
            if not line.product_id.purchase_ok:
                raise ValidationError(
                    _("El Producto/Servicio de la línea %s no está habilitado para Compras.")
                    % index
                )
            if not (line.description or "").strip():
                raise ValidationError(_("La línea %s no tiene descripción.") % index)
            if not line.quantity or line.quantity <= 0:
                raise ValidationError(
                    _("La línea %s debe tener una cantidad mayor que cero.") % index
                )
            if not line.product_uom_id:
                raise ValidationError(_("La línea %s no tiene unidad de medida.") % index)
            # Odoo 19 no usa `category_id` en uom.uom. Las UDM se organizan
            # por una jerarquía de referencia; `_has_common_reference` es la API
            # estándar para comprobar que ambas unidades pertenecen al mismo
            # árbol de conversión. Este control solo se ejecuta en el flujo CUN.
            if not line.product_uom_id._has_common_reference(line.product_id.uom_id):
                raise ValidationError(
                    _(
                        "La unidad de medida de la línea %s no es compatible con "
                        "la unidad del Producto/Servicio."
                    )
                    % index
                )
            if line.cun_awarded_price_unit <= 0:
                raise ValidationError(
                    _("La línea %s no tiene un precio unitario adjudicado válido.") % index
                )
            invalid_taxes = line.cun_awarded_tax_ids.filtered(
                lambda tax: (
                    tax.company_id != self.company_id
                    or tax.type_tax_use not in ("purchase", "none")
                )
            )
            if invalid_taxes:
                raise ValidationError(
                    _(
                        "La línea %(line)s contiene impuestos que no son válidos "
                        "para Compras o para la compañía de la Requisición: %(taxes)s"
                    )
                    % {
                        "line": index,
                        "taxes": ", ".join(invalid_taxes.mapped("display_name")),
                    }
                )

        active_orders = self._cun_get_linked_purchase_orders().filtered(
            lambda order: order.state != "cancel"
        )
        if active_orders:
            names = ", ".join(active_orders.mapped("name"))
            raise UserError(
                _("La Requisición ya tiene una Orden de compra activa o pendiente de confirmar: %s") % names
            )

        return partner

    def _cun_get_cop_currency(self):
        """Return the Colombian peso used by the CUN procurement flow only."""
        self.ensure_one()
        currency = self.env.ref("base.COP", raise_if_not_found=False)
        if not currency:
            currency = self.env["res.currency"].sudo().search(
                [("name", "=", "COP")], limit=1
            )
        if not currency:
            raise ValidationError(
                _(
                    "No se encontró la moneda COP en Odoo. Active/configure el "
                    "peso colombiano antes de preparar la Orden de compra CUN."
                )
            )
        return currency

    def _cun_prepare_purchase_order_line_vals(self, line, planned_date):
        self.ensure_one()
        taxes = line.cun_awarded_tax_ids.sudo()
        if taxes:
            taxes.cun_supplier_ensure_tax_groups()
        return {
            "product_id": line.product_id.id,
            "name": (line.description or line.product_id.display_name or "").strip(),
            "product_qty": line.quantity,
            "product_uom_id": line.product_uom_id.id,
            "price_unit": line.cun_awarded_price_unit,
            "tax_ids": [(6, 0, line.cun_awarded_tax_ids.ids)],
            # The awarded commercial data is authoritative. Supplying an
            # explicit planned date lets us bypass the standard supplier-price
            # recomputation while still satisfying the standard PO-line rules.
            "date_planned": planned_date,
        }

    def _cun_generate_rfq(self, automatic=False):
        self.ensure_one()
        if not automatic:
            self._cun_check_can_generate_rfq()

        partner = self._cun_validate_before_rfq()
        PurchaseOrder = self.env["purchase.order"].sudo()

        rfq_date = fields.Datetime.now()
        winner = self.cun_proposed_winner_invitation_id.sudo()
        delivery_days = max(0, winner.proposal_delivery_days or 0) if winner else 0
        planned_date = (
            fields.Datetime.add(rfq_date, days=delivery_days)
            if delivery_days else rfq_date
        )
        cop_currency = self._cun_get_cop_currency()
        order_vals = {
            "partner_id": partner.id,
            "company_id": self.company_id.id,
            # La contratación CUN se formaliza siempre en pesos colombianos.
            # Esto afecta únicamente RFQ/OC vinculadas a una Requisición CUN;
            # las compras estándar de Odoo conservan su comportamiento normal.
            "currency_id": cop_currency.id,
            "date_order": rfq_date,
            "origin": _("Requisición %s") % self.name,
            "cun_requisition_id": self.id,
            # 20.38: las Actas solo aplican cuando la regla contractual de la
            # requisición marca la OC como Contrato. Se activan al confirmar.
            "cun_require_initial_act": False,
            "cun_require_final_act": False,
            "user_id": self.cun_quoting_user_id.id,
            "payment_term_id": winner.proposal_payment_term_id.id if winner and winner.proposal_payment_term_id else False,
            "cun_awarded_delivery_days": delivery_days,
            "cun_awarded_delivery_location": self.cun_delivery_location_display or False,
            "order_line": [
                (0, 0, self._cun_prepare_purchase_order_line_vals(line, planned_date))
                for line in self.product_line_ids
            ],
        }

        rfq = PurchaseOrder.with_context(
            skip_uom_conversion=True,
            cun_po_line_system_write=True,
        ).create(order_vals)
        if rfq.state not in ("draft", "sent"):
            raise UserError(
                _("La Orden preparada se creó en un estado inesperado: %s") % rfq.state
            )
        if float_compare(
            rfq.amount_total,
            self.cun_adjudication_total_amount,
            precision_rounding=cop_currency.rounding,
        ) != 0:
            raise ValidationError(
                _(
                    "El total calculado de la Orden preparada (%(rfq)s) no coincide con el "
                    "total adjudicado (%(award)s). No se conservará la Orden preparada."
                )
                % {
                    "rfq": rfq.amount_total,
                    "award": self.cun_adjudication_total_amount,
                }
            )

        self.with_context(
            cun_skip_procurement_transition=True,
            cun_rfq_system_write=True,
        ).sudo().write({"cun_procurement_state": "rfq_created"})

        self._cun_complete_flow_activities(
            "purchase_retry",
            "purchase_reissue",
            feedback=_(
                "Actividad completada automáticamente: la Orden de compra fue preparada."
            ),
        )

        if self.cun_quoting_user_id:
            self._cun_schedule_flow_activity(
                "purchase_review",
                self.cun_quoting_user_id,
                _("Revisar y confirmar OC %s") % rfq.name,
                _(
                    "La Orden de compra fue preparada desde la Requisición %(request)s con el "
                    "proveedor y los valores adjudicados. Revísela y continúe con "
                    "el flujo estándar de Compras de Odoo."
                )
                % {"request": self.name},
            )

        self.message_post(
            body=Markup(
                "<div style='border-left:4px solid #17659b;padding:12px 16px;'>"
                "<p><strong>Orden de compra preparada{}.</strong></p>"
                "<p><strong>Documento:</strong> {}<br/>"
                "<strong>Proveedor:</strong> {}<br/>"
                "<strong>Origen:</strong> {}<br/>"
                "<strong>Total:</strong> {}</p>"
                "<p>La Requisición quedó bloqueada para cambios económicos y de "
                "adjudicación. La revisión y confirmación continúan mediante el "
                "flujo estándar de Compras de Odoo.</p>"
                "</div>"
            ).format(
                Markup(" automáticamente") if automatic else Markup(""),
                escape(rfq.name or ""),
                escape(partner.display_name or ""),
                escape(rfq.origin or ""),
                escape(str(rfq.amount_total)),
            ),
            subtype_xmlid="mail.mt_note",
        )
        rfq.message_post(
            body=Markup(
                "<p><strong>Orden preparada desde Requisición CUN.</strong></p>"
                "<p>Requisición: <strong>{}</strong>. Proveedor y líneas corresponden "
                "a la adjudicación aprobada.</p>"
            ).format(escape(self.name or "")),
            subtype_xmlid="mail.mt_note",
        )
        return rfq

    def _cun_auto_generate_rfq_if_ready(self):
        """Generate the initial RFQ without rolling back the business milestone.

        Adjudication approval or provider onboarding can be performed by users
        outside the purchasing role. RFQ creation therefore runs as a controlled
        system operation. A savepoint protects the already validated business
        transition; if RFQ creation fails, the requisition stays Ready for RFQ
        and the buyer receives a retry activity.
        """
        self.ensure_one()
        if self.cun_procurement_state != "ready_for_rfq":
            return self.env["purchase.order"]

        try:
            with self.env.cr.savepoint():
                return self._cun_generate_rfq(automatic=True)
        except Exception as error:  # noqa: BLE001 - business recovery must preserve readiness
            _logger.exception(
                "Automatic purchase order preparation failed for CUN requisition %s", self.name
            )
            self.message_post(
                body=Markup(
                    "<div style='border-left:4px solid #dc3545;padding:12px 16px;'>"
                    "<p><strong>No fue posible preparar automáticamente la Orden de compra.</strong></p>"
                    "<p>La Requisición permanece en <strong>Lista para compra</strong> "
                    "y no se creó una Orden de compra.</p>"
                    "<p><strong>Detalle técnico:</strong> {}</p>"
                    "</div>"
                ).format(escape(str(error))),
                subtype_xmlid="mail.mt_note",
            )
            if self.cun_quoting_user_id:
                self._cun_schedule_flow_activity(
                    "purchase_retry",
                    self.cun_quoting_user_id,
                    _("Reintentar preparación OC - %s") % self.name,
                    _(
                        "La preparación automática de la Orden falló. Revise la "
                        "Requisición y use la acción disponible para reintentar."
                    ),
                )
            return self.env["purchase.order"]

    def action_cun_generate_rfq(self):
        """Manual recovery/reissue for a Ready requisition.

        Normal first RFQ generation is automatic. This action is intentionally
        kept for a failed automatic generation or after a cancelled RFQ.
        """
        self.ensure_one()
        self._cun_generate_rfq(automatic=False)
        return {"type": "ir.actions.client", "tag": "reload"}


    def _cun_sync_post_purchase_flow(self):
        """Synchronize the CPE with receipt, vendor bill and payment milestones.

        The source documents remain standard Odoo documents.  The requisition
        only mirrors the most advanced real milestone so users can follow the
        complete CUN process from one place without duplicating accounting or
        inventory data.
        """
        for request in self.filtered("cun_is_cpe_request"):
            if request.cun_procurement_state == "cancelled":
                continue

            orders = request.cun_purchase_order_ids.sudo().filtered(
                lambda order: order.state in ("purchase", "done")
            ).sorted(key=lambda order: order.id, reverse=True)
            order = orders[:1]
            if not order:
                continue

            # Refresh the standard relations before evaluating the milestone.
            # This is especially important immediately after creating a vendor
            # bill or reconciling a payment in the same transaction.
            fields_to_invalidate = [
                field_name
                for field_name in ("invoice_ids", "invoice_status", "picking_ids")
                if field_name in order._fields
            ]
            if fields_to_invalidate:
                order.invalidate_recordset(fields_to_invalidate)

            new_state = "purchase_order"
            detail = {}

            invoices = order.invoice_ids.sudo().filtered(
                lambda move: move.move_type == "in_invoice" and move.state != "cancel"
            )
            if invoices:
                invoices.invalidate_recordset(["payment_state", "amount_residual", "state"])
                posted = invoices.filtered(lambda move: move.state == "posted")
                drafts = invoices.filtered(lambda move: move.state == "draft")
                currency = order.currency_id
                total_invoiced = sum(abs(move.amount_total) for move in invoices)
                residual = sum(abs(move.amount_residual) for move in posted)
                rounding = currency.rounding or 0.01

                fully_paid = bool(
                    posted
                    and not drafts
                    and order.invoice_status == "invoiced"
                    and all(move.payment_state == "paid" for move in posted)
                )
                has_partial_payment = bool(
                    posted
                    and (
                        any(move.payment_state == "partial" for move in posted)
                        or (
                            total_invoiced > rounding
                            and residual > rounding
                            and residual < (total_invoiced - rounding)
                        )
                        or (
                            any(move.payment_state == "paid" for move in posted)
                            and order.invoice_status != "invoiced"
                        )
                    )
                )
                has_payment_in_process = bool(
                    posted and any(move.payment_state == "in_payment" for move in posted)
                )

                if fully_paid:
                    new_state = "paid"
                elif has_partial_payment:
                    new_state = "payment_partial"
                elif has_payment_in_process:
                    new_state = "payment_in_process"
                elif posted:
                    new_state = "vendor_bill_posted"
                else:
                    new_state = "vendor_bill_draft"

                detail = {
                    "invoice_names": ", ".join(
                        (move.name if move.name and move.name != "/" else _("Borrador #%s") % move.id)
                        for move in invoices
                    ),
                    "total_invoiced": total_invoiced,
                    "residual": residual,
                    "currency": currency,
                }
            else:
                # El hito de Recepción CUN representa exclusivamente bienes que
                # pasan por Inventario. Los servicios no se fuerzan a stock.picking;
                # su facturación sigue la política estándar de Compras de Odoo.
                receipt_lines = order.order_line.filtered(
                    lambda line: not line.display_type
                    and not getattr(line, "is_downpayment", False)
                    and line.product_id
                    and line.product_id.type == "consu"
                    and float_compare(
                        line.product_qty or 0.0,
                        0.0,
                        precision_rounding=line.product_uom_id.rounding or 0.01,
                    ) > 0
                )
                any_received = any(
                    float_compare(
                        line.qty_received or 0.0,
                        0.0,
                        precision_rounding=line.product_uom_id.rounding or 0.01,
                    ) > 0
                    for line in receipt_lines
                )
                all_received = bool(receipt_lines) and all(
                    float_compare(
                        line.qty_received or 0.0,
                        line.product_qty or 0.0,
                        precision_rounding=line.product_uom_id.rounding or 0.01,
                    ) >= 0
                    for line in receipt_lines
                )

                receipts = self.env["stock.picking"]
                if "picking_ids" in order._fields:
                    receipts = order.picking_ids.sudo().filtered(
                        lambda picking: picking.picking_type_code == "incoming"
                        and not picking.return_id
                    )
                done_receipts = receipts.filtered(lambda picking: picking.state == "done")
                open_receipts = receipts.filtered(
                    lambda picking: picking.state not in ("done", "cancel")
                )

                if all_received:
                    new_state = "receipt_completed"
                elif any_received:
                    new_state = "receipt_partial"

                manual_received = order._cun_manual_receipt_lines().filtered(
                    lambda line: float_compare(
                        line.qty_received or 0.0,
                        0.0,
                        precision_rounding=line.product_uom_id.rounding or 0.01,
                    ) > 0
                )
                manual_label = ", ".join(
                    "%s (%s/%s %s)" % (
                        line.product_id.display_name or line.name,
                        line.qty_received,
                        line.product_qty,
                        line.product_uom_id.display_name or "",
                    )
                    for line in manual_received
                )
                detail = {
                    "done_receipts": ", ".join(done_receipts.mapped("name"))
                    or manual_label
                    or _("Cantidades recibidas registradas en la Orden"),
                    "open_receipts": ", ".join(open_receipts.mapped("name")),
                }

            # Receipts and bills can be processed in parallel. A partial
            # invoice does not close the outstanding delivery activity, and a
            # subsequent delivery can reopen a new invoicing activity even if
            # the requisition's financial milestone remains unchanged.
            if order.cun_po_sent_at and (
                not order.cun_requisition_contract_required
                or order.cun_initial_act_state == 'signed'
            ):
                if order.cun_requires_stock_receipt:
                    if order.cun_stock_receipt_complete:
                        request._cun_complete_flow_activities(
                            "purchase_receive",
                            feedback=_(
                                "Recepción de bienes completada para la Orden %s."
                            ) % order.name,
                        )
                    else:
                        receiving_user = order._cun_flow_coordinator_user()
                        request._cun_schedule_flow_activity(
                            "purchase_receive", receiving_user,
                            _("Recibir productos - %s") % order.name,
                            _(
                                "Quedan bienes pendientes de recibir o reponer. "
                                "Utilice las recepciones y devoluciones de Inventario."
                            ),
                        )
                if order.cun_ready_to_invoice and not order.cun_invoice_acts_blocked:
                    accounting_user = order._cun_group_flow_user(
                        "cun_erp_provider_management.group_cun_accounting_flow_user",
                        fallback_user=order._cun_flow_coordinator_user(),
                    )
                    request._cun_schedule_flow_activity(
                        "purchase_invoice", accounting_user,
                        _("Crear factura proveedor - %s") % order.name,
                        _(
                            "Hay cantidades aceptadas aún sin facturar. "
                            "Puede facturarlas sin esperar a recibir el resto de la Orden."
                        ),
                    )
                elif invoices:
                    request._cun_complete_flow_activities(
                        "purchase_invoice",
                        feedback=_(
                            "No quedan cantidades aceptadas pendientes de facturar en la Orden %s."
                        ) % order.name,
                    )

            previous_state = request.cun_procurement_state
            if previous_state == new_state:
                continue

            request.with_context(
                cun_skip_procurement_transition=True,
                cun_rfq_system_write=True,
            ).sudo().write({"cun_procurement_state": new_state})

            # Activity lifecycle is synchronized above, independently of the
            # single milestone badge stored on the requisition.

            if new_state == "receipt_partial":
                body = Markup(
                    "<div style='border-left:4px solid #f0ad4e;padding:12px 16px;'>"
                    "<p><strong>Recepción parcial registrada.</strong></p>"
                    "<p><strong>Orden:</strong> {}<br/>"
                    "<strong>Recepción(es) completada(s):</strong> {}<br/>"
                    "<strong>Pendiente(s):</strong> {}</p>"
                    "<p>Las entregas restantes siguen pendientes. Los bienes ya aceptados "
                    "pueden facturarse por separado desde la Orden de compra.</p>"
                    "</div>"
                ).format(
                    escape(order.name or ""),
                    escape(detail.get("done_receipts") or "-"),
                    escape(detail.get("open_receipts") or "-"),
                )
            elif new_state == "receipt_completed":
                body = Markup(
                    "<div style='border-left:4px solid #198754;padding:12px 16px;'>"
                    "<p><strong>Recepción completada.</strong></p>"
                    "<p><strong>Orden:</strong> {}<br/>"
                    "<strong>Recepción(es):</strong> {}</p>"
                    "<p>La compra queda disponible para continuar con la factura del proveedor.</p>"
                    "</div>"
                ).format(
                    escape(order.name or ""),
                    escape(detail.get("done_receipts") or "-"),
                )
            elif new_state == "vendor_bill_draft":
                body = Markup(
                    "<div style='border-left:4px solid #17659b;padding:12px 16px;'>"
                    "<p><strong>Factura de proveedor creada.</strong></p>"
                    "<p><strong>Orden:</strong> {}<br/>"
                    "<strong>Factura(s):</strong> {}<br/>"
                    "<strong>Total facturado:</strong> {}</p>"
                    "<p>La factura está en borrador y debe ser revisada/contabilizada en Contabilidad.</p>"
                    "</div>"
                ).format(
                    escape(order.name or ""),
                    escape(detail.get("invoice_names") or "-"),
                    escape(request._cun_format_money_for_message(detail.get("total_invoiced", 0.0))),
                )
            elif new_state == "vendor_bill_posted":
                body = Markup(
                    "<div style='border-left:4px solid #17659b;padding:12px 16px;'>"
                    "<p><strong>Factura de proveedor contabilizada.</strong></p>"
                    "<p><strong>Orden:</strong> {}<br/>"
                    "<strong>Factura(s):</strong> {}<br/>"
                    "<strong>Saldo pendiente:</strong> {}</p>"
                    "<p>La obligación queda pendiente de pago mediante el flujo estándar de Contabilidad de Odoo.</p>"
                    "</div>"
                ).format(
                    escape(order.name or ""),
                    escape(detail.get("invoice_names") or "-"),
                    escape(request._cun_format_money_for_message(detail.get("residual", 0.0))),
                )
            elif new_state == "payment_in_process":
                body = Markup(
                    "<div style='border-left:4px solid #0d6efd;padding:12px 16px;'>"
                    "<p><strong>Pago registrado / en proceso.</strong></p>"
                    "<p><strong>Orden:</strong> {}<br/>"
                    "<strong>Factura(s):</strong> {}<br/>"
                    "<strong>Saldo pendiente:</strong> {}</p>"
                    "<p>Odoo mantiene el pago en proceso hasta completar su conciliación.</p>"
                    "</div>"
                ).format(
                    escape(order.name or ""),
                    escape(detail.get("invoice_names") or "-"),
                    escape(request._cun_format_money_for_message(detail.get("residual", 0.0))),
                )
            elif new_state == "payment_partial":
                body = Markup(
                    "<div style='border-left:4px solid #f0ad4e;padding:12px 16px;'>"
                    "<p><strong>Pago parcial registrado.</strong></p>"
                    "<p><strong>Orden:</strong> {}<br/>"
                    "<strong>Factura(s):</strong> {}<br/>"
                    "<strong>Saldo pendiente:</strong> {}</p>"
                    "<p>La Requisición permanecerá abierta hasta completar el saldo de las facturas asociadas.</p>"
                    "</div>"
                ).format(
                    escape(order.name or ""),
                    escape(detail.get("invoice_names") or "-"),
                    escape(request._cun_format_money_for_message(detail.get("residual", 0.0))),
                )
            elif new_state == "paid":
                body = Markup(
                    "<div style='border-left:4px solid #198754;padding:12px 16px;'>"
                    "<p><strong>Compra pagada.</strong></p>"
                    "<p><strong>Orden:</strong> {}<br/>"
                    "<strong>Factura(s):</strong> {}<br/>"
                    "<strong>Saldo pendiente:</strong> {}</p>"
                    "<p>Las facturas asociadas a la Orden quedaron pagadas según el estado contable estándar de Odoo.</p>"
                    "</div>"
                ).format(
                    escape(order.name or ""),
                    escape(detail.get("invoice_names") or "-"),
                    escape(request._cun_format_money_for_message(0.0)),
                )
            else:
                # Returning to the confirmed PO baseline can happen if a draft
                # bill is cancelled or a receipt is reversed before invoicing.
                body = Markup(
                    "<div style='border-left:4px solid #6c757d;padding:12px 16px;'>"
                    "<p><strong>Flujo financiero de la compra actualizado.</strong></p>"
                    "<p>La Requisición volvió al estado correspondiente a la Orden de compra <strong>{}</strong>.</p>"
                    "</div>"
                ).format(escape(order.name or ""))

            request.message_post(body=body, subtype_xmlid="mail.mt_note")

        return True

    def action_cun_sync_post_purchase_flow(self):
        """Manual recovery for documents created before this synchronization.

        New receipts, bills and reconciliations synchronize automatically.  The
        button is deliberately kept as a safe recovery tool for already-existing
        CPE/PO records created on previous module versions, without migrations.
        """
        self.ensure_one()
        if not self.cun_is_cpe_request:
            raise UserError(_("Esta acción solo aplica a Requisiciones de compras CUN."))

        user = self.env.user
        is_allowed = (
            user.has_group(
                "cun_erp_provider_management.group_cun_integral_flow_manager"
            )
            or user.has_group("cun_erp_provider_management.group_cun_accounting_flow_user")
            or user.has_group("purchase.group_purchase_manager")
            or user.has_group("base.group_system")
            or (
                user.has_group("cun_erp_provider_management.group_cun_requisition_quoting_user")
                and self.cun_quoting_user_id == user
            )
        )
        if not is_allowed:
            raise AccessError(
                _("No tiene permisos para sincronizar el flujo contable de esta Requisición.")
            )

        self.sudo()._cun_sync_post_purchase_flow()
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_cun_open_purchase_documents(self):
        self.ensure_one()
        orders = self.cun_purchase_order_ids
        if not orders:
            raise UserError(_("La Requisición todavía no tiene Orden de compra."))

        action = {
            "type": "ir.actions.act_window",
            "name": _("Órdenes de compra - %s") % self.name,
            "res_model": "purchase.order",
            "view_mode": "list,form",
            "domain": [("id", "in", orders.ids)],
            "context": {"create": False},
        }
        if len(orders) > 1:
            view = self.env.ref(
                "cun_erp_provider_management.cun_requisition_purchase_order_list_colored",
                raise_if_not_found=False,
            )
            if view:
                action["views"] = [(view.id, "list"), (False, "form")]
        if len(orders) == 1:
            action.update({"view_mode": "form", "res_id": orders.id})
        return action


class ApprovalProductLinePurchaseLockCun(models.Model):
    _inherit = "approval.product.line"

    _CUN_RFQ_LOCKED_FIELDS = {
        # Solicitud / presupuesto
        "product_id",
        "description",
        "quantity",
        "product_uom_id",
        "cun_approved_budget_vat",
        "cun_cost_center_id",
        # Adjudicación económica
        "cun_awarded_price_unit",
        "cun_awarded_tax_ids",
    }

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("cun_rfq_system_write"):
            request_ids = {
                vals.get("approval_request_id")
                for vals in vals_list
                if vals.get("approval_request_id")
            }
            locked = self.env["approval.request"].browse(list(request_ids)).filtered(
                lambda request: request.cun_procurement_state
                in _CUN_PURCHASE_LOCK_STATES
            )
            if locked:
                raise UserError(
                    _("No se pueden agregar líneas: la Requisición ya generó su Orden de compra.")
                )
        return super().create(vals_list)

    def write(self, vals):
        if (
            self._CUN_RFQ_LOCKED_FIELDS & set(vals)
            and not self.env.context.get("cun_rfq_system_write")
        ):
            locked = self.filtered(
                lambda line: line.approval_request_id.cun_procurement_state
                in _CUN_PURCHASE_LOCK_STATES
            )
            if locked:
                raise UserError(
                    _(
                        "La Requisición ya generó su Orden de compra y sus datos de solicitud, "
                        "presupuesto y adjudicación económica no pueden modificarse."
                    )
                )
        return super().write(vals)

    def unlink(self):
        if not self.env.context.get("cun_rfq_system_write"):
            locked = self.filtered(
                lambda line: line.approval_request_id.cun_procurement_state
                in _CUN_PURCHASE_LOCK_STATES
            )
            if locked:
                raise UserError(
                    _("No se pueden eliminar líneas: la Requisición ya generó su Orden de compra.")
                )
        return super().unlink()


class PurchaseOrderCunRequisition(models.Model):
    _inherit = "purchase.order"

    cun_requisition_id = fields.Many2one(
        "approval.request",
        string="Requisición CUN",
        readonly=True,
        copy=False,
        index=True,
        ondelete="restrict",
        tracking=True,
    )
    cun_awarded_delivery_days = fields.Integer(
        string="Plazo adjudicado de entrega (días)",
        readonly=True,
        copy=False,
    )
    cun_awarded_delivery_location = fields.Char(
        string="Lugar de entrega adjudicado",
        readonly=True,
        copy=False,
    )
    cun_po_sent_at = fields.Datetime(
        string="OC CUN enviada",
        readonly=True,
        copy=False,
    )
    cun_po_sent_by_user_id = fields.Many2one(
        "res.users",
        string="OC enviada por",
        readonly=True,
        copy=False,
    )
    cun_po_sent_email = fields.Char(
        string="Correo de envío OC",
        readonly=True,
        copy=False,
    )
    cun_has_received_qty = fields.Boolean(
        string="Tiene recepción registrada",
        compute="_compute_cun_has_received_qty",
    )
    # Registro adicional para servicios: no reemplaza ni altera stock.picking.
    cun_service_receipt_ids = fields.One2many(
        "cun.purchase.service.receipt", "order_id", string="Recibido de servicio CUN",
        readonly=True, copy=False,
    )
    cun_has_service_lines = fields.Boolean(
        string="Contiene servicios", compute="_compute_cun_service_receipt_state", compute_sudo=True,
    )
    cun_service_receipt_signed = fields.Boolean(
        string="Servicio recibido y firmado", compute="_compute_cun_service_receipt_state", compute_sudo=True,
    )

    def _cun_service_receipt_lines(self):
        self.ensure_one()
        return self.order_line.filtered(
            lambda line: not line.display_type
            and not getattr(line, "is_downpayment", False)
            and line.product_id
            and line.product_id.type == "service"
        )

    cun_service_movement_ids = fields.One2many(
        "cun.purchase.service.movement", "order_id", string="Movimientos firmados de servicio CUN",
        readonly=True, copy=False,
    )
    cun_has_service_pending_qty = fields.Boolean(
        string="Servicios pendientes de recibir", compute="_compute_cun_service_receipt_state", compute_sudo=True,
    )
    cun_service_reconfirmation_pending = fields.Boolean(
        string="Confirmar nuevamente recibido de servicio", copy=False,
        help="Se habilita tras cancelar o eliminar la última factura de proveedor CUN. "
             "La nueva constancia firmada no duplica cantidades aceptadas.")
    cun_can_receive_service = fields.Boolean(
        string="Puede recibir servicio CUN", compute="_compute_cun_can_receive_service")

    cun_billing_state = fields.Selection(
        [
            ("not_billed", "Sin factura"),
            ("draft", "Factura en borrador"),
            ("partial", "Facturación parcial"),
            ("partial_draft", "Facturación parcial y borrador"),
            ("invoiced", "Totalmente facturado"),
            ("cancelled", "Factura cancelada"),
        ],
        string="Estado de facturación CUN",
        compute="_compute_cun_billing_state",
        compute_sudo=True,
        help=("Estado informativo exclusivo CUN. Solo indica 'Totalmente "
              "facturado' cuando las cantidades de la OC están cubiertas por "
              "facturas contabilizadas. Las facturas en borrador no cuentan "
              "como contabilizadas. No modifica el estado contable nativo."),
    )

    @api.depends(
        "state", "order_line.product_qty", "order_line.display_type",
        "order_line.invoice_lines.quantity", "order_line.invoice_lines.product_uom_id",
        "order_line.invoice_lines.move_id.state",
        "order_line.invoice_lines.move_id.move_type",
        "order_line.invoice_lines.move_id.reversal_move_ids.state",
    )
    def _compute_cun_billing_state(self):
        """Estado comercial visible, SIN cambiar invoice_status nativo.

        Odoo 19 incluye facturas en borrador en qty_invoiced y puede mostrar
        'Fully Billed' sin asiento publicado. Para CUN distinguimos el estado
        real de las facturas sin cambiar el mecanismo de compra ni permitir
        que se creen facturas duplicadas.
        """
        for order in self:
            lines = order.order_line.filtered(
                lambda line: not line.display_type
                and not getattr(line, "is_downpayment", False)
            )
            bill_lines = lines.mapped("invoice_lines").filtered(
                lambda inv_line: inv_line.move_id.move_type == "in_invoice"
            )
            bills = bill_lines.mapped("move_id")
            drafts = bills.filtered(lambda bill: bill.state == "draft")
            posted = bills.filtered(lambda bill: bill.state == "posted")
            cancelled = bills.filtered(lambda bill: bill.state == "cancel")

            if posted:
                # Solo la cantidad contabilizada, neta de notas de crédito
                # vinculadas a las mismas líneas de compra, cuenta como total.
                fully_posted = bool(lines)
                for line in lines:
                    net_posted = 0.0
                    for inv_line in line.invoice_lines.filtered(
                        lambda item: item.move_id.state == "posted"
                        and item.move_id.move_type in ("in_invoice", "in_refund")
                    ):
                        converted = inv_line.product_uom_id._compute_quantity(
                            inv_line.quantity, line.product_uom_id, round=False
                        )
                        net_posted += converted * (
                            -1 if inv_line.move_id.move_type == "in_refund" else 1
                        )
                    if float_compare(
                        net_posted, line.product_qty,
                        precision_rounding=line.product_uom_id.rounding or 0.01,
                    ) < 0:
                        fully_posted = False
                        break
                # Algunas notas de crédito nativas pierden purchase_line_id;
                # si revierten una factura contabilizada no debe mostrarse
                # "Totalmente facturado" sin revisar el saldo real.
                if fully_posted and any(
                    reversal.state == "posted"
                    and reversal.move_type == "in_refund"
                    and not any(
                        refund_line.purchase_line_id in lines
                        for refund_line in reversal.invoice_line_ids
                    )
                    for bill in posted
                    for reversal in bill.reversal_move_ids
                ):
                    fully_posted = False
                if fully_posted:
                    order.cun_billing_state = "invoiced"
                elif drafts:
                    order.cun_billing_state = "partial_draft"
                else:
                    order.cun_billing_state = "partial"
            elif drafts:
                order.cun_billing_state = "draft"
            elif cancelled:
                order.cun_billing_state = "cancelled"
            else:
                order.cun_billing_state = "not_billed"

    def _cun_active_vendor_bills(self):
        self.ensure_one()
        return self.invoice_ids.filtered(lambda inv: inv.move_type == "in_invoice" and inv.state != "cancel")

    def _cun_active_service_bills(self):
        """Facturas vigentes que incluyen, de verdad, servicios de esta OC."""
        self.ensure_one()
        service_lines = self._cun_service_receipt_lines()
        return self._cun_active_vendor_bills().filtered(
            lambda bill: any(line.purchase_line_id in service_lines
                             for line in bill.invoice_line_ids))

    @api.depends("cun_has_service_lines", "cun_has_service_pending_qty",
                 "cun_service_reconfirmation_pending", "invoice_ids.state",
                 "invoice_ids.invoice_line_ids.purchase_line_id")
    def _compute_cun_can_receive_service(self):
        for order in self:
            order.cun_can_receive_service = bool(
                order.cun_has_service_lines
                and (order.cun_has_service_pending_qty or order.cun_service_reconfirmation_pending)
                and not order._cun_active_service_bills())

    def _cun_refresh_after_invoice_change(self):
        """Recalcular campos nativos tras cancelar/eliminar facturas vinculadas."""
        for order in self.filtered("cun_requisition_id"):
            order.invalidate_recordset(["invoice_ids"])
            lines = order.order_line
            lines.invalidate_recordset(["invoice_lines", "qty_invoiced", "qty_to_invoice"])
            # Usar los cálculos de Odoo, no modificar cantidades ni pagos con SQL.
            # Odoo 19 calcula qty_invoiced Y qty_to_invoice en un mismo
            # compute. _compute_qty_to_invoice no existe en purchase.order.line.
            lines._compute_qty_invoiced()
            order.invalidate_recordset(["invoice_status", "cun_ready_to_invoice"])
            # La implementación nativa de Odoo 19 se llama _get_invoiced.
            # No escribir invoice_status a mano ni convertir borradores en facturas.
            order._get_invoiced()

    def _cun_mark_reconfirmation_after_bill_loss(self):
        for order in self.filtered("cun_requisition_id"):
            if (not order._cun_active_service_bills()
                    and any(order._cun_service_accepted_quantity(ln) > 0
                            for ln in order._cun_service_receipt_lines())):
                order.sudo().write({"cun_service_reconfirmation_pending": True})

    cun_has_service_accepted_qty = fields.Boolean(
        string="Servicios disponibles para devolución", compute="_compute_cun_service_receipt_state", compute_sudo=True,
    )
    cun_legacy_service_receipt_signed = fields.Boolean(
        string="Recibido anterior firmado", compute="_compute_cun_service_receipt_state", compute_sudo=True,
    )

    def _cun_service_accepted_quantity(self, purchase_line):
        """Net accepted service quantity from immutable signed CUN evidence.

        Legacy single receipt is a full-quantity baseline. Subsequent signed
        movements add partial receipts or subtract documentary reversals.
        """
        self.ensure_one()
        if purchase_line.order_id != self or purchase_line.product_id.type != "service":
            return 0.0
        legacy_qty = sum(
            item.qty_ordered for receipt in self.cun_service_receipt_ids.sudo()
            if receipt.state == "signed" for item in receipt.line_ids
            if item.purchase_line_id == purchase_line
        )
        changes = sum(
            item.quantity * (1 if movement.operation == "receive" else -1)
            for movement in self.cun_service_movement_ids.sudo()
            if movement.operation in ("receive", "return")
            for item in movement.line_ids if item.purchase_line_id == purchase_line
        )
        return max(0.0, legacy_qty + changes)

    @api.depends(
        "order_line.product_id.type", "order_line.display_type", "order_line.product_qty",
        "cun_service_receipt_ids.state", "cun_service_receipt_ids.line_ids.qty_ordered",
        "cun_service_movement_ids.operation", "cun_service_movement_ids.line_ids.quantity",
    )
    def _compute_cun_service_receipt_state(self):
        for order in self:
            lines = order._cun_service_receipt_lines()
            order.cun_has_service_lines = bool(lines)
            order.cun_legacy_service_receipt_signed = any(
                receipt.state == "signed" for receipt in order.cun_service_receipt_ids
            )
            complete = bool(lines)
            accepted_any = False
            pending = False
            for line in lines:
                accepted = order._cun_service_accepted_quantity(line)
                rounding = line.product_uom_id.rounding or 0.01
                if float_compare(accepted, 0.0, precision_rounding=rounding) > 0:
                    accepted_any = True
                if float_compare(accepted, line.product_qty, precision_rounding=rounding) < 0:
                    pending = True
                    complete = False
            order.cun_service_receipt_signed = complete
            order.cun_has_service_pending_qty = pending
            order.cun_has_service_accepted_qty = accepted_any

    def action_cun_open_service_receipt(self):
        """Legacy entry point now creates *quantitative* signed service evidence."""
        return self.action_cun_open_service_movement("receive")

    def action_cun_open_service_movement(self, operation="receive"):
        self.ensure_one()
        if not self.env.user.has_group("purchase.group_purchase_user"):
            raise UserError(_("Solo Compras puede registrar movimientos de servicio CUN."))
        if not self.cun_requisition_id or not self._cun_service_receipt_lines():
            raise UserError(_("Esta OC CUN no contiene servicios para recibir o devolver."))
        self._cun_require_ready_for_receipt()
        if operation == "receive":
            if self._cun_active_service_bills():
                raise UserError(_("Ya existe una factura de proveedor vigente. No se puede duplicar el recibido de servicio."))
            if self.cun_service_reconfirmation_pending and not self.cun_has_service_pending_qty:
                operation = "revalidate"
            elif not self.cun_has_service_pending_qty:
                raise UserError(_("Todos los servicios ya están recibidos. Registre una devolución si corresponde."))
        if operation == "return" and not self.cun_has_service_accepted_qty:
            raise UserError(_("No existen cantidades de servicio aceptadas para devolver."))
        return {
            "name": (_("Confirmar nuevamente recibido de servicio CUN") if operation == "revalidate"
                     else (_("Recibir servicio CUN") if operation == "receive"
                           else _("Devolver servicio CUN"))),
            "type": "ir.actions.act_window", "res_model": "cun.service.movement.wizard",
            "view_mode": "form", "target": "new",
            "view_id": self.env.ref("cun_erp_provider_management.view_cun_service_movement_wizard_form").id,
            "context": {"default_order_id": self.id, "default_operation": operation},
        }

    def action_cun_return_service(self):
        return self.action_cun_open_service_movement("return")

    def action_cun_view_legacy_service_receipt(self):
        self.ensure_one()
        receipt = self.cun_service_receipt_ids.filtered(lambda rec: rec.state == "signed")[:1]
        if not receipt:
            raise UserError(_("No existe recibido de servicio histórico firmado."))
        return {"type": "ir.actions.act_window", "name": _("Recibido histórico de servicio"),
                "res_model": "cun.purchase.service.receipt", "view_mode": "form",
                "res_id": receipt.id, "target": "current"}

    cun_requires_stock_receipt = fields.Boolean(
        string="Requiere recepción de Inventario",
        compute="_compute_cun_stock_receipt_state",
    )
    cun_stock_receipt_complete = fields.Boolean(
        string="Recepción de Inventario completada",
        compute="_compute_cun_stock_receipt_state",
    )
    cun_ready_to_invoice = fields.Boolean(
        string="Tiene cantidades aceptadas pendientes de facturar",
        compute="_compute_cun_ready_to_invoice",
    )
    cun_invoice_acts_blocked = fields.Boolean(
        string="Actas impiden facturar ahora",
        compute="_compute_cun_invoice_acts_blocked",
        help=("Para una OC CUN con contrato, el Acta Inicial y el Acta Final "
              "deben estar firmadas por ambas partes antes de crear o contabilizar facturas."),
    )

    def _cun_invoice_acts_are_pending(self):
        """Contractual OC requires both Acts signed before ANY vendor bill.

        A partial native Inventory receipt is accepted quantitatively, but it
        must not waive the signed Final Act. For non-contract CUN OCs and
        standard Odoo OCs the normal partial invoice flow remains unchanged.
        """
        self.ensure_one()
        if not (self.cun_requisition_id and self.cun_requisition_contract_required):
            return False
        return bool(
            self.cun_initial_act_state != "signed"
            or bool(self.cun_initial_act_id.sudo().order_cancelled)
            or self.cun_final_act_state != "signed"
            or bool(self.cun_final_act_id.sudo().order_cancelled)
        )

    @api.depends(
        "cun_requisition_id", "cun_requisition_contract_required",
        "cun_initial_act_state", "cun_final_act_state",
        "cun_initial_act_id.order_cancelled", "cun_final_act_id.order_cancelled",
        "cun_final_receipt_complete",
    )
    def _compute_cun_invoice_acts_blocked(self):
        for order in self:
            order.cun_invoice_acts_blocked = order._cun_invoice_acts_are_pending()
    # Montos informativos del recibido CUN: nunca alteran el precio ni el
    # total comercial de la OC nativa (documento adjudicado/auditable).
    cun_received_untaxed = fields.Monetary(
        string="Recibido sin IVA", currency_field="currency_id",
        compute="_compute_cun_receipt_amounts",
    )
    cun_received_tax = fields.Monetary(
        string="IVA de lo recibido", currency_field="currency_id",
        compute="_compute_cun_receipt_amounts",
    )
    cun_received_total = fields.Monetary(
        string="Total recibido a satisfacción", currency_field="currency_id",
        compute="_compute_cun_receipt_amounts",
    )
    cun_pending_total = fields.Monetary(
        string="Diferencia pendiente por recibir", currency_field="currency_id",
        compute="_compute_cun_receipt_amounts",
    )
    cun_invoiceable_total = fields.Monetary(
        string="Facturable ahora (con IVA)", currency_field="currency_id",
        compute="_compute_cun_receipt_amounts",
    )
    cun_received_goods_total = fields.Monetary(
        string="Bienes recibidos (con IVA)", currency_field="currency_id",
        compute="_compute_cun_receipt_amounts",
    )
    cun_received_services_total = fields.Monetary(
        string="Servicios aceptados (con IVA)", currency_field="currency_id",
        compute="_compute_cun_receipt_amounts",
    )

    @api.depends(
        "order_line.cun_qty_accepted", "order_line.cun_qty_pending",
        "order_line.cun_received_untaxed", "order_line.cun_received_total",
        "order_line.cun_pending_total", "order_line.cun_invoiceable_total",
        "order_line.product_id.type", "order_line.display_type",
        "cun_invoice_acts_blocked",
    )
    def _compute_cun_receipt_amounts(self):
        for order in self:
            lines = order.order_line.filtered(
                lambda l: not l.display_type and not getattr(l, "is_downpayment", False)
                and l.product_id.type in ("consu", "service")
            ) if order.cun_requisition_id else self.env["purchase.order.line"]
            order.cun_received_untaxed = sum(lines.mapped("cun_received_untaxed"))
            order.cun_received_total = sum(lines.mapped("cun_received_total"))
            order.cun_received_tax = order.cun_received_total - order.cun_received_untaxed
            order.cun_pending_total = sum(lines.mapped("cun_pending_total"))
            order.cun_invoiceable_total = (
                0.0 if order.cun_invoice_acts_blocked
                else sum(lines.mapped("cun_invoiceable_total"))
            )
            order.cun_received_goods_total = sum(lines.filtered(
                lambda l: l.product_id.type == "consu"
            ).mapped("cun_received_total"))
            order.cun_received_services_total = sum(lines.filtered(
                lambda l: l.product_id.type == "service"
            ).mapped("cun_received_total"))

    cun_initial_act_allowed = fields.Boolean(
        string="Acta Inicial habilitada",
        compute="_compute_cun_initial_act_allowed",
    )
    cun_currency_is_cop = fields.Boolean(
        string="Moneda CUN es COP",
        compute="_compute_cun_currency_is_cop",
    )

    cun_order_flow_state = fields.Selection(
        [
            ("prepared", "Orden lista para confirmar"),
            ("purchase", "Orden de compra"),
            ("cancel", "Cancelada"),
        ],
        string="Flujo CUN",
        compute="_compute_cun_order_flow_state",
    )
    cun_operational_step = fields.Selection(
        [
            ("confirm", "Confirmar OC"),
            ("send_po", "Pendiente de envío"),
            ("acts", "Actas contractuales"),
            ("receipt", "Recepción pendiente"),
            ("invoice", "Factura pendiente"),
            ("bill_draft", "Factura en borrador"),
            ("bill_cancelled", "Factura cancelada"),
            ("completed", "Completado"),
            ("cancel", "Cancelada"),
        ],
        string="Flujo operativo CUN",
        compute="_compute_cun_operational_step",
    )

    @api.depends("order_line.qty_received", "order_line.display_type", "cun_service_movement_ids.line_ids.quantity")
    def _compute_cun_has_received_qty(self):
        for order in self:
            lines = order.order_line.filtered(
                lambda line: not line.display_type and not getattr(line, "is_downpayment", False)
            )
            order.cun_has_received_qty = any(
                ((order._cun_service_accepted_quantity(line) if line.product_id.type == "service"
                  else (line.qty_received or 0.0)) > 0.0) for line in lines
            )

    @api.depends(
        "order_line.product_id.type",
        "order_line.product_qty",
        "order_line.qty_received",
        "order_line.display_type",
    )
    def _compute_cun_stock_receipt_state(self):
        """Separate Odoo Inventory receipts from service billing.

        Odoo 19 creates ``stock.picking`` receipts for Goods (``type=consu``).
        Services use Purchase's billing policy and, by default, are billed on
        ordered quantities.  CUN must not force a stock receipt onto services.
        """
        for order in self:
            stock_lines = order.order_line.filtered(
                lambda line: not line.display_type
                and not getattr(line, "is_downpayment", False)
                and line.product_id
                and line.product_id.type == "consu"
                and float_compare(
                    line.product_qty or 0.0,
                    0.0,
                    precision_rounding=line.product_uom_id.rounding or 0.01,
                ) > 0
            )
            order.cun_requires_stock_receipt = bool(stock_lines)
            order.cun_stock_receipt_complete = (
                not stock_lines
                or all(
                    float_compare(
                        line.qty_received or 0.0,
                        line.product_qty or 0.0,
                        precision_rounding=line.product_uom_id.rounding or 0.01,
                    ) >= 0
                    for line in stock_lines
                )
            )


    def _cun_invoiceable_accepted_lines(self):
        """Bill only accepted quantities while respecting native bill policy.

        Goods must have a positive net receipt. Services require CUN's separate
        signed acceptance. Negative invoiceable balances are handled through
        vendor credit notes, not automatically mixed into a regular bill.
        """
        self.ensure_one()
        # También cubre bienes configurados nativamente «facturar por lo pedido»:
        # qty_to_invoice puede incluir 3 aunque Inventario solo haya recibido 2.
        return self.order_line.filtered(
            lambda line: not line.display_type
            and not getattr(line, "is_downpayment", False)
            and line.product_id.type in ("consu", "service")
            and float_compare(
                line.cun_qty_invoiceable or 0.0, 0.0,
                precision_rounding=line.product_uom_id.rounding or 0.01,
            ) > 0
        )

    @api.depends(
        "order_line.cun_qty_invoiceable", "order_line.qty_to_invoice",
        "order_line.qty_received", "order_line.product_id.type",
        "order_line.display_type", "cun_service_receipt_signed",
        "cun_service_movement_ids.line_ids.quantity",
    )
    def _compute_cun_ready_to_invoice(self):
        for order in self:
            order.cun_ready_to_invoice = bool(order._cun_invoiceable_accepted_lines())

    def _cun_manual_receipt_lines(self, pending_only=False):
        """Native Odoo lines whose received quantity is entered manually.

        CUN intentionally relies on Odoo's own ``qty_received`` field so partial
        receptions continue to behave exactly like standard Purchase.
        """
        self.ensure_one()
        lines = self.order_line.filtered(
            lambda line: not line.display_type
            and not getattr(line, "is_downpayment", False)
            and getattr(line, "qty_received_method", False) == "manual"
        )
        if not pending_only:
            return lines
        return lines.filtered(
            lambda line: float_compare(
                line.qty_received or 0.0,
                line.product_qty or 0.0,
                precision_rounding=line.product_uom_id.rounding or 0.01,
            ) < 0
        )

    def _cun_require_ready_for_receipt(self):
        self.ensure_one()
        if not self.cun_requisition_id:
            return True
        if self.state not in ("purchase", "done"):
            raise UserError(_("Confirme primero la Orden de compra CUN."))
        if not self.cun_po_sent_at:
            raise UserError(
                _("Primero envíe la Orden de compra al proveedor mediante 'Enviar OC CUN'.")
            )
        # La recepción de bienes se realiza desde Inventario y la de servicios
        # desde su recibido firmado. El Acta Final NO puede ser prerrequisito de
        # la recepción que precisamente certifica.
        self._cun_require_initial_act_before_receipt()
        return True

    def action_view_picking(self):
        """Gate, then delegate completely to Odoo's native receipt action.

        CUN only controls *when* a goods receipt may be opened.  It does not
        create missing pickings, does not emulate Inventory for services and
        does not replace ``stock.picking`` with a custom receipt flow.
        """
        for order in self.filtered("cun_requisition_id"):
            order._cun_require_ready_for_receipt()
        return super().action_view_picking()

    @api.depends("cun_requisition_id", "cun_requisition_contract_required")
    def _compute_cun_initial_act_allowed(self):
        """Actas are enabled only when the requisition requires contract."""
        for order in self:
            order.cun_initial_act_allowed = bool(
                order.cun_requisition_id and order.cun_requisition_contract_required
            )

    def action_cun_create_purchase_agreement(self):
        self.ensure_one()
        if not self.cun_requisition_id:
            raise UserError(_("Esta acción solo aplica a Órdenes de compra CUN."))
        if self.requisition_id:
            return self.action_cun_open_purchase_agreement()
        if self.state not in ("purchase", "done"):
            raise UserError(_("Confirme primero la Orden de compra antes de crear el Contrato de compra."))

        Agreement = self.env["purchase.requisition"].sudo()
        line_commands = []
        for line in self.order_line.filtered(lambda item: not item.display_type):
            if not line.product_id:
                raise UserError(
                    _("La línea '%s' no tiene producto y no puede llevarse al Contrato de compra.")
                    % (line.name or "")
                )
            line_commands.append(
                (0, 0, {
                    "product_id": line.product_id.id,
                    "product_uom_id": line.product_uom_id.id,
                    "product_qty": line.product_qty,
                    "price_unit": line.price_unit,
                    "product_description_variants": line.name or False,
                })
            )
        agreement = Agreement.create({
            "requisition_type": "blanket_order",
            "vendor_id": self.partner_id.id,
            "user_id": self.user_id.id or self.env.user.id,
            "company_id": self.company_id.id,
            "currency_id": self.currency_id.id,
            "date_start": fields.Date.context_today(self),
            "reference": "%s / %s" % (self.name or "", self.cun_requisition_id.name or ""),
            "description": _(
                "Contrato de compra creado desde la Orden CUN %(order)s, originada en la Requisición %(request)s."
            ) % {"order": self.name, "request": self.cun_requisition_id.name},
            "line_ids": line_commands,
        })
        # El usuario pidió que el contrato nazca desde la OC sin pasos extra.
        # Las líneas provienen de una OC ya confirmada, por lo que el acuerdo se
        # confirma inmediatamente usando el flujo estándar de Odoo.
        agreement.action_confirm()
        self.sudo().write({"requisition_id": agreement.id})
        self.message_post(
            body=Markup(
                "<p><strong>Contrato de compra creado desde la OC.</strong></p>"
                "<p>Contrato: <strong>{}</strong> · Estado: <strong>Confirmado</strong>.</p>"
                "<p>Acta Inicial quedó habilitada para selección.</p>"
            ).format(escape(agreement.name or "")),
            subtype_xmlid="mail.mt_note",
        )
        return self.action_cun_open_purchase_agreement()

    def action_cun_open_purchase_agreement(self):
        self.ensure_one()
        if not self.requisition_id:
            raise UserError(_("Esta Orden todavía no tiene Contrato de compra relacionado."))
        view = self.env.ref(
            "cun_erp_provider_management.purchase_requisition_form_cun_contract"
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Contrato de compra"),
            "res_model": "purchase.requisition",
            "res_id": self.requisition_id.id,
            "view_mode": "form",
            "view_id": view.id,
            "views": [(view.id, "form")],
            "target": "current",
            "context": {
                **self.env.context,
                "create": False,
                "delete": False,
                "cun_contract_from_cun_po": True,
            },
        }

    @api.depends("state", "cun_requisition_id")
    def _compute_cun_order_flow_state(self):
        for order in self:
            if not order.cun_requisition_id:
                order.cun_order_flow_state = False
            elif order.state in ("purchase", "done"):
                order.cun_order_flow_state = "purchase"
            elif order.state == "cancel":
                order.cun_order_flow_state = "cancel"
            else:
                order.cun_order_flow_state = "prepared"


    @api.depends(
        "state",
        "cun_po_sent_at",
        "cun_initial_act_state",
        "cun_requires_stock_receipt",
        "cun_stock_receipt_complete",
        "cun_has_service_lines",
        "cun_service_receipt_signed",
        "cun_ready_to_invoice",
        "cun_requisition_contract_required",
        "cun_final_act_state",
        "cun_invoice_acts_blocked",
        "invoice_status", "invoice_ids.state", "cun_billing_state", "cun_has_received_qty",
    )
    def _compute_cun_operational_step(self):
        """Guide the CUN sequence without changing native Purchase semantics.

        Goods use Odoo Inventory. Services require an independent signed CUN
        receipt before advancing to vendor billing.
        """
        for order in self:
            if not order.cun_requisition_id:
                order.cun_operational_step = False
            elif order.state == "cancel":
                order.cun_operational_step = "cancel"
            elif order.state not in ("purchase", "done"):
                order.cun_operational_step = "confirm"
            elif order.cun_requisition_contract_required and order.cun_initial_act_state != 'signed':
                order.cun_operational_step = "acts"
            elif not order.cun_po_sent_at:
                order.cun_operational_step = "send_po"
            elif (order.cun_billing_state == "invoiced"
                  and order.cun_stock_receipt_complete
                  and (not order.cun_has_service_lines or order.cun_service_receipt_signed)):
                order.cun_operational_step = "completed"
            elif order.cun_requisition_contract_required and order.cun_invoice_acts_blocked:
                # The Final Act is always mandatory for contracted purchases,
                # including if a previously signed Act was later cancelled.
                order.cun_operational_step = (
                    "acts" if order._cun_receipt_is_fully_accepted() else "receipt"
                )
            elif order.cun_billing_state in ("draft", "partial_draft"):
                # Un borrador NO completa el proceso comercial CUN.
                order.cun_operational_step = "bill_draft"
            elif order.cun_billing_state == "cancelled":
                order.cun_operational_step = "bill_cancelled"
            elif order.cun_ready_to_invoice:
                # Non-contract partial receipts follow standard Odoo billing.
                order.cun_operational_step = "invoice"
            elif (order._cun_active_vendor_bills() and order.cun_has_received_qty):
                # Con una factura existente, el hito vigente es facturación:
                # no anunciar otra recepción de lo que ya se aceptó.
                order.cun_operational_step = "invoice"
            elif (order.cun_requires_stock_receipt and not order.cun_stock_receipt_complete
                  or order.cun_has_service_lines and not order.cun_service_receipt_signed):
                order.cun_operational_step = "receipt"
            else:
                order.cun_operational_step = "invoice"

    def _cun_group_flow_user(self, group_xmlid, fallback_user=None):
        """Resolve an active internal user for one guided CUN purchase step."""
        self.ensure_one()
        group = self.env.ref(group_xmlid, raise_if_not_found=False)
        if group:
            # Odoo 19: group_ids are explicit, all_group_ids also include
            # groups inherited from Responsable de compras CUN.
            users = self.env["res.users"].sudo().search([
                ("all_group_ids", "in", group.id),
                ("active", "=", True),
                ("share", "=", False),
                ("company_ids", "in", self.company_id.id),
            ])
            if self.env.user in users:
                return self.env.user
            if self.user_id and self.user_id in users:
                return self.user_id
            if users:
                return users.sorted(key=lambda user: user.id)[:1]
        return fallback_user or self.user_id or self.env.user

    def _cun_flow_coordinator_user(self):
        self.ensure_one()
        return (
            self.user_id
            or self.cun_requisition_id.cun_quoting_user_id
            or self.env.user
        )

    def _cun_schedule_requisition_activity(self, code, user, summary, note):
        self.ensure_one()
        request = self.cun_requisition_id.sudo()
        if not request or not user:
            return self.env["mail.activity"]
        return request._cun_schedule_flow_activity(
            code, user, summary, note
        )

    def _cun_complete_requisition_activity(self, *codes, feedback=None):
        self.ensure_one()
        request = self.cun_requisition_id.sudo()
        if not request:
            return False
        return request._cun_complete_flow_activities(*codes, feedback=feedback)

    def _cun_after_po_sent(self):
        """Advance guided activities after the first/next PO e-mail succeeds."""
        for order in self.filtered("cun_requisition_id"):
            order._cun_complete_requisition_activity(
                "purchase_send",
                feedback=_(
                    "Actividad completada automáticamente: la Orden de compra %s fue enviada al proveedor."
                ) % order.name,
            )
            # El Acta Final se activa tras el recibido; no al enviar la OC.
            if not order.cun_has_required_acts:
                if order.cun_requires_stock_receipt and not order.cun_stock_receipt_complete:
                    order._cun_schedule_requisition_activity(
                        "purchase_receive",
                        order._cun_flow_coordinator_user(),
                        _("Registrar recepción - %s") % order.name,
                        _("La OC fue enviada. Continúe con la recepción estándar de Inventario de Odoo."),
                    )
                elif order.invoice_status != "invoiced":
                    accounting_user = order._cun_group_flow_user(
                        "cun_erp_provider_management.group_cun_accounting_flow_user",
                        fallback_user=order._cun_flow_coordinator_user(),
                    )
                    order._cun_schedule_requisition_activity(
                        "purchase_invoice",
                        accounting_user,
                        _("Crear factura proveedor - %s") % order.name,
                        _("La OC fue enviada y no tiene recepción de Inventario pendiente."),
                    )
            order._cun_sync_act_flow_activities()
        return True

    def _cun_sync_act_flow_activities(self):
        """Schedule contract activities in their operational order.

        Initial Act: before PO dispatch. Final Act: after real acceptance.
        A partial stock receipt does not activate the Final Act signature.
        """
        for order in self.filtered('cun_requisition_id'):
            if not order.cun_requisition_contract_required:
                continue
            initial = order._cun_ensure_act('initial', generate_draft=False)
            final = order._cun_ensure_act('final', generate_draft=False)
            coordinator = order._cun_flow_coordinator_user()
            signer = order._cun_group_flow_user(
                'cun_erp_provider_management.group_cun_act_signer',
                fallback_user=coordinator,
            )
            if order.state == 'cancel':
                order._cun_complete_requisition_activity('purchase_act_sign', 'purchase_act_provider')
                continue

            # Formalize the Initial Act before sending the PO.
            if initial.state == 'pending_cun':
                order._cun_schedule_requisition_activity(
                    'purchase_act_sign', signer,
                    _('Firmar Acta Inicial - %s') % order.name,
                    _('Firme el Acta Inicial CUN; después se enviará al proveedor.'),
                )
                continue
            order._cun_complete_requisition_activity('purchase_act_sign')
            if initial.state != 'signed':
                order._cun_schedule_requisition_activity(
                    'purchase_act_provider', coordinator,
                    _('Esperar firma proveedor Acta Inicial - %s') % order.name,
                    _('El Acta Inicial requiere firma del proveedor antes de enviar la OC.'),
                )
                continue
            order._cun_complete_requisition_activity('purchase_act_provider')

            if not order.cun_po_sent_at:
                order._cun_schedule_requisition_activity(
                    'purchase_send', coordinator,
                    _('Enviar OC CUN - %s') % order.name,
                    _('El contrato y el Acta Inicial están listos. Envíe la OC al proveedor.'),
                )
                continue
            order._cun_complete_requisition_activity('purchase_send')

            if not order._cun_receipt_is_fully_accepted():
                order._cun_schedule_requisition_activity(
                    'purchase_receive', coordinator,
                    _('Registrar recibido - %s') % order.name,
                    _('Valide la recepción nativa de bienes o firme el Recibido de servicio CUN. '
                      'El Acta Final se activará al completar las cantidades.'),
                )
                # A contracted CUN PO cannot generate invoices until its Final
                # Act is signed. Remove reminders introduced by the old partial
                # exception; non-contract billing keeps the normal rule.
                if order.cun_requisition_contract_required:
                    order._cun_complete_requisition_activity('purchase_invoice')
                elif order.cun_ready_to_invoice:
                    order._cun_schedule_requisition_activity(
                        'purchase_invoice',
                        order._cun_group_flow_user(
                            'cun_erp_provider_management.group_cun_accounting_flow_user',
                            fallback_user=coordinator,
                        ),
                        _('Facturar recibido parcial - %s') % order.name,
                        _('Puede facturar solo cantidades realmente aceptadas '
                          'con las evidencias correspondientes.'),
                    )
                continue
            order._cun_complete_requisition_activity('purchase_receive')

            if final.state == 'pending_cun':
                order._cun_schedule_requisition_activity(
                    'purchase_act_sign', signer,
                    _('Firmar Acta Final - %s') % order.name,
                    _('La entrega está completa. Firme el Acta Final CUN; se invitará al proveedor.'),
                )
            elif final.state == 'pending_provider':
                order._cun_complete_requisition_activity('purchase_act_sign')
                order._cun_schedule_requisition_activity(
                    'purchase_act_provider', coordinator,
                    _('Esperar firma proveedor Acta Final - %s') % order.name,
                    _('Revise la invitación enviada y la firma del proveedor del Acta Final.'),
                )
            elif final.state == 'signed':
                order._cun_complete_requisition_activity('purchase_act_sign', 'purchase_act_provider')

            # The Final Act is the contractual milestone preceding billing.
            if final.state == 'signed' and order.invoice_status != 'invoiced':
                order._cun_schedule_requisition_activity(
                    'purchase_invoice',
                    order._cun_group_flow_user(
                        'cun_erp_provider_management.group_cun_accounting_flow_user',
                        fallback_user=coordinator,
                    ),
                    _('Crear factura proveedor - %s') % order.name,
                    _('Puede facturar las cantidades realmente recibidas y aceptadas.'),
                )
        return True

    def _cun_purchase_line_tax_label(self, line):
        """Return trustworthy tax labels for the CUN PO PDF.

        Standard Odoo prints account.tax.tax_label, which can retain an old
        invoice label (for example 19%) even after the configured tax amount
        was changed to 20%. CUN purchase orders display the effective amount.
        """
        self.ensure_one()
        labels = []
        for tax in line.tax_ids:
            raw_label = (tax.name or tax.tax_label or tax.tax_group_id.name or _("Impuesto")).strip()
            if tax.amount_type in ("percent", "division"):
                amount = float(tax.amount or 0.0)
                amount_text = ("%.4f" % amount).rstrip("0").rstrip(".")
                if "iva" in raw_label.lower() or "iva" in (tax.tax_group_id.name or "").lower():
                    label = "IVA %s%%" % amount_text
                else:
                    label = "%s (%s%%)" % (raw_label, amount_text)
            else:
                label = raw_label
            if label and label not in labels:
                labels.append(label)
        return ", ".join(labels) or _("Sin impuesto")

    def _cun_purchase_tax_group_label(self, group_name):
        """Make IVA explicit in CUN PO totals without altering account.tax globally."""
        self.ensure_one()
        label = str(group_name or "").strip()
        if not label:
            return _("IVA / Impuestos")
        has_iva = any(
            "iva" in ((tax.name or tax.tax_group_id.name or "").lower())
            for line in self.order_line.filtered(lambda item: not item.display_type)
            for tax in line.tax_ids
        )
        if has_iva and "iva" not in label.lower():
            percentage = re.search(r"-?\d+(?:[\.,]\d+)?\s*%", label)
            if percentage:
                return "IVA %s" % percentage.group(0).replace(" ", "")
            if re.match(r"(?i)^impuesto\s+del\s+", label):
                return re.sub(r"(?i)^impuesto\s+del\s+", "IVA ", label)
        return label

    def _cun_po_email_custom_message(self):
        self.ensure_one()
        value = self.env.context.get("cun_po_custom_message")
        if value:
            return Markup(value)
        delivery_html = Markup("")
        if self.cun_awarded_delivery_days or self.cun_awarded_delivery_location:
            delivery_html = Markup(
                "<p><strong>Condiciones de entrega adjudicadas:</strong><br/>"
                "Plazo: {} días calendario desde la Orden de compra.<br/>"
                "Lugar: {}</p>"
            ).format(
                escape(str(self.cun_awarded_delivery_days or 0)),
                escape(self.cun_awarded_delivery_location or "Por definir"),
            )
        return Markup(
            "<p>Adjuntamos la Orden de compra emitida por la CUN "
            "correspondiente al proceso indicado a continuación.</p>"
            "{}"
            "<p>Si requiere aclaraciones, responda este mensaje indicando "
            "el número de Orden de compra.</p>"
        ).format(delivery_html)

    def _cun_purchase_order_email_chatter_card(
        self, email_to, subject, custom_message=None, success=True, error=None
    ):
        self.ensure_one()
        rows = []
        for line in self.order_line.filtered(lambda item: not item.display_type):
            taxes = ", ".join(line.tax_ids.mapped("name")) or _("Sin impuesto")
            rows.append(
                Markup(
                    "<tr>"
                    "<td style='padding:6px 8px;border-bottom:1px solid #e8edef;'>{}</td>"
                    "<td style='padding:6px 8px;border-bottom:1px solid #e8edef;text-align:right;'>{} {}</td>"
                    "<td style='padding:6px 8px;border-bottom:1px solid #e8edef;text-align:right;'>{}</td>"
                    "<td style='padding:6px 8px;border-bottom:1px solid #e8edef;'>{}</td>"
                    "<td style='padding:6px 8px;border-bottom:1px solid #e8edef;text-align:right;'>{}</td>"
                    "</tr>"
                ).format(
                    escape(line.product_id.display_name or line.name or ""),
                    escape(str(line.product_qty)),
                    escape(line.product_uom_id.display_name or ""),
                    escape(str(line.price_unit)),
                    escape(taxes),
                    escape(str(line.price_subtotal)),
                )
            )
        status_color = "#198754" if success else "#dc3545"
        status_text = _("Correo enviado correctamente") if success else _("Error al enviar correo")
        error_html = Markup("")
        if error:
            error_html = Markup("<p style='color:#dc3545;'><strong>Error:</strong> {}</p>").format(escape(str(error)))
        message_html = Markup(custom_message or "")
        return Markup(
            "<div style='font-family:Arial,sans-serif;border:1px solid #dfe6ea;border-radius:8px;overflow:hidden;max-width:720px;'>"
            "<div style='padding:16px 18px;border-bottom:3px solid #17659b;background:#f8fafb;'>"
            "<strong style='color:#17659b;font-size:18px;'>Orden de compra CUN enviada</strong>"
            "</div><div style='padding:18px;'>"
            "<p><strong>Para:</strong> {}<br/><strong>Asunto:</strong> {}</p>{}"
            "<table style='width:100%;border-collapse:collapse;margin:14px 0;'>"
            "<thead><tr style='background:#17659b;color:white;'>"
            "<th style='padding:7px;text-align:left;'>Producto</th><th style='padding:7px;text-align:right;'>Cantidad</th>"
            "<th style='padding:7px;text-align:right;'>Precio unitario</th><th style='padding:7px;text-align:left;'>Impuestos</th>"
            "<th style='padding:7px;text-align:right;'>Subtotal</th></tr></thead><tbody>{}</tbody></table>"
            "<p><strong>Total:</strong> {} {}</p>"
            "<p style='color:{};font-weight:bold;'>{}</p>{}"
            "</div><div style='background:#f1f5f7;padding:12px;text-align:center;font-size:12px;color:#607d8b;'>"
            "El PDF estándar de la Orden de compra fue adjuntado al correo.</div></div>"
        ).format(
            escape(email_to or ""),
            escape(subject or ""),
            message_html,
            Markup("".join(str(row) for row in rows)),
            escape(str(self.amount_total)),
            escape(self.currency_id.name or ""),
            escape(status_color),
            escape(status_text),
            error_html,
        )

    def action_cun_send_purchase_order(self):
        """Open a CUN-specific review wizard before sending the standard PO PDF.

        Only message/observations and addressing data are editable. Economic
        lines remain read-only and are always rendered from purchase.order.
        """
        self.ensure_one()
        if not self.cun_requisition_id:
            raise UserError(_("Esta acción solo aplica a Órdenes de compra CUN."))
        if self.state not in ("purchase", "done"):
            raise UserError(_("Confirme primero la Orden de compra antes de enviarla al proveedor."))
        if self.cun_requisition_contract_required:
            if not self.cun_contract_pdf_available:
                return self.action_cun_open_contract_upload()
            self._cun_require_initial_act_before_receipt()
        if not self.partner_id.email:
            raise UserError(_("El proveedor no tiene un correo configurado."))

        return {
            "name": _("Enviar Orden de compra CUN"),
            "type": "ir.actions.act_window",
            "res_model": "cun.purchase.order.send.wizard",
            "view_mode": "form",
            "view_id": self.env.ref(
                "cun_erp_provider_management.cun_purchase_order_send_wizard_view_form"
            ).id,
            "target": "new",
            "context": {
                **self.env.context,
                "default_order_id": self.id,
                "active_id": self.id,
                "active_model": "purchase.order",
            },
        }

    @api.depends("currency_id")
    def _compute_cun_currency_is_cop(self):
        for order in self:
            order.cun_currency_is_cop = order.currency_id.name == "COP"

    def _cun_get_cop_currency(self):
        currency = self.env.ref("base.COP", raise_if_not_found=False)
        if not currency:
            currency = self.env["res.currency"].sudo().search(
                [("name", "=", "COP")], limit=1
            )
        if not currency:
            raise ValidationError(
                _(
                    "No se encontró la moneda COP en Odoo. Active/configure el "
                    "peso colombiano para continuar con la compra CUN."
                )
            )
        return currency

    @api.constrains("currency_id", "cun_requisition_id")
    def _check_cun_purchase_currency(self):
        cun_orders = self.filtered("cun_requisition_id")
        if not cun_orders:
            return
        cop_currency = self._cun_get_cop_currency()
        invalid = cun_orders.filtered(lambda order: order.currency_id != cop_currency)
        if invalid:
            raise ValidationError(
                _(
                    "Las Órdenes de compra originadas en una Requisición "
                    "CUN deben manejarse en pesos colombianos (COP)."
                )
            )

    def action_cun_set_currency_cop(self):
        """Visible recovery for RFQs created before the COP rule was introduced."""
        self.ensure_one()
        if not self.cun_requisition_id:
            raise UserError(_("Esta acción solo aplica a documentos de compra CUN."))
        if self.state not in ("draft", "sent"):
            raise UserError(
                _(
                    "La moneda solo puede normalizarse antes de confirmar la "
                    "Orden de compra."
                )
            )
        cop_currency = self._cun_get_cop_currency()
        if self.currency_id == cop_currency:
            return {"type": "ir.actions.client", "tag": "reload"}

        previous_currency = self.currency_id.display_name
        self.write({"currency_id": cop_currency.id})
        self.message_post(
            body=Markup(
                "<p><strong>Moneda normalizada a COP para el flujo CUN.</strong></p>"
                "<p>Moneda anterior: {}. Los precios adjudicados se conservaron "
                "sin modificación.</p>"
            ).format(escape(previous_currency or "")),
            subtype_xmlid="mail.mt_note",
        )
        self.cun_requisition_id.sudo().message_post(
            body=Markup(
                "<p>La Orden preparada <strong>{}</strong> fue normalizada a moneda "
                "<strong>COP</strong> antes de confirmar la Orden de compra.</p>"
            ).format(escape(self.name or "")),
            subtype_xmlid="mail.mt_note",
        )
        return {"type": "ir.actions.client", "tag": "reload"}

    def _cun_has_signed_service_history(self):
        self.ensure_one()
        return bool(self.cun_service_movement_ids.sudo() or self.cun_service_receipt_ids.sudo().filtered(
            lambda receipt: receipt.state == "signed"))

    def _cun_get_cancel_reissue_blockers(self):
        """Return downstream documents that make OC reissue unsafe."""
        self.ensure_one()
        receipts = self.env["stock.picking"]
        if "picking_ids" in self._fields:
            receipts = self.picking_ids.sudo().filtered(
                lambda picking: picking.picking_type_code == "incoming"
                and picking.state == "done"
                and not picking.return_id
            )
        bills = self.invoice_ids.sudo().filtered(
            lambda move: move.move_type == "in_invoice" and move.state != "cancel"
        )
        return receipts, bills

    def _cun_sync_requisition_from_purchase_state(self, previous_states):
        for order in self.filtered("cun_requisition_id"):
            request = order.cun_requisition_id.sudo()
            previous_state = previous_states.get(order.id)

            if order.state == "purchase" and previous_state != "purchase":
                request.with_context(
                    cun_skip_procurement_transition=True,
                    cun_rfq_system_write=True,
                ).write({"cun_procurement_state": "purchase_order"})

                request._cun_complete_flow_activities(
                    "purchase_review",
                    feedback=_(
                        "Actividad completada automáticamente: la Orden de compra %s fue confirmada."
                    )
                    % order.name,
                )
                if order.cun_requisition_contract_required:
                    signer = order._cun_group_flow_user(
                        "cun_erp_provider_management.group_cun_act_signer",
                        fallback_user=order._cun_flow_coordinator_user(),
                    )
                    request._cun_schedule_flow_activity(
                        "purchase_act_sign",
                        signer,
                        _("Firmar Actas CUN - %s") % order.name,
                        _(
                            "La OC requiere contrato. Complete primero la firma del Acta Inicial; "
                            "el Acta Final se firmará al completar la recepción."
                        ),
                    )
                else:
                    request._cun_schedule_flow_activity(
                        "purchase_send",
                        order._cun_flow_coordinator_user(),
                        _("Enviar OC CUN - %s") % order.name,
                        _(
                            "La Orden ya fue confirmada. Revise el correo, el PDF, productos, "
                            "precios e impuestos en el asistente y envíe la OC al proveedor."
                        ),
                    )

                request.message_post(
                    body=Markup(
                        "<div style='border-left:4px solid #198754;padding:12px 16px;'>"
                        "<p><strong>Orden de compra confirmada.</strong></p>"
                        "<p><strong>Documento:</strong> {}<br/>"
                        "<strong>Confirmada por:</strong> {}<br/>"
                        "<strong>Proveedor:</strong> {}</p>"
                        "<p>La confirmación se realizó mediante el flujo estándar "
                        "de Compras de Odoo.</p>"
                        "</div>"
                    ).format(
                        escape(order.name or ""),
                        escape(self.env.user.display_name or ""),
                        escape(order.partner_id.display_name or ""),
                    ),
                    subtype_xmlid="mail.mt_note",
                )

            elif order.state == "cancel" and previous_state != "cancel":
                request._cun_complete_flow_activities(
                    "purchase_review",
                    "purchase_send",
                    "purchase_act_sign",
                    "purchase_act_provider",
                    "purchase_receive",
                    "purchase_invoice",
                    feedback=_(
                        "Actividad completada automáticamente: la Orden de compra %s fue cancelada."
                    ) % order.name,
                )
                if previous_state in ("purchase", "done"):
                    receipts, bills = order._cun_get_cancel_reissue_blockers()
                    if receipts or bills or order._cun_has_signed_service_history():
                        request.with_context(
                            cun_skip_procurement_transition=True,
                            cun_rfq_system_write=True,
                        ).write({"cun_procurement_state": "oc_cancelled_reaward"})
                        request.message_post(
                            body=Markup(
                                "<div style='border-left:4px solid #dc3545;padding:12px 16px;'>"
                                "<p><strong>Orden de compra cancelada con movimientos posteriores.</strong></p>"
                                "<p><strong>Documento:</strong> {}<br/>"
                                "<strong>Cancelada por:</strong> {}<br/>"
                                "<strong>Recepciones completadas:</strong> {}<br/>"
                                "<strong>Facturas activas:</strong> {}<br/>"
                                "<strong>Documentos de servicio CUN firmados:</strong> {}</p>"
                                "<p>La Requisición no vuelve automáticamente a Lista para compra "
                                "porque recrear la OC duplicaría movimientos reales. Revise primero "
                                "los documentos logísticos/contables asociados.</p>"
                                "</div>"
                            ).format(
                                escape(order.name or ""),
                                escape(self.env.user.display_name or ""),
                                escape(", ".join(receipts.mapped("name")) or "-"),
                                escape(", ".join(bills.mapped("display_name")) or "-"),
                                escape(", ".join(order.cun_service_movement_ids.sudo().mapped("name")) or
                                       (_("Recibido de servicio anterior") if order.cun_legacy_service_receipt_signed else "-")),
                            ),
                            subtype_xmlid="mail.mt_note",
                        )
                        continue

                    other_active = request.cun_purchase_order_ids.filtered(
                        lambda candidate: candidate.id != order.id
                        and candidate.state != "cancel"
                    )
                    if other_active:
                        next_state = (
                            "purchase_order"
                            if any(candidate.state in ("purchase", "done") for candidate in other_active)
                            else "rfq_created"
                        )
                    else:
                        next_state = "oc_cancelled_reaward"

                    request.with_context(
                        cun_skip_procurement_transition=True,
                        cun_rfq_system_write=True,
                    ).write({"cun_procurement_state": next_state})
                    request._cun_complete_flow_activities(
                        "purchase_review",
                        feedback=_(
                            "Actividad completada automáticamente: la Orden de compra %s fue cancelada."
                        )
                        % order.name,
                    )
                    request.message_post(
                        body=Markup(
                            "<div style='border-left:4px solid #f0ad4e;padding:12px 16px;'>"
                            "<p><strong>Orden de compra cancelada.</strong></p>"
                            "<p><strong>Documento:</strong> {}<br/>"
                            "<strong>Cancelada por:</strong> {}</p>"
                            "<p>Como no existen recepciones completadas ni facturas activas, "
                            "la Requisición quedó en <strong>OC cancelada - Requiere nueva adjudicación</strong>. "
                            "La OC y sus Actas se conservan como histórico.</p>"
                            "</div>"
                        ).format(
                            escape(order.name or ""),
                            escape(self.env.user.display_name or ""),
                        ),
                        subtype_xmlid="mail.mt_note",
                    )
                    if not other_active and request.cun_quoting_user_id:
                        request._cun_schedule_flow_activity(
                            "purchase_reissue",
                            request.cun_quoting_user_id,
                            _("Reabrir adjudicación - %s") % request.name,
                            _(
                                "La Orden de compra confirmada fue cancelada sin movimientos "
                                "posteriores. Reabra la adjudicación y seleccione nuevamente un ganador."
                            ),
                        )
                    continue

                other_active = request.cun_purchase_order_ids.filtered(
                    lambda candidate: candidate.id != order.id
                    and candidate.state != "cancel"
                )
                if other_active:
                    if any(candidate.state == "purchase" for candidate in other_active):
                        next_state = "purchase_order"
                    else:
                        next_state = "rfq_created"
                else:
                    next_state = "ready_for_rfq"

                request.with_context(
                    cun_skip_procurement_transition=True,
                    cun_rfq_system_write=True,
                ).write({"cun_procurement_state": next_state})

                request._cun_complete_flow_activities(
                    "purchase_review",
                    feedback=_(
                        "Actividad completada automáticamente: la Orden preparada %s fue cancelada."
                    )
                    % order.name,
                )

                request.message_post(
                    body=Markup(
                        "<div style='border-left:4px solid #f0ad4e;padding:12px 16px;'>"
                        "<p><strong>Orden preparada cancelada.</strong></p>"
                        "<p><strong>Documento:</strong> {}<br/>"
                        "<strong>Cancelada por:</strong> {}</p>"
                        "<p>El documento cancelado se conserva como histórico. "
                        "La Requisición volvió a <strong>Lista para compra</strong>; "
                        "no se reutilizará este documento cancelado.</p>"
                        "</div>"
                    ).format(
                        escape(order.name or ""),
                        escape(self.env.user.display_name or ""),
                    ),
                    subtype_xmlid="mail.mt_note",
                )

                if not other_active and request.cun_quoting_user_id:
                    request._cun_schedule_flow_activity(
                        "purchase_reissue",
                        request.cun_quoting_user_id,
                        _("Preparar nueva OC - %s") % request.name,
                        _(
                            "La Orden preparada anterior fue cancelada y se conserva como "
                            "histórico. Prepare una nueva Orden desde la Requisición."
                        ),
                    )

    def _cun_finalize_service_acceptance(self):
        """Synchronize CUN net service acceptance with native *manual* qty_received.

        No stock moves, no change to ordered quantity/price, no fake receipt for
        services whose received quantity comes from an external native source.
        """
        for order in self.sudo():
            if not order.cun_requisition_id:
                continue
            if order.cun_requisition_contract_required:
                order._cun_require_initial_act_before_receipt()
            changed = False
            for line in order._cun_service_receipt_lines():
                if getattr(line, "qty_received_method", False) != "manual":
                    continue
                accepted = min(max(0.0, order._cun_service_accepted_quantity(line)), line.product_qty)
                if float_compare(accepted, line.qty_received or 0.0,
                                 precision_rounding=line.product_uom_id.rounding or 0.01) != 0:
                    line.with_context(cun_po_line_system_write=True).sudo().write({"qty_received": accepted})
                    changed = True
            if changed:
                order.order_line.invalidate_recordset(["qty_received", "qty_to_invoice"])
                order.invalidate_recordset(["invoice_status"])
        return True

    def _cun_portal_visible_acts(self):
        """Return only Act records the authenticated supplier may see.

        The purchase portal already authorizes access to the PO.  We re-check
        the commercial partner and then read the linked Acts under sudo so a
        company/Act record rule cannot turn the post-sign redirect into a 500.
        """
        self.ensure_one()
        user = self.env.user
        if user._is_public() or not user.has_group("base.group_portal"):
            return self.env["cun.purchase.order.act"]
        user_partner = user.partner_id.sudo().commercial_partner_id
        order_partner = self.sudo().partner_id.commercial_partner_id
        if not user_partner or not order_partner or user_partner.id != order_partner.id:
            return self.env["cun.purchase.order.act"]
        return self.sudo().cun_act_ids.filtered(lambda act: bool(act.provider_invited_at))

    def _cun_require_signed_final_act_before_invoice(self):
        """Both signed Acts are mandatory for any CUN contracted invoice.

        This guard is reused when creating bills from Purchase and when posting
        drafts from Accounting. A partial native stock receipt NEVER bypasses
        the required contractual signatures.
        """
        self.ensure_one()
        if not (self.cun_requisition_id and self.cun_requisition_contract_required):
            return True
        initial = self.cun_initial_act_id.sudo()
        if not initial or initial.order_cancelled or initial.state != 'signed':
            raise UserError(_(
                'La Orden %(order)s requiere el Acta Inicial firmada por CUN '
                'y proveedor antes de facturar. Consulte la pestaña Actas.'
            ) % {'order': self.name})
        final = self.cun_final_act_id.sudo()
        if not final or final.order_cancelled or final.state != 'signed':
            if not self._cun_receipt_is_fully_accepted():
                # Identify which native stock quantities remain outstanding,
                # without claiming they were received or changing the PO.
                missing = []
                for line in self.order_line.filtered(
                    lambda item: not item.display_type
                    and not getattr(item, 'is_downpayment', False)
                    and item.product_id.type == 'consu'
                ):
                    rounding = line.product_uom_id.rounding or 0.01
                    if float_compare(line.qty_received or 0.0, line.product_qty or 0.0,
                                     precision_rounding=rounding) < 0:
                        missing.append('%s: %s de %s %s' % (
                            line.product_id.display_name,
                            line.qty_received or 0.0,
                            line.product_qty or 0.0,
                            line.product_uom_id.name or '',
                        ))
                detail = '; '.join(missing[:5]) or _(
                    'revise los recibidos de bienes y servicios pendientes.'
                )
                raise UserError(_(
                    'No puede facturar la Orden %(order)s porque el Acta Final '
                    'aún no está firmada y la recepción no está completa. '
                    'Recibido: %(detail)s. Complete la entrega o tramite formalmente '
                    'la diferencia antes de firmar el Acta Final con CUN y proveedor.'
                ) % {'order': self.name, 'detail': detail})
            raise UserError(_(
                'No puede facturar la Orden %(order)s hasta que el Acta Final '
                'esté firmada por CUN y proveedor. Estado actual: %(state)s. '
                'Consulte la pestaña Actas.'
            ) % {
                'order': self.name,
                'state': final.state if final else _('Acta Final pendiente'),
            })
        return True

    def _cun_require_ready_for_vendor_bill(self):
        """Bill accepted quantities without bypassing mandatory CUN Acts.

        Odoo's positive qty_to_invoice remains the source of truth.  This check
        does not demand full delivery of every goods line: backorders, returns
        and exchanges continue through stock.picking.
        """
        self.ensure_one()
        if not self.cun_requisition_id:
            return True
        if self.state not in ("purchase", "done"):
            raise UserError(_("Confirme primero la Orden de compra CUN."))
        if not self.cun_po_sent_at:
            raise UserError(_(
                "Primero envíe la Orden de compra al proveedor mediante 'Enviar OC CUN'."
            ))
        self._cun_require_initial_act_before_receipt()
        self._cun_require_signed_final_act_before_invoice()
        # A signed service receipt may update manual quantities before invoicing.
        self._cun_finalize_service_acceptance()
        self.order_line.invalidate_recordset(["qty_received", "qty_to_invoice"])
        self.invalidate_recordset(["invoice_status"])
        if self._cun_invoiceable_accepted_lines():
            return True
        if self.cun_has_service_lines and not self.cun_has_service_accepted_qty and not self.cun_has_received_qty:
            raise UserError(_(
                "Para facturar los servicios firme primero el Recibido de servicio CUN. "
                "Si hay bienes, valide una recepción de Inventario para facturarlos parcialmente."
            ))
        if self.cun_requires_stock_receipt and not self.cun_has_received_qty:
            raise UserError(_(
                "No hay bienes recibidos para facturar. Valide una recepción de "
                "Inventario de Odoo y vuelva a intentarlo."
            ))
        raise UserError(_(
            "No hay cantidades aceptadas pendientes de facturar. Revise las facturas "
            "existentes, los recibidos y las devoluciones. Si la devolución afecta una "
            "factura ya contabilizada, gestione su nota de crédito en Contabilidad."
        ))

    def action_cun_create_vendor_bill(self):
        """Use native Odoo billing on positive accepted quantities only."""
        self.ensure_one()
        if not self.cun_requisition_id:
            raise UserError(_("Esta acción solo aplica a Órdenes de compra CUN."))
        self._cun_require_ready_for_vendor_bill()
        return self.action_create_invoice()

    def action_create_invoice(self, attachment_ids=False):
        """Create standard vendor bills, excluding unaccepted CUN lines.

        Odoo 19 includes *all* purchase lines in the draft, including zero qty
        lines and ordered-quantity services.  We let native Purchase build the
        draft, then remove only lines not yet accepted or not yet billable,
        before exposing it to the user.  This preserves standard invoice taxes,
        links and payment workflows without manufacturing stock movements.
        """
        cun_orders = self.filtered("cun_requisition_id")
        accepted_by_order = {}
        for order in cun_orders:
            order._cun_require_ready_for_vendor_bill()
            accepted_by_order[order.id] = set(order._cun_invoiceable_accepted_lines().ids)

        # Needed to identify *new* draft invoices, not to alter old ones.
        existing = self.mapped("invoice_ids") if cun_orders else self.env["account.move"]
        if cun_orders:
            # Neutralize non-accepted quantities *before* native totals are
            # computed.  Otherwise a negative qty from a supplier return could
            # cause Odoo to transform a new vendor bill into a credit note.
            allowed = [line_id for ids in accepted_by_order.values() for line_id in ids]
            native_orders = self.with_context(
                cun_invoice_accepted_line_ids=allowed,
                cun_invoice_cun_order_ids=list(accepted_by_order),
            )
            result = super(PurchaseOrderCunRequisition, native_orders).action_create_invoice(
                attachment_ids=attachment_ids
            )
        else:
            result = super().action_create_invoice(attachment_ids=attachment_ids)

        if cun_orders:
            self.invalidate_recordset(["invoice_ids", "invoice_status"])
            new_bills = (self.mapped("invoice_ids") - existing).filtered(
                lambda bill: bill.move_type == "in_invoice" and bill.state == "draft"
            )
            for bill in new_bills:
                excluded = bill.invoice_line_ids.filtered(
                    lambda aml: aml.purchase_line_id.order_id.id in accepted_by_order
                    and aml.purchase_line_id.id not in accepted_by_order[aml.purchase_line_id.order_id.id]
                )
                # A CUN bill must never silently include an unaccepted service,
                # an unreceived good or a negative balance from a supplier return.
                if excluded:
                    excluded.unlink()

            for request in cun_orders.mapped("cun_requisition_id").sudo():
                request._cun_sync_post_purchase_flow()
        return result

    def write(self, vals):
        previous_states = {}
        if "state" in vals:
            previous_states = {order.id: order.state for order in self}

        result = super().write(vals)

        if previous_states:
            self._cun_sync_requisition_from_purchase_state(previous_states)
        return result

    def button_draft(self):
        cancelled_cun = self.filtered(
            lambda order: order.cun_requisition_id and order.state == "cancel"
        )
        if cancelled_cun:
            names = ", ".join(cancelled_cun.mapped("name"))
            raise UserError(
                _(
                    "Las Órdenes CUN canceladas no se reactivan. "
                    "Prepare una nueva Orden desde la Requisición correspondiente. "
                    "Documento(s): %s"
                )
                % names
            )
        return super().button_draft()

class PurchaseOrderLineCunLock(models.Model):
    _inherit = "purchase.order.line"

    # Campos únicamente informativos; la línea comercial nativa no se altera.
    cun_qty_accepted = fields.Float(
        string="Aceptado CUN", compute="_compute_cun_receipt_balances",
        digits="Product Unit of Measure",
    )
    cun_qty_pending = fields.Float(
        string="Pendiente CUN", compute="_compute_cun_receipt_balances",
        digits="Product Unit of Measure",
    )
    cun_qty_invoiceable = fields.Float(
        string="Facturable CUN", compute="_compute_cun_receipt_balances",
        digits="Product Unit of Measure",
    )
    cun_received_untaxed = fields.Monetary(
        string="Importe recibido sin IVA", currency_field="currency_id",
        compute="_compute_cun_receipt_balances",
    )
    cun_received_total = fields.Monetary(
        string="Importe recibido con IVA", currency_field="currency_id",
        compute="_compute_cun_receipt_balances",
    )
    cun_pending_total = fields.Monetary(
        string="Importe pendiente con IVA", currency_field="currency_id",
        compute="_compute_cun_receipt_balances",
    )
    cun_invoiceable_total = fields.Monetary(
        string="Importe facturable con IVA", currency_field="currency_id",
        compute="_compute_cun_receipt_balances",
    )

    def _cun_amount_for_quantity(self, quantity):
        """Calcular importe con el motor fiscal nativo; no prorratear un IVA fijo."""
        self.ensure_one()
        if not quantity or not self.order_id.currency_id:
            return 0.0, 0.0
        price = self.price_unit * (1 - (self.discount or 0.0) / 100.0)
        totals = self.tax_ids.with_company(self.company_id).compute_all(
            price,
            currency=self.order_id.currency_id,
            quantity=quantity,
            product=self.product_id,
            partner=self.order_id.partner_id,
            rounding_method=self.order_id.company_id.tax_calculation_rounding_method,
        )
        return totals["total_excluded"], totals["total_included"]

    @api.depends(
        "order_id.cun_requisition_id", "order_id.cun_service_receipt_signed",
        "order_id.cun_service_movement_ids.line_ids.quantity",
        "order_id.cun_service_receipt_ids.line_ids.qty_ordered",
        "product_id.type", "product_qty", "qty_received", "qty_invoiced",
        "qty_to_invoice", "price_unit", "discount", "tax_ids",
        "price_subtotal", "price_total", "display_type", "is_downpayment",
        "currency_id", "order_id.company_id.tax_calculation_rounding_method",
    )
    def _compute_cun_receipt_balances(self):
        for line in self:
            accepted = pending = invoiceable = 0.0
            subtotal = received_total = pending_total = invoiceable_total = 0.0
            if (line.order_id.cun_requisition_id and not line.display_type
                    and not getattr(line, "is_downpayment", False)
                    and line.product_id.type in ("consu", "service")):
                ordered = max(0.0, line.product_qty or 0.0)
                if line.product_id.type == "service":
                    # La firma del recibido CUN es la evidencia de entrega del servicio.
                    accepted = min(ordered, line.order_id._cun_service_accepted_quantity(line))
                else:
                    # Inventario Odoo ofrece cantidad neta: recepciones - devoluciones.
                    accepted = min(ordered, max(0.0, line.qty_received or 0.0))
                pending = max(0.0, ordered - accepted)
                invoiceable = min(
                    max(0.0, accepted - max(0.0, line.qty_invoiced or 0.0)),
                    max(0.0, line.qty_to_invoice or 0.0),
                )
                if accepted:
                    subtotal, received_total = line._cun_amount_for_quantity(accepted)
                if invoiceable:
                    _untaxed_invoiceable, invoiceable_total = line._cun_amount_for_quantity(invoiceable)
                # Garantiza el cuadre con el valor comercial original de la línea.
                pending_total = max(0.0, (line.price_total or 0.0) - received_total)
            line.cun_qty_accepted = accepted
            line.cun_qty_pending = pending
            line.cun_qty_invoiceable = invoiceable
            line.cun_received_untaxed = subtotal
            line.cun_received_total = received_total
            line.cun_pending_total = pending_total
            line.cun_invoiceable_total = invoiceable_total

    def _prepare_account_move_line(self, move=False):
        """Keep Odoo's invoice-line preparation but omit unaccepted CUN qty.

        This transient context is set exclusively by purchase.order during the
        same billing RPC; it never changes ordered or inventory quantities.
        Unaccepted zero-quantity lines are removed from the fresh draft after
        the native action completes.
        """
        vals = super()._prepare_account_move_line(move=move)
        context = self.env.context
        if ("cun_invoice_accepted_line_ids" in context
                and self.order_id.id in context.get("cun_invoice_cun_order_ids", [])
                and not self.display_type):
            if self.id not in context["cun_invoice_accepted_line_ids"]:
                vals["quantity"] = 0.0
            else:
                # Nunca facturar más unidades que las recibidas a satisfacción,
                # aunque la política del producto sea «Cantidades pedidas».
                vals["quantity"] = self.cun_qty_invoiceable
        return vals

    _CUN_PROTECTED_LINE_FIELDS = {
        "product_id",
        "name",
        "product_qty",
        "product_uom_id",
        "price_unit",
        "tax_ids",
        "discount",
    }

    def _cun_raise_if_locked_order_line(self, orders, operation):
        if self.env.context.get("cun_po_line_system_write"):
            return True
        locked = orders.filtered(lambda o: o.cun_requisition_id)
        if locked:
            names = ", ".join(locked.mapped("name"))
            raise UserError(
                _(
                    "No se pueden %(operation)s productos en la Orden CUN %(orders)s. "
                    "Las líneas provienen de la adjudicación aprobada en la Requisición "
                    "y permanecen protegidas para conservar la trazabilidad."
                )
                % {"operation": operation, "orders": names}
            )
        return True

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("cun_po_line_system_write"):
            order_ids = {vals.get("order_id") for vals in vals_list if vals.get("order_id")}
            if order_ids:
                orders = self.env["purchase.order"].browse(order_ids).exists()
                self._cun_raise_if_locked_order_line(orders, _("agregar"))
        return super().create(vals_list)

    def write(self, vals):
        # Las líneas adjudicadas son inmutables desde la OC CUN. La recepción
        # ocurre en stock.picking y no necesita modificar estos campos comerciales.
        if self._CUN_PROTECTED_LINE_FIELDS & set(vals):
            self._cun_raise_if_locked_order_line(self.mapped("order_id"), _("modificar"))
        return super().write(vals)

    def unlink(self):
        self._cun_raise_if_locked_order_line(self.mapped("order_id"), _("eliminar"))
        return super().unlink()

