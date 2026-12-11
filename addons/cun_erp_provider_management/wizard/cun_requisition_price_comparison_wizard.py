import json

from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class CunRequisitionPriceComparisonWizard(models.TransientModel):
    _name = "cun.requisition.price.comparison.wizard"
    _description = "Comparación de ofertas CUN"

    request_id = fields.Many2one(
        "approval.request",
        string="Requisición",
        required=True,
        readonly=True,
    )
    cun_award_mode = fields.Selection(related="request_id.cun_award_mode", readonly=True)
    eligible_invitation_ids = fields.Many2many(
        "cun.requisition.quotation.vendor",
        string="Propuestas disponibles",
        compute="_compute_eligible_invitation_ids",
    )
    winner_invitation_id = fields.Many2one(
        "cun.requisition.quotation.vendor",
        string="Proveedor seleccionado",
        domain="[('id', 'in', eligible_invitation_ids)]",
        help=(
            "Seleccione el proveedor que desea precargar en la adjudicación. "
            "Los valores de la propuesta podrán corregirse después si CUN identifica una diferencia."
        ),
    )
    matrix_choice_json = fields.Text(default="{}", copy=False)
    comparison_html = fields.Html(
        string="Comparación",
        compute="_compute_comparison_html",
        sanitize=False,
        readonly=True,
    )
    selection_reason_preview = fields.Text(
        string="Conclusión / justificación sugerida",
        compute="_compute_selection_reason_preview",
        readonly=True,
        help=(
            "Conclusión generada por el análisis comparativo para el proveedor seleccionado. "
            "Al usar el proveedor desde el comparador, este texto se copia en la Justificación de selección de la Requisición."
        ),
    )
    applied_selection_reason = fields.Text(
        string="Justificación actual de la adjudicación",
        related="request_id.cun_selection_reason",
        readonly=True,
    )
    correction_line_ids = fields.One2many(
        "cun.requisition.price.comparison.correction.line",
        "wizard_id",
        string="Correcciones manuales",
        copy=False,
    )

    product_choice_ids = fields.One2many(
        "cun.requisition.price.comparison.product.choice", "wizard_id",
        string="Productos de la requisición", readonly=True,
    )
    selected_request_line_id = fields.Many2one(
        "approval.product.line", string="Producto en revisión", readonly=True,
    )
    focused_product_name = fields.Char(
        string="Producto seleccionado", compute="_compute_focused_product_name",
    )
    selection_progress = fields.Char(
        string="Avance de selección", compute="_compute_selection_progress",
    )

    @api.depends("selected_request_line_id", "selected_request_line_id.description", "selected_request_line_id.product_id")
    def _compute_focused_product_name(self):
        for wizard in self:
            line = wizard.selected_request_line_id
            wizard.focused_product_name = (
                (line.cun_external_description or line.description or line.product_id.display_name)
                if line else _("Seleccione un producto")
            )

    @api.depends("request_id.product_line_ids.cun_awarded_vendor_id")
    def _compute_selection_progress(self):
        for wizard in self:
            lines = wizard.request_id.product_line_ids
            chosen = len(lines.filtered("cun_awarded_vendor_id"))
            wizard.selection_progress = _("%s de %s productos con proveedor seleccionado") % (chosen, len(lines))

    def action_stage_matrix_choice(self, request_line_id, invitation_id):
        """Stage one winner per product; do not change the requisition yet."""
        self.ensure_one()
        request = self.request_id
        request._cun_check_can_manage_quotation()
        if request.cun_award_mode != "product" or request.cun_procurement_state != "proposal_evaluation" or request.cun_adjudication_state not in ("draft", "correction_required"):
            raise UserError(_("La selección por producto ya no está disponible."))
        line = request.product_line_ids.filtered(lambda item: item.id == int(request_line_id))[:1]
        invitation = self.eligible_invitation_ids.filtered(lambda item: item.id == int(invitation_id))[:1]
        if not line or not invitation:
            raise UserError(_("El producto o la propuesta no están disponibles."))
        offer = invitation.proposal_line_ids.filtered(lambda item: item.request_line_id == line)[:1]
        if not offer or offer.price_unit <= 0:
            raise UserError(_("La propuesta no tiene un precio válido para este producto."))
        selections = json.loads(self.matrix_choice_json or "{}")
        selections[str(line.id)] = invitation.id
        self.matrix_choice_json = json.dumps(selections)
        return True

    def action_apply_matrix_selections(self):
        """Apply staged winners together, then return to requisition for approval."""
        self.ensure_one()
        request = self.request_id
        request._cun_check_can_manage_quotation()
        if request.cun_award_mode != "product" or request.cun_procurement_state != "proposal_evaluation" or request.cun_adjudication_state not in ("draft", "correction_required"):
            raise UserError(_("La requisición no permite modificar ganadores."))
        selected = json.loads(self.matrix_choice_json or "{}")
        missing = [line for line in request.product_line_ids if str(line.id) not in selected]
        if missing:
            labels = [line.cun_external_description or line.description or line.product_id.display_name or str(line.id) for line in missing]
            raise UserError(_("Seleccione un proveedor para cada producto:\n%s") % "\n".join("• " + label for label in labels))
        changes = []
        for line in request.product_line_ids:
            invitation = self.eligible_invitation_ids.filtered(lambda inv: inv.id == int(selected[str(line.id)]))[:1]
            if not invitation:
                raise UserError(_("Una oferta seleccionada ya no está disponible."))
            offer = invitation.proposal_line_ids.filtered(lambda item: item.request_line_id == line)[:1]
            if not offer or offer.price_unit <= 0:
                raise UserError(_("No existe una oferta válida para %s.") % (line.description or line.display_name))
            values, warning = request._cun_values_from_proposal_line_for_award(offer)
            values['cun_awarded_vendor_id'] = invitation.id
            changes.append((line, values, invitation))
        for line, values, invitation in changes:
            line.with_context(cun_adjudication_system_write=True).write(values)
        request.message_post(body=Markup("<p><strong>Selección múltiple desde la matriz de ofertas.</strong></p><ul>" + "".join(
            "<li>{}: {}</li>".format(escape(line.cun_external_description or line.description or line.product_id.display_name or ''), escape(invitation.display_name))
            for line, values, invitation in changes
        ) + "</ul>"))
        return {'type': 'ir.actions.act_window', 'name': _('Requisición %s') % request.name,
                'res_model': 'approval.request', 'res_id': request.id, 'view_mode': 'form', 'target': 'current'}

    def action_finish_product_selection(self):
        """Return to the requisition; do not perform formal approval or generate OC."""
        self.ensure_one()
        request = self.request_id
        request._cun_check_can_manage_quotation()
        if request.cun_award_mode != "product":
            raise UserError(_("Esta acción corresponde a selección por producto."))
        missing = request.product_line_ids.filtered(lambda l: not l.cun_awarded_vendor_id)
        if missing:
            names = [l.cun_external_description or l.description or l.product_id.display_name or str(l.id) for l in missing]
            raise UserError(_("Debe seleccionar un proveedor para cada producto antes de finalizar:\n%s") % "\n".join("• " + n for n in names))
        return {
            "type": "ir.actions.act_window", "name": _("Requisición %s") % request.name,
            "res_model": "approval.request", "res_id": request.id,
            "view_mode": "form", "target": "current",
        }

    focused_offer_line_ids = fields.Many2many(
        "cun.requisition.price.comparison.correction.line",
        compute="_compute_focused_offer_line_ids", string="Ofertas del producto",
    )

    @api.depends("selected_request_line_id", "correction_line_ids")
    def _compute_focused_offer_line_ids(self):
        for wizard in self:
            wizard.focused_offer_line_ids = wizard.correction_line_ids.filtered(
                lambda line: line.request_line_id == wizard.selected_request_line_id
            )

    @api.depends("request_id")
    def _compute_eligible_invitation_ids(self):
        for wizard in self:
            if not wizard.request_id:
                wizard.eligible_invitation_ids = [(5, 0, 0)]
                continue
            wizard.eligible_invitation_ids = wizard.request_id.cun_quotation_vendor_ids.filtered(
                lambda invitation: invitation.proposal_state in ("received", "winner")
                and invitation.proposal_pdf_available
            )

    @api.model_create_multi
    def create(self, vals_list):
        wizards = super().create(vals_list)
        for wizard in wizards:
            if wizard.request_id:
                wizard._cun_refresh_correction_lines()
                wizard._cun_refresh_product_choices()
                wizard.matrix_choice_json = json.dumps({str(line.id): line.cun_awarded_vendor_id.id for line in wizard.request_id.product_line_ids if line.cun_awarded_vendor_id})
                proposed = wizard.request_id.cun_proposed_winner_invitation_id
                if (
                    not wizard.winner_invitation_id
                    and proposed
                    and proposed in wizard.eligible_invitation_ids
                ):
                    wizard.winner_invitation_id = proposed
        return wizards

    def _cun_refresh_correction_lines(self):
        """Mirror proposal values used for manual correction."""
        for wizard in self:
            wizard.request_id._cun_check_can_manage_quotation()
            wizard.correction_line_ids.unlink()

            correction_values = []

            for invitation in wizard.eligible_invitation_ids:
                invitation._cun_ensure_proposal_lines()

                for source_line in invitation.proposal_line_ids.filtered(
                    lambda line: line.request_line_id in wizard.request_id.product_line_ids
                ):
                    correction_values.append(
                        {
                            "wizard_id": wizard.id,
                            "source_line_id": source_line.id,
                            "invitation_id": invitation.id,
                            "request_line_id": source_line.request_line_id.id,
                            "product_label": (
                                source_line.external_description
                                or source_line.description
                                or _("Ítem")
                            ),
                            "quantity": source_line.quantity,
                            "uom_id": source_line.uom_id.id,
                            "price_unit": source_line.price_unit,
                            "tax_percent": source_line.tax_percent,
                        }
                    )

            if correction_values:
                self.env[
                    "cun.requisition.price.comparison.correction.line"
                ].create(correction_values)
        return True

    def _cun_refresh_product_choices(self):
        for wizard in self:
            wizard.product_choice_ids.unlink()
            choices = []
            for request_line in wizard.request_id.product_line_ids:
                choices.append({
                    "wizard_id": wizard.id,
                    "request_line_id": request_line.id,
                })
            if choices:
                self.env["cun.requisition.price.comparison.product.choice"].create(choices)
                wizard.selected_request_line_id = wizard.request_id.product_line_ids[:1].id

    def _format_money(self, amount):
        self.ensure_one()
        currency = self.request_id.company_id.currency_id
        try:
            numeric = float(amount or 0.0)
        except (TypeError, ValueError):
            numeric = 0.0
        value = f"{numeric:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
        symbol = (currency.symbol or currency.name or "").strip()
        return f"{symbol} {value}".strip()

    def _state_badge(self, invitation):
        if invitation.proposal_source == "structured":
            return Markup("<span class='badge text-bg-success'>Estructurada</span>")
        state = invitation.proposal_extraction_state
        if state == "success":
            return Markup("<span class='badge text-bg-success'>Extraída</span>")
        if state == "partial":
            return Markup("<span class='badge text-bg-warning'>Parcial</span>")
        if state == "error":
            return Markup("<span class='badge text-bg-danger'>Revisar</span>")
        return Markup("<span class='badge text-bg-secondary'>Pendiente</span>")

    def _cun_get_provider_context(self, invitations):
        """Build the Odoo-native provider context reused by HTML and justification."""
        self.ensure_one()
        request = self.request_id
        PurchaseOrder = self.env["purchase.order"].sudo()
        provider_context = {}

        for invitation in invitations:
            partner = (
                invitation.partner_id.sudo()
                if invitation.partner_id
                else self.env["res.partner"]
            )
            previous_orders = self.env["purchase.order"]
            if partner:
                previous_orders = PurchaseOrder.search(
                    [
                        ("partner_id", "=", partner.id),
                        ("company_id", "=", request.company_id.id),
                        ("state", "in", ["purchase", "done"]),
                    ],
                    order="date_order desc, id desc",
                )

            location_parts = []
            if partner:
                if partner.city:
                    location_parts.append(partner.city)
                if partner.country_id:
                    location_parts.append(partner.country_id.name)

            last_order_date = (
                previous_orders[:1].date_order.date()
                if previous_orders[:1] and previous_orders[:1].date_order
                else False
            )
            # Historial de desempeño real, consolidado por semestre, sin
            # reemplazar la evaluación comercial previa a la adjudicación.
            scored_orders = previous_orders.filtered('cun_supplier_eval_complete')
            history_score_percent = None
            history_period = False
            history_evaluation_count = 0
            history_phase_scores = {}
            consecutive_low = False
            if scored_orders:
                latest = scored_orders[0]
                history_period = latest.cun_supplier_eval_period
                semester_orders = scored_orders.filtered(
                    lambda po: po.cun_supplier_eval_period == history_period)
                history_score_percent = (
                    sum(semester_orders.mapped('cun_supplier_eval_score')) / len(semester_orders)
                    if semester_orders else None
                )
                history_evaluation_count = len(semester_orders)
                # Información agregada exclusivamente de evaluaciones finalizadas,
                # vinculadas a OC CUN completas y a la compañía de la requisición.
                # No se divulgan respuestas, observaciones ni datos personales.
                phase_values = {'initial': [], 'requester': [], 'closing': []}
                for historical_order in semester_orders:
                    for survey in historical_order.sudo().cun_supplier_evaluation_ids:
                        if survey.state == 'submitted' and survey.phase in phase_values:
                            phase_values[survey.phase].append(float(survey.score))
                history_phase_scores = {
                    phase: sum(values) / len(values)
                    for phase, values in phase_values.items() if values
                }
                consecutive_low = (
                    len(scored_orders) >= 2 and
                    scored_orders[0].cun_supplier_eval_score < 60 and
                    scored_orders[1].cun_supplier_eval_score < 60
                )

            provider_context[invitation.id] = {
                "kind": (
                    _("Proveedor Odoo")
                    if partner and partner.supplier_rank > 0
                    else _("Candidato externo")
                ),
                "vat": invitation.vat or (partner.vat if partner else False) or "—",
                "location": ", ".join(location_parts) or "—",
                "order_count": len(previous_orders),
                "last_order_date": last_order_date,
                "last_order": (
                    fields.Date.to_string(last_order_date)
                    if last_order_date
                    else "—"
                ),
                "supplier_performance_score": history_score_percent,
                "supplier_performance_period": history_period,
                "supplier_formal_evaluated_orders": history_evaluation_count,
                "supplier_phase_scores": history_phase_scores,
                "supplier_consecutive_low": consecutive_low,
            }
        return provider_context

    def _cun_build_assisted_evaluation(
        self, invitations, provider_context, return_details=False
    ):
        """Return explainable commercial scores and analysis HTML.

        The score is advisory only. It never writes the proposed winner and it
        deliberately treats missing values as *not informed*, never as zero.
        """
        self.ensure_one()
        request = self.request_id

        weights = {
            "price": 35.0,
            "delivery": 15.0,
            "payment": 10.0,
            "warranty": 10.0,
            "transport": 5.0,
            "validity": 5.0,
            "completeness": 10.0,
            "history": 10.0,
        }

        def proposal_lines(invitation):
            return invitation.proposal_line_ids.filtered(
                lambda line: line.request_line_id in request.product_line_ids
            )

        def price_complete(invitation):
            lines = proposal_lines(invitation)
            request_line_ids = set(request.product_line_ids.ids)
            proposal_request_line_ids = set(lines.mapped("request_line_id").ids)
            return bool(request_line_ids) and (
                len(lines) == len(request_line_ids)
                and proposal_request_line_ids == request_line_ids
                and all(line.price_unit > 0 for line in lines)
            )

        def commercial_presence(invitation):
            return {
                "delivery": bool(invitation.proposal_delivery_days and invitation.proposal_delivery_days > 0),
                "validity": bool(invitation.proposal_validity_days and invitation.proposal_validity_days > 0),
                "payment": bool(invitation.proposal_payment_term_id),
                "transport": invitation.proposal_transport_included in ("yes", "no"),
                "warranty": bool(invitation.proposal_warranty_months and invitation.proposal_warranty_months > 0),
            }

        comparable_totals = {
            invitation.id: float(invitation.proposal_total_amount or 0.0)
            for invitation in invitations
            if price_complete(invitation) and invitation.proposal_total_amount > 0
        }
        min_total = min(comparable_totals.values()) if comparable_totals else None

        positive_delivery = [
            invitation.proposal_delivery_days
            for invitation in invitations
            if invitation.proposal_delivery_days and invitation.proposal_delivery_days > 0
        ]
        min_delivery = min(positive_delivery) if positive_delivery else None

        positive_validity = [
            invitation.proposal_validity_days
            for invitation in invitations
            if invitation.proposal_validity_days and invitation.proposal_validity_days > 0
        ]
        max_validity = max(positive_validity) if positive_validity else None

        positive_warranty = [
            invitation.proposal_warranty_months
            for invitation in invitations
            if invitation.proposal_warranty_months and invitation.proposal_warranty_months > 0
        ]
        max_warranty = max(positive_warranty) if positive_warranty else None

        today = fields.Date.context_today(self)
        evaluations = {}
        for invitation in invitations:
            presence = commercial_presence(invitation)
            context = provider_context[invitation.id]
            total = comparable_totals.get(invitation.id, 0.0)
            complete_price = invitation.id in comparable_totals

            price_score = (
                weights["price"] * (min_total / total)
                if complete_price and min_total and total
                else 0.0
            )
            delivery_score = (
                weights["delivery"] * (min_delivery / invitation.proposal_delivery_days)
                if min_delivery and presence["delivery"]
                else 0.0
            )
            payment_score = weights["payment"] if presence["payment"] else 0.0
            warranty_score = (
                weights["warranty"] * (invitation.proposal_warranty_months / max_warranty)
                if max_warranty and presence["warranty"]
                else 0.0
            )
            transport_score = (
                weights["transport"]
                if invitation.proposal_transport_included == "yes"
                else 0.0
            )
            validity_score = (
                weights["validity"] * (invitation.proposal_validity_days / max_validity)
                if max_validity and presence["validity"]
                else 0.0
            )
            completeness_count = sum(1 for present in presence.values() if present)
            completeness_score = weights["completeness"] * completeness_count / 5.0

            order_count = int(context.get("order_count") or 0)
            history_count_score = min(order_count, 10) / 10.0 * 7.0
            history_recency_score = 0.0
            last_order_date = context.get("last_order_date")
            if last_order_date:
                days_since = max((today - last_order_date).days, 0)
                if days_since <= 365:
                    history_recency_score = 3.0
                elif days_since <= 730:
                    history_recency_score = 2.0
                elif days_since <= 1095:
                    history_recency_score = 1.0
            history_score = min(weights["history"], history_count_score + history_recency_score)
            # Si existe evaluación formal por OC, su puntuación sustituye al
            # proxy anterior de frecuencia/recencia (mismo peso 10 %).
            # Si no existe, se preserva el comparador anterior sin penalizar.
            if context.get("supplier_performance_score") is not None:
                history_score = weights["history"] * context["supplier_performance_score"] / 100.0

            components = {
                "price": price_score,
                "delivery": delivery_score,
                "payment": payment_score,
                "warranty": warranty_score,
                "transport": transport_score,
                "validity": validity_score,
                "completeness": completeness_score,
                "history": history_score,
            }
            score = sum(components.values())

            missing_labels = []
            presence_labels = {
                "delivery": _("plazo de entrega"),
                "validity": _("validez de la oferta"),
                "payment": _("forma de pago"),
                "transport": _("transporte / cargue / descargue"),
                "warranty": _("garantía"),
            }
            for key, present in presence.items():
                if not present:
                    missing_labels.append(presence_labels[key])

            strengths = []
            cautions = []
            if complete_price and min_total and abs(total - min_total) < 0.01:
                strengths.append(_("Menor valor total: %s") % self._format_money(total))
            elif complete_price and min_total:
                difference = ((total / min_total) - 1.0) * 100.0
                cautions.append(
                    _("Valor total %s (%.1f%% por encima del menor valor).")
                    % (self._format_money(total), difference)
                )
            else:
                cautions.append(
                    _("La propuesta económica tiene ítems sin precio; no participa en la recomendación final.")
                )

            if presence["delivery"] and min_delivery == invitation.proposal_delivery_days:
                strengths.append(_("Mejor plazo de entrega informado: %s días") % invitation.proposal_delivery_days)
            if presence["validity"] and max_validity == invitation.proposal_validity_days:
                strengths.append(_("Mayor validez informada: %s días") % invitation.proposal_validity_days)
            if presence["warranty"] and max_warranty == invitation.proposal_warranty_months:
                strengths.append(_("Mayor garantía informada: %s meses") % invitation.proposal_warranty_months)
            if invitation.proposal_transport_included == "yes":
                strengths.append(_("Incluye transporte, cargue y descargue en el sitio."))
            elif invitation.proposal_transport_included == "no":
                cautions.append(_("No incluye transporte, cargue y descargue en el sitio."))
            if invitation.proposal_payment_term_id:
                strengths.append(
                    _("Forma de pago informada: %s")
                    % invitation.proposal_payment_term_id.display_name
                )
            if completeness_count == 5:
                strengths.append(_("Condiciones comerciales informadas completamente (5/5)."))
            elif missing_labels:
                cautions.append(
                    _("Datos comerciales no informados: %s.") % ", ".join(missing_labels)
                )
            if context.get("supplier_performance_score") is not None:
                strengths.append(_(
                    "Evaluación de desempeño CUN (%s): %.2f/100; aporta %.2f de los 10 puntos del historial. "
                    "Basada en %s OC con evaluación completa.")
                    % (context["supplier_performance_period"],
                       context["supplier_performance_score"], history_score,
                       context.get("supplier_formal_evaluated_orders") or 0))
                if context.get("supplier_consecutive_low"):
                    cautions.append(_("Dos evaluaciones cerradas consecutivas por debajo de 60: revisión de suspensión propuesta, no automática."))
            if order_count and context.get("supplier_performance_score") is None:
                strengths.append(_(
                    "Sin encuestas CUN completas: el historial (%.2f/10) se calcula "
                    "provisionalmente por número y antigüedad de compras anteriores; "
                    "no es una calificación formal del proveedor.") % history_score)
            if order_count:
                history_text = _("%s órdenes de compra previas registradas en Odoo") % order_count
                if context.get("last_order") and context["last_order"] != "—":
                    history_text += _("; última compra: %s") % context["last_order"]
                strengths.append(history_text + ".")
            else:
                cautions.append(_("Sin órdenes de compra previas ni encuestas CUN completas: historial 0/10, sin penalización formal por evaluación."))

            evaluations[invitation.id] = {
                "score": score,
                "components": components,
                "complete_price": complete_price,
                "completeness_count": completeness_count,
                "strengths": strengths,
                "cautions": cautions,
                "total": total,
                "history_source": (
                    "cun_evaluations" if context.get("supplier_performance_score") is not None
                    else "purchase_orders"
                ),
                "formal_score": context.get("supplier_performance_score"),
                "formal_period": context.get("supplier_performance_period"),
                "formal_evaluated_orders": context.get("supplier_formal_evaluated_orders", 0),
                "formal_phase_scores": context.get("supplier_phase_scores") or {},
            }

        ranked = sorted(
            [inv for inv in invitations if evaluations[inv.id]["complete_price"]],
            key=lambda inv: (-evaluations[inv.id]["score"], inv.id),
        )

        def evaluation_cell(data):
            """Mostrar claramente la fuente, evitando inventar notas de evaluación."""
            if data["formal_score"] is None:
                return (
                    "<span class='text-muted small'>Sin evaluación CUN cerrada</span>"
                    "<span class='d-block small text-muted'>Se usa historial de compras</span>"
                )
            return (
                "<strong>{:.1f}/100</strong>"
                "<span class='d-block small text-muted'>{} · {} OC</span>"
            ).format(
                data["formal_score"],
                escape(data["formal_period"] or "—"),
                data["formal_evaluated_orders"],
            )

        def history_total_cell(data):
            """Mostrar el historial como evaluación total /100, no su aporte /10.

            La escala de 100 es solo una presentación del indicador; el aporte
            ponderado al comparador sigue limitado a 10 puntos.
            """
            if data["formal_score"] is not None:
                return (
                    "<strong>Evaluación total: {:.1f}/100</strong>"
                    "<span class='d-block small text-muted'>"
                    "Historial CUN: {} · {} OC con evaluación completa</span>"
                ).format(
                    data["formal_score"],
                    escape(data["formal_period"] or "—"),
                    data["formal_evaluated_orders"],
                )
            # La alternativa por frecuencia/recencia también se presenta /100,
            # pero no se denomina evaluación formal CUN.
            history_total = (
                100.0 * data["components"]["history"] / weights["history"]
                if weights["history"] else 0.0
            )
            return (
                "<strong>Historial de compras: {:.1f}/100</strong>"
                "<span class='d-block small text-muted'>"
                "Sin evaluación CUN completa</span>"
            ).format(history_total)

        ranking_rows = []
        for position, invitation in enumerate(ranked, start=1):
            data = evaluations[invitation.id]
            badge = ""
            if len(ranked) > 1 and position == 1:
                badge = " <span class='badge text-bg-success'>Mejor valorada</span>"
            elif len(ranked) == 1:
                badge = " <span class='badge text-bg-info'>Única evaluable</span>"
            ranking_rows.append(
                "<tr>"
                f"<td>{position}</td>"
                f"<td><strong>{escape(invitation.name or _('Proveedor'))}</strong>{badge}</td>"
                f"<td class='text-end'><strong>{data['score']:.1f}/100</strong></td>"
                f"<td class='text-end'>{escape(self._format_money(data['total']))}</td>"
                f"<td>{evaluation_cell(data)}</td>"
                f"<td class='text-end'>{history_total_cell(data)}</td>"
                f"<td class='text-center'>{data['completeness_count']}/5</td>"
                "</tr>"
            )
        for invitation in invitations.filtered(lambda inv: not evaluations[inv.id]["complete_price"]):
            data = evaluations[invitation.id]
            ranking_rows.append(
                "<tr class='text-muted'>"
                "<td>—</td>"
                f"<td><strong>{escape(invitation.name or _('Proveedor'))}</strong> "
                "<span class='badge text-bg-warning'>Económicamente incompleta</span></td>"
                f"<td class='text-end'>{data['score']:.1f}/100*</td>"
                "<td class='text-end'>—</td>"
                f"<td>{evaluation_cell(data)}</td>"
                f"<td class='text-end'>{history_total_cell(data)}</td>"
                f"<td class='text-center'>{data['completeness_count']}/5</td>"
                "</tr>"
            )

        ranking_html = (
            "<div class='table-responsive mt-2'>"
            "<table class='table table-sm table-bordered align-middle mb-2'>"
            "<thead class='table-light'><tr>"
            "<th style='width:55px'>Pos.</th><th>Proveedor</th>"
            "<th class='text-end'>Puntaje comparativo</th><th class='text-end'>Total ofertado</th>"
            "<th>Evaluación CUN</th><th class='text-end'>Total historial CUN</th>"
            "<th class='text-center'>Datos comerciales</th>"
            "</tr></thead><tbody>"
            + "".join(ranking_rows)
            + "</tbody></table></div>"
        )

        provider_blocks = []
        for invitation in invitations:
            data = evaluations[invitation.id]
            strengths_html = (
                "<ul class='mb-2'>"
                + "".join(f"<li>{escape(item)}</li>" for item in data["strengths"])
                + "</ul>"
                if data["strengths"]
                else "<div class='text-muted mb-2'>Sin fortalezas comparativas suficientes con la información disponible.</div>"
            )
            cautions_html = (
                "<ul class='mb-0'>"
                + "".join(f"<li>{escape(item)}</li>" for item in data["cautions"])
                + "</ul>"
                if data["cautions"]
                else "<div class='text-muted'>Sin observaciones adicionales.</div>"
            )
            component_labels = [
                ("price", _("Precio"), 35),
                ("delivery", _("Entrega"), 15),
                ("payment", _("Pago informado"), 10),
                ("warranty", _("Garantía"), 10),
                ("transport", _("Transporte"), 5),
                ("validity", _("Validez"), 5),
                ("completeness", _("Completitud"), 10),
                ("history", _("Historial"), 10),
            ]
            breakdown = " · ".join(
                f"{escape(label)} {data['components'][key]:.1f}/{maximum}"
                for key, label, maximum in component_labels
            )
            phase_labels = (
                ("initial", _("Inicial - Compras")),
                ("requester", _("Final - Área solicitante")),
                ("closing", _("Final - Compras")),
            )
            if data["formal_score"] is None:
                formal_html = (
                    "<div class='cun-cmp-history-origin'>"
                    "<strong>Sin encuestas CUN completas.</strong> "
                    "Se aplica la regla anterior: compras históricas y recencia; "
                    "no equivale a un resultado de evaluación formal."
                    "</div>"
                )
            else:
                stages = " · ".join(
                    "{}: {:.1f}/100".format(escape(label), data["formal_phase_scores"][key])
                    for key, label in phase_labels if key in data["formal_phase_scores"]
                )
                formal_html = (
                    "<div class='cun-cmp-history-origin'>"
                    "<strong>Evaluación formal CUN:</strong> {:.2f}/100 "
                    "({} · {} OC con evaluación completa). Aporte al comparador: {:.2f}/10."
                    "<div class='small text-muted mt-1'>{}</div></div>"
                ).format(data["formal_score"], escape(data["formal_period"] or "—"),
                         data["formal_evaluated_orders"], data["components"]["history"], stages)
            provider_blocks.append(
                "<div class='border rounded p-3 mb-2'>"
                f"<div class='d-flex justify-content-between gap-2 flex-wrap'><strong>{escape(invitation.name or _('Proveedor'))}</strong>"
                f"<span class='badge text-bg-light border'>{data['score']:.1f}/100</span></div>"
                f"<div class='text-muted small mt-2'><strong>Detalle del puntaje:</strong> {breakdown}</div>"
                + formal_html
                + "<div class='small fw-bold mt-2'>Fortalezas identificadas</div>"
                + strengths_html
                + "<div class='small fw-bold'>Datos a tener en cuenta</div>"
                + cautions_html
                + "</div>"
            )

        if not ranked:
            conclusion = _(
                "No es posible emitir una recomendación comparativa porque ninguna propuesta tiene todos los precios requeridos. "
                "Revise o complete los valores económicos antes de seleccionar un proveedor."
            )
        elif len(ranked) == 1:
            only = ranked[0]
            conclusion = _(
                "%(provider)s es la única propuesta económicamente evaluable en este momento (puntaje informativo: %(score).1f/100). "
                "No existe una segunda propuesta completa para determinar una mejor opción por comparación."
            ) % {
                "provider": only.name or _("Proveedor"),
                "score": evaluations[only.id]["score"],
            }
        else:
            first = ranked[0]
            second = ranked[1]
            first_score = evaluations[first.id]["score"]
            second_score = evaluations[second.id]["score"]
            if abs(first_score - second_score) < 0.05:
                conclusion = _(
                    "Las propuestas de %(first)s y %(second)s obtienen la misma valoración comparativa (%(score).1f/100). "
                    "El comparador no identifica una recomendación única; la decisión debe apoyarse en la revisión del Cotizador."
                ) % {
                    "first": first.name or _("Proveedor"),
                    "second": second.name or _("Proveedor"),
                    "score": first_score,
                }
            else:
                conclusion = _(
                    "Con base en la ponderación definida, %(provider)s presenta la propuesta comercial mejor valorada "
                    "(%(score).1f/100). La conclusión combina precio, condiciones comerciales, completitud y evaluaciones CUN si existen; de lo contrario, historial de compras."
                ) % {
                    "provider": first.name or _("Proveedor"),
                    "score": first_score,
                }

        weights_text = _(
            "Precio 35% · Plazo de entrega 15% · Forma de pago informada 10% · Garantía 10% · "
            "Transporte 5% · Validez 5% · Completitud comercial 10% · Historial del proveedor 10%"
        )
        analysis_html = (
            "<section class='cun-cmp-assisted-summary'>"
            "<div class='cun-cmp-assisted-title'><strong>Evaluación comparativa</strong>"
            f"<span class='fa fa-info-circle cun-help-icon' title='{escape(weights_text)}. "
            "Evaluación informativa: no adjudica automáticamente.' role='img'></span></div>"
            + ranking_html
            + "<details class='cun-cmp-extra-details cun-cmp-history-help'>"
              "<summary><i class='fa fa-info-circle me-1' aria-hidden='true'></i>"
              "¿Qué significan Evaluación CUN, Total historial CUN y Puntaje comparativo?</summary>"
              "<div class='cun-cmp-extra-body small'>"
              "<p class='mb-2'><strong>1. Evaluación CUN:</strong> muestra la nota formal de desempeño "
              "del proveedor, sobre 100, obtenida de órdenes de compra (OC) anteriores de esta compañía "
              "con todas las encuestas requeridas finalizadas. Se promedian las OC del último semestre "
              "que tenga evaluaciones completas. Las encuestas utilizan sus pesos configurados "
              "(predeterminados: Inicial Compras 20 %, Área Solicitante 50 % y Final Compras 30 %). "
              "Una encuesta pendiente no es una calificación de cero.</p>"
              "<p class='mb-2'><strong>2. Total historial CUN:</strong> presenta el indicador histórico "
              "en escala de 0 a 100, con la etiqueta <strong>Evaluación total</strong> cuando existen "
              "evaluaciones CUN completas. Por eso puede coincidir con la columna Evaluación CUN: "
              "ambas usan el mismo consolidado. Si no hay evaluaciones cerradas, la celda muestra "
              "<strong>Historial de compras</strong>, calculado con las compras anteriores: "
              "hasta 7 puntos por cantidad de OC y hasta 3 por antigüedad de la última compra, "
              "equivalentes a un máximo de 100 en esta columna. Ese valor no es una evaluación formal.</p>"
              "<p class='mb-2'><strong>3. Puntaje comparativo:</strong> califica la oferta actual "
              "sobre 100. Suma precio (35), plazo de entrega (15), pago (10), garantía (10), "
              "transporte (5), validez (5), completitud comercial (10) e historial (10). "
              "El historial aporta como máximo <strong>10 de esos 100 puntos</strong>, "
              "no puntos adicionales. Ejemplo: una evaluación histórica de 77,5/100 aporta "
              "7,75 puntos al puntaje comparativo.</p>"
              "<p class='mb-0'>En adjudicación por producto, el historial corresponde a cada "
              "proveedor y no modifica los precios ni los importes adjudicados de los ítems. "
              "El comparador solo recomienda; Compras decide la adjudicación.</p>"
              "</div></details>"
            + "<p class='cun-cmp-conclusion'><strong>Recomendación:</strong> "
            + str(escape(conclusion))
            + "</p>"
            + "<details class='cun-cmp-extra-details'>"
            "<summary>Ver justificaciones y desglose de puntajes</summary>"
            "<div class='cun-cmp-extra-body'>"
            + "".join(provider_blocks)
            + "<p class='text-muted small mb-0'>Las propuestas incompletas no participan en la recomendación final. "
            "El comprador revisa y decide la adjudicación.</p>"
            + "</div></details></section>"
        )
        payload = {
            "html": Markup(analysis_html),
            "conclusion": conclusion,
            "evaluations": evaluations,
            "ranked_ids": [inv.id for inv in ranked],
        }
        return payload if return_details else payload["html"]

    @api.depends(
        "winner_invitation_id",
        "request_id",
        "request_id.cun_selection_reason",
        "request_id.cun_quotation_vendor_ids.proposal_line_ids.price_unit",
        "request_id.cun_quotation_vendor_ids.proposal_line_ids.tax_percent",
        "request_id.cun_quotation_vendor_ids.proposal_line_ids.total_amount",
        "request_id.cun_quotation_vendor_ids.proposal_delivery_days",
        "request_id.cun_quotation_vendor_ids.proposal_validity_days",
        "request_id.cun_quotation_vendor_ids.proposal_payment_term_id",
        "request_id.cun_quotation_vendor_ids.proposal_transport_included",
        "request_id.cun_quotation_vendor_ids.proposal_warranty_months",
    )
    def _compute_selection_reason_preview(self):
        for wizard in self:
            winner = wizard.winner_invitation_id
            invitations = wizard.eligible_invitation_ids
            if not wizard.request_id or not winner or winner not in invitations:
                wizard.selection_reason_preview = False
                continue

            provider_context = wizard._cun_get_provider_context(invitations)
            details = wizard._cun_build_assisted_evaluation(
                invitations, provider_context, return_details=True
            )
            conclusion = details["conclusion"] or ""
            ranked_ids = details["ranked_ids"]
            evaluation = details["evaluations"].get(winner.id, {})

            # If the selected provider is the comparator recommendation (or tied
            # with it), reuse the exact conclusion shown by the comparator.
            use_comparator_conclusion = not ranked_ids or winner.id == ranked_ids[0]
            if ranked_ids and winner.id != ranked_ids[0]:
                first_eval = details["evaluations"].get(ranked_ids[0], {})
                use_comparator_conclusion = abs(
                    float(evaluation.get("score", 0.0))
                    - float(first_eval.get("score", 0.0))
                ) < 0.05

            if use_comparator_conclusion:
                reason = conclusion
            else:
                reason = _(
                    "%(conclusion)s Proveedor seleccionado por el Cotizador: %(provider)s "
                    "(puntaje comparativo: %(score).1f/100). La selección se mantiene como decisión del responsable de compras."
                ) % {
                    "conclusion": conclusion,
                    "provider": winner.name or _("Proveedor"),
                    "score": float(evaluation.get("score", 0.0)),
                }
            wizard.selection_reason_preview = reason.strip()

    @api.depends(
        "request_id",
        "request_id.product_line_ids",
        "request_id.product_line_ids.cun_awarded_vendor_id",
        "matrix_choice_json",
        "request_id.cun_quotation_vendor_ids.proposal_extraction_state",
        "request_id.cun_quotation_vendor_ids.proposal_extraction_message",
        "request_id.cun_quotation_vendor_ids.proposal_extraction_confidence",
        "request_id.cun_quotation_vendor_ids.proposal_line_ids.price_unit",
        "request_id.cun_quotation_vendor_ids.proposal_line_ids.tax_percent",
        "request_id.cun_quotation_vendor_ids.proposal_line_ids.total_amount",
        "request_id.cun_quotation_vendor_ids.proposal_delivery_days",
        "request_id.cun_quotation_vendor_ids.proposal_validity_days",
        "request_id.cun_quotation_vendor_ids.proposal_payment_term_id",
        "request_id.cun_quotation_vendor_ids.proposal_transport_included",
        "request_id.cun_quotation_vendor_ids.proposal_warranty_months",
    )
    def _compute_comparison_html(self):
        for wizard in self:
            request = wizard.request_id
            if not request:
                wizard.comparison_html = False
                continue

            invitations = request.cun_quotation_vendor_ids.filtered(
                lambda invitation: invitation.proposal_state in ("received", "winner")
                and invitation.proposal_pdf_available
            )
            if not invitations:
                wizard.comparison_html = Markup(
                    "<div class='alert alert-warning'>No existen propuestas recibidas para comparar.</div>"
                )
                continue

            # El mismo contexto alimenta cabeceras, matriz por producto y
            # ranking. Así único y múltiple muestran siempre la misma fuente.
            provider_context = wizard._cun_get_provider_context(invitations)
            headers = ["<th class='cun-product-col-header'>Producto</th>"]
            for invitation in invitations:
                rating = provider_context[invitation.id].get("supplier_performance_score")
                if rating is None:
                    performance_header = _("Evaluación CUN: sin encuestas completas")
                    performance_help = _("Se utiliza el historial de compras previas, no una calificación formal.")
                else:
                    performance_header = _("Evaluación CUN: %.1f/100") % rating
                    performance_help = _("Resultado formal del último semestre con evaluaciones completas.")
                if invitation.proposal_source == "structured":
                    source_label = _("Formulario CUN")
                    source_tooltip = _("Datos declarados por el proveedor mediante formulario estructurado CUN, sin extracción del PDF")
                else:
                    source_label = _("PDF histórico")
                    source_tooltip = _("Valores extraídos del PDF histórico. Confianza de extracción: %.0f%%") % (
                        invitation.proposal_extraction_confidence
                    )
                headers.append(
                    "<th class='cun-provider-col-header'>"
                    f"<div class='cun-provider-head-name'>{escape(invitation.name or _('Proveedor'))}</div>"
                    f"<div class='cun-provider-head-badge' title='{escape(source_tooltip)}'>"
                    f"<span class='cun-cmp-source-label'>{escape(source_label)}</span></div>"
                    f"<div class='cun-provider-head-performance' title='{escape(performance_help)}'>"
                    f"{escape(performance_header)}</div>"
                    "</th>"
                )

            rows = []
            product_mode = request.cun_award_mode == 'product'
            try:
                staged = json.loads(wizard.matrix_choice_json or '{}') if product_mode else {}
                if not isinstance(staged, dict):
                    staged = {}
            except (ValueError, TypeError):
                staged = {}
            staged_totals = {inv.id: 0.0 for inv in invitations}
            staged_counts = {inv.id: 0 for inv in invitations}
            for request_line in request.product_line_ids:
                cells = [
                    "<td style='font-weight:600'>"
                    f"{escape(request_line.cun_external_description or request_line.description or _('Ítem'))}"
                    f"<div class='text-muted small'>Cantidad: {request_line.quantity:g} {escape(request_line.product_uom_id.display_name or '')}</div>"
                    "</td>"
                ]

                totals = []
                proposal_by_invitation = {}
                for invitation in invitations:
                    proposal_line = invitation.proposal_line_ids.filtered(
                        lambda line: line.request_line_id == request_line
                    )[:1]
                    proposal_by_invitation[invitation.id] = proposal_line
                    if proposal_line and proposal_line.price_unit > 0:
                        totals.append(proposal_line.total_amount)
                positive_totals = [value for value in totals if value > 0]
                minimum_total = min(positive_totals) if positive_totals else None

                for invitation in invitations:
                    proposal_line = proposal_by_invitation.get(invitation.id)
                    if not proposal_line or proposal_line.price_unit <= 0:
                        cells.append(
                            "<td class='text-muted' style='background:#fafafa'>"
                            "<strong>No ofertado</strong><br/>Revise la propuesta manualmente."
                            "</td>"
                        )
                        continue

                    is_minimum = (
                        minimum_total is not None
                        and abs(proposal_line.total_amount - minimum_total) < 0.01
                    )
                    style = "background:#eef8f0;border:1px solid #b7dfc1" if is_minimum else ""
                    cheapest = (
                        "<div class='small' style='color:#198754;font-weight:700'>Menor total del ítem</div>"
                        if is_minimum
                        else ""
                    )
                    checked_invitation = staged.get(str(request_line.id), request_line.cun_awarded_vendor_id.id or 0)
                    checked = " checked" if int(checked_invitation or 0) == invitation.id else ""
                    if product_mode and checked:
                        staged_totals[invitation.id] += proposal_line.total_amount
                        staged_counts[invitation.id] += 1
                    choice_html = (
                        "<label class='cun-matrix-choice'>"
                        f"<input type='checkbox' class='cun-matrix-check' data-product='{request_line.id}' data-provider='{invitation.id}' "
                        f"data-total='{float(proposal_line.total_amount or 0.0):.6f}' "
                        f"data-label='{escape(request_line.cun_external_description or request_line.description or request_line.product_id.display_name or '')}' "
                        f"data-vendor='{escape(invitation.name or '')}'{checked}/>"
                        "<span>Elegir para este producto</span></label>"
                    ) if request.cun_award_mode == 'product' else ''
                    cells.append(
                        f"<td class='cun-cmp-offer-cell' style='{style}'>"
                        f"<div class='cun-cmp-offer-total'><strong>Total:</strong> {escape(wizard._format_money(proposal_line.total_amount))}</div>"
                        f"<div class='cun-cmp-offer-breakdown'>Sin IVA: {escape(wizard._format_money(proposal_line.price_unit))} "
                        f"<span class='cun-cmp-iva'>· IVA {proposal_line.tax_percent:g}%</span></div>"
                        f"{cheapest}{choice_html}"
                        "</td>"
                    )
                rows.append("<tr>" + "".join(cells) + "</tr>")

            if product_mode:
                total_cells = ["<td><strong>Total preseleccionado (IVA incluido)</strong></td>"]
                for invitation in invitations:
                    count = staged_counts[invitation.id]
                    amount = staged_totals[invitation.id]
                    selected_text = escape(wizard._format_money(amount)) if count else _("No seleccionado")
                    total_cells.append(
                        f"<td><strong class='cun-selected-provider-total' data-provider='{invitation.id}' "
                        f"data-symbol='{escape(request.company_id.currency_id.symbol or request.company_id.currency_id.name or '')}'>"
                        f"{selected_text}</strong>"
                        f"<div class='small text-muted mt-1'>Oferta completa (PDF): "
                        f"{escape(wizard._format_money(invitation.proposal_total_amount))}</div></td>"
                    )
                rows.append("<tr style='border-top:2px solid #6c757d'>" + "".join(total_cells) + "</tr>")
                rows.append(
                    "<tr><td colspan='%s' class='text-end'><strong>Total preseleccionado CUN: "
                    "<span class='cun-selected-grand-total'></span></strong></td></tr>" % (len(invitations) + 1)
                )
            else:
                total_cells = ["<td><strong>Total propuesta original</strong></td>"]
                for invitation in invitations:
                    if invitation.proposal_line_ids and all(
                        line.price_unit > 0 for line in invitation.proposal_line_ids
                    ):
                        total_cells.append(
                            f"<td><strong>{escape(wizard._format_money(invitation.proposal_total_amount))}</strong></td>"
                        )
                    else:
                        total_cells.append("<td class='text-muted'>Incompleto</td>")
                rows.append("<tr style='border-top:2px solid #6c757d'>" + "".join(total_cells) + "</tr>")

            yes_no = {"yes": _("Sí"), "no": _("No"), False: "—"}

            commercial_criteria = [
                (_("Entrega"), lambda inv: f"{inv.proposal_delivery_days} días" if inv.proposal_delivery_days else "—"),
                (_("Validez"), lambda inv: f"{inv.proposal_validity_days} días" if inv.proposal_validity_days else "—"),
                (_("Pago"), lambda inv: inv.proposal_payment_term_id.display_name or "—"),
                (_("Transporte incluido"), lambda inv: yes_no.get(inv.proposal_transport_included, "—")),
                (_("Garantía"), lambda inv: f"{inv.proposal_warranty_months} meses" if inv.proposal_warranty_months else "—"),
            ]
            native_criteria = [
                (_("Tipo"), lambda inv: provider_context[inv.id]["kind"]),
                (_("Documento"), lambda inv: provider_context[inv.id]["vat"]),
                (_("Ubicación"), lambda inv: provider_context[inv.id]["location"]),
                (_("Compras anteriores"), lambda inv: str(provider_context[inv.id]["order_count"])),
                (_("Última OC"), lambda inv: provider_context[inv.id]["last_order"]),
            ]
            provider_detail_cards = []
            for invitation in invitations:
                provider_data = provider_context[invitation.id]
                formal_rating = provider_data.get("supplier_performance_score")
                performance_label = (
                    "{:.1f}/100 ({}; {} OC evaluadas)".format(
                        formal_rating, provider_data.get("supplier_performance_period") or "—",
                        provider_data.get("supplier_formal_evaluated_orders") or 0)
                    if formal_rating is not None else _("Sin evaluaciones CUN completas")
                )
                metadata = commercial_criteria + native_criteria + [
                    (_("Evaluación formal CUN"), lambda inv, value=performance_label: value),
                ]
                details = "".join(
                    "<div class='cun-cmp-meta-item'>"
                    f"<span>{escape(label)}</span><strong>{escape(str(getter(invitation) or '—'))}</strong>"
                    "</div>"
                    for label, getter in metadata
                )
                provider_detail_cards.append(
                    "<section class='cun-cmp-provider-detail'>"
                    f"<h6>{escape(invitation.name or _('Proveedor'))}</h6>"
                    f"<div class='cun-cmp-meta-grid'>{details}</div>"
                    "</section>"
                )
            provider_details_html = (
                "<details class='cun-cmp-extra-details'>"
                "<summary>Condiciones comerciales y antecedentes de proveedores</summary>"
                "<div class='cun-cmp-extra-body'>" + "".join(provider_detail_cards) + "</div></details>"
            )

            extraction_notes = []
            for invitation in invitations:
                if invitation.proposal_source == "structured":
                    origin = _("Valores recibidos mediante el formulario estructurado CUN.")
                else:
                    origin = _("Valores obtenidos desde el PDF histórico de la propuesta.")
                detail = invitation.proposal_extraction_message or ""
                detail_html = (
                    f"<div class='text-muted small'>{escape(detail)}</div>"
                    if detail and detail.strip() != origin.strip()
                    else ""
                )
                extraction_notes.append(
                    f"<li class='mb-1'><strong>{escape(invitation.name or _('Proveedor'))}:</strong> "
                    f"{escape(origin)}{detail_html}</li>"
                )
            notes_html = (
                "<details class='cun-cmp-extra-details'>"
                "<summary>Origen de los datos y mensajes de extracción</summary>"
                "<ul class='cun-cmp-extraction-notes'>" + "".join(extraction_notes) + "</ul>"
                "</details>"
            )
            assisted_evaluation = wizard._cun_build_assisted_evaluation(
                invitations, provider_context
            )

            wizard.comparison_html = Markup(
                "<div class='cun-cmp-scroll' role='region' tabindex='0' "
                "aria-label='Matriz de comparación de ofertas, desplazamiento vertical y horizontal'>"
                "<table class='table table-sm table-bordered align-middle cun-v185-comparison-table'>"
                "<thead><tr>" + "".join(headers) + "</tr></thead>"
                "<tbody>" + "".join(rows) + "</tbody>"
                "</table></div>"
                + provider_details_html
                + str(assisted_evaluation)
                + notes_html
            )

    def action_save_corrections(self):
        self.ensure_one()
        request = self.request_id
        request._cun_check_can_manage_quotation()
        if request.cun_procurement_state != "proposal_evaluation":
            raise UserError(_("La Requisición ya no está en Preparación de adjudicación."))
        if request.cun_adjudication_state not in ("draft", "correction_required"):
            raise UserError(_("La adjudicación ya no puede modificarse."))

        changes = []
        touched_invitations = self.env["cun.requisition.quotation.vendor"]
        for line in self.correction_line_ids:
            source = line.source_line_id
            if not source or source.invitation_id not in self.eligible_invitation_ids:
                continue
            if line.price_unit < 0:
                raise UserError(_("El precio unitario no puede ser negativo."))
            if line.tax_percent < 0 or line.tax_percent > 100:
                raise UserError(_("El IVA debe estar entre 0 y 100%."))

            price_changed = abs((source.price_unit or 0.0) - (line.price_unit or 0.0)) > 0.00001
            tax_changed = abs((source.tax_percent or 0.0) - (line.tax_percent or 0.0)) > 0.00001
            if not price_changed and not tax_changed:
                continue

            old_price = source.price_unit
            old_tax = source.tax_percent
            source.sudo().with_context(cun_proposal_system_write=True).write(
                {
                    "price_unit": line.price_unit,
                    "tax_percent": line.tax_percent,
                }
            )
            touched_invitations |= source.invitation_id
            changes.append(
                {
                    "provider": source.invitation_id.name or _("Proveedor"),
                    "product": source.external_description or source.description or _("Ítem"),
                    "old_price": old_price,
                    "new_price": line.price_unit,
                    "old_tax": old_tax,
                    "new_tax": line.tax_percent,
                }
            )

        if not changes:
            raise UserError(_("No hay correcciones manuales pendientes por guardar."))

        for invitation in touched_invitations:
            total = len(invitation.proposal_line_ids)
            detected = len(invitation.proposal_line_ids.filtered(lambda item: item.price_unit > 0))
            state = "success" if total and detected == total else ("partial" if detected else "error")
            message = _(
                "Valores revisados manualmente en el comparador. %(count)s de %(total)s ítems tienen precio."
            ) % {"count": detected, "total": total}
            invitation.sudo().with_context(cun_invitation_system_write=True).write(
                {
                    "proposal_extraction_state": state,
                    "proposal_extraction_message": message,
                }
            )

        items = Markup("").join(
            Markup(
                "<li><strong>{provider}</strong> — {product}: "
                "precio {old_price} → {new_price}; IVA {old_tax:g}% → {new_tax:g}%</li>"
            ).format(
                provider=escape(change["provider"]),
                product=escape(change["product"]),
                old_price=escape(self._format_money(change["old_price"])),
                new_price=escape(self._format_money(change["new_price"])),
                old_tax=change["old_tax"],
                new_tax=change["new_tax"],
            )
            for change in changes
        )
        request.message_post(
            body=Markup(
                "<div style='border-left:4px solid #d59b00;padding:12px 16px;'>"
                "<p><strong>Corrección manual del comparador de precios CUN.</strong></p>"
                "<p>Corregido por: <strong>{user}</strong>. La evidencia PDF presentada no fue modificada.</p>"
                "<ul>{items}</ul>"
                "<p>Los valores corregidos serán los utilizados si este proveedor se precarga como ganador.</p>"
                "</div>"
            ).format(
                user=escape(self.env.user.display_name or ""),
                items=items,
            ),
            subtype_xmlid="mail.mt_note",
        )

        # Keep the editable mirror aligned with the stored reviewed values.
        self._cun_refresh_correction_lines()
        return {
            "type": "ir.actions.act_window",
            "name": _("Comparación de ofertas - %s") % request.name,
            "res_model": self._name,
            "view_mode": "form",
            "res_id": self.id,
            "target": "new",
        }

    def action_reextract(self):
        self.ensure_one()
        self.request_id._cun_check_can_manage_quotation()
        invitations = self.eligible_invitation_ids
        invitations._cun_extract_prices_from_pdf(force=True)
        self._cun_refresh_correction_lines()
        return {
            "type": "ir.actions.act_window",
            "name": _("Comparación de ofertas - %s") % self.request_id.name,
            "res_model": self._name,
            "view_mode": "form",
            "res_id": self.id,
            "target": "new",
        }

    def action_apply_winner(self):
        self.ensure_one()
        if self.request_id.cun_award_mode == 'product':
            raise UserError(_('En adjudicación por producto, seleccione el ganador de cada línea desde la requisición. El comparador solo ayuda a evaluar ofertas.'))
        request = self.request_id
        request._cun_check_can_manage_quotation()
        if request.cun_procurement_state != "proposal_evaluation":
            raise UserError(_("La Requisición ya no está en Preparación de adjudicación."))
        if request.cun_adjudication_state not in ("draft", "correction_required"):
            raise UserError(_("La adjudicación ya no puede modificarse."))

        winner = self.winner_invitation_id
        if not winner:
            raise UserError(_("Seleccione un proveedor en el comparador."))
        if winner not in self.eligible_invitation_ids:
            raise UserError(_("El proveedor seleccionado no pertenece a las propuestas comparables."))

        missing = winner.proposal_line_ids.filtered(lambda line: line.price_unit <= 0)
        if missing:
            names = ", ".join(
                missing.mapped("request_line_id.cun_external_description")
                or missing.mapped("description")
            )
            raise UserError(
                _(
                    "No se puede precargar este proveedor porque faltan precios extraídos para: %s. "
                    "Revise la propuesta o complete la adjudicación manualmente."
                )
                % names
            )

        selection_reason = (self.selection_reason_preview or "").strip()
        if not selection_reason:
            provider_context = self._cun_get_provider_context(self.eligible_invitation_ids)
            details = self._cun_build_assisted_evaluation(
                self.eligible_invitation_ids, provider_context, return_details=True
            )
            selection_reason = (details.get("conclusion") or "").strip()

        request.with_context(cun_skip_winner_auto_preload=True).write(
            {
                "cun_proposed_winner_invitation_id": winner.id,
                "cun_selection_reason": selection_reason,
            }
        )
        preload_result = request._cun_apply_proposed_winner_economics(
            winner, persist=True
        )
        tax_warnings = preload_result["tax_warnings"]

        warning_html = Markup("")
        if tax_warnings:
            warning_html = Markup("<ul>{}</ul>").format(
                Markup("").join(Markup("<li>{}</li>").format(escape(item)) for item in tax_warnings)
            )

        request.message_post(
            body=Markup(
                "<div style='border-left:4px solid #17659b;padding:12px 16px;'>"
                "<p><strong>Proveedor precargado desde Comparación de ofertas CUN.</strong></p>"
                "<p><strong>Seleccionado por:</strong> {}<br/>"
                "<strong>Proveedor:</strong> {}<br/>"
                "<strong>Total extraído:</strong> {}</p>"
                "<p>Precio unitario e IVA fueron precargados desde la propuesta. El Cotizador puede corregirlos antes de enviar a validación.</p>"
                "<p><strong>Justificación precargada desde la conclusión del comparador:</strong><br/>{}</p>"
                "{}"
                "</div>"
            ).format(
                escape(self.env.user.display_name or ""),
                escape(winner.name or ""),
                escape(self._format_money(winner.proposal_total_amount)),
                escape(selection_reason),
                warning_html,
            ),
            subtype_xmlid="mail.mt_note",
        )
        return {"type": "ir.actions.client", "tag": "reload"}


