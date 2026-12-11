import base64

from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class CunPurchaseOrderSendWizard(models.TransientModel):
    _name = "cun.purchase.order.send.wizard"
    _description = "Enviar Orden de compra CUN"

    order_id = fields.Many2one(
        "purchase.order",
        string="Orden de compra",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Para",
        related="order_id.partner_id",
        readonly=True,
    )
    email_to = fields.Char(string="Correo", required=True)
    subject = fields.Char(string="Asunto", required=True)
    message_html = fields.Html(
        string="Mensaje / observaciones",
        sanitize=True,
        help=(
            "Texto editable que se agrega al correo. Los productos, precios, "
            "impuestos y totales se toman siempre de la Orden de compra y no "
            "se editan desde este envío."
        ),
    )
    order_line_ids = fields.One2many(
        related="order_id.order_line",
        string="Productos",
        readonly=True,
    )
    currency_id = fields.Many2one(
        related="order_id.currency_id",
        readonly=True,
    )
    amount_untaxed = fields.Monetary(
        related="order_id.amount_untaxed",
        currency_field="currency_id",
        readonly=True,
    )
    amount_tax = fields.Monetary(
        related="order_id.amount_tax",
        currency_field="currency_id",
        readonly=True,
    )
    amount_total = fields.Monetary(
        related="order_id.amount_total",
        currency_field="currency_id",
        readonly=True,
    )
    tax_total_display = fields.Char(
        string="IVA / Impuestos aplicados",
        compute="_compute_tax_total_display",
        readonly=True,
    )

    flow_help_html = fields.Html(
        string="Resumen del envío",
        compute="_compute_flow_help_html",
        sanitize=True,
    )
    tax_summary_html = fields.Html(
        string="Detalle tributario",
        compute="_compute_tax_summary_html",
        sanitize=True,
    )


    @api.depends(
        "amount_tax",
        "currency_id",
        "order_id.order_line.tax_ids",
        "order_id.order_line.price_subtotal",
    )
    def _compute_tax_total_display(self):
        for wizard in self:
            order = wizard.order_id
            if not order:
                wizard.tax_total_display = False
                continue
            labels = []
            for line in order.order_line.filtered(lambda item: not item.display_type):
                label = order._cun_purchase_line_tax_label(line)
                if label and label != _("Sin impuesto") and label not in labels:
                    labels.append(label)
            amount = float(wizard.amount_tax or 0.0)
            value = f"{amount:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
            currency = wizard.currency_id
            symbol = ((currency.symbol or currency.name or "") if currency else "").strip()
            amount_text = f"{symbol} {value}".strip()
            taxes_text = ", ".join(labels) if labels else _("Sin impuesto")
            wizard.tax_total_display = _("%(amount)s · %(taxes)s") % {
                "amount": amount_text,
                "taxes": taxes_text,
            }

    @api.depends("order_id.order_line.tax_ids", "order_id.order_line.price_subtotal")
    def _compute_tax_summary_html(self):
        for wizard in self:
            order = wizard.order_id
            if not order:
                wizard.tax_summary_html = False
                continue
            labels = []
            for line in order.order_line.filtered(lambda item: not item.display_type):
                label = order._cun_purchase_line_tax_label(line)
                if label and label != _("Sin impuesto") and label not in labels:
                    labels.append(label)
            if labels:
                wizard.tax_summary_html = Markup(
                    "<div class='alert alert-light border mb-0 py-2 px-3'>"
                    "<strong>IVA / Impuestos aplicados:</strong> {}</div>"
                ).format(escape(", ".join(labels)))
            else:
                wizard.tax_summary_html = Markup(
                    "<div class='text-muted'><strong>IVA / Impuestos:</strong> Sin impuesto.</div>"
                )

    @api.depends("order_id.cun_requisition_id", "order_id.cun_requisition_contract_required")
    def _compute_flow_help_html(self):
        for wizard in self:
            if wizard.order_id.cun_requisition_contract_required:
                wizard.flow_help_html = Markup("Se adjuntarán la Orden de compra, el contrato PDF y el Acta Inicial completamente firmada. El Acta Final se firma al recibir a satisfacción.")
            else:
                wizard.flow_help_html = Markup("Se adjuntará el PDF estándar de esta OC; no se exigen actas contractuales.")


    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        order = self.env["purchase.order"].browse(
            self.env.context.get("default_order_id") or self.env.context.get("active_id")
        ).exists()
        if not order:
            return values
        values.setdefault("order_id", order.id)
        values.setdefault("email_to", order.partner_id.email or "")
        values.setdefault(
            "subject",
            _("Orden de compra CUN %(order)s - %(request)s")
            % {
                "order": order.name,
                "request": order.cun_requisition_id.name or "",
            },
        )
        paragraphs = [
            Markup("<p>Adjuntamos la Orden de compra emitida por la CUN.</p>")
        ]
        if order.cun_awarded_delivery_days or order.cun_awarded_delivery_location:
            paragraphs.append(
                Markup(
                    "<p><strong>Compromiso de entrega adjudicado:</strong><br/>"
                    "Plazo: {} días calendario desde la Orden de compra.<br/>"
                    "Lugar: {}</p>"
                ).format(
                    escape(str(order.cun_awarded_delivery_days or 0)),
                    escape(order.cun_awarded_delivery_location or "Por definir"),
                )
            )
        signed_acts = order._cun_acts_ready_for_email()
        if signed_acts:
            paragraphs.append(
                Markup(
                    "<p>Además se adjuntan como evidencia las Actas que ya están "
                    "completamente firmadas: <strong>{}</strong>.</p>"
                ).format(
                    escape(", ".join(act._cun_act_label() for act in signed_acts))
                )
            )

        default_message = Markup(
            "".join(str(item) for item in paragraphs)
        )

        values.setdefault("message_html", default_message)
        return values

    def action_send(self):
        self.ensure_one()
        order = self.order_id
        if not order.cun_requisition_id:
            raise UserError(_("Esta acción solo aplica a Órdenes de compra CUN."))
        if order.state not in ("purchase", "done"):
            raise UserError(_("Confirme primero la Orden de compra antes de enviarla."))
        # Seguridad transaccional: incluso si alguien abre este asistente
        # directamente, no se puede enviar la OC saltándose la encuesta.
        order._cun_require_evaluation_at_step('send_order')
        if order.cun_supplier_eval_activation_error:
            raise UserError(_('No se pudo preparar la evaluación obligatoria: %s') %
                            order.cun_supplier_eval_activation_error)
        order._cun_require_act_selection()
        if order.cun_requisition_contract_required:
            order._cun_validate_contract_document()
            order._cun_require_initial_act_before_receipt()
        if not self.email_to:
            raise UserError(_("Indique el correo del proveedor."))

        order._cun_acts_ready_for_email()
        act_attachments = order._cun_po_acta_email_attachments()
        contract_attachment = []
        if order.cun_requisition_contract_required and order.cun_contract_pdf_available:
            contract_attachment = [(
                order.cun_contract_document_filename or "Contrato_CUN.pdf",
                base64.b64encode(order._cun_get_contract_pdf_bytes()),
            )]

        # En este flujo usamos adjuntos explícitos. Por eso generamos también
        # el reporte estándar de la Orden de compra y lo añadimos junto al Acta.
        try:
            po_content, _report_type = (
                self.env["ir.actions.report"]
                .sudo()
                .with_context(force_report_rendering=True)
                ._render_qweb_pdf(
                    "purchase.action_report_purchase_order",
                    [order.id],
                )
            )
        except Exception as exc:
            raise UserError(
                _(
                    "No fue posible generar el PDF estándar de la Orden de compra. "
                    "Error: %s"
                )
                % str(exc)
            ) from exc

        if not po_content or not po_content.startswith(b"%PDF-"):
            raise UserError(
                _("Odoo no generó un PDF válido para la Orden de compra.")
            )

        po_filename = "%s.pdf" % (order.name or "Orden_de_compra_CUN")

        template = self.env.ref(
            "cun_erp_provider_management.mail_template_cun_purchase_order_v151",
            raise_if_not_found=False,
        )
        if not template:
            raise UserError(_("No se encontró la plantilla de correo de Orden de compra CUN."))

        try:
            template.with_context(
                cun_po_custom_message=self.message_html or "",
            ).sudo().send_mail(
                order.id,
                force_send=True,
                email_values={
                    "email_to": self.email_to,
                    "subject": self.subject,
                    # mail.template espera el contenido extra en Base64. El PDF
                    # oficial permanece almacenado en S3; esta copia se crea
                    # únicamente como adjunto del correo de salida.
                    "attachments": [(po_filename, base64.b64encode(po_content))]
                    + contract_attachment
                    + [
                        (filename, base64.b64encode(content))
                        for filename, content in act_attachments
                    ],
                },
            )
            order.sudo().write({
                "cun_po_sent_at": fields.Datetime.now(),
                "cun_po_sent_by_user_id": self.env.user.id,
                "cun_po_sent_email": self.email_to,
            })
            order._cun_mark_required_acts_sent(self.email_to)
            order._cun_after_po_sent()
            order.message_post(
                body=order._cun_purchase_order_email_chatter_card(
                    email_to=self.email_to,
                    subject=self.subject,
                    custom_message=self.message_html,
                    success=True,
                ),
                subtype_xmlid="mail.mt_note",
            )
        except Exception as exc:
            order.message_post(
                body=order._cun_purchase_order_email_chatter_card(
                    email_to=self.email_to,
                    subject=self.subject,
                    custom_message=self.message_html,
                    success=False,
                    error=exc,
                ),
                subtype_xmlid="mail.mt_note",
            )
            raise UserError(
                _("No fue posible enviar la Orden de compra CUN. Error: %s") % str(exc)
            ) from exc

        return {"type": "ir.actions.act_window_close"}