class CunRequisitionPriceComparisonCorrectionLine(models.TransientModel):
    _name = "cun.requisition.price.comparison.correction.line"
    _description = "Corrección manual de extracción de precios CUN"
    _order = "request_line_id, invitation_id, id"

    wizard_id = fields.Many2one(
        "cun.requisition.price.comparison.wizard",
        string="Comparador",
        required=True,
        ondelete="cascade",
        index=True,
    )
    source_line_id = fields.Many2one(
        "cun.requisition.quotation.line",
        string="Línea extraída",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    invitation_id = fields.Many2one(
        "cun.requisition.quotation.vendor",
        string="Proveedor",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    request_line_id = fields.Many2one(
        "approval.product.line",
        string="Línea de requisición",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    product_label = fields.Char(string="Producto", readonly=True)
    quantity = fields.Float(string="Cantidad", readonly=True)
    uom_id = fields.Many2one("uom.uom", string="Unidad", readonly=True)
    currency_id = fields.Many2one(
        "res.currency",
        string="Moneda",
        related="source_line_id.currency_id",
        readonly=True,
    )
    price_unit = fields.Monetary(
        string="Precio unitario",
        currency_field="currency_id",
    )
    tax_percent = fields.Float(string="IVA (%)")
    total_amount = fields.Monetary(
        string="Total",
        currency_field="currency_id",
        compute="_compute_total_amount",
    )
    source_pdf_available = fields.Boolean(
        related="invitation_id.proposal_source_pdf_available",
        readonly=True,
    )

    @api.depends("quantity", "price_unit", "tax_percent")
    def _compute_total_amount(self):
        for line in self:
            base = (line.quantity or 0.0) * (line.price_unit or 0.0)
            line.total_amount = base * (1.0 + ((line.tax_percent or 0.0) / 100.0))

    is_current_winner = fields.Boolean(
        string="Elegido",
        compute="_compute_is_current_winner",
        help="Esta oferta es la seleccionada actualmente para el producto.",
    )

    @api.depends("request_line_id.cun_awarded_vendor_id", "invitation_id")
    def _compute_is_current_winner(self):
        for line in self:
            line.is_current_winner = bool(
                line.request_line_id and line.invitation_id
                and line.request_line_id.cun_awarded_vendor_id == line.invitation_id
            )

    def action_choose_product_winner(self):
        """Apply one reviewed offer to one request line; never alter other awards.

        The comparison remains advisory: the buyer can still edit the line in
        the requisition and final approval continues through the normal flow.
        """
        self.ensure_one()
        wizard = self.wizard_id
        request = wizard.request_id
        request._cun_check_can_manage_quotation()
        if request.cun_award_mode != 'product':
            raise UserError(_("Esta acción solo aplica a adjudicación por producto."))
        if request.cun_procurement_state != 'proposal_evaluation' or request.cun_adjudication_state not in ('draft', 'correction_required'):
            raise UserError(_("La adjudicación ya no se encuentra en preparación editable."))
        if self.invitation_id not in wizard.eligible_invitation_ids:
            raise UserError(_("La oferta ya no está disponible para esta requisición."))
        if self.request_line_id not in request.product_line_ids:
            raise UserError(_("El producto no pertenece a esta requisición."))
        if self.price_unit <= 0:
            raise UserError(_("La oferta debe tener un precio unitario mayor que cero."))
        if (abs(self.price_unit - self.source_line_id.price_unit) > 0.00001
                or abs(self.tax_percent - self.source_line_id.tax_percent) > 0.00001):
            raise UserError(_("Guarde primero las correcciones de precio e IVA antes de elegir la oferta para este producto."))
        # Apply the current reviewed values using the existing tax-mapping
        # helper, without changing the source PDF or any other award lines.
        proposal = self.source_line_id
        values, warning = request._cun_values_from_proposal_line_for_award(proposal)
        values['cun_awarded_vendor_id'] = self.invitation_id.id
        self.request_line_id.with_context(cun_adjudication_system_write=True).write(values)
        request.message_post(body=Markup(
            '<p><strong>Oferta seleccionada por producto desde el comparador.</strong><br/>'
            'Producto: {}<br/>Proveedor: {}<br/>Usuario: {}</p>'
        ).format(escape(self.product_label or ''), escape(self.invitation_id.display_name), escape(self.env.user.display_name)))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Comparación de ofertas - %s') % request.name,
            'res_model': 'cun.requisition.price.comparison.wizard',
            'view_mode': 'form', 'res_id': wizard.id, 'target': 'new',
        }

    def action_view_pdf(self):
        """Open the official PDF without replacing the comparator dialog.

        Odoo only keeps one nested modal reliably.  Returning an ``act_url``
        with ``target=new`` lets the PDF coexist with the comparison wizard:
        the comparator stays exactly where it is while the browser opens the
        evidence in a separate tab/window.
        """
        self.ensure_one()
        self.wizard_id.request_id._cun_check_can_manage_quotation()
        if not self.invitation_id.proposal_pdf_available:
            raise UserError(_("La propuesta todavía no tiene un PDF oficial almacenado."))
        return {
            "type": "ir.actions.act_url",
            "url": "/cun/compras/propuesta/%s/pdf" % self.invitation_id.id,
            "target": "new",
        }

    def action_view_source_pdf(self):
        """Open provider evidence independently from the comparator modal."""
        self.ensure_one()
        self.wizard_id.request_id._cun_check_can_manage_quotation()
        if not self.invitation_id.proposal_source_pdf_available:
            raise UserError(_("La propuesta todavía no tiene un PDF original del proveedor."))
        return {
            "type": "ir.actions.act_url",
            "url": "/cun/compras/propuesta/%s/pdf-proveedor" % self.invitation_id.id,
            "target": "new",
        }
