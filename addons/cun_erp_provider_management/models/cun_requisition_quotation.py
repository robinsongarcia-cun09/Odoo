import difflib
import hashlib
import io
import re
import secrets
import unicodedata
from urllib.parse import quote

try:
    import phonenumbers
    from phonenumbers import NumberParseException, PhoneNumberFormat
except ImportError:  # Installed by the native Odoo WhatsApp dependency.
    phonenumbers = None
    NumberParseException = Exception
    PhoneNumberFormat = None

try:
    from PyPDF2 import PdfReader
except ImportError:  # Odoo 19 on Python >= 3.13 uses the renamed pypdf package.
    try:
        from pypdf import PdfReader
    except ImportError:  # pragma: no cover - guarded at runtime with a clear message.
        PdfReader = None


from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..services.s3_service import CunS3Error, CunS3Service
from ..services.url_service import CunUrlService
from ..services.proposal_pdf import build_structured_proposal_pdf
from ..services.pdf_validation import CunPdfValidationError, validate_pdf_upload
from ..services.provider_field_validation import validate_field


CPE_CATEGORY_XMLID = "cun_erp_provider_management.approval_category_cun_goods_services"


def _normalized_vat(value):
    return re.sub(r"[.\s]", "", (value or "")).upper()


def _normalized_email(value):
    return (value or "").strip().lower()


def _cun_whatsapp_e164(value, default_region="CO"):
    """Return a WhatsApp destination in E.164 without changing stored data.

    CUN currently stores Colombian phone numbers in national format (for example
    ``3202579404``).  Meta/WhatsApp needs an international destination, so the
    conversion is intentionally performed only at delivery time.  Numbers that
    already include a country prefix are preserved/normalized by ``phonenumbers``.
    """
    raw_value = (value or "").strip()
    if not raw_value:
        raise ValidationError(_("El proveedor/candidato no tiene teléfono para WhatsApp."))
    if phonenumbers is None:
        raise UserError(_("No está disponible la dependencia phonenumbers requerida por WhatsApp."))
    try:
        parsed = phonenumbers.parse(
            raw_value,
            None if raw_value.startswith("+") else default_region,
        )
    except NumberParseException as exc:
        raise ValidationError(
            _("El teléfono %(phone)s no tiene un formato válido para WhatsApp.", phone=raw_value)
        ) from exc
    if not phonenumbers.is_possible_number(parsed) or not phonenumbers.is_valid_number(parsed):
        raise ValidationError(
            _("El teléfono %(phone)s no es un número válido para WhatsApp.", phone=raw_value)
        )
    return phonenumbers.format_number(parsed, PhoneNumberFormat.E164)


def _cun_normalize_pdf_text(value):
    """Normalize extracted PDF text only for matching; never alter stored PDFs."""
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = value.upper().replace("\xa0", " ")
    return re.sub(r"\s+", " ", value).strip()


def _cun_strip_internal_product_code(value):
    """Remove an Odoo-style leading [default_code] from supplier-facing text."""
    return re.sub(r"^\s*\[[^\]]+\]\s*", "", value or "").strip()


def _cun_external_product_label(request_line):
    """Supplier-facing product label. Internal Odoo references are never required."""
    description = _cun_strip_internal_product_code(request_line.description or "")
    if description:
        return description
    product_name = _cun_strip_internal_product_code(request_line.product_id.name or "")
    if product_name:
        return product_name
    return _cun_strip_internal_product_code(request_line.product_id.display_name or "") or "Ítem"


def _cun_match_tokens(value):
    normalized = _cun_normalize_pdf_text(_cun_strip_internal_product_code(value))
    stopwords = {
        "DE", "DEL", "LA", "EL", "LOS", "LAS", "Y", "O", "PARA", "POR",
        "CON", "EN", "UN", "UNA", "UNIDAD", "UNIDADES", "UND", "ITEM",
        "PRODUCTO", "SERVICIO", "REFERENCIA", "REF",
    }
    return [
        token for token in re.findall(r"[A-Z0-9]+", normalized)
        if len(token) >= 3 and token not in stopwords
    ]


def _cun_description_similarity(pdf_line, candidate):
    """Score 0..1 using business description only, never Odoo default_code."""
    pdf_normalized = _cun_normalize_pdf_text(pdf_line)
    candidate_normalized = _cun_normalize_pdf_text(_cun_strip_internal_product_code(candidate))
    if not pdf_normalized or not candidate_normalized:
        return 0.0
    if candidate_normalized in pdf_normalized:
        return 0.98

    candidate_tokens = set(_cun_match_tokens(candidate_normalized))
    pdf_tokens = set(_cun_match_tokens(pdf_normalized))
    if not candidate_tokens or not pdf_tokens:
        return 0.0
    overlap = len(candidate_tokens & pdf_tokens)
    coverage = overlap / len(candidate_tokens)
    precision = overlap / len(pdf_tokens)
    sequence = difflib.SequenceMatcher(None, candidate_normalized, pdf_normalized).ratio()
    return min(1.0, (0.58 * coverage) + (0.17 * precision) + (0.25 * sequence))


def _cun_parse_pdf_number(raw_value):
    """Parse common Colombian/US money notations extracted from supplier PDFs."""
    value = re.sub(r"[^0-9,.-]", "", raw_value or "").strip()
    if not value or value in {"-", ".", ","}:
        return None

    negative = value.startswith("-")
    value = value.lstrip("-")
    if "." in value and "," in value:
        if value.rfind(",") > value.rfind("."):
            value = value.replace(".", "").replace(",", ".")
        else:
            value = value.replace(",", "")
    elif value.count(".") > 1:
        value = value.replace(".", "")
    elif value.count(",") > 1:
        value = value.replace(",", "")
    elif "," in value:
        tail = value.rsplit(",", 1)[1]
        value = value.replace(",", ".") if len(tail) <= 2 else value.replace(",", "")
    elif "." in value:
        tail = value.rsplit(".", 1)[1]
        if len(tail) == 3:
            value = value.replace(".", "")

    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return -number if negative else number


class ApprovalRequest(models.Model):
    _inherit = "approval.request"

    cun_quotation_deadline = fields.Datetime(
        string="Fecha límite para presentar cotización",
        tracking=True,
        copy=False,
    )

    @api.constrains("cun_quotation_deadline")
    def _cun_check_quotation_deadline_on_save(self):
        """Check the deadline *when edited*, not on every old record write.

        Historical quotations can have expired deadlines legitimately. Do not
        block unrelated state transitions, read operations or cron jobs.
        """
        now = fields.Datetime.now()
        for request in self:
            deadline = request.cun_quotation_deadline
            if not request.cun_is_cpe_request or not deadline:
                continue
            if deadline <= now:
                raise ValidationError(_(
                    "Fecha límite para presentar cotización: debe ser posterior "
                    "a la fecha y hora actual."
                ))
            assigned_at = request.cun_quoting_assigned_at
            if assigned_at and deadline <= assigned_at:
                raise ValidationError(_(
                    "Fecha límite para presentar cotización: debe ser posterior "
                    "a la fecha y hora de asignación del Cotizador CUN."
                ))
    cun_delivery_address = fields.Char(
        string="Dirección de entrega del producto",
        tracking=True,
        copy=False,
        help=(
            "Dirección física/punto de recepción dentro de la sede seleccionada. "
            "La sede y el área se toman de la Requisición CUN."
        ),
    )
    cun_min_offer_validity_days = fields.Integer(
        string="Validez mínima de la oferta (días calendario)",
        tracking=True,
        copy=False,
        default=0,
    )
    cun_min_warranty_months = fields.Integer(
        string="Garantía mínima exigida (meses)",
        tracking=True,
        copy=False,
        default=0,
    )
    cun_delivery_location_display = fields.Char(
        string="Lugar de entrega",
        compute="_compute_cun_delivery_location_display",
    )
    # Do not restrict this relation with field-level ``groups``.
    #
    # The requester/initial approver form never exposes the quotation page; that
    # node is removed from the view architecture with ``groups`` and the
    # invitation model keeps its own ACLs.  Adding groups here makes Odoo raise
    # a technical AccessError when the web client reads approval.request during
    # the requester's normal creation/approval flow, even though the quotation
    # UI is not available to that user.
    cun_quotation_vendor_ids = fields.One2many(
        "cun.requisition.quotation.vendor",
        "request_id",
        string="Proveedores / candidatos invitados",
        copy=False,
    )
    cun_can_manage_quotation = fields.Boolean(
        string="Puede gestionar cotización",
        compute="_compute_cun_can_manage_quotation",
    )
    cun_has_pending_quotation_invitations = fields.Boolean(
        string="Tiene invitaciones pendientes de envío",
        compute="_compute_cun_has_pending_quotation_invitations",
    )
    cun_quotation_cancelled_at = fields.Datetime(
        string="Fecha de cancelación",
        readonly=True,
        copy=False,
        tracking=True,
    )
    cun_quotation_cancelled_by_id = fields.Many2one(
        "res.users",
        string="Cancelada por",
        readonly=True,
        copy=False,
        tracking=True,
    )
    cun_quotation_cancellation_reason = fields.Text(
        string="Motivo de cancelación",
        readonly=True,
        copy=False,
        tracking=True,
    )

    # ------------------------------------------------------------------
    # Adjudicación / validación superior
    # ------------------------------------------------------------------
    cun_adjudication_state = fields.Selection(
        [
            ("draft", "Preparación"),
            ("pending_validation", "Pendiente de validación"),
            ("correction_required", "Corrección requerida"),
            ("approved", "Adjudicación aprobada"),
        ],
        string="Estado de adjudicación",
        default="draft",
        required=True,
        readonly=True,
        copy=False,
        tracking=True,
        index=True,
    )
    cun_proposed_winner_invitation_id = fields.Many2one(
        "cun.requisition.quotation.vendor",
        string="Proveedor propuesto",
        copy=False,
        tracking=True,
        domain="[('request_id', '=', id), ('proposal_state', 'in', ['received', 'winner'])]",
    )
    cun_selection_reason = fields.Text(
        string="Justificación de selección",
        copy=False,
        tracking=True,
    )
    cun_adjudication_validator_user_id = fields.Many2one(
        "res.users",
        string="Validador de adjudicación",
        copy=False,
        tracking=True,
        domain="[('id', 'in', cun_adjudication_validator_user_ids)]",
    )
    cun_adjudication_validator_user_ids = fields.Many2many(
        "res.users",
        string="Validadores disponibles",
        compute="_compute_cun_adjudication_validator_user_ids",
        compute_sudo=True,
    )
    cun_can_validate_adjudication = fields.Boolean(
        string="Puede validar adjudicación",
        compute="_compute_cun_can_validate_adjudication",
    )
    cun_adjudication_submitted_at = fields.Datetime(
        string="Enviada a validación",
        readonly=True,
        copy=False,
    )
    cun_adjudication_submitted_by_id = fields.Many2one(
        "res.users",
        string="Enviada por",
        readonly=True,
        copy=False,
    )
    cun_adjudication_validated_at = fields.Datetime(
        string="Validada el",
        readonly=True,
        copy=False,
    )
    cun_adjudication_validated_by_id = fields.Many2one(
        "res.users",
        string="Validada por",
        readonly=True,
        copy=False,
    )
    cun_comparator_tab_visible = fields.Boolean(
        string="Comparador Cotizador visible",
        default=False,
        copy=False,
        tracking=True,
        help=(
            "Se activa al enviar la adjudicación a validación. Si el Validador "
            "la devuelve se oculta; después de una aprobación permanece visible "
            "como evidencia durante el resto del flujo."
        ),
    )
    cun_comparator_html = fields.Html(
        string="Comparador de propuestas",
        compute="_compute_cun_comparator_html",
        sanitize=False,
        readonly=True,
    )

    cun_adjudication_return_reason = fields.Text(
        string="Último motivo de devolución",
        readonly=True,
        copy=False,
    )
    cun_winner_partner_id = fields.Many2one(
        "res.partner",
        string="Proveedor ganador",
        readonly=True,
        copy=False,
        tracking=True,
    )
    cun_last_onboarding_rejection_reference = fields.Char(
        string="Última solicitud de proveedor rechazada",
        readonly=True,
        copy=False,
    )
    cun_last_onboarding_rejection_reason = fields.Text(
        string="Motivo del último rechazo de proveedor",
        readonly=True,
        copy=False,
    )
    cun_last_onboarding_rejection_at = fields.Datetime(
        string="Último rechazo de proveedor",
        readonly=True,
        copy=False,
    )
    cun_adjudication_untaxed_amount = fields.Monetary(
        string="Subtotal adjudicado",
        currency_field="cun_currency_id",
        compute="_compute_cun_adjudication_amounts",
        store=True,
    )
    cun_adjudication_tax_amount = fields.Monetary(
        string="Impuestos adjudicados",
        currency_field="cun_currency_id",
        compute="_compute_cun_adjudication_amounts",
        store=True,
    )
    cun_adjudication_total_amount = fields.Monetary(
        string="Total adjudicado",
        currency_field="cun_currency_id",
        compute="_compute_cun_adjudication_amounts",
        store=True,
        tracking=True,
    )

    @api.depends(
        "cun_quotation_vendor_ids.invitation_state",
        "cun_quotation_vendor_ids.email_state",
        "cun_quotation_vendor_ids.whatsapp_state",
    )
    def _compute_cun_has_pending_quotation_invitations(self):
        """Show send/retry only while at least one configured channel needs it.

        Email and WhatsApp are independent delivery channels.  A WhatsApp failure
        must never roll back a successfully delivered email (and vice versa).
        WhatsApp only participates in this calculation when the approved CUN
        template is actually available in Odoo.
        """
        user = self.env.user
        # The field is used by invisible form modifiers, including when a
        # regular requester starts a CUN requisition.  Those users have no
        # ACL on cun.requisition.quotation.vendor; never traverse that model
        # during their form read.  This must NOT grant quotation access.
        quotation_reader = any(user.has_group(xmlid) for xmlid in (
            "cun_erp_provider_management.group_cun_requisition_quoting_user",
            "cun_erp_provider_management.group_cun_adjudication_validator",
            "cun_erp_provider_management.group_cun_integral_flow_manager",
            "purchase.group_purchase_manager",
            "base.group_system",
        ))
        for request in self:
            if not quotation_reader:
                request.cun_has_pending_quotation_invitations = False
                continue

            # Computed form indicators must not depend on whether this viewer
            # is the assigned cotizador.  The sensitive vendor records remain
            # governed by their original ACL/ir.rule outside this computation.
            invitations = request.sudo().cun_quotation_vendor_ids
            wa_ready = bool(
                invitations[:1]._cun_get_whatsapp_quotation_template()
            ) if invitations else False
            request.cun_has_pending_quotation_invitations = any(
                invitation.invitation_state == "draft"
                or invitation.email_state == "error"
                or (wa_ready and invitation.whatsapp_state in ("pending", "error", "not_configured"))
                for invitation in invitations
            )

    @api.depends(
        "cun_site_id",
        "cun_site_id.name",
        "cun_requester_department_id",
        "cun_requester_department_id.name",
        "cun_delivery_address",
    )
    def _compute_cun_delivery_location_display(self):
        for request in self:
            parts = []
            if request.cun_site_id:
                parts.append(_("Sede: %s") % request.cun_site_id.display_name)
            elif request.cun_site:
                parts.append(_("Sede: %s") % request.cun_site)
            if request.cun_requester_department_id:
                parts.append(_("Área: %s") % request.cun_requester_department_id.display_name)
            if request.cun_delivery_address:
                parts.append(_("Dirección: %s") % request.cun_delivery_address)
            request.cun_delivery_location_display = " · ".join(parts)

    @api.constrains("cun_min_offer_validity_days", "cun_min_warranty_months")
    def _check_cun_commercial_requirements(self):
        for request in self:
            if request.cun_min_offer_validity_days < 0:
                raise ValidationError(_("La validez mínima de la oferta no puede ser negativa."))
            if request.cun_min_warranty_months < 0:
                raise ValidationError(_("La garantía mínima exigida no puede ser negativa."))

    def _compute_cun_adjudication_validator_user_ids(self):
        group = self.env.ref(
            "cun_erp_provider_management.group_cun_adjudication_validator",
            raise_if_not_found=False,
        )
        Users = self.env["res.users"].sudo()

        for request in self:
            if not group or not request.company_id:
                request.cun_adjudication_validator_user_ids = [(5, 0, 0)]
                continue

            validators = Users.search(
                [
                    ("active", "=", True),
                    ("share", "=", False),
                    ("all_group_ids", "in", group.id),
                    ("company_ids", "in", request.company_id.id),
                ],
                order="name",
            )
            request.cun_adjudication_validator_user_ids = validators

    @api.depends("cun_adjudication_validator_user_id")
    @api.depends_context("uid")
    def _compute_cun_can_validate_adjudication(self):
        user = self.env.user
        is_system_admin = user.has_group("base.group_system")
        is_integral_manager = user.has_group(
            "cun_erp_provider_management.group_cun_integral_flow_manager"
        )
        for request in self:
            request.cun_can_validate_adjudication = bool(
                is_system_admin
                or is_integral_manager
                or (
                    request.cun_adjudication_validator_user_id
                    and request.cun_adjudication_validator_user_id == user
                    and user.has_group(
                        "cun_erp_provider_management.group_cun_adjudication_validator"
                    )
                )
            )

    @api.depends(
        "product_line_ids.cun_awarded_untaxed_amount",
        "product_line_ids.cun_awarded_tax_amount",
        "product_line_ids.cun_awarded_total_amount",
    )
    def _compute_cun_adjudication_amounts(self):
        for request in self:
            request.cun_adjudication_untaxed_amount = sum(
                request.product_line_ids.mapped("cun_awarded_untaxed_amount")
            )
            request.cun_adjudication_tax_amount = sum(
                request.product_line_ids.mapped("cun_awarded_tax_amount")
            )
            request.cun_adjudication_total_amount = sum(
                request.product_line_ids.mapped("cun_awarded_total_amount")
            )

    @api.depends("cun_quoting_user_id")
    @api.depends_context("uid")
    def _compute_cun_can_manage_quotation(self):
        user = self.env.user
        is_purchase_manager = user.has_group("purchase.group_purchase_manager")
        is_system_admin = user.has_group("base.group_system")
        is_integral_manager = user.has_group(
            "cun_erp_provider_management.group_cun_integral_flow_manager"
        )
        for request in self:
            request.cun_can_manage_quotation = bool(
                is_integral_manager
                or is_purchase_manager
                or is_system_admin
                or (
                    request.cun_quoting_user_id
                    and request.cun_quoting_user_id == user
                )
            )

    def action_cun_open_cancel_quotation_wizard(self):
        self.ensure_one()
        self._cun_check_can_manage_quotation()

        if self.request_status != "approved":
            raise UserError(
                _("Solo puede cancelarse una Requisición que ya fue aprobada.")
            )

        if self.cun_procurement_state not in {
            "quotation_management",
            "quotation_sent",
            "waiting_proposals",
            "proposal_evaluation",
        }:
            raise UserError(
                _(
                    "La Requisición solo puede cancelarse durante "
                    "Gestión de cotización."
                )
            )

        return {
            "type": "ir.actions.act_window",
            "name": _("Cancelar Requisición de compras"),
            "res_model": "cun.requisition.cancel.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                **self.env.context,
                "default_request_id": self.id,
            },
        }

    def _cun_cancel_quotation(self, reason):
        self.ensure_one()
        self._cun_check_can_manage_quotation()

        reason = (reason or "").strip()
        if not reason:
            raise ValidationError(_("El motivo de cancelación es obligatorio."))

        if self.request_status != "approved":
            raise UserError(_("La Requisición debe estar aprobada."))

        if self.cun_procurement_state not in {
            "quotation_management",
            "quotation_sent",
            "waiting_proposals",
            "proposal_evaluation",
        }:
            raise UserError(
                _("La Requisición ya no se encuentra en Gestión de cotización.")
            )

        invitations = self.cun_quotation_vendor_ids.sudo()
        if invitations:
            invitations.with_context(cun_invitation_system_write=True).write(
                {
                    "invitation_state": "cancelled",
                    "access_token_digest": False,
                    "whatsapp_access_token_digest": False,
                    "access_token_issued_at": False,
                }
            )

        self._cun_complete_flow_activities(
            "manage_quotation",
            "review_proposal",
            "prepare_adjudication",
            feedback=_(
                "Actividad cerrada automáticamente porque la Requisición CUN fue cancelada."
            ),
        )

        self.with_context(cun_skip_procurement_transition=True).sudo().write(
            {
                "cun_procurement_state": "cancelled",
                "cun_quotation_cancelled_at": fields.Datetime.now(),
                "cun_quotation_cancelled_by_id": self.env.user.id,
                "cun_quotation_cancellation_reason": reason,
            }
        )

        self.message_post(
            body=Markup(
                "<div style='border-left:4px solid #dc3545;padding:12px 16px;'>"
                "<p><strong>Requisición de compras cancelada.</strong></p>"
                "<p><strong>Cancelada por:</strong> {}<br/>"
                "<strong>Motivo:</strong> {}</p>"
                "<p>La recepción de propuestas quedó cerrada y los accesos "
                "seguros de los proveedores/candidatos fueron invalidados.</p>"
                "<p>No se generó ninguna RFQ ni Orden de compra por esta acción.</p>"
                "</div>"
            ).format(
                escape(self.env.user.display_name or ""),
                escape(reason),
            ),
            subtype_xmlid="mail.mt_note",
        )
        return True

    def _cun_get_linked_purchase_orders(self):
        self.ensure_one()
        PurchaseOrder = self.env["purchase.order"].sudo()
        orders = PurchaseOrder.browse()

        for field_name in ("purchase_order_ids", "purchase_order_id"):
            if field_name in self._fields:
                value = self[field_name]
                if value and value._name == "purchase.order":
                    orders |= value.sudo()

        for field_name in (
            "approval_request_id",
            "approval_id",
            "approval_request_ids",
        ):
            if field_name not in PurchaseOrder._fields:
                continue
            field = PurchaseOrder._fields[field_name]
            if field.type == "many2many":
                orders |= PurchaseOrder.search([(field_name, "in", self.id)])
            else:
                orders |= PurchaseOrder.search([(field_name, "=", self.id)])

        return orders

    def action_cun_delete_cancelled_requisition(self):
        self.ensure_one()
        user = self.env.user
        can_delete = (
            user.has_group("purchase.group_purchase_manager")
            or user.has_group("base.group_system")
        )
        if not can_delete:
            raise AccessError(
                _(
                    "Solo un Gerente/Administrador de Compras puede eliminar "
                    "definitivamente una Requisición cancelada."
                )
            )

        if not self.cun_is_cpe_request or self.cun_procurement_state != "cancelled":
            raise UserError(
                _("Solo pueden eliminarse por esta acción Requisiciones CUN canceladas.")
            )

        purchase_orders = self._cun_get_linked_purchase_orders()
        if purchase_orders:
            refs = ", ".join(purchase_orders.mapped("name"))
            raise UserError(
                _(
                    "No es posible eliminar la Requisición porque ya tiene "
                    "RFQ/Orden(es) de compra relacionada(s): %s"
                )
                % refs
            )

        invitations = self.cun_quotation_vendor_ids.sudo()
        for invitation in invitations:
            if invitation.proposal_storage_key:
                deleted = invitation._cun_delete_s3_key(
                    invitation.proposal_storage_key,
                    invitation.proposal_s3_bucket,
                    raise_exception=False,
                )
                if not deleted:
                    raise UserError(
                        _(
                            "No se pudo eliminar de AWS S3 el PDF de propuesta "
                            "de %s. La Requisición NO fue eliminada."
                        )
                        % invitation.name
                    )

        if invitations:
            invitations.with_context(cun_invitation_system_unlink=True).unlink()

        self.sudo().unlink()

        return self.env["approval.request"].action_cun_open_my_purchase_requisitions()

    def action_cun_start_adjudication_preparation(self):
        """Close proposal reception and move explicitly to adjudication preparation."""
        self.ensure_one()
        self._cun_check_can_manage_quotation()

        if self.request_status != "approved":
            raise UserError(_("La Requisición debe estar aprobada."))

        if self.cun_procurement_state not in ("quotation_sent", "waiting_proposals"):
            raise UserError(
                _(
                    "Solo puede iniciar la preparación de adjudicación mientras "
                    "la Requisición está en Gestión de cotización."
                )
            )

        valid_proposals = self.cun_quotation_vendor_ids.filtered(
            lambda invitation: (
                invitation.proposal_state in ("received", "winner")
                and invitation.proposal_pdf_available
                and invitation.proposal_submitted_at
                and self.cun_quotation_deadline
                and invitation.proposal_submitted_at <= self.cun_quotation_deadline
            )
        )
        if not valid_proposals:
            raise ValidationError(
                _(
                    "Debe existir al menos una propuesta PDF recibida dentro de "
                    "la fecha límite antes de iniciar la adjudicación."
                )
            )

        self.with_context(
            cun_skip_procurement_transition=True,
            cun_adjudication_system_write=True,
        ).sudo().write(
            {
                "cun_procurement_state": "proposal_evaluation",
                "cun_adjudication_state": (
                    "correction_required"
                    if self.cun_adjudication_state == "correction_required"
                    else "draft"
                ),
            }
        )

        self._cun_complete_flow_activities(
            "manage_quotation",
            "review_proposal",
            feedback=_(
                "Actividad completada automáticamente: se cerró la recepción de propuestas "
                "y la Requisición pasó a Preparación de adjudicación."
            ),
        )
        if self.cun_quoting_user_id:
            self._cun_schedule_flow_activity(
                "prepare_adjudication",
                self.cun_quoting_user_id,
                _("Preparar adjudicación CUN - %s") % self.name,
                _(
                    "Revise las propuestas recibidas, seleccione el proveedor propuesto, "
                    "registre la justificación, precios, impuestos y Validador de adjudicación."
                ),
            )

        self.message_post(
            body=Markup(
                "<div style='border-left:4px solid #17659b;padding:12px 16px;'>"
                "<p><strong>Recepción cerrada. Inicia la preparación de "
                "adjudicación.</strong></p>"
                "<p>Propuestas válidas recibidas: <strong>{}</strong>.</p>"
                "<p>Desde este momento no se reciben nuevas propuestas ni "
                "reemplazos. Si es necesario volver a recibir archivos, un "
                "Gerente de Compras puede usar <strong>Reabrir recepción</strong> "
                "antes de enviar la adjudicación a validación.</p>"
                "</div>"
            ).format(escape(str(len(valid_proposals)))),
            subtype_xmlid="mail.mt_note",
        )

        return {"type": "ir.actions.client", "tag": "reload"}

    def _cun_values_from_proposal_line_for_award(self, proposal_line):
        """Build adjudication values from one received proposal line.

        This is the single source used both by the price comparator and by a
        direct manual selection of ``Proveedor propuesto``.  Keeping it here
        prevents the two entry paths from producing different prices/taxes.
        """
        self.ensure_one()
        values = {
            "cun_awarded_price_unit": proposal_line.price_unit or 0.0,
        }

        same_as_submitted = abs(
            (proposal_line.tax_percent or 0.0)
            - (proposal_line.provider_tax_percent or 0.0)
        ) <= 0.0001
        tax = (
            proposal_line.provider_tax_id
            if same_as_submitted
            else self.env["account.tax"]
        )
        if not tax:
            tax = self.env["account.tax"].cun_supplier_tax_for_percentage(
                self.company_id,
                proposal_line.tax_percent,
                include_disabled=True,
            )
        if not tax and proposal_line.tax_percent > 0:
            # Compatibility with historical/manual proposals that only stored
            # a percentage and predate the explicit CUN supplier-tax mapping.
            tax = self.env["account.tax"].search(
                [
                    ("company_id", "=", self.company_id.id),
                    ("type_tax_use", "in", ["purchase", "none"]),
                    ("amount_type", "=", "percent"),
                    ("amount", "=", proposal_line.tax_percent),
                    ("active", "=", True),
                ],
                order="type_tax_use desc, sequence, id",
                limit=1,
            )

        if tax:
            values["cun_awarded_tax_ids"] = [(6, 0, tax.ids)]
            warning = False
        else:
            values["cun_awarded_tax_ids"] = [(5, 0, 0)]
            warning = (
                _(
                    "El IVA %(tax)s%% presentado no tiene un impuesto Odoo de "
                    "Compras disponible para %(product)s."
                )
                % {
                    "tax": proposal_line.tax_percent,
                    "product": (
                        proposal_line.request_line_id.cun_external_description
                        or proposal_line.description
                        or _("Ítem")
                    ),
                }
                if proposal_line.tax_percent > 0
                else False
            )
        return values, warning

    @staticmethod
    def _cun_persisted_record_id(record):
        """Return the database id behind an onchange pseudo-record.

        Odoo executes ``@api.onchange`` on virtual records (``NewId``).  For an
        already-saved requisition/line, ``record._origin`` points to the real
        database record.  Comparing the virtual record directly with a normal
        Many2one record produces a false negative even when both refer to the
        same requisition.
        """
        if not record:
            return False
        origin = getattr(record, "_origin", False)
        if origin and origin.id:
            return origin.id
        record_id = getattr(record, "id", False)
        return record_id if isinstance(record_id, int) else False

    def _cun_winner_belongs_to_request(self, winner):
        """Compare requisition identity safely in normal and onchange flows."""
        self.ensure_one()
        if not winner or not winner.request_id:
            return False
        request_id = self._cun_persisted_record_id(self)
        winner_request_id = self._cun_persisted_record_id(winner.request_id)
        return bool(request_id and winner_request_id and request_id == winner_request_id)

    def _cun_apply_proposed_winner_economics(self, winner=None, persist=False):
        """Preload winner prices/taxes into the adjudication lines.

        ``persist=False`` is used by ``onchange`` so the user sees the values
        immediately without writing to the database.  ``persist=True`` is used
        by server-side flows such as the comparator or a direct RPC write.
        Missing/zero proposal prices are intentionally left at zero so the
        Cotizador can complete them manually; final adjudication validation
        remains the authority that blocks incomplete economics.
        """
        self.ensure_one()
        winner = winner or self.cun_proposed_winner_invitation_id
        if not winner:
            return {"missing": [], "tax_warnings": []}
        if not self._cun_winner_belongs_to_request(winner):
            raise ValidationError(
                _("El proveedor propuesto no pertenece a esta Requisición.")
            )

        winner._cun_ensure_proposal_lines()
        proposal_by_request_line = {
            self._cun_persisted_record_id(line.request_line_id): line
            for line in winner.proposal_line_ids
            if self._cun_persisted_record_id(line.request_line_id)
        }
        missing = []
        tax_warnings = []

        for request_line in self.product_line_ids:
            request_line_id = self._cun_persisted_record_id(request_line)
            proposal_line = proposal_by_request_line.get(request_line_id)
            if not proposal_line or proposal_line.price_unit <= 0:
                values = {
                    "cun_awarded_price_unit": 0.0,
                    "cun_awarded_tax_ids": [(5, 0, 0)],
                }
                missing.append(
                    request_line.cun_external_description
                    or request_line.description
                    or request_line.product_id.display_name
                    or _("Ítem")
                )
            else:
                values, tax_warning = self._cun_values_from_proposal_line_for_award(
                    proposal_line
                )
                if tax_warning:
                    tax_warnings.append(tax_warning)

            if persist:
                request_line.with_context(
                    cun_adjudication_system_write=True
                ).write(values)
            else:
                request_line.update(values)

        return {"missing": missing, "tax_warnings": tax_warnings}

    @api.onchange("cun_proposed_winner_invitation_id")
    def _onchange_cun_proposed_winner_invitation_id(self):
        """Make direct supplier selection behave like the comparator path."""
        for request in self:
            if not request.cun_is_cpe_request:
                continue
            if not request.cun_proposed_winner_invitation_id:
                for line in request.product_line_ids:
                    line.update(
                        {
                            "cun_awarded_price_unit": 0.0,
                            "cun_awarded_tax_ids": [(5, 0, 0)],
                        }
                    )
                continue

            result = request._cun_apply_proposed_winner_economics(persist=False)
            messages = []
            if result["missing"]:
                messages.append(
                    _(
                        "No se pudieron precargar precios para: %s. Complete esos "
                        "valores manualmente antes de enviar a validación."
                    )
                    % ", ".join(result["missing"])
                )
            messages.extend(result["tax_warnings"])
            if messages:
                return {
                    "warning": {
                        "title": _("Proveedor cargado con observaciones"),
                        "message": "\n".join(messages),
                    }
                }

    def _cun_validate_adjudication_payload(self):
        self.ensure_one()

        if self.request_status != "approved":
            raise UserError(_("La Requisición debe estar aprobada."))

        if self.cun_procurement_state != "proposal_evaluation":
            raise UserError(
                _(
                    "Primero cierre la recepción de propuestas e ingrese a "
                    "Preparación de adjudicación."
                )
            )

        winner = self.cun_proposed_winner_invitation_id
        if not winner:
            raise ValidationError(_("Seleccione el proveedor propuesto."))

        if not self._cun_winner_belongs_to_request(winner):
            raise ValidationError(
                _("El proveedor propuesto no pertenece a esta Requisición.")
            )

        if winner.proposal_state not in ("received", "winner"):
            raise ValidationError(
                _("Solo puede proponerse un proveedor con propuesta recibida.")
            )

        if not winner.proposal_pdf_available:
            raise ValidationError(
                _("La propuesta seleccionada no tiene un PDF disponible.")
            )

        if (
            not winner.proposal_submitted_at
            or not self.cun_quotation_deadline
            or winner.proposal_submitted_at > self.cun_quotation_deadline
        ):
            raise ValidationError(
                _(
                    "La propuesta seleccionada no fue recibida dentro de la "
                    "fecha límite de la Requisición."
                )
            )

        if not (self.cun_selection_reason or "").strip():
            raise ValidationError(_("La justificación de selección es obligatoria."))

        validator = self.cun_adjudication_validator_user_id
        if not validator:
            raise ValidationError(_("Seleccione el Validador de adjudicación."))

        group = self.env.ref(
            "cun_erp_provider_management.group_cun_adjudication_validator",
            raise_if_not_found=False,
        )
        if not group or group not in validator.all_group_ids:
            raise ValidationError(
                _(
                    "%s no tiene el rol Validador de adjudicación CUN."
                )
                % validator.display_name
            )

        if self.company_id not in validator.company_ids:
            raise ValidationError(
                _("El Validador seleccionado no pertenece a la compañía de la Requisición.")
            )

        if not self.product_line_ids:
            raise ValidationError(_("La Requisición no tiene líneas para adjudicar."))

        missing_prices = self.product_line_ids.filtered(
            lambda line: line.cun_awarded_price_unit <= 0
        )
        if missing_prices:
            raise ValidationError(
                _(
                    "Todos los ítems deben tener un precio unitario mayor a cero "
                    "antes de enviar la adjudicación."
                )
            )

        if self.cun_total_approved_budget <= 0:
            raise ValidationError(
                _("La Requisición no tiene un presupuesto aprobado válido.")
            )

        if self.cun_adjudication_total_amount <= 0:
            raise ValidationError(_("El total adjudicado debe ser mayor a cero."))

        if self.cun_adjudication_total_amount > self.cun_total_approved_budget:
            raise ValidationError(
                _(
                    "El total adjudicado (%(total)s) supera el presupuesto "
                    "aprobado de la Requisición (%(budget)s)."
                )
                % {
                    "total": self.cun_adjudication_total_amount,
                    "budget": self.cun_total_approved_budget,
                }
            )

        return True

    def action_cun_view_proposed_winner_pdf(self):
        self.ensure_one()
        self._cun_check_can_view_adjudication()
        winner = self.cun_proposed_winner_invitation_id
        if not winner:
            raise UserError(_("Todavía no se ha seleccionado un proveedor propuesto."))
        return winner.action_view_proposal_pdf()

    def _cun_comparator_format_money(self, amount):
        self.ensure_one()
        currency = self.company_id.currency_id
        try:
            numeric = float(amount or 0.0)
        except (TypeError, ValueError):
            numeric = 0.0
        value = f"{numeric:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
        symbol = (currency.symbol or currency.name or "").strip()
        return f"{symbol} {value}".strip()

    @api.depends(
        "cun_quotation_vendor_ids.proposal_state",
        "cun_quotation_vendor_ids.proposal_pdf_available",
        "cun_quotation_vendor_ids.partner_id",
        "cun_quotation_vendor_ids.proposal_total_amount",
        "cun_quotation_vendor_ids.proposal_line_ids.price_unit",
        "cun_quotation_vendor_ids.proposal_line_ids.tax_percent",
        "cun_quotation_vendor_ids.proposal_line_ids.total_amount",
        "cun_quotation_vendor_ids.proposal_validity_days",
        "cun_quotation_vendor_ids.proposal_payment_term_id",
        "cun_quotation_vendor_ids.proposal_delivery_days",
        "cun_quotation_vendor_ids.proposal_transport_included",
        "cun_quotation_vendor_ids.proposal_warranty_months",
        "cun_quotation_vendor_ids.proposal_warranty_coverage",
        "cun_quotation_vendor_ids.proposal_service_center_city",
        "cun_quotation_vendor_ids.proposal_service_center_address",
        "cun_quotation_vendor_ids.proposal_preventive_maintenance",
        "cun_quotation_vendor_ids.proposal_authorized_distributor",
        "cun_quotation_vendor_ids.proposal_warranty_type",
        "cun_quotation_vendor_ids.proposal_warranty_type_other",
        "cun_delivery_address",
        "cun_site_id",
        "cun_requester_department_id",
        "cun_min_offer_validity_days",
        "cun_min_warranty_months",
        "product_line_ids.quantity",
        "product_line_ids.cun_external_description",
        "product_line_ids.description",
        "product_line_ids.product_uom_id",
        "product_line_ids.cun_awarded_vendor_id",
        "product_line_ids.cun_awarded_total_amount",
        "cun_adjudication_total_amount",
        "cun_award_mode",
    )
    def _compute_cun_comparator_html(self):
        """Build the Cotizador comparator: economics + commercial conditions.

        The comparison is reserved for staff allowed to view quotations. A
        normal requester or approver may still open the parent requisition,
        including in draft, without an ACL on the invitation model.
        """
        quotation_reader = any(self.env.user.has_group(xmlid) for xmlid in (
            "cun_erp_provider_management.group_cun_requisition_quoting_user",
            "cun_erp_provider_management.group_cun_adjudication_validator",
            "cun_erp_provider_management.group_cun_integral_flow_manager",
            "purchase.group_purchase_manager",
            "base.group_system",
        ))
        yes_no = {"yes": _("Sí"), "no": _("No"), False: "—"}
        for request in self:
            if not quotation_reader:
                request.cun_comparator_html = False
                continue
            invitations = request.sudo().cun_quotation_vendor_ids.filtered(
                lambda inv: (
                    inv.proposal_state in ("received", "winner", "not_selected")
                    and inv.proposal_pdf_available
                )
            )
            if not invitations:
                request.cun_comparator_html = Markup(
                    "<div class='alert alert-warning mb-0'>"
                    "No existen propuestas PDF disponibles para comparar."
                    "</div>"
                )
                continue

            def safe(value):
                return str(escape(value or ""))

            def label(selection_field, value):
                return dict(selection_field.selection).get(value, value or "—")

            # In product mode a supplier may win only one line: a badge in the
            # provider header would incorrectly imply that their whole offer won.
            product_mode = request.cun_award_mode == 'product'
            headers = [
                "<th style='min-width:270px;vertical-align:middle'>Criterio</th>"
            ]
            for invitation in invitations:
                winner_badge = (
                    " <span class='badge text-bg-success ms-1'>Ganador</span>"
                    if not product_mode and invitation.proposal_state == 'winner' else ''
                )
                headers.append(
                    "<th style='min-width:240px;vertical-align:middle'>"
                    f"{safe(invitation.name or _('Proveedor'))}{winner_badge}</th>"
                )

            rows = []
            for req_line in request.product_line_ids:
                description = safe(
                    req_line.cun_external_description or req_line.description or _('Ítem')
                )
                uom = safe(req_line.product_uom_id.display_name if req_line.product_uom_id else '')
                qty = f'{req_line.quantity:g}'
                valid_offers = []
                for invitation in invitations:
                    offer = invitation.proposal_line_ids.filtered(
                        lambda item: item.request_line_id == req_line
                    )[:1]
                    if offer and offer.price_unit > 0 and offer.total_amount > 0:
                        valid_offers.append((invitation, offer))
                # Only an ECONOMIC reference. Warranty, delivery, supplier
                # compliance and other terms remain in the commercial matrix.
                cheapest = min((float(offer.total_amount) for _, offer in valid_offers), default=None)
                best_vendors = [inv for inv, offer in valid_offers
                                if cheapest is not None and abs(float(offer.total_amount) - cheapest) <= 0.01]
                selected_vendor = req_line.cun_awarded_vendor_id if product_mode else False
                recommended = ', '.join(inv.name for inv in best_vendors)
                info = (
                    '<div class="text-success small mt-1" title="Referencia económica por total de esta línea, incluyendo impuestos; compare también las condiciones comerciales.">'
                    '<strong>Menor valor ofertado:</strong> %s</div>' % safe(recommended)
                    if recommended and product_mode else ''
                )
                cells = [
                    "<td style='vertical-align:top'>"
                    f'<strong>{description}</strong>'
                    f'<div class="text-muted small mt-1">Cantidad: {qty} {uom}</div>'
                    + info + '</td>'
                ]
                for invitation in invitations:
                    line = invitation.proposal_line_ids.filtered(
                        lambda item: item.request_line_id == req_line
                    )[:1]
                    if not line or line.price_unit <= 0:
                        cells.append("<td class='text-muted'>No ofertado</td>")
                        continue
                    selected = bool(product_mode and selected_vendor and selected_vendor.id == invitation.id)
                    is_best = bool(product_mode and cheapest is not None and
                                   abs(float(line.total_amount or 0.0) - cheapest) <= 0.01)
                    flag = (
                        '<div><span class="badge text-bg-success mt-1">Seleccionado para este producto</span></div>'
                        if selected else ''
                    )
                    best = (
                        '<div class="text-success small mt-1">Menor valor de la línea</div>'
                        if is_best else ''
                    )
                    cell_style = 'vertical-align:top;background:#eef9f1;' if selected else 'vertical-align:top;'
                    cells.append(
                        f"<td style='{cell_style}'>"
                        f"<div><strong>Unitario:</strong> {safe(request._cun_comparator_format_money(line.price_unit))}</div>"
                        f"<div><strong>IVA:</strong> {float(line.tax_percent or 0.0):g}%</div>"
                        f"<div><strong>Total:</strong> {safe(request._cun_comparator_format_money(line.total_amount))}</div>"
                        + flag + best + '</td>'
                    )
                rows.append('<tr>' + ''.join(cells) + '</tr>')

            if product_mode:
                # The PDF is evidence of the complete offer; contractual value
                # comes only from the lines *awarded* to this supplier.
                total_cells = ["<td><strong>Total seleccionado (IVA incluido)</strong></td>"]
                for invitation in invitations:
                    selected_lines = request.product_line_ids.filtered(
                        lambda line: line.cun_awarded_vendor_id == invitation
                    )
                    awarded = sum(selected_lines.mapped('cun_awarded_total_amount'))
                    selected_label = (
                        "<strong>" + safe(request._cun_comparator_format_money(awarded)) + "</strong>"
                        if selected_lines else "<span class='text-muted'>No seleccionado</span>"
                    )
                    total_cells.append(
                        "<td>" + selected_label +
                        "<div class='small text-muted mt-1'>Oferta completa (PDF): " +
                        safe(request._cun_comparator_format_money(invitation.proposal_total_amount)) +
                        "</div></td>"
                    )
                rows.append("<tr style='border-top:2px solid #6c757d'>" + "".join(total_cells) + "</tr>")
                rows.append(
                    "<tr><td colspan='%s' class='text-end'><strong>Total adjudicado CUN (IVA incluido): %s</strong></td></tr>"
                    % (len(invitations) + 1, safe(request._cun_comparator_format_money(request.cun_adjudication_total_amount)))
                )
            else:
                total_cells = ["<td><strong>Total propuesta original</strong></td>"]
                for invitation in invitations:
                    total_cells.append(
                        "<td><strong>" + safe(request._cun_comparator_format_money(invitation.proposal_total_amount)) +
                        "</strong><div class='small text-muted mt-1'>" +
                        safe(invitation.proposal_total_in_words or "") + "</div></td>"
                    )
                rows.append("<tr style='border-top:2px solid #6c757d'>" + "".join(total_cells) + "</tr>")

            commercial_rows = []
            shared_location = safe(request.cun_delivery_location_display or "—")
            commercial_rows.append(
                "<tr><td><strong>Lugar de entrega CUN</strong></td>"
                + "".join(f"<td>{shared_location}</td>" for _inv in invitations)
                + "</tr>"
            )

            def compliance(offered, minimum, unit):
                if not minimum:
                    return ""
                return (
                    "<div class='small text-muted'>"
                    + safe(_("Referencia CUN:"))
                    + f" {minimum:g} {safe(unit)}</div>"
                )

            criteria = [
                (
                    "Validez de la oferta (días calendario)",
                    lambda inv: (
                        (
                            f"{inv.proposal_validity_days} días"
                            if inv.proposal_validity_days
                            else "—"
                        )
                        + compliance(
                            inv.proposal_validity_days,
                            request.cun_min_offer_validity_days,
                            "días",
                        )
                    ),
                ),
                (
                    "Forma de pago ofrecida",
                    lambda inv: safe(inv.proposal_payment_term_id.display_name or "—"),
                ),
                (
                    "Plazo de entrega (días calendario desde la OC)",
                    lambda inv: safe(
                        f"{inv.proposal_delivery_days} días"
                        if inv.proposal_delivery_days
                        else "—"
                    ),
                ),
                (
                    "Incluye transporte, cargue y descargue en el sitio",
                    lambda inv: safe(yes_no.get(inv.proposal_transport_included, "—")),
                ),
                (
                    "Garantía ofrecida (meses)",
                    lambda inv: (
                        (
                            f"{inv.proposal_warranty_months} meses"
                            if inv.proposal_warranty_months
                            else "—"
                        )
                        + compliance(
                            inv.proposal_warranty_months,
                            request.cun_min_warranty_months,
                            "meses",
                        )
                    ),
                ),
                (
                    "Cobertura de la garantía",
                    lambda inv: safe(inv.proposal_warranty_coverage or "—"),
                ),
                (
                    "Centro de servicio técnico",
                    lambda inv: safe(
                        " · ".join(filter(None, [
                            inv.proposal_service_center_city,
                            inv.proposal_service_center_address,
                        ])) or "—"
                    ),
                ),
                (
                    "Incluye mantenimiento preventivo durante la garantía",
                    lambda inv: safe(yes_no.get(inv.proposal_preventive_maintenance, "—")),
                ),
                (
                    "Distribuidor autorizado del fabricante",
                    lambda inv: safe(yes_no.get(inv.proposal_authorized_distributor, "—")),
                ),
                (
                    "Tipo de garantía",
                    lambda inv: safe(
                        (
                            inv.proposal_warranty_type_other
                            if inv.proposal_warranty_type == "other"
                            else label(inv._fields["proposal_warranty_type"], inv.proposal_warranty_type)
                        ) or "—"
                    ),
                ),
                (
                    "Valor de la oferta original en letras",
                    lambda inv: safe(inv.proposal_total_in_words or "—"),
                ),
            ]
            for criterion, getter in criteria:
                commercial_rows.append(
                    "<tr><td><strong>" + safe(criterion) + "</strong></td>"
                    + "".join(f"<td>{getter(inv)}</td>" for inv in invitations)
                    + "</tr>"
                )

            # La evidencia de la pestaña utiliza el mismo motor de puntuación
            # que el modal, para proveedor único y adjudicación por productos.
            # new() construye un asistente temporal EN MEMORIA: no crea
            # registros, adjudica productos ni modifica la requisición.
            comparison_wizard = self.env[
                "cun.requisition.price.comparison.wizard"
            ].new({"request_id": request.id})
            provider_context = comparison_wizard._cun_get_provider_context(invitations)
            assisted_evaluation_html = comparison_wizard._cun_build_assisted_evaluation(
                invitations, provider_context
            )

            request.cun_comparator_html = Markup(
                "<div class='cun-comparison-evidence'>"
                "<h5 class='mb-2'>Comparación económica</h5>"
                "<div class='cun-evidence-table-scroll' role='region' tabindex='0' aria-label='Comparación económica de ofertas'>"
                "<table class='table table-sm table-bordered align-middle mb-0'>"
                "<thead class='table-light'><tr>" + "".join(headers) + "</tr></thead>"
                "<tbody>" + "".join(rows) + "</tbody></table></div>"
                "<h5 class='mb-2 mt-4'>Condiciones comerciales</h5>"
                "<div class='cun-evidence-table-scroll' role='region' tabindex='0' aria-label='Condiciones comerciales de ofertas'>"
                "<table class='table table-sm table-bordered align-middle mb-0'>"
                "<thead class='table-light'><tr>" + "".join(headers) + "</tr></thead>"
                "<tbody>" + "".join(commercial_rows) + "</tbody></table></div>"
                # Puntajes, origen del historial, promedio por etapa, ayudas y
                # justificaciones: misma fuente que el comparador modal.
                + str(assisted_evaluation_html)
                + "</div>"
            )

    def action_cun_open_price_comparison(self):
        """Prepare supplier economics and open the assisted comparison modal."""
        self.ensure_one()
        self._cun_check_can_manage_quotation()
        if self.request_status != "approved" or self.cun_procurement_state != "proposal_evaluation":
            raise UserError(
                _("La comparación de ofertas está disponible en Preparación de adjudicación.")
            )
        if self.cun_adjudication_state not in ("draft", "correction_required"):
            raise UserError(
                _("La adjudicación ya fue enviada a validación y la comparación quedó bloqueada.")
            )

        invitations = self.cun_quotation_vendor_ids.filtered(
            lambda invitation: invitation.proposal_state in ("received", "winner")
            and invitation.proposal_pdf_available
        )
        if not invitations:
            raise UserError(_("No existen propuestas recibidas para comparar."))

        for invitation in invitations:
            invitation._cun_extract_prices_from_pdf(force=False)

        wizard = self.env["cun.requisition.price.comparison.wizard"].create(
            {"request_id": self.id}
        )
        return {
            "name": _("Comparación de ofertas - %s") % self.name,
            "type": "ir.actions.act_window",
            "res_model": "cun.requisition.price.comparison.wizard",
            "view_mode": "form",
            "res_id": wizard.id,
            "target": "new",
        }

    def _cun_clear_adjudication_activities(self, feedback=None):
        self.ensure_one()
        return self._cun_complete_flow_activities(
            "prepare_adjudication",
            "validate_adjudication",
            "correct_adjudication",
            "provider_registration_wait",
            "provider_rejection_review",
            feedback=feedback
            or _(
                "Actividad completada automáticamente al cambiar la fase de adjudicación CUN."
            ),
        )

    def _cun_format_money_for_message(self, amount):
        """Format CUN monetary values for human-facing email/chatter cards."""
        self.ensure_one()
        currency = self.company_id.currency_id
        try:
            numeric_amount = float(amount or 0.0)
        except (TypeError, ValueError):
            numeric_amount = 0.0
        value = f"{numeric_amount:,.2f}"
        value = value.replace(",", "_").replace(".", ",").replace("_", ".")
        symbol = (currency.symbol or currency.name or "").strip()
        currency_name = (currency.name or "").strip()
        if symbol and symbol != currency_name:
            return f"{symbol} {value} {currency_name}".strip()
        return f"{value} {currency_name}".strip()

    def _cun_build_adjudication_validator_chatter_card(
        self, subject, delivered=True, error_detail=False
    ):
        """Internal, safe visual copy of the adjudication email.

        The chatter copy intentionally contains no credential or private token.
        It mirrors the business information sent to the assigned validator so
        every CUN email remains auditable with a consistent visual layout.
        """
        self.ensure_one()
        validator = self.cun_adjudication_validator_user_id
        winner = self.cun_proposed_winner_invitation_id
        logo_url = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param(
                "cun_erp_provider_management.cun_email_logo_url",
                "https://cun-repo-registrocalificado.s3.us-east-1.amazonaws.com/cun_logo.png",
            )
        )
        status_label = (
            _("Correo enviado correctamente")
            if delivered
            else _("Error al enviar el correo")
        )
        status_color = "#198754" if delivered else "#dc3545"
        error_block = Markup("")
        if error_detail:
            error_block = Markup(
                """
                <div style="margin-top:18px;padding:12px 14px;background:#fff3f3;
                            border-left:4px solid #dc3545;">
                  <strong>Detalle técnico:</strong> {}
                </div>
                """
            ).format(escape(str(error_detail)))

        return Markup(
            """
            <div style="font-family:Arial,sans-serif;color:#263238;
                        max-width:700px;margin:0 auto;border:1px solid #dfe7eb;
                        border-radius:8px;overflow:hidden;">
              <div style="text-align:center;padding:20px 0;
                          border-bottom:3px solid #17659b;background:#f8fbfc;">
                <img src="{}" alt="CUN" style="max-width:210px;"/>
              </div>
              <div style="padding:26px 22px;">
                <h2 style="color:#17659b;margin-top:0;">
                  Validación de adjudicación requerida
                </h2>
                <p>Se notificó al Validador asignado para revisar la adjudicación
                   de la Requisición <strong>{}</strong>.</p>
                <table style="width:100%;border-collapse:collapse;margin:18px 0;">
                  <tr><td style="padding:7px 0;font-weight:bold;width:34%;">Destinatario:</td>
                      <td style="padding:7px 0;">{} ({})</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">Asunto:</td>
                      <td style="padding:7px 0;">{}</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">Cotizador:</td>
                      <td style="padding:7px 0;">{}</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">Proveedor propuesto:</td>
                      <td style="padding:7px 0;">{}</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">Total adjudicado:</td>
                      <td style="padding:7px 0;">{}</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">Presupuesto aprobado:</td>
                      <td style="padding:7px 0;">{}</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">Estado correo:</td>
                      <td style="padding:7px 0;color:{};font-weight:bold;">{}</td></tr>
                </table>
                <p><strong>Justificación:</strong></p>
                <div style="padding:12px 14px;background:#f8fbfc;
                            border-left:4px solid #17659b;">{}</div>
                {}
              </div>
              <div style="background:#f1f5f7;padding:16px;text-align:center;
                          font-size:12px;">
                Este correo fue generado automáticamente por el Centro de Asistencia CUN.
              </div>
            </div>
            """
        ).format(
            escape(logo_url),
            escape(self.name or ""),
            escape(validator.display_name or ""),
            escape(validator.email or ""),
            escape(subject or ""),
            escape(self.cun_quoting_user_id.display_name or ""),
            escape(winner.name or ""),
            escape(self._cun_format_money_for_message(self.cun_adjudication_total_amount)),
            escape(self._cun_format_money_for_message(self.cun_total_approved_budget)),
            escape(status_color),
            escape(status_label),
            escape(self.cun_selection_reason or ""),
            error_block,
        )

    def _cun_log_adjudication_validator_email(
        self, subject, delivered=True, error_detail=False
    ):
        self.ensure_one()
        self.message_post(
            subject=subject,
            body=self._cun_build_adjudication_validator_chatter_card(
                subject, delivered=delivered, error_detail=error_detail
            ),
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )

    def _cun_send_adjudication_validator_email(self):
        self.ensure_one()
        validator = self.cun_adjudication_validator_user_id
        if not validator or not validator.email:
            return False

        winner = self.cun_proposed_winner_invitation_id
        logo_url = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param(
                "cun_erp_provider_management.cun_email_logo_url",
                "https://cun-repo-registrocalificado.s3.us-east-1.amazonaws.com/cun_logo.png",
            )
        )
        record_url = CunUrlService(self.env).internal_url(
            f"/odoo/approvals/{self.id}"
        )
        subject = _("Validar adjudicación CUN - %s") % (self.name or "")

        body = Markup(
            """
            <div style="font-family:Arial,sans-serif;color:#263238;
                        max-width:700px;margin:0 auto;border:1px solid #dfe7eb;
                        border-radius:8px;overflow:hidden;">
              <div style="text-align:center;padding:20px 0;
                          border-bottom:3px solid #17659b;background:#f8fbfc;">
                <img src="{}" alt="CUN" style="max-width:210px;"/>
              </div>
              <div style="padding:26px 22px;">
                <h2 style="color:#17659b;margin-top:0;">
                  Validación de adjudicación requerida
                </h2>
                <p>Se le asignó la validación de la Requisición
                   <strong>{}</strong>.</p>
                <table style="width:100%;border-collapse:collapse;margin:18px 0;">
                  <tr><td style="padding:7px 0;font-weight:bold;width:34%;">Cotizador:</td>
                      <td>{}</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">Proveedor propuesto:</td>
                      <td>{}</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">Total adjudicado:</td>
                      <td>{}</td></tr>
                </table>
                <p><strong>Justificación:</strong></p>
                <p>{}</p>
                <p style="text-align:center;margin:28px 0;">
                  <a href="{}"
                     style="background:#17659b;color:white;text-decoration:none;
                            padding:12px 22px;border-radius:4px;display:inline-block;">
                    Revisar Requisición
                  </a>
                </p>
              </div>
              <div style="background:#f1f5f7;padding:16px;text-align:center;font-size:12px;">
                Este correo fue generado automáticamente por el Centro de Asistencia CUN.
              </div>
            </div>
            """
        ).format(
            escape(logo_url),
            escape(self.name or ""),
            escape(self.cun_quoting_user_id.display_name or ""),
            escape(winner.name or ""),
            escape(self._cun_format_money_for_message(self.cun_adjudication_total_amount)),
            escape(self.cun_selection_reason or ""),
            escape(record_url),
        )

        mail = self.env["mail.mail"].sudo().create(
            {
                "subject": subject,
                "email_from": (
                    self.company_id.partner_id.email_formatted
                    or self.env.user.email_formatted
                    or self.env.user.email
                ),
                "email_to": validator.email,
                "body_html": body,
                "auto_delete": False,
            }
        )
        try:
            mail.send(raise_exception=True)
            self._cun_log_adjudication_validator_email(subject, delivered=True)
            return True
        except Exception as error:
            self._cun_log_adjudication_validator_email(
                subject, delivered=False, error_detail=error
            )
            return False

    def action_cun_submit_adjudication(self):
        self.ensure_one()
        self._cun_check_can_manage_quotation()

        if self.cun_adjudication_state not in ("draft", "correction_required"):
            raise UserError(
                _("La adjudicación no está disponible para enviar a validación.")
            )

        self._cun_validate_adjudication_payload()

        self._cun_clear_adjudication_activities(
            feedback=_(
                "Actividad completada automáticamente: la adjudicación fue enviada a validación."
            )
        )
        self.sudo().with_context(cun_skip_procurement_transition=True).write(
            {
                "cun_adjudication_state": "pending_validation",
                "cun_procurement_state": "proposal_evaluation",
                "cun_comparator_tab_visible": True,
                "cun_adjudication_submitted_at": fields.Datetime.now(),
                "cun_adjudication_submitted_by_id": self.env.user.id,
                "cun_adjudication_validated_at": False,
                "cun_adjudication_validated_by_id": False,
                "cun_adjudication_return_reason": False,
                "cun_last_onboarding_rejection_reference": False,
                "cun_last_onboarding_rejection_reason": False,
                "cun_last_onboarding_rejection_at": False,
            }
        )

        validator = self.cun_adjudication_validator_user_id
        self._cun_schedule_flow_activity(
            "validate_adjudication",
            validator,
            _("Validar adjudicación CUN - %s") % self.name,
            _(
                "Revise la propuesta PDF seleccionada, la justificación y los "
                "datos económicos. Puede aprobar o devolver al Cotizador."
            ),
        )

        self._cun_send_adjudication_validator_email()

        return {"type": "ir.actions.client", "tag": "reload"}

    def action_cun_open_adjudication_return_wizard(self):
        self.ensure_one()
        if not self.cun_can_validate_adjudication:
            raise AccessError(
                _("Usted no es el Validador asignado a esta adjudicación.")
            )
        if self.cun_adjudication_state != "pending_validation":
            raise UserError(_("La adjudicación no está pendiente de validación."))

        return {
            "type": "ir.actions.act_window",
            "name": _("Devolver adjudicación al Cotizador"),
            "res_model": "cun.adjudication.return.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_request_id": self.id},
        }

    def _cun_return_adjudication(self, reason):
        self.ensure_one()

        if not self.cun_can_validate_adjudication:
            raise AccessError(
                _("Usted no es el Validador asignado a esta adjudicación.")
            )
        if self.cun_adjudication_state != "pending_validation":
            raise UserError(_("La adjudicación no está pendiente de validación."))

        reason = (reason or "").strip()
        if not reason:
            raise ValidationError(_("El motivo de devolución es obligatorio."))

        self._cun_clear_adjudication_activities(
            feedback=_(
                "Actividad completada automáticamente: la adjudicación fue devuelta al Cotizador."
            )
        )
        self.sudo().with_context(cun_skip_procurement_transition=True).write(
            {
                "cun_adjudication_state": "correction_required",
                "cun_procurement_state": "proposal_evaluation",
                "cun_comparator_tab_visible": False,
                "cun_adjudication_return_reason": reason,
            }
        )

        quoting_user = self.cun_quoting_user_id
        if quoting_user:
            self._cun_schedule_flow_activity(
                "correct_adjudication",
                quoting_user,
                _("Corregir adjudicación CUN - %s") % self.name,
                _("Motivo de devolución: %s") % reason,
            )

        self.message_post(
            body=Markup(
                "<div style='border-left:4px solid #f0ad4e;padding:12px 16px;'>"
                "<p><strong>Adjudicación devuelta al Cotizador.</strong></p>"
                "<p><strong>Validador:</strong> {}<br/>"
                "<strong>Motivo:</strong> {}</p>"
                "<p>La Requisición continúa activa. El Cotizador puede corregir "
                "la selección, justificación o datos económicos y volver a enviar.</p>"
                "</div>"
            ).format(
                escape(self.env.user.display_name or ""),
                escape(reason),
            ),
            partner_ids=quoting_user.partner_id.ids if quoting_user else [],
            subtype_xmlid="mail.mt_note",
        )
        return True

    def _cun_build_adjudication_result_email_body(self, invitation, selected):
        self.ensure_one()
        logo_url = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param(
                "cun_erp_provider_management.cun_email_logo_url",
                "https://cun-repo-registrocalificado.s3.us-east-1.amazonaws.com/cun_logo.png",
            )
        )

        if selected:
            title = _("Propuesta seleccionada")
            intro = _(
                "Nos permitimos informar que su propuesta fue seleccionada "
                "para continuar con el proceso de compra de la CUN."
            )
            detail = _(
                "La CUN continuará con la preparación y gestión de la Orden de "
                "compra. Las siguientes comunicaciones se enviarán por los "
                "canales registrados."
            )
            accent = "#198754"
            panel = "#eef9f1"
        else:
            title = _("Resultado del proceso de cotización")
            intro = _(
                "Agradecemos su participación. En esta oportunidad su propuesta "
                "no fue seleccionada para continuar con la adjudicación."
            )
            detail = _(
                "Este resultado corresponde únicamente a esta Requisición y no "
                "modifica su estado como proveedor CUN ni impide participar en "
                "futuros procesos."
            )
            accent = "#17659b"
            panel = "#eef6fb"

        return Markup(
            """
            <div style="font-family:Arial,sans-serif;color:#263238;
                        max-width:700px;margin:0 auto;border:1px solid #dfe7eb;
                        border-radius:8px;overflow:hidden;">
              <div style="text-align:center;padding:20px 0;
                          border-bottom:3px solid {accent};background:#f8fbfc;">
                <img src="{logo}" alt="CUN" style="max-width:210px;"/>
              </div>
              <div style="padding:26px 22px;">
                <h2 style="color:{accent};margin-top:0;">{title}</h2>
                <p>Señores <strong>{provider}</strong>,</p>
                <p>{intro}</p>
                <table style="width:100%;border-collapse:collapse;margin:18px 0;">
                  <tr>
                    <td style="padding:7px 0;font-weight:bold;width:34%;">Requisición:</td>
                    <td style="padding:7px 0;">{request}</td>
                  </tr>
                  <tr>
                    <td style="padding:7px 0;font-weight:bold;">Estado de su propuesta:</td>
                    <td style="padding:7px 0;font-weight:bold;color:{accent};">{status}</td>
                  </tr>
                </table>
                <div style="margin-top:20px;padding:14px;background:{panel};
                            border-left:4px solid {accent};">
                  {detail}
                </div>
              </div>
              <div style="background:#f1f5f7;padding:16px;text-align:center;font-size:12px;">
                Este correo fue generado automáticamente por el proceso de Compras CUN.
              </div>
            </div>
            """
        ).format(
            accent=escape(accent),
            logo=escape(logo_url),
            title=escape(title),
            provider=escape(invitation.name or _("Proveedor")),
            intro=escape(intro),
            request=escape(self.name or ""),
            status=escape(_("Seleccionada") if selected else _("No seleccionada")),
            panel=escape(panel),
            detail=escape(detail),
        )

    def _cun_log_adjudication_result_email(
        self, invitation, subject, selected, delivered=True, error_detail=False
    ):
        self.ensure_one()
        result_label = _("Ganador") if selected else _("No seleccionado")
        delivery_label = _("Enviado") if delivered else _("Error de envío")
        error_html = Markup("")
        if error_detail:
            error_html = Markup(
                "<br/><strong>Detalle técnico:</strong> {}"
            ).format(escape(str(error_detail)))

        self.message_post(
            subject=subject,
            body=Markup(
                "<div style='border-left:4px solid #17659b;padding:10px 14px;'>"
                "<p><strong>Notificación de resultado de cotización.</strong></p>"
                "<p><strong>Proveedor:</strong> {}<br/>"
                "<strong>Correo:</strong> {}<br/>"
                "<strong>Resultado:</strong> {}<br/>"
                "<strong>Entrega:</strong> {}{}</p>"
                "</div>"
            ).format(
                escape(invitation.name or ""),
                escape(invitation.email or ""),
                escape(result_label),
                escape(delivery_label),
                error_html,
            ),
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )

    def _cun_send_adjudication_result_email(self, invitation, selected):
        self.ensure_one()
        if not invitation or not invitation.email:
            return False

        subject = (
            _("Propuesta seleccionada - %s") % self.name
            if selected
            else _("Resultado de cotización - %s") % self.name
        )
        mail = self.env["mail.mail"].sudo().create(
            {
                "subject": subject,
                "email_from": (
                    self.company_id.partner_id.email_formatted
                    or self.env.user.email_formatted
                    or self.env.user.email
                ),
                "email_to": invitation.email,
                "body_html": self._cun_build_adjudication_result_email_body(
                    invitation, selected
                ),
                "auto_delete": False,
            }
        )
        try:
            mail.send(raise_exception=True)
            self._cun_log_adjudication_result_email(
                invitation, subject, selected, delivered=True
            )
            return True
        except Exception as error:
            self._cun_log_adjudication_result_email(
                invitation,
                subject,
                selected,
                delivered=False,
                error_detail=error,
            )
            return False

    def _cun_send_adjudication_result_notifications(
        self, winner, losers, winner_requires_registration=False
    ):
        """Notifica el resultado definitivo sin duplicar el onboarding externo."""
        self.ensure_one()

        for invitation in losers.filtered(
            lambda inv: bool(inv.email and inv.proposal_pdf_available)
        ):
            self._cun_send_adjudication_result_email(invitation, selected=False)

        # El ganador externo pendiente de registro ya recibe el correo seguro
        # de onboarding. Ese mismo correo informa que fue seleccionado.
        if winner and winner.email and not winner_requires_registration:
            self._cun_send_adjudication_result_email(winner, selected=True)

    def _cun_find_approved_partner_for_winner(self):
        """Return the native Odoo vendor linked to the winning invitation.

        Existing quotation vendors come from the standard ``res.partner`` vendor
        master (``supplier_rank > 0``). The custom Provider Management flow is
        only required for a genuinely new external candidate that wins.
        """
        self.ensure_one()
        winner = self.cun_proposed_winner_invitation_id
        if not winner:
            return self.env["res.partner"]

        company_id = self.company_id.id

        if (
            winner.partner_id
            and winner.partner_id.active
            and winner.partner_id.supplier_rank > 0
            and (not winner.partner_id.company_id or winner.partner_id.company_id.id == company_id)
        ):
            return winner.partner_id

        # Compatibility for historical candidates: if the NIT already belongs
        # to a native Odoo vendor, reuse that vendor instead of duplicating it
        # through the onboarding flow.
        vat = _normalized_vat(winner.vat)
        if not vat:
            return self.env["res.partner"]

        candidates = self.env["res.partner"].sudo().search(
            [
                ("active", "=", True),
                ("supplier_rank", ">", 0),
                ("company_id", "in", [False, company_id]),
            ]
        )
        return candidates.filtered(
            lambda partner: _normalized_vat(partner.vat) == vat
        )[:1]

    def _cun_restore_proposals_after_onboarding_rejection(self):
        """Make previously evaluated PDFs eligible for a new adjudication round."""
        self.ensure_one()
        invitations = self.cun_quotation_vendor_ids.sudo()

        for invitation in invitations:
            if (
                invitation.proposal_pdf_available
                and invitation.proposal_state in ("winner", "not_selected")
            ):
                invitation.with_context(
                    cun_invitation_system_write=True
                ).write({"proposal_state": "received"})

    def _cun_handle_winner_provider_rejection(self, application):
        """Return a waiting requisition to adjudication preparation.

        The rejected onboarding is preserved as history. No proposal PDF is
        deleted and no email is sent to non-selected providers.
        """
        self.ensure_one()

        if (
            self.cun_procurement_state != "waiting_provider_registration"
            or self.cun_adjudication_state != "approved"
            or not self.cun_proposed_winner_invitation_id
        ):
            return False

        winner = self.cun_proposed_winner_invitation_id
        if _normalized_vat(winner.vat) != _normalized_vat(application.vat):
            return False

        # The onboarding access token must no longer be reusable.
        winner.with_context(cun_invitation_system_write=True).sudo().write(
            {
                "access_token_digest": False,
                "whatsapp_access_token_digest": False,
                "access_token_issued_at": False,
            }
        )

        self._cun_clear_adjudication_activities(
            feedback=_(
                "Actividad completada automáticamente: el onboarding del proveedor ganador "
                "fue rechazado y la Requisición volvió a Preparación de adjudicación."
            )
        )
        self._cun_restore_proposals_after_onboarding_rejection()

        # A new commercial validation is mandatory. Clear the current
        # adjudication decision, but preserve all PDFs and chatter history.
        self.product_line_ids.with_context(
            cun_adjudication_system_write=True
        ).write(
            {
                "cun_awarded_price_unit": 0.0,
                "cun_awarded_tax_ids": [(5, 0, 0)],
            }
        )

        rejection_reason = (application.rejection_reason or "").strip()
        rejected_at = application.rejected_at or fields.Datetime.now()

        self.with_context(
            cun_skip_procurement_transition=True,
            cun_adjudication_system_write=True,
        ).sudo().write(
            {
                "cun_procurement_state": "proposal_evaluation",
                "cun_adjudication_state": "draft",
                "cun_proposed_winner_invitation_id": False,
                "cun_selection_reason": False,
                "cun_adjudication_validator_user_id": False,
                "cun_adjudication_submitted_at": False,
                "cun_adjudication_submitted_by_id": False,
                "cun_adjudication_validated_at": False,
                "cun_adjudication_validated_by_id": False,
                "cun_adjudication_return_reason": False,
                "cun_winner_partner_id": False,
                "cun_last_onboarding_rejection_reference": application.name,
                "cun_last_onboarding_rejection_reason": rejection_reason,
                "cun_last_onboarding_rejection_at": rejected_at,
            }
        )

        self.message_post(
            body=Markup(
                "<div style='border-left:4px solid #dc3545;padding:12px 16px;'>"
                "<p><strong>Proveedor ganador rechazado en el registro CUN.</strong></p>"
                "<p><strong>Proveedor:</strong> {}<br/>"
                "<strong>NIT:</strong> {}<br/>"
                "<strong>Solicitud:</strong> {}<br/>"
                "<strong>Motivo:</strong> {}</p>"
                "<p>La Requisición volvió a <strong>Preparación de adjudicación</strong>. "
                "El Cotizador puede seleccionar otro proveedor o volver a proponer "
                "el mismo proveedor, pero deberá realizar una nueva adjudicación y "
                "una nueva validación.</p>"
                "<p>Las propuestas PDF recibidas se conservaron para trazabilidad. "
                "No se generó ninguna RFQ ni Orden de compra.</p>"
                "</div>"
            ).format(
                escape(winner.name or application.provider_name or ""),
                escape(application.vat or winner.vat or ""),
                escape(application.name or ""),
                escape(rejection_reason or _("Sin detalle adicional")),
            ),
            subtype_xmlid="mail.mt_note",
        )

        application._cun_complete_provider_review_activities(
            feedback=_(
                "Actividad completada automáticamente: la solicitud fue rechazada y la Requisición %s volvió a Preparación de adjudicación."
            )
            % self.name
        )
        application.message_post(
            body=Markup(
                "<div style='border-left:4px solid #dc3545;padding:12px 16px;'>"
                "<p><strong>Resultado comunicado a la Requisición CUN.</strong></p>"
                "<p><strong>Requisición:</strong> {}<br/>"
                "<strong>Motivo:</strong> {}</p>"
                "<p>La Requisición volvió a <strong>Preparación de adjudicación</strong> "
                "para que el Cotizador realice una nueva selección.</p>"
                "</div>"
            ).format(
                escape(self.name or ""),
                escape(rejection_reason or _("Sin detalle adicional")),
            ),
            subtype_xmlid="mail.mt_note",
        )

        quoting_user = self.cun_quoting_user_id
        if quoting_user:
            self._cun_schedule_flow_activity(
                "provider_rejection_review",
                quoting_user,
                _("Revisar adjudicación por rechazo de proveedor - %s") % self.name,
                _(
                    "El proveedor ganador fue rechazado en %(application)s. "
                    "Motivo: %(reason)s. Seleccione nuevamente proveedor, "
                    "justificación, valores y Validador."
                )
                % {
                    "application": application.name,
                    "reason": rejection_reason or _("Sin detalle adicional"),
                },
            )

        return True

    def _cun_link_approved_winner_partner(self, partner, application=None):
        self.ensure_one()
        winner = self.cun_proposed_winner_invitation_id
        if not winner or not partner:
            return False

        if (
            application
            and application.cun_adjudication_request_id
            and application.cun_adjudication_request_id.id != self.id
        ):
            raise ValidationError(
                _("La solicitud de proveedor no pertenece a esta Requisición CUN.")
            )

        winner.with_context(cun_invitation_system_write=True).sudo().write(
            {
                "provider_type": "existing",
                "partner_id": partner.id,
                "name": partner.name,
                "vat": partner.vat,
                "email": partner.email,
                "phone": partner.phone or partner.mobile,
            }
        )
        self.with_context(
            cun_skip_procurement_transition=True,
            cun_adjudication_system_write=True,
        ).sudo().write(
            {
                "cun_winner_partner_id": partner.id,
                "cun_procurement_state": "ready_for_rfq",
            }
        )
        self._cun_complete_flow_activities(
            "provider_registration_wait",
            feedback=_(
                "Actividad completada automáticamente: el proveedor ganador quedó disponible en el maestro nativo de Odoo."
            ),
        )

        application_line = Markup("")
        if application:
            application_line = Markup(
                "<strong>Solicitud de proveedor:</strong> {}<br/>"
            ).format(escape(application.name or ""))

        self.message_post(
            body=Markup(
                "<div style='border-left:4px solid #198754;padding:12px 16px;'>"
                "<p><strong>Proveedor ganador vinculado al maestro de proveedores de Odoo.</strong></p>"
                "<p>{}<strong>Proveedor:</strong> {}<br/>"
                "<strong>NIT:</strong> {}</p>"
                "<p>La identidad coincide con el candidato ganador y la "
                "Requisición cambió a <strong>Lista para compra</strong>.</p>"
                "</div>"
            ).format(
                application_line,
                escape(partner.display_name or ""),
                escape(partner.vat or ""),
            ),
            subtype_xmlid="mail.mt_note",
        )

        if application:
            # Close any leftover provider-review activities as a defensive final
            # step.  Activities already completed when review started are simply
            # ignored, while manual activities remain untouched.
            application._cun_complete_provider_review_activities(
                feedback=_(
                    "Actividad completada automáticamente: el proveedor fue aprobado y quedó vinculado a la Requisición %s."
                )
                % self.name
            )
            application.message_post(
                body=Markup(
                    "<div style='border-left:4px solid #198754;padding:12px 16px;'>"
                    "<p><strong>Proveedor aprobado y vinculado a Requisición CUN.</strong></p>"
                    "<p><strong>Requisición:</strong> {}<br/>"
                    "<strong>Proveedor Odoo:</strong> {}<br/>"
                    "<strong>NIT:</strong> {}</p>"
                    "<p>El onboarding quedó conectado con la adjudicación ganadora. "
                    "La Requisición continuará automáticamente desde "
                    "<strong>Lista para compra</strong>.</p>"
                    "</div>"
                ).format(
                    escape(self.name or ""),
                    escape(partner.display_name or ""),
                    escape(partner.vat or ""),
                ),
                subtype_xmlid="mail.mt_note",
            )

        # La entrada inicial a Lista para compra dispara la RFQ estándar
        # automáticamente. Si la creación técnica falla, el helper conserva
        # esta Requisición en Lista para compra y crea una actividad de reintento.
        self._cun_auto_generate_rfq_if_ready()
        return True

    def _cun_try_release_waiting_provider_registration(self, raise_if_missing=False):
        self.ensure_one()
        if self.cun_procurement_state != "waiting_provider_registration":
            return False

        # Prefer the explicit CUN-PROV created from this adjudication.  VAT
        # matching remains only as compatibility for historical records.
        application = self.env["cun.erp.provider.application"].sudo().search(
            [
                ("cun_adjudication_request_id", "=", self.id),
                ("state", "=", "approved"),
            ],
            order="id desc",
            limit=1,
        )
        if application:
            partner = application._get_approved_partner()
            if partner:
                return self._cun_link_approved_winner_partner(
                    partner, application=application
                )

        partner = self._cun_find_approved_partner_for_winner()
        if partner:
            return self._cun_link_approved_winner_partner(partner)

        if raise_if_missing:
            winner = self.cun_proposed_winner_invitation_id
            raise UserError(
                _(
                    "Todavía no existe un proveedor nativo de Odoo que coincida "
                    "con el NIT del candidato ganador.\\n\\n"
                    "NIT esperado: %(vat)s\\n"
                    "Correo de referencia: %(email)s\\n\\n"
                    "El NIT es la identidad principal y debe coincidir "
                    "exactamente, incluido su dígito de verificación."
                )
                % {
                    "vat": winner.vat or "—",
                    "email": winner.email or "—",
                }
            )
        return False

    def action_cun_check_winner_provider_registration(self):
        self.ensure_one()
        self._cun_check_can_manage_quotation()
        self._cun_try_release_waiting_provider_registration(raise_if_missing=True)
        return {"type": "ir.actions.client", "tag": "reload"}

    def _cun_build_winner_registration_chatter_card(
        self, subject, delivered=True, error_detail=False
    ):
        """Safe chatter copy of the winner onboarding email.

        The real email contains a private registration token. The chatter copy
        deliberately omits that URL while preserving the business trace.
        """
        self.ensure_one()
        winner = self.cun_proposed_winner_invitation_id
        logo_url = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param(
                "cun_erp_provider_management.cun_email_logo_url",
                "https://cun-repo-registrocalificado.s3.us-east-1.amazonaws.com/cun_logo.png",
            )
        )
        status_label = (
            _("Correo enviado correctamente")
            if delivered
            else _("Error al enviar el correo")
        )
        status_color = "#198754" if delivered else "#dc3545"
        error_block = Markup("")
        if error_detail:
            error_block = Markup(
                """
                <div style="margin-top:18px;padding:12px 14px;background:#fff3f3;
                            border-left:4px solid #dc3545;">
                  <strong>Detalle técnico:</strong> {}
                </div>
                """
            ).format(escape(str(error_detail)))

        return Markup(
            """
            <div style="font-family:Arial,sans-serif;color:#263238;
                        max-width:700px;margin:0 auto;border:1px solid #dfe7eb;
                        border-radius:8px;overflow:hidden;">
              <div style="text-align:center;padding:20px 0;
                          border-bottom:3px solid #17659b;background:#f8fbfc;">
                <img src="{}" alt="CUN" style="max-width:210px;"/>
              </div>
              <div style="padding:26px 22px;">
                <h2 style="color:#17659b;margin-top:0;">
                  Registro como proveedor CUN requerido
                </h2>
                <p>La adjudicación de la Requisición <strong>{}</strong> requiere
                   que el ganador complete el onboarding CUN.</p>
                <table style="width:100%;border-collapse:collapse;margin:18px 0;">
                  <tr><td style="padding:7px 0;font-weight:bold;width:34%;">Proveedor / candidato:</td>
                      <td style="padding:7px 0;">{}</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">Correo:</td>
                      <td style="padding:7px 0;">{}</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">Asunto:</td>
                      <td style="padding:7px 0;">{}</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">Estado correo:</td>
                      <td style="padding:7px 0;color:{};font-weight:bold;">{}</td></tr>
                </table>
                <div style="margin-top:20px;padding:12px 14px;background:#eef6fb;
                            border-left:4px solid #17659b;">
                  El enlace seguro de registro fue enviado únicamente al proveedor.
                  El token privado no se muestra en el chatter.
                </div>
                {}
              </div>
              <div style="background:#f1f5f7;padding:16px;text-align:center;
                          font-size:12px;">
                Este correo fue generado automáticamente por el Centro de Asistencia CUN.
              </div>
            </div>
            """
        ).format(
            escape(logo_url),
            escape(self.name or ""),
            escape(winner.name or ""),
            escape(winner.email or ""),
            escape(subject or ""),
            escape(status_color),
            escape(status_label),
            error_block,
        )

    def _cun_log_winner_registration_email(
        self, subject, delivered=True, error_detail=False
    ):
        self.ensure_one()
        self.message_post(
            subject=subject,
            body=self._cun_build_winner_registration_chatter_card(
                subject, delivered=delivered, error_detail=error_detail
            ),
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )

    def _cun_send_winner_registration_email(self):
        self.ensure_one()
        winner = self.cun_proposed_winner_invitation_id
        if not winner or not winner.email:
            return False

        registration_token = winner._cun_issue_access_token()
        registration_url = CunUrlService(self.env).portal_url(
            "/proveedores/registro"
            f"?adjudicacion={quote(registration_token, safe='')}"
        )
        logo_url = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param(
                "cun_erp_provider_management.cun_email_logo_url",
                "https://cun-repo-registrocalificado.s3.us-east-1.amazonaws.com/cun_logo.png",
            )
        )

        body = Markup(
            """
            <div style="font-family:Arial,sans-serif;color:#263238;
                        max-width:700px;margin:0 auto;border:1px solid #dfe7eb;
                        border-radius:8px;overflow:hidden;">
              <div style="text-align:center;padding:20px 0;
                          border-bottom:3px solid #17659b;background:#f8fbfc;">
                <img src="{}" alt="CUN" style="max-width:210px;"/>
              </div>
              <div style="padding:26px 22px;">
                <h2 style="color:#17659b;margin-top:0;">
                  Propuesta seleccionada - Registro como proveedor CUN
                </h2>
                <p>Señores <strong>{}</strong>,</p>
                <p>Su propuesta fue <strong>seleccionada como ganadora</strong>
                   para la Requisición <strong>{}</strong>.</p>
                <p>Antes de continuar con la compra debe completar el registro
                   y aprobación como proveedor CUN.</p>
                <p style="text-align:center;margin:28px 0;">
                  <a href="{}"
                     style="background:#17659b;color:white;text-decoration:none;
                            padding:12px 22px;border-radius:4px;display:inline-block;">
                    Iniciar registro de proveedor
                  </a>
                </p>
                <p>El enlace ya contiene de forma segura los datos de identidad
                   utilizados en la cotización. El NIT y el correo se precargan
                   para evitar que la Requisición pierda la trazabilidad con el
                   proveedor ganador.</p>
              </div>
              <div style="background:#f1f5f7;padding:16px;text-align:center;font-size:12px;">
                Este correo fue generado automáticamente por el Centro de Asistencia CUN.
              </div>
            </div>
            """
        ).format(
            escape(logo_url),
            escape(winner.name or ""),
            escape(self.name or ""),
            escape(registration_url),
        )

        subject = _("Propuesta seleccionada - Registro de proveedor requerido - %s") % self.name
        mail = self.env["mail.mail"].sudo().create(
            {
                "subject": subject,
                "email_from": (
                    self.company_id.partner_id.email_formatted
                    or self.env.user.email_formatted
                    or self.env.user.email
                ),
                "email_to": winner.email,
                "body_html": body,
                "auto_delete": False,
            }
        )
        try:
            mail.send(raise_exception=True)
            self._cun_log_winner_registration_email(subject, delivered=True)
            return True
        except Exception as error:
            self._cun_log_winner_registration_email(
                subject, delivered=False, error_detail=error
            )
            return False

    def action_cun_approve_adjudication(self):
        self.ensure_one()

        if not self.cun_can_validate_adjudication:
            raise AccessError(
                _("Usted no es el Validador asignado a esta adjudicación.")
            )
        if self.cun_adjudication_state != "pending_validation":
            raise UserError(_("La adjudicación no está pendiente de validación."))

        self._cun_validate_adjudication_payload()
        self._cun_complete_flow_activities(
            "validate_adjudication",
            feedback=_(
                "Actividad completada automáticamente: la adjudicación fue aprobada."
            ),
        )

        winner = self.cun_proposed_winner_invitation_id
        invitations = self.cun_quotation_vendor_ids.sudo()
        losers = invitations - winner
        if losers:
            losers.with_context(cun_invitation_system_write=True).write(
                {"proposal_state": "not_selected"}
            )
        winner.with_context(cun_invitation_system_write=True).write(
            {"proposal_state": "winner"}
        )

        approved_partner = self._cun_find_approved_partner_for_winner()
        next_procurement_state = (
            "ready_for_rfq" if approved_partner else "waiting_provider_registration"
        )

        self._cun_clear_adjudication_activities()
        self.sudo().with_context(cun_skip_procurement_transition=True).write(
            {
                "cun_adjudication_state": "approved",
                "cun_adjudication_validated_at": fields.Datetime.now(),
                "cun_adjudication_validated_by_id": self.env.user.id,
                "cun_winner_partner_id": approved_partner.id or False,
                "cun_procurement_state": next_procurement_state,
            }
        )

        # El resultado se comunica al aprobar definitivamente la adjudicación.
        # Para el ganador externo pendiente de onboarding, el correo de registro
        # hace también de notificación de ganador para no enviar dos mensajes.
        self._cun_send_adjudication_result_notifications(
            winner,
            losers,
            winner_requires_registration=not bool(approved_partner),
        )

        if approved_partner and (
            winner.provider_type != "existing"
            or winner.partner_id != approved_partner
        ):
            winner.with_context(cun_invitation_system_write=True).sudo().write(
                {
                    "provider_type": "existing",
                    "partner_id": approved_partner.id,
                    "name": approved_partner.name,
                    "vat": approved_partner.vat,
                    "email": approved_partner.email,
                    "phone": approved_partner.phone or approved_partner.mobile,
                }
            )

        next_label = (
            _("Lista para compra")
            if approved_partner
            else _("Pendiente de registro de proveedor")
        )

        self.message_post(
            body=Markup(
                "<div style='border-left:4px solid #198754;padding:12px 16px;'>"
                "<p><strong>Adjudicación aprobada.</strong></p>"
                "<p><strong>Proveedor ganador:</strong> {}<br/>"
                "<strong>Validada por:</strong> {}<br/>"
                "<strong>Total adjudicado:</strong> {}<br/>"
                "<strong>Presupuesto aprobado:</strong> {}<br/>"
                "<strong>Siguiente estado:</strong> {}</p>"
                "<p><strong>Justificación de selección:</strong> {}</p>"
                "</div>"
            ).format(
                escape(winner.name or ""),
                escape(self.env.user.display_name or ""),
                escape(str(self.cun_adjudication_total_amount)),
                escape(str(self.cun_total_approved_budget)),
                escape(next_label),
                escape(self.cun_selection_reason or ""),
            ),
            subtype_xmlid="mail.mt_note",
        )

        if approved_partner:
            # El proveedor ya existe en el maestro nativo de Odoo: la RFQ estándar se genera
            # automáticamente desde los datos de la adjudicación validada.
            self._cun_auto_generate_rfq_if_ready()
        else:
            self._cun_send_winner_registration_email()
            if self.cun_quoting_user_id:
                self._cun_schedule_flow_activity(
                    "provider_registration_wait",
                    self.cun_quoting_user_id,
                    _("Proveedor ganador pendiente de registro - %s") % self.name,
                    _(
                        "El proveedor ganador debe completar y obtener aprobación "
                        "en el registro de proveedores CUN antes de preparar la Orden de compra."
                    ),
                )

        return {"type": "ir.actions.client", "tag": "reload"}

    def action_cun_open_quotation_reopen_wizard(self):
        """Open the reopen modal without depending on an action XMLID.

        This avoids module-upgrade failures caused by resolving a referenced
        ir.actions.act_window while the inherited Approval view is loading.
        """
        self.ensure_one()

        if not self.env.user.has_group("purchase.group_purchase_manager"):
            raise AccessError(
                _("Solo un Gerente de Compras puede reabrir la recepción.")
            )

        if not self.cun_is_cpe_request:
            raise UserError(
                _("Esta acción solo aplica a Requisiciones de compras CUN.")
            )

        if self.request_status != "approved":
            raise UserError(_("La Requisición debe estar aprobada."))

        if self.cun_procurement_state not in (
            "quotation_sent",
            "waiting_proposals",
            "proposal_evaluation",
        ):
            raise UserError(
                _(
                    "La recepción solo puede reabrirse durante Gestión de "
                    "cotización o Preparación de adjudicación."
                )
            )

        if self.cun_adjudication_state == "pending_validation":
            raise UserError(
                _(
                    "La adjudicación ya fue enviada a validación. No puede "
                    "reabrirse la recepción en este momento."
                )
            )

        return {
            "type": "ir.actions.act_window",
            "name": _("Reabrir recepción de propuestas"),
            "res_model": "cun.requisition.quotation.reopen.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                **self.env.context,
                "default_request_id": self.id,
            },
        }

    def _cun_check_can_view_adjudication(self):
        self.ensure_one()
        user = self.env.user
        allowed = bool(
            user.has_group(
                "cun_erp_provider_management.group_cun_integral_flow_manager"
            )
            or user.has_group("purchase.group_purchase_manager")
            or user.has_group("base.group_system")
            or self.cun_quoting_user_id == user
            or (
                self.cun_adjudication_validator_user_id == user
                and user.has_group(
                    "cun_erp_provider_management.group_cun_adjudication_validator"
                )
            )
        )
        if not allowed:
            raise AccessError(
                _(
                    "Solo el Cotizador asignado, el Validador de adjudicación "
                    "asignado o un Administrador autorizado puede consultar "
                    "esta propuesta."
                )
            )
        return True

    def _cun_check_can_manage_quotation(self):
        self.ensure_one()
        if not self.cun_is_cpe_request:
            raise UserError(_("Esta operación solo aplica a Requisiciones de compras CUN."))
        if not self.cun_can_manage_quotation:
            raise AccessError(
                _(
                    "Solo el Cotizador CUN asignado o un Gerente de Compras "
                    "puede gestionar esta cotización."
                )
            )

    def _cun_validate_quotation_before_send(self):
        self.ensure_one()
        self._cun_check_can_manage_quotation()

        if self.request_status != "approved":
            raise UserError(_("La Requisición debe estar completamente aprobada."))

        if not self.cun_quoting_user_id:
            raise UserError(_("La Requisición todavía no tiene Cotizador CUN asignado."))

        quotation_open_states = {
            "quotation_management",
            "quotation_sent",
            "waiting_proposals",
        }
        if self.cun_procurement_state not in quotation_open_states:
            raise UserError(
                _(
                    "La solicitud de cotización solo puede enviarse mientras "
                    "la recepción de cotizaciones esté abierta. Si la recepción "
                    "ya fue cerrada para preparar la adjudicación, debe reabrirse "
                    "mediante el flujo autorizado antes de enviar nuevas invitaciones."
                )
            )

        if not self.cun_quotation_deadline:
            raise ValidationError(
                _("La fecha límite para presentar cotización es obligatoria.")
            )

        if self.cun_quotation_deadline <= fields.Datetime.now():
            raise ValidationError(
                _("La fecha límite para presentar cotización debe ser futura.")
            )

        if (self.cun_quoting_assigned_at
                and self.cun_quotation_deadline <= self.cun_quoting_assigned_at):
            raise ValidationError(_(
                "La fecha límite para presentar cotización debe ser posterior "
                "a la fecha de asignación del Cotizador CUN."
            ))

        if not self.product_line_ids:
            raise ValidationError(
                _(
                    "La Requisición no tiene líneas para cotizar. "
                    "Debe existir al menos un bien o servicio aprobado."
                )
            )

        for index, line in enumerate(self.product_line_ids, start=1):
            if not (line.description or "").strip():
                raise ValidationError(
                    _("La línea %s no tiene descripción para enviar al proveedor.") % index
                )
            if not line.quantity or line.quantity <= 0:
                raise ValidationError(
                    _("La línea %s debe tener una cantidad mayor a cero.") % index
                )
            if not line.product_uom_id:
                raise ValidationError(
                    _("La línea %s no tiene unidad de compra.") % index
                )

        if not self.cun_quotation_vendor_ids:
            raise ValidationError(
                _("Agregue al menos un proveedor o candidato para solicitar cotización.")
            )

        self.cun_quotation_vendor_ids._cun_validate_identity()

    def action_cun_send_quotation_requests(self):
        """Deliver each quotation invitation through email and native WhatsApp.

        The two channels are deliberately independent: one can fail without
        invalidating the other.  When both are sent for the first time they share
        the same secure URL, exactly as required by the CUN quotation flow.
        """
        self.ensure_one()
        self._cun_validate_quotation_before_send()

        wa_ready = bool(
            self.cun_quotation_vendor_ids[:1]._cun_get_whatsapp_quotation_template()
        ) if self.cun_quotation_vendor_ids else False
        to_send = self.cun_quotation_vendor_ids.filtered(
            lambda invitation: invitation.invitation_state == "draft"
            or invitation.email_state == "error"
            or (wa_ready and invitation.whatsapp_state in ("pending", "error", "not_configured"))
        )
        if not to_send:
            raise UserError(
                _("No hay invitaciones nuevas o con error pendientes de envío.")
            )

        delivered = self.env["cun.requisition.quotation.vendor"]
        failed = self.env["cun.requisition.quotation.vendor"]

        for invitation in to_send:
            result = invitation._cun_send_invitation_channels()
            if result["email_ok"] or result["whatsapp_ok"]:
                delivered |= invitation
            if result["email_failed"] or result["whatsapp_failed"]:
                failed |= invitation

        if delivered and self.cun_procurement_state == "quotation_management":
            # The first successful delivery opens reception.  Retrying the other
            # channel later never rolls the Requisition backwards.
            self.with_context(cun_skip_procurement_transition=True).write(
                {"cun_procurement_state": "quotation_sent"}
            )

        if failed:
            failed_names = Markup(", ").join(
                escape(invitation.name) for invitation in failed
            )
            self.message_post(
                body=Markup(
                    "<p><strong>Invitaciones con algún canal pendiente.</strong></p>"
                    "<p>{}</p>"
                    "<p>Correo y WhatsApp se controlan por separado; un canal "
                    "correctamente enviado no se revierte porque el otro falle.</p>"
                ).format(failed_names),
                subtype_xmlid="mail.mt_note",
            )

        email_ok = len(to_send.filtered(lambda inv: inv.email_state == "delivered"))
        whatsapp_ok = len(to_send.filtered(lambda inv: inv.whatsapp_state == "sent"))
        message = _(
            "Proceso de invitaciones completado. Correos enviados: %(email)s; "
            "WhatsApp enviados: %(whatsapp)s.",
            email=email_ok,
            whatsapp=whatsapp_ok,
        )
        return {"type": "ir.actions.client", "tag": "reload"}


    def write(self, vals):
        protected_adjudication_fields = {
            "cun_proposed_winner_invitation_id",
            "cun_selection_reason",
            "cun_adjudication_validator_user_id",
        }
        if protected_adjudication_fields & set(vals):
            for request in self:
                if (
                    request.cun_is_cpe_request
                    and request.cun_adjudication_state
                    not in ("draft", "correction_required")
                    and not self.env.context.get("cun_adjudication_system_write")
                ):
                    raise UserError(
                        _(
                            "La adjudicación está en validación o ya fue aprobada "
                            "y no puede modificarse."
                        )
                    )
                if (
                    request.cun_is_cpe_request
                    and not self.env.context.get("cun_adjudication_system_write")
                ):
                    request._cun_check_can_manage_quotation()

        winner_change_requests = self.env["approval.request"]
        if (
            "cun_proposed_winner_invitation_id" in vals
            and not self.env.context.get("cun_adjudication_system_write")
        ):
            new_winner_id = vals.get("cun_proposed_winner_invitation_id") or False
            for request in self.filtered("cun_is_cpe_request"):
                if request.cun_proposed_winner_invitation_id.id != new_winner_id:
                    winner_change_requests |= request

        # Important: clear the previous winner economics BEFORE the parent write.
        # The web client can save the newly selected winner and edited One2many
        # economic lines in the same transaction when the user clicks
        # "Enviar a validación". Clearing after super().write() erased the
        # freshly entered prices/taxes and forced the Cotizador to enter them
        # two or three times. By clearing first, any incoming product_line_ids
        # commands from the same form save are applied afterwards and remain
        # persisted immediately.
        for request in winner_change_requests:
            request.product_line_ids.with_context(
                cun_adjudication_system_write=True
            ).write(
                {
                    "cun_awarded_price_unit": 0.0,
                    "cun_awarded_tax_ids": [(5, 0, 0)],
                }
            )

        result = super().write(vals)

        # If the winner is changed outside the web-form onchange (RPC, import,
        # server action, etc.), keep the same preload contract.  When the web
        # form already sends changed product_line_ids, those values are the
        # authoritative onchange/user result and must not be overwritten here.
        if (
            winner_change_requests
            and "product_line_ids" not in vals
            and not self.env.context.get("cun_skip_winner_auto_preload")
        ):
            for request in winner_change_requests:
                if request.cun_proposed_winner_invitation_id:
                    request._cun_apply_proposed_winner_economics(persist=True)

        return result


class CunRequisitionQuotationVendor(models.Model):
    _name = "cun.requisition.quotation.vendor"
    _description = "Proveedor invitado a cotización CUN"
    _order = "id"
    _rec_name = "name"

    request_id = fields.Many2one(
        "approval.request",
        string="Requisición",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(
        "res.company",
        related="request_id.company_id",
        store=True,
        readonly=True,
    )
    provider_type = fields.Selection(
        [
            ("existing", "Proveedor existente"),
            ("candidate", "Proveedor nuevo"),
        ],
        string="Tipo",
        required=True,
        default="existing",
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Proveedor Odoo",
        ondelete="restrict",
    )
    name = fields.Char(
        string="Proveedor / candidato",
        required=True,
    )
    vat = fields.Char(
        string="NIT / documento",
        required=True,
        index=True,
    )
    email = fields.Char(
        string="Correo",
        required=True,
    )
    phone = fields.Char(
        string="Teléfono",
        required=True,
    )

    invitation_semaphore = fields.Selection(
        [
            ("green", "●"),
            ("yellow", "●"),
            ("red", "●"),
            ("neutral", "●"),
        ],
        string="Invitación ?",
        compute="_compute_cun_semaphores",
        help=(
            "Semáforo de invitación: 🟢 enviada o consultada; "
            "🟡 pendiente; 🔴 cancelada o vencida."
        ),
    )
    email_semaphore = fields.Selection(
        [
            ("green", "●"),
            ("yellow", "●"),
            ("red", "●"),
            ("neutral", "●"),
        ],
        string="Correo ?",
        compute="_compute_cun_semaphores",
        help=(
            "Semáforo de correo: 🟢 enviado correctamente; "
            "🟡 pendiente o en proceso; 🔴 error/cancelación."
        ),
    )
    whatsapp_semaphore = fields.Selection(
        [
            ("green", "●"),
            ("yellow", "●"),
            ("red", "●"),
            ("neutral", "●"),
        ],
        string="WhatsApp ?",
        compute="_compute_cun_semaphores",
        help=(
            "Semáforo de WhatsApp: 🟢 enviado por el canal nativo de Odoo; "
            "🟡 pendiente; 🔴 error; ⚪ integración no configurada."
        ),
    )
    proposal_semaphore = fields.Selection(
        [
            ("green", "●"),
            ("yellow", "●"),
            ("red", "●"),
            ("neutral", "●"),
        ],
        string="Propuesta ?",
        compute="_compute_cun_semaphores",
        help=(
            "Semáforo de propuesta: 🟢 propuesta recibida/ganadora; "
            "🟡 esperando propuesta; 🔴 plazo vencido o Requisición cancelada; "
            "⚪ no seleccionada."
        ),
    )

    invitation_state = fields.Selection(
        [
            ("draft", "Por enviar"),
            ("sent", "Invitación enviada"),
            ("opened", "Invitación consultada"),
            ("expired", "Vencida"),
            ("closed", "Recepción cerrada"),
            ("cancelled", "Cancelada"),
        ],
        string="Estado invitación",
        default="draft",
        required=True,
        readonly=True,
        copy=False,
        index=True,
    )
    proposal_state = fields.Selection(
        [
            ("pending", "Sin propuesta"),
            ("received", "Propuesta recibida"),
            ("not_selected", "No seleccionada"),
            ("winner", "Ganadora"),
        ],
        string="Estado propuesta",
        default="pending",
        required=True,
        readonly=True,
        copy=False,
    )
    email_state = fields.Selection(
        [
            ("pending", "Pendiente"),
            ("sent", "Encolado"),
            ("delivered", "Enviado"),
            ("error", "Error"),
        ],
        string="Estado correo",
        default="pending",
        required=True,
        readonly=True,
        copy=False,
    )
    mail_id = fields.Many2one(
        "mail.mail",
        string="Correo técnico",
        readonly=True,
        copy=False,
        ondelete="set null",
        groups="base.group_system",
    )
    email_error = fields.Text(
        string="Error de correo",
        readonly=True,
        copy=False,
    )
    whatsapp_state = fields.Selection(
        [
            ("pending", "Pendiente"),
            ("sent", "Enviado"),
            ("error", "Error"),
            ("not_configured", "No configurado"),
        ],
        string="Estado WhatsApp",
        default="pending",
        required=True,
        readonly=True,
        copy=False,
        index=True,
    )
    whatsapp_error = fields.Text(
        string="Error WhatsApp",
        readonly=True,
        copy=False,
    )
    whatsapp_sent_at = fields.Datetime(
        string="Fecha envío WhatsApp",
        readonly=True,
        copy=False,
    )
    invitation_sent_at = fields.Datetime(
        string="Fecha envío invitación",
        readonly=True,
        copy=False,
    )
    invitation_opened_at = fields.Datetime(
        string="Fecha consulta invitación",
        readonly=True,
        copy=False,
    )

    proposal_line_ids = fields.One2many(
        "cun.requisition.quotation.line",
        "invitation_id",
        string="Detalle económico",
        copy=False,
    )
    cun_selected_amount_display = fields.Char(
        string="Total seleccionado (IVA incluido)",
        compute="_compute_cun_selected_amount_display",
        readonly=True,
        help="Monto adjudicado a este proveedor. La oferta PDF completa se conserva por separado.",
    )

    @api.depends(
        "request_id.cun_award_mode",
        "request_id.cun_proposed_winner_invitation_id",
        "request_id.cun_adjudication_total_amount",
        "request_id.product_line_ids.cun_awarded_vendor_id",
        "request_id.product_line_ids.cun_awarded_total_amount",
    )
    def _compute_cun_selected_amount_display(self):
        for invitation in self:
            request = invitation.request_id
            if request.cun_award_mode == 'product':
                lines = request.product_line_ids.filtered(
                    lambda line: line.cun_awarded_vendor_id == invitation
                )
                amount = sum(lines.mapped('cun_awarded_total_amount'))
                selected = bool(lines)
                waiting = not any(request.product_line_ids.mapped('cun_awarded_vendor_id'))
            else:
                selected = request.cun_proposed_winner_invitation_id == invitation
                amount = request.cun_adjudication_total_amount if selected else 0.0
                waiting = not request.cun_proposed_winner_invitation_id
            invitation.cun_selected_amount_display = (
                request._cun_comparator_format_money(amount)
                if selected else (_("Pendiente de selección") if waiting else _("No seleccionado"))
            )

    proposal_currency_id = fields.Many2one(
        "res.currency",
        string="Moneda propuesta",
        copy=False,
    )
    proposal_validity_date = fields.Date(
        string="Vigencia de la propuesta",
        copy=False,
    )
    proposal_delivery_days = fields.Integer(
        string="Tiempo de entrega (días)",
        copy=False,
    )
    proposal_validity_days = fields.Integer(
        string="Validez de la oferta (días calendario)",
        copy=False,
    )
    proposal_payment_term_id = fields.Many2one(
        "account.payment.term",
        string="Forma de pago ofrecida",
        copy=False,
        check_company=True,
    )
    proposal_transport_included = fields.Selection(
        [("yes", "Sí"), ("no", "No")],
        string="Incluye transporte, cargue y descargue",
        copy=False,
    )
    proposal_warranty_months = fields.Integer(
        string="Garantía ofrecida (meses)",
        copy=False,
    )
    proposal_warranty_coverage = fields.Text(
        string="Cobertura de la garantía",
        copy=False,
    )
    proposal_service_center_city = fields.Char(
        string="Ciudad centro de servicio técnico",
        copy=False,
    )
    proposal_service_center_address = fields.Char(
        string="Dirección centro de servicio técnico",
        copy=False,
    )
    proposal_preventive_maintenance = fields.Selection(
        [("yes", "Sí"), ("no", "No")],
        string="Incluye mantenimiento preventivo",
        copy=False,
    )
    proposal_authorized_distributor = fields.Selection(
        [("yes", "Sí"), ("no", "No")],
        string="Distribuidor autorizado del fabricante",
        copy=False,
    )
    proposal_warranty_type = fields.Selection(
        [
            ("manufacturer", "Garantía de fabricante"),
            ("supplier", "Garantía del proveedor / distribuidor"),
            ("integral", "Garantía integral (partes y mano de obra)"),
            ("extended", "Garantía extendida"),
            ("service", "Garantía de servicio"),
            ("other", "Otra"),
        ],
        string="Tipo de garantía",
        copy=False,
    )
    proposal_warranty_type_other = fields.Char(
        string="Otro tipo de garantía",
        copy=False,
    )
    proposal_total_in_words = fields.Char(
        string="Valor total en letras",
        compute="_compute_proposal_total_in_words",
    )

    # Draft commercial conditions are kept separate from the last submitted
    # proposal so the comparator remains immutable until Enviar propuesta.
    proposal_draft_validity_days = fields.Integer(copy=False)
    proposal_draft_payment_term_id = fields.Many2one(
        "account.payment.term", copy=False, check_company=True
    )
    proposal_draft_delivery_days = fields.Integer(copy=False)
    proposal_draft_transport_included = fields.Selection(
        [("yes", "Sí"), ("no", "No")], copy=False
    )
    proposal_draft_warranty_months = fields.Integer(copy=False)
    proposal_draft_warranty_coverage = fields.Text(copy=False)
    proposal_draft_service_center_city = fields.Char(copy=False)
    proposal_draft_service_center_address = fields.Char(copy=False)
    proposal_draft_preventive_maintenance = fields.Selection(
        [("yes", "Sí"), ("no", "No")], copy=False
    )
    proposal_draft_authorized_distributor = fields.Selection(
        [("yes", "Sí"), ("no", "No")], copy=False
    )
    proposal_draft_warranty_type = fields.Selection(
        [
            ("manufacturer", "Garantía de fabricante"),
            ("supplier", "Garantía del proveedor / distribuidor"),
            ("integral", "Garantía integral (partes y mano de obra)"),
            ("extended", "Garantía extendida"),
            ("service", "Garantía de servicio"),
            ("other", "Otra"),
        ],
        copy=False,
    )
    proposal_draft_warranty_type_other = fields.Char(copy=False)
    proposal_notes = fields.Text(
        string="Observaciones de la propuesta",
        copy=False,
    )
    proposal_draft_notes = fields.Text(
        string="Observaciones en borrador",
        copy=False,
    )
    proposal_draft_saved_at = fields.Datetime(
        string="Borrador guardado el",
        readonly=True,
        copy=False,
    )
    proposal_draft_base_version = fields.Integer(
        string="Versión base del borrador",
        default=0,
        readonly=True,
        copy=False,
    )
    proposal_source = fields.Selection(
        [
            ("pdf", "PDF libre del proveedor"),
            ("structured", "Formulario estructurado CUN"),
        ],
        string="Origen de la propuesta",
        default="pdf",
        readonly=True,
        copy=False,
    )
    proposal_untaxed_amount = fields.Monetary(
        string="Subtotal",
        currency_field="proposal_currency_id",
        compute="_compute_proposal_amounts",
        store=True,
    )
    proposal_tax_amount = fields.Monetary(
        string="Impuestos",
        currency_field="proposal_currency_id",
        compute="_compute_proposal_amounts",
        store=True,
    )
    proposal_total_amount = fields.Monetary(
        string="Total propuesta",
        currency_field="proposal_currency_id",
        compute="_compute_proposal_amounts",
        store=True,
    )
    proposal_version = fields.Integer(
        string="Versión propuesta",
        default=0,
        readonly=True,
        copy=False,
    )
    proposal_submitted_at = fields.Datetime(
        string="Propuesta enviada el",
        readonly=True,
        copy=False,
    )

    proposal_storage_key = fields.Char(
        string="Clave S3 propuesta",
        readonly=True,
        copy=False,
        groups="base.group_system",
    )
    proposal_pdf_available = fields.Boolean(
        string="PDF disponible",
        compute="_compute_proposal_pdf_available",
        compute_sudo=True,
    )
    proposal_s3_custom_name = fields.Char(
        string="Custom name S3 propuesta",
        readonly=True,
        copy=False,
        groups="base.group_system",
    )
    proposal_s3_bucket = fields.Char(
        string="Bucket S3 propuesta",
        readonly=True,
        copy=False,
        groups="base.group_system",
    )
    proposal_filename = fields.Char(
        string="PDF de propuesta",
        readonly=True,
        copy=False,
    )
    proposal_mime_type = fields.Char(
        string="MIME propuesta",
        readonly=True,
        copy=False,
    )
    proposal_size = fields.Integer(
        string="Tamaño propuesta",
        readonly=True,
        copy=False,
    )
    proposal_s3_response_data = fields.Json(
        string="Respuesta S3 propuesta",
        readonly=True,
        copy=False,
        groups="base.group_system",
    )
    proposal_extraction_state = fields.Selection(
        [
            ("pending", "Pendiente"),
            ("success", "Extraída"),
            ("partial", "Extracción parcial"),
            ("error", "Error de extracción"),
        ],
        string="Extracción PDF",
        default="pending",
        readonly=True,
        copy=False,
    )
    proposal_extraction_message = fields.Text(
        string="Detalle extracción PDF",
        readonly=True,
        copy=False,
    )
    proposal_extraction_confidence = fields.Float(
        string="Confianza extracción (%)",
        readonly=True,
        copy=False,
    )
    proposal_extracted_at = fields.Datetime(
        string="PDF analizado el",
        readonly=True,
        copy=False,
    )
    proposal_extracted_version = fields.Integer(
        string="Versión PDF analizada",
        readonly=True,
        copy=False,
    )

    # -----------------------------------------------------------------
    # PDF de soporte cargado por el proveedor.
    #
    # Es un documento independiente del PDF oficial CUN. Puede utilizarse
    # únicamente para PRELLENAR el borrador y para consulta/evidencia.
    # Nunca alimenta proposal_storage_key, proposal_source ni el comparador.
    # -----------------------------------------------------------------
    proposal_source_pdf_storage_key = fields.Char(
        string="Clave S3 PDF proveedor",
        readonly=True,
        copy=False,
        groups="base.group_system",
    )
    proposal_source_pdf_bucket = fields.Char(
        string="Bucket PDF proveedor",
        readonly=True,
        copy=False,
        groups="base.group_system",
    )
    proposal_source_pdf_filename = fields.Char(
        string="PDF original del proveedor",
        readonly=True,
        copy=False,
    )
    proposal_source_pdf_mime_type = fields.Char(
        string="MIME PDF proveedor",
        readonly=True,
        copy=False,
    )
    proposal_source_pdf_size = fields.Integer(
        string="Tamaño PDF proveedor",
        readonly=True,
        copy=False,
    )
    proposal_source_pdf_response_data = fields.Json(
        string="Respuesta S3 PDF proveedor",
        readonly=True,
        copy=False,
        groups="base.group_system",
    )
    proposal_source_pdf_uploaded_at = fields.Datetime(
        string="PDF proveedor cargado el",
        readonly=True,
        copy=False,
    )
    proposal_source_pdf_available = fields.Boolean(
        string="PDF original disponible",
        compute="_compute_proposal_source_pdf_available",
        compute_sudo=True,
    )
    proposal_source_pdf_prefill_state = fields.Selection(
        [
            ("none", "Sin análisis"),
            ("success", "Datos precargados"),
            ("partial", "Precarga parcial"),
            ("error", "No fue posible precargar"),
        ],
        string="Precarga desde PDF",
        default="none",
        readonly=True,
        copy=False,
    )
    proposal_source_pdf_prefill_message = fields.Text(
        string="Resultado de precarga",
        readonly=True,
        copy=False,
    )
    proposal_source_pdf_prefilled_at = fields.Datetime(
        string="Precarga realizada el",
        readonly=True,
        copy=False,
    )

    access_token_digest = fields.Char(
        string="Hash token acceso",
        readonly=True,
        copy=False,
        index=True,
        groups="base.group_system",
    )
    access_token_issued_at = fields.Datetime(
        string="Token emitido",
        readonly=True,
        copy=False,
        groups="base.group_system",
    )
    whatsapp_access_token_digest = fields.Char(
        string="Hash token acceso WhatsApp",
        readonly=True,
        copy=False,
        index=True,
        groups="base.group_system",
        help="Hash técnico del enlace seguro enviado por WhatsApp; el token nunca se guarda en claro.",
    )

    _request_partner_unique = models.Constraint(
        "UNIQUE(request_id, partner_id)",
        "El mismo proveedor CUN no puede agregarse dos veces a la Requisición.",
    )

    @api.depends(
        "invitation_state",
        "email_state",
        "whatsapp_state",
        "proposal_state",
        "request_id.cun_procurement_state",
        "request_id.cun_quotation_deadline",
    )
    def _compute_cun_semaphores(self):
        now = fields.Datetime.now()
        for invitation in self:
            request_cancelled = (
                invitation.request_id.cun_procurement_state == "cancelled"
            )

            if request_cancelled:
                invitation.invitation_semaphore = "red"
                invitation.email_semaphore = "red"
                invitation.whatsapp_semaphore = "red"
                invitation.proposal_semaphore = "red"
                continue

            invitation.invitation_semaphore = {
                "draft": "yellow",
                "sent": "green",
                "opened": "green",
                "expired": "red",
                "closed": "green",
                "cancelled": "red",
            }.get(invitation.invitation_state, "neutral")

            invitation.email_semaphore = {
                "pending": "yellow",
                "sent": "yellow",
                "delivered": "green",
                "error": "red",
            }.get(invitation.email_state, "neutral")

            invitation.whatsapp_semaphore = {
                "pending": "yellow",
                "sent": "green",
                "error": "red",
                "not_configured": "neutral",
            }.get(invitation.whatsapp_state, "neutral")

            if invitation.proposal_state in ("received", "winner"):
                invitation.proposal_semaphore = "green"
            elif invitation.proposal_state == "not_selected":
                invitation.proposal_semaphore = "neutral"
            elif (
                invitation.proposal_state == "pending"
                and invitation.request_id.cun_quotation_deadline
                and invitation.request_id.cun_quotation_deadline <= now
            ):
                invitation.proposal_semaphore = "red"
            else:
                invitation.proposal_semaphore = "yellow"

    @api.depends(
        "proposal_line_ids.subtotal_untaxed",
        "proposal_line_ids.tax_amount",
        "proposal_line_ids.total_amount",
    )
    def _compute_proposal_amounts(self):
        for invitation in self:
            invitation.proposal_untaxed_amount = sum(
                invitation.proposal_line_ids.mapped("subtotal_untaxed")
            )
            invitation.proposal_tax_amount = sum(
                invitation.proposal_line_ids.mapped("tax_amount")
            )
            invitation.proposal_total_amount = sum(
                invitation.proposal_line_ids.mapped("total_amount")
            )

    def _cun_ensure_proposal_lines(self):
        """Create one immutable requested-line snapshot per requisition line."""
        Line = self.env["cun.requisition.quotation.line"].sudo()
        for invitation in self:
            existing_request_line_ids = set(
                invitation.proposal_line_ids.mapped("request_line_id").ids
            )
            values = []
            for request_line in invitation.request_id.product_line_ids:
                if request_line.id in existing_request_line_ids:
                    continue
                values.append(
                    {
                        "invitation_id": invitation.id,
                        "request_line_id": request_line.id,
                        "description": (
                            request_line.cun_external_description
                            or _cun_external_product_label(request_line)
                        ),
                        "quantity": request_line.quantity,
                        "uom_id": request_line.product_uom_id.id,
                    }
                )
            if values:
                Line.with_context(cun_proposal_system_write=True).create(values)
        return True

    def _cun_default_proposal_currency(self):
        self.ensure_one()
        return self.request_id.company_id.currency_id

    @api.depends("proposal_total_amount", "proposal_currency_id")
    def _compute_proposal_total_in_words(self):
        for invitation in self:
            currency = invitation.proposal_currency_id or invitation.company_id.currency_id
            if not currency:
                invitation.proposal_total_in_words = False
                continue
            try:
                invitation.proposal_total_in_words = currency.with_context(
                    lang="es_CO"
                ).amount_to_text(invitation.proposal_total_amount or 0.0)
            except Exception:
                invitation.proposal_total_in_words = str(invitation.proposal_total_amount or 0.0)

    def _cun_prepare_structured_draft(self):
        """Prepare provider-editable draft values without touching submitted economics."""
        for invitation in self.sudo():
            invitation._cun_ensure_proposal_lines()
            needs_reset = (
                invitation.proposal_draft_saved_at is False
                or invitation.proposal_draft_base_version != invitation.proposal_version
            )
            if not needs_reset:
                continue

            structured_current = (
                invitation.proposal_source == "structured"
                and invitation.proposal_version > 0
            )
            default_tax_percent = self.env[
                "account.tax"
            ].cun_supplier_default_percentage(invitation.company_id)
            for line in invitation.proposal_line_ids:
                line.with_context(cun_proposal_system_write=True).write(
                    {
                        "draft_price_unit": line.provider_price_unit if structured_current else 0.0,
                        "draft_tax_percent": (
                            line.provider_tax_percent if structured_current else default_tax_percent
                        ),
                    }
                )
            invitation.with_context(cun_invitation_system_write=True).write(
                {
                    "proposal_draft_notes": (
                        invitation.proposal_notes if structured_current else False
                    ),
                    "proposal_draft_validity_days": (
                        invitation.proposal_validity_days if structured_current else 0
                    ),
                    "proposal_draft_payment_term_id": (
                        invitation.proposal_payment_term_id.id if structured_current else False
                    ),
                    "proposal_draft_delivery_days": (
                        invitation.proposal_delivery_days if structured_current else 0
                    ),
                    "proposal_draft_transport_included": (
                        invitation.proposal_transport_included if structured_current else False
                    ),
                    "proposal_draft_warranty_months": (
                        invitation.proposal_warranty_months if structured_current else 0
                    ),
                    "proposal_draft_warranty_coverage": (
                        invitation.proposal_warranty_coverage if structured_current else False
                    ),
                    "proposal_draft_service_center_city": (
                        invitation.proposal_service_center_city if structured_current else False
                    ),
                    "proposal_draft_service_center_address": (
                        invitation.proposal_service_center_address if structured_current else False
                    ),
                    "proposal_draft_preventive_maintenance": (
                        invitation.proposal_preventive_maintenance if structured_current else False
                    ),
                    "proposal_draft_authorized_distributor": (
                        invitation.proposal_authorized_distributor if structured_current else False
                    ),
                    "proposal_draft_warranty_type": (
                        invitation.proposal_warranty_type if structured_current else False
                    ),
                    "proposal_draft_warranty_type_other": (
                        invitation.proposal_warranty_type_other if structured_current else False
                    ),
                    "proposal_draft_saved_at": fields.Datetime.now(),
                    "proposal_draft_base_version": invitation.proposal_version,
                }
            )
        return True

    def _cun_generate_structured_proposal_pdf(self):
        """Generate the official CUN PDF from provider draft values."""
        self.ensure_one()
        invitation = self.sudo()
        invitation._cun_ensure_proposal_lines()
        now = fields.Datetime.now()
        local_dt = fields.Datetime.context_timestamp(invitation, now)
        company = invitation.company_id.sudo()
        currency = invitation.proposal_currency_id or company.currency_id
        payload = {
            "requisition": invitation.request_id.name or "",
            "provider_name": invitation.name or "",
            "provider_vat": invitation.vat or "",
            "provider_email": invitation.email or "",
            "provider_phone": invitation.phone or "",
            "submitted_at": local_dt.strftime("%d/%m/%Y %H:%M:%S"),
            "deadline": (
                fields.Datetime.context_timestamp(
                    invitation, invitation.request_id.cun_quotation_deadline
                ).strftime("%d/%m/%Y %H:%M:%S")
                if invitation.request_id.cun_quotation_deadline
                else ""
            ),
            "company_name": company.name or "CUN",
            "company_vat": company.vat or "",
            "company_logo": company.logo or False,
            "currency_name": currency.name or "COP",
            "currency_symbol": currency.symbol or "$",
            "delivery_location": invitation.request_id.cun_delivery_location_display or "",
            "min_validity_days": invitation.request_id.cun_min_offer_validity_days or 0,
            "min_warranty_months": invitation.request_id.cun_min_warranty_months or 0,
            "validity_days": invitation.proposal_draft_validity_days or 0,
            "payment_term": invitation.proposal_draft_payment_term_id.display_name or "",
            "delivery_days": invitation.proposal_draft_delivery_days or 0,
            "transport_included": dict(invitation._fields["proposal_draft_transport_included"].selection).get(
                invitation.proposal_draft_transport_included, ""
            ),
            "warranty_months": invitation.proposal_draft_warranty_months or 0,
            "warranty_coverage": invitation.proposal_draft_warranty_coverage or "",
            "service_center_city": invitation.proposal_draft_service_center_city or "",
            "service_center_address": invitation.proposal_draft_service_center_address or "",
            "preventive_maintenance": dict(invitation._fields["proposal_draft_preventive_maintenance"].selection).get(
                invitation.proposal_draft_preventive_maintenance, ""
            ),
            "authorized_distributor": dict(invitation._fields["proposal_draft_authorized_distributor"].selection).get(
                invitation.proposal_draft_authorized_distributor, ""
            ),
            "warranty_type_code": invitation.proposal_draft_warranty_type or "",
            "warranty_type": dict(invitation._fields["proposal_draft_warranty_type"].selection).get(
                invitation.proposal_draft_warranty_type, ""
            ),
            "warranty_type_other": invitation.proposal_draft_warranty_type_other or "",
            "total_in_words": currency.with_context(lang="es_CO").amount_to_text(
                sum(
                    (line.quantity or 0.0) * (line.draft_price_unit or 0.0)
                    * (1.0 + ((line.draft_tax_percent or 0.0) / 100.0))
                    for line in invitation.proposal_line_ids
                )
            ),
            "notes": invitation.proposal_draft_notes or "",
            "lines": [
                {
                    "description": line.external_description or line.description or _("Ítem"),
                    "uom": line.uom_id.display_name or "",
                    "quantity": line.quantity or 0.0,
                    "price_unit": line.draft_price_unit or 0.0,
                    "tax_percent": line.draft_tax_percent or 0.0,
                }
                for line in invitation.proposal_line_ids
            ],
        }
        content = build_structured_proposal_pdf(payload)
        filename = "Propuesta_CUN_%s_v%s.pdf" % (
            invitation.request_id.name or "CPE",
            invitation.proposal_version + 1,
        )
        return content, filename, now

    def _cun_proposal_is_open(self):
        self.ensure_one()
        request = self.request_id
        deadline = request.cun_quotation_deadline
        return bool(
            request.cun_procurement_state in ("quotation_sent", "waiting_proposals")
            and deadline
            and deadline > fields.Datetime.now()
            and self.invitation_state not in ("cancelled", "closed", "expired")
        )

    @api.constrains(
        "proposal_validity_days", "proposal_delivery_days", "proposal_warranty_months",
        "proposal_draft_validity_days", "proposal_draft_delivery_days",
        "proposal_draft_warranty_months",
    )
    def _check_cun_commercial_days(self):
        for invitation in self:
            values = (
                invitation.proposal_validity_days,
                invitation.proposal_delivery_days,
                invitation.proposal_warranty_months,
                invitation.proposal_draft_validity_days,
                invitation.proposal_draft_delivery_days,
                invitation.proposal_draft_warranty_months,
            )
            if any((value or 0) < 0 for value in values):
                raise ValidationError(_("Los días y meses de las condiciones comerciales no pueden ser negativos."))

    @api.onchange("partner_id")
    def _onchange_partner_id(self):
        for record in self:
            if record.provider_type != "existing" or not record.partner_id:
                continue
            partner = record.partner_id
            record.name = partner.name
            record.vat = partner.vat
            record.email = partner.email
            record.phone = partner.phone or partner.mobile

    @api.onchange("provider_type")
    def _onchange_provider_type(self):
        for record in self:
            if record.provider_type == "candidate":
                record.partner_id = False
                if record._origin and record._origin.provider_type == "existing":
                    record.name = False
                    record.vat = False
                    record.email = False
                    record.phone = False

    @api.model
    def _cun_validate_new_candidate_details(self, values):
        """Collect per-field issues; a NIT problem must not conceal contact errors.

        The legal entity NIT rule still comes from the provider registration
        model. Existing res.partner suppliers keep their native data workflow.
        """
        errors = []
        name = (values.get("name") or "").strip()
        vat = (values.get("vat") or "").strip()
        email = (values.get("email") or "").strip()
        phone = (values.get("phone") or "").strip()
        normalized_nit = False
        if not name:
            errors.append(_("Razón social: indique el nombre del candidato."))
        if not vat:
            errors.append(_("NIT / documento: indique un NIT con dígito de verificación."))
        else:
            try:
                normalized_nit = self.env[
                    "cun.erp.provider.application"
                ].cun_normalize_colombian_nit_with_dv(vat)
            except ValidationError as exc:
                errors.append(_("NIT / documento: %s", str(exc)))
        if not email:
            errors.append(_("Correo: indique el correo del candidato."))
        else:
            email_error = validate_field("email", email)
            if email_error:
                errors.append(_("Correo: %s", email_error))
        if not phone:
            errors.append(_("Teléfono: indique el teléfono del candidato."))
        else:
            phone_error = validate_field("phone", phone)
            if phone_error:
                errors.append(
                    phone_error if phone_error.startswith("Teléfono:")
                    else _("Teléfono: %s", phone_error)
                )
        if errors:
            raise ValidationError(_(
                "Revise los datos del proveedor nuevo antes de solicitar cotización:\n- %s",
                "\n- ".join(errors),
            ))
        return normalized_nit

    @api.model_create_multi
    def create(self, vals_list):
        records = self.env[self._name]
        for vals in vals_list:
            if vals.get("provider_type", "existing") == "candidate":
                vals["vat"] = self._cun_validate_new_candidate_details(vals)

            request = self.env["approval.request"].browse(vals.get("request_id")).exists()
            if not request:
                raise ValidationError(_("La Requisición indicada no existe."))
            request._cun_check_can_manage_quotation()

            if vals.get("provider_type", "existing") == "existing" and vals.get("partner_id"):
                partner = self.env["res.partner"].browse(vals["partner_id"]).exists()
                if partner:
                    vals.update(
                        {
                            "name": partner.name,
                            "vat": partner.vat,
                            "email": partner.email,
                            "phone": partner.phone or partner.mobile,
                        }
                    )
            record = super().create(vals)
            if not record.proposal_currency_id:
                record.with_context(cun_invitation_system_write=True).sudo().write(
                    {"proposal_currency_id": record._cun_default_proposal_currency().id}
                )
            record._cun_ensure_proposal_lines()
            records |= record

        records._cun_validate_identity()
        records._cun_check_duplicates()
        return records

    def write(self, vals):
        if not self.env.context.get("cun_invitation_system_write") and (
            {"name", "vat", "email", "phone", "provider_type"} & set(vals)
        ):
            for record in self:
                if vals.get("provider_type", record.provider_type) == "candidate":
                    combined = {
                        "name": record.name,
                        "vat": record.vat,
                        "email": record.email,
                        "phone": record.phone,
                    }
                    combined.update(vals)
                    canonical_nit = record._cun_validate_new_candidate_details(combined)
                    if "vat" in vals and len(self) == 1:
                        vals = dict(vals, vat=canonical_nit)

        identity_fields = {
            "provider_type",
            "partner_id",
            "name",
            "vat",
            "email",
            "phone",
            "request_id",
        }
        system_write = self.env.context.get("cun_invitation_system_write")
        for record in self:
            # Public/Portal controllers only update technical invitation state
            # after a token/partner authorization check. They must not be
            # evaluated as Cotizador/Gerente users.
            if not system_write:
                record.request_id._cun_check_can_manage_quotation()
            if (
                identity_fields & set(vals)
                and record.invitation_state != "draft"
                and not system_write
            ):
                raise UserError(
                    _(
                        "La identidad del proveedor/candidato no puede modificarse "
                        "después de enviar la invitación."
                    )
                )

        result = super().write(vals)
        if identity_fields & set(vals):
            self._cun_validate_identity()
            self._cun_check_duplicates()
        return result

    def unlink(self):
        system_unlink = self.env.context.get("cun_invitation_system_unlink")
        for record in self:
            if system_unlink:
                continue
            record.request_id._cun_check_can_manage_quotation()
            if record.invitation_state != "draft":
                raise UserError(
                    _("Solo se pueden eliminar proveedores cuya invitación no se haya enviado.")
                )
        return super().unlink()

    @api.constrains(
        "provider_type",
        "partner_id",
        "name",
        "vat",
        "email",
        "phone",
        "request_id",
    )
    def _constraint_identity(self):
        self._cun_validate_identity()
        self._cun_check_duplicates()

    def _cun_validate_identity(self):
        for record in self:
            if not record.request_id:
                continue

            if record.provider_type == "existing":
                if not record.partner_id:
                    raise ValidationError(_("Seleccione un proveedor del maestro de Odoo."))
                if not record.partner_id.active:
                    raise ValidationError(
                        _("%s está archivado y no puede utilizarse.") % record.partner_id.display_name
                    )
                if getattr(record.partner_id, "supplier_rank", 0) < 1:
                    raise ValidationError(
                        _(
                            "%s no está registrado como proveedor en el maestro nativo de Odoo."
                        )
                        % record.partner_id.display_name
                    )
                if (
                    record.partner_id.company_id
                    and record.request_id.company_id
                    and record.partner_id.company_id != record.request_id.company_id
                ):
                    raise ValidationError(
                        _(
                            "%s pertenece a otra compañía y no puede utilizarse "
                            "en esta Requisición."
                        )
                        % record.partner_id.display_name
                    )
            else:
                if record.partner_id:
                    raise ValidationError(
                        _("Un candidato nuevo no puede estar vinculado a res.partner.")
                    )

                # Same identity rule as public Provider Registration:
                # external candidate = Persona jurídica + Colombian NIT with DV.
                normalized_nit = record._cun_validate_new_candidate_details({
                    "name": record.name,
                    "vat": record.vat,
                    "email": record.email,
                    "phone": record.phone,
                })
                if _normalized_vat(record.vat) != _normalized_vat(normalized_nit):
                    raise ValidationError(
                        _(
                            "El NIT del candidato nuevo debe registrarse en "
                            "formato canónico con dígito de verificación: %s"
                        )
                        % normalized_nit
                    )

                existing_vendor = self.env["res.partner"].sudo().search(
                    [
                        ("active", "=", True),
                        ("supplier_rank", ">", 0),
                        ("company_id", "in", [False, record.company_id.id]),
                    ]
                ).filtered(
                    lambda partner: _normalized_vat(partner.vat)
                    == _normalized_vat(record.vat)
                )[:1]
                if existing_vendor:
                    raise ValidationError(
                        _(
                            "El NIT %(vat)s ya existe en el maestro nativo de proveedores "
                            "de Odoo como '%(provider)s'. Selecciónelo como "
                            "'Proveedor existente' en lugar de crear un proveedor nuevo."
                        )
                        % {
                            "vat": record.vat,
                            "provider": existing_vendor.display_name,
                        }
                    )

            missing = []
            if not (record.name or "").strip():
                missing.append(_("Nombre / razón social"))
            if not _normalized_vat(record.vat):
                missing.append(_("NIT / documento"))
            if not _normalized_email(record.email):
                missing.append(_("Correo"))
            if not (record.phone or "").strip():
                missing.append(_("Teléfono"))
            if missing:
                raise ValidationError(
                    _("Faltan datos del proveedor/candidato: %s") % ", ".join(missing)
                )

    def _cun_check_duplicates(self):
        for record in self:
            if not record.request_id or not record.id:
                continue

            domain = [
                ("request_id", "=", record.request_id.id),
                ("id", "!=", record.id),
            ]
            others = self.search(domain)

            if record.partner_id and others.filtered(
                lambda other: other.partner_id == record.partner_id
            ):
                raise ValidationError(
                    _("El proveedor %s ya está agregado a esta Requisición.")
                    % record.partner_id.display_name
                )

            vat = _normalized_vat(record.vat)
            email = _normalized_email(record.email)
            duplicate = others.filtered(
                lambda other: (
                    vat
                    and _normalized_vat(other.vat) == vat
                )
                or (
                    email
                    and _normalized_email(other.email) == email
                )
            )
            if duplicate:
                raise ValidationError(
                    _(
                        "Ya existe otro proveedor/candidato en la Requisición "
                        "con el mismo NIT/documento o correo."
                    )
                )

    def _cun_upload_proposal_pdf(self, filename, content):
        self.ensure_one()
        if not filename or not content:
            raise ValidationError(_("Adjunte el PDF de la propuesta."))
        safe_filename = filename.strip()
        if not safe_filename.lower().endswith(".pdf") or not content.startswith(b"%PDF-"):
            raise ValidationError(_("La propuesta debe adjuntarse en un PDF válido."))
        service = CunS3Service(self.env)
        partner = self.partner_id.commercial_partner_id if self.partner_id else False
        if partner:
            entity_id = service.opaque_entity_id("partner", "res.partner", partner.id)
        else:
            entity_id = service.opaque_entity_id(
                "quotation_vendor", "cun.requisition.quotation.vendor", self.id
            )
        storage_key = service.build_cun_object_key(
            entity_id=entity_id,
            role="proveedor",
            module_code="cotizaciones_cun",
            request_id=self.request_id.name or f"cpe_{self.request_id.id}",
            object_name=f"propuesta_cun_v{self.proposal_version + 1:02d}.pdf",
        )
        try:
            payload = service.upload_bytes(
                storage_key,
                content,
                content_type="application/pdf",
                metadata={
                    "source": "odoo-requisition-quotation",
                    "requisition": self.request_id.name,
                    "provider_type": self.provider_type,
                },
            )
        except CunS3Error as error:
            raise UserError(_("No fue posible cargar el PDF de la propuesta en AWS S3: %s") % error) from error
        return {
            "storage_key": storage_key,
            "custom_name": storage_key,
            "bucket": payload.get("bucket"),
            "filename": safe_filename,
            "mime_type": "application/pdf",
            "size": len(content),
            "response_data": payload,
        }

    def _cun_upload_source_pdf(self, filename, content):
        """Store the supplier's original PDF separately from the official CUN PDF."""
        self.ensure_one()
        if not filename or not content:
            raise ValidationError(_("Adjunte el PDF del proveedor."))
        safe_filename = filename.strip()
        try:
            validate_pdf_upload(
                safe_filename,
                content,
                label=_("Propuesta del proveedor"),
                max_bytes=None,
            )
        except CunPdfValidationError as error:
            raise ValidationError(str(error)) from error

        service = CunS3Service(self.env)
        partner = self.partner_id.commercial_partner_id if self.partner_id else False
        if partner:
            entity_id = service.opaque_entity_id("partner", "res.partner", partner.id)
        else:
            entity_id = service.opaque_entity_id(
                "quotation_vendor", "cun.requisition.quotation.vendor", self.id
            )
        storage_key = service.build_cun_object_key(
            entity_id=entity_id,
            role="proveedor",
            module_code="cotizaciones_cun",
            request_id=self.request_id.name or f"cpe_{self.request_id.id}",
            object_name="propuesta_proveedor.pdf",
        )
        try:
            payload = service.upload_bytes(
                storage_key,
                content,
                content_type="application/pdf",
                metadata={
                    "source": "supplier-original-pdf",
                    "requisition": self.request_id.name,
                    "provider_type": self.provider_type,
                    "usage": "prefill-and-evidence-only",
                },
            )
        except CunS3Error as error:
            raise UserError(
                _("No fue posible guardar el PDF del proveedor en AWS S3: %s")
                % error
            ) from error

        old_key = self.sudo().proposal_source_pdf_storage_key
        old_bucket = self.sudo().proposal_source_pdf_bucket
        now = fields.Datetime.now()

        self.with_context(cun_invitation_system_write=True).sudo().write(
            {
                "proposal_source_pdf_storage_key": storage_key,
                "proposal_source_pdf_bucket": payload.get("bucket"),
                "proposal_source_pdf_filename": safe_filename,
                "proposal_source_pdf_mime_type": "application/pdf",
                "proposal_source_pdf_size": len(content),
                "proposal_source_pdf_response_data": payload,
                "proposal_source_pdf_uploaded_at": now,
                "proposal_source_pdf_prefill_state": "none",
                "proposal_source_pdf_prefill_message": False,
                "proposal_source_pdf_prefilled_at": False,
            }
        )

        if old_key and old_key != storage_key:
            self._cun_delete_s3_key(
                old_key,
                old_bucket,
                raise_exception=False,
            )
        return True

    @api.depends("proposal_source_pdf_storage_key")
    def _compute_proposal_source_pdf_available(self):
        for invitation in self:
            invitation.proposal_source_pdf_available = bool(
                invitation.sudo().proposal_source_pdf_storage_key
            )

    def _cun_get_source_pdf_url(self):
        self.ensure_one()
        secure = self.sudo()
        if not secure.proposal_source_pdf_storage_key:
            raise UserError(_("El proveedor todavía no ha cargado un PDF original."))
        try:
            return CunS3Service(self.env).generate_download_url(
                secure.proposal_source_pdf_storage_key,
                bucket=secure.proposal_source_pdf_bucket or None,
                filename=secure.proposal_source_pdf_filename or "propuesta_proveedor.pdf",
            )
        except CunS3Error as error:
            raise UserError(
                _("No fue posible generar el enlace temporal del PDF del proveedor: %s")
                % error
            ) from error

    def _cun_get_source_pdf_content(self):
        self.ensure_one()
        secure = self.sudo()
        if not secure.proposal_source_pdf_storage_key:
            raise UserError(_("El proveedor todavía no ha cargado un PDF original."))
        try:
            content = CunS3Service(self.env).download_bytes(
                secure.proposal_source_pdf_storage_key,
                bucket=secure.proposal_source_pdf_bucket or None,
            )
        except CunS3Error as error:
            raise UserError(
                _("No fue posible recuperar el PDF original del proveedor: %s")
                % error
            ) from error
        if not content.startswith(b"%PDF-"):
            raise UserError(_("El archivo almacenado no corresponde a un PDF válido."))
        return (
            content,
            secure.proposal_source_pdf_filename or "propuesta_proveedor.pdf",
            secure.proposal_source_pdf_mime_type or "application/pdf",
        )

    def _cun_match_payment_term_from_pdf_text(self, raw_text):
        self.ensure_one()
        normalized = _cun_normalize_pdf_text(raw_text)
        if not normalized:
            return self.env["account.payment.term"]
        terms = self.env["account.payment.term"].sudo().search(
            [
                ("active", "=", True),
                ("company_id", "in", [False, self.company_id.id]),
            ],
            order="sequence, id",
        )
        exact = terms.filtered(
            lambda term: _cun_normalize_pdf_text(term.display_name) in normalized
        )
        return exact[:1]

    @staticmethod
    def _cun_extract_integer_condition(raw_text, patterns):
        normalized = _cun_normalize_pdf_text(raw_text)
        for pattern in patterns:
            match = re.search(pattern, normalized, flags=re.IGNORECASE)
            if match:
                try:
                    return max(0, int(float(match.group(1).replace(",", "."))))
                except (TypeError, ValueError):
                    continue
        return None

    def _cun_prefill_draft_from_source_pdf(self):
        """Best-effort prefill from supplier PDF.

        This is deliberately isolated from the official proposal PDF analyser.
        It writes only DRAFT fields. The provider must review/edit and submit
        the structured CUN form before anything reaches the comparator.
        """
        for invitation in self.sudo():
            invitation._cun_ensure_proposal_lines()
            invitation._cun_prepare_structured_draft()

            try:
                content, _filename, _mime = invitation._cun_get_source_pdf_content()
                raw_text = invitation._cun_extract_text_from_pdf_bytes(content)
                if not raw_text.strip():
                    raise UserError(
                        _(
                            "El PDF no contiene texto extraíble. Puede conservarse "
                            "como soporte, pero los datos deben diligenciarse manualmente."
                        )
                    )

                extracted_lines = 0
                confidence_values = []
                missing = []

                for line in invitation.proposal_line_ids:
                    result = invitation._cun_extract_line_price_from_text(
                        line.request_line_id,
                        raw_text,
                    )
                    if result["matched"]:
                        line.with_context(cun_proposal_system_write=True).write(
                            {
                                "draft_price_unit": result["price_unit"],
                                "draft_tax_percent": result["tax_percent"],
                            }
                        )
                        extracted_lines += 1
                        confidence_values.append(result["confidence"])
                    else:
                        missing.append(line.external_description or line.description)

                validity_days = invitation._cun_extract_integer_condition(
                    raw_text,
                    [
                        r"(?:VALIDEZ|VIGENCIA)(?:\s+DE\s+LA)?(?:\s+OFERTA)?[^0-9]{0,35}([0-9]{1,4})\s*DIAS?",
                    ],
                )
                delivery_days = invitation._cun_extract_integer_condition(
                    raw_text,
                    [
                        r"(?:PLAZO\s+DE\s+ENTREGA|TIEMPO\s+DE\s+ENTREGA|ENTREGA)[^0-9]{0,35}([0-9]{1,4})\s*DIAS?",
                    ],
                )
                warranty_months = invitation._cun_extract_integer_condition(
                    raw_text,
                    [
                        r"(?:GARANTIA|GARANTIA\s+OFRECIDA)[^0-9]{0,35}([0-9]{1,4})\s*MESES?",
                    ],
                )
                payment_term = invitation._cun_match_payment_term_from_pdf_text(raw_text)

                vals = {
                    "proposal_draft_saved_at": fields.Datetime.now(),
                    "proposal_draft_base_version": invitation.proposal_version,
                }
                detected_labels = []
                if validity_days is not None:
                    vals["proposal_draft_validity_days"] = validity_days
                    detected_labels.append(_("validez"))
                if delivery_days is not None:
                    vals["proposal_draft_delivery_days"] = delivery_days
                    detected_labels.append(_("plazo de entrega"))
                if warranty_months is not None:
                    vals["proposal_draft_warranty_months"] = warranty_months
                    detected_labels.append(_("garantía"))
                if payment_term:
                    vals["proposal_draft_payment_term_id"] = payment_term.id
                    detected_labels.append(_("forma de pago"))

                total_lines = len(invitation.proposal_line_ids)
                partial = (
                    extracted_lines < total_lines
                    or not detected_labels
                )
                state = "partial" if partial else "success"

                avg_conf = (
                    sum(confidence_values) / len(confidence_values) * 100.0
                    if confidence_values
                    else 0.0
                )
                message_parts = [
                    _("%(found)s de %(total)s ítems precargados")
                    % {"found": extracted_lines, "total": total_lines}
                ]
                if detected_labels:
                    message_parts.append(
                        _("condiciones detectadas: %s") % ", ".join(detected_labels)
                    )
                if missing:
                    message_parts.append(
                        _("revise manualmente: %s") % ", ".join(missing)
                    )

                vals.update(
                    {
                        "proposal_source_pdf_prefill_state": state,
                        "proposal_source_pdf_prefill_message": ". ".join(message_parts) + ".",
                        "proposal_source_pdf_prefilled_at": fields.Datetime.now(),
                    }
                )
                invitation.with_context(cun_invitation_system_write=True).write(vals)
            except Exception as error:
                invitation.with_context(cun_invitation_system_write=True).write(
                    {
                        "proposal_source_pdf_prefill_state": "error",
                        "proposal_source_pdf_prefill_message": str(error),
                        "proposal_source_pdf_prefilled_at": fields.Datetime.now(),
                    }
                )
                raise
        return True

    def action_view_source_pdf(self):
        self.ensure_one()
        self.request_id._cun_check_can_view_adjudication()
        if not self.proposal_source_pdf_available:
            raise UserError(_("El proveedor todavía no ha cargado un PDF original."))

        viewer = self.env["cun.requisition.pdf.viewer.wizard"].create(
            {
                "invitation_id": self.id,
                "invitation_pdf_kind": "source",
            }
        )
        return {
            "name": _("PDF original - %s") % (self.name or _("Proveedor")),
            "type": "ir.actions.act_window",
            "res_model": "cun.requisition.pdf.viewer.wizard",
            "view_mode": "form",
            "res_id": viewer.id,
            "view_id": self.env.ref(
                "cun_erp_provider_management.view_cun_requisition_pdf_viewer_wizard_form"
            ).id,
            "target": "new",
        }

    def _cun_delete_s3_key(self, storage_key, bucket=False, raise_exception=False):
        if not storage_key:
            return True
        try:
            return CunS3Service(self.env).delete(storage_key, bucket=bucket or None)
        except CunS3Error as error:
            if raise_exception:
                raise UserError(_("No fue posible eliminar el PDF anterior de AWS S3: %s") % error) from error
            return False

    @api.depends("proposal_storage_key")
    def _compute_proposal_pdf_available(self):
        for invitation in self:
            invitation.proposal_pdf_available = bool(
                invitation.sudo().proposal_storage_key
            )

    def _cun_get_proposal_pdf_url(self):
        self.ensure_one()

        # proposal_storage_key and proposal_s3_bucket are deliberately
        # restricted to Administradores del sistema. Cotizadores do not need
        # to read those technical fields directly; they only need the business
        # action "Ver PDF". Resolve the S3 metadata server-side under sudo.
        secure_invitation = self.sudo()
        storage_key = secure_invitation.proposal_storage_key
        storage_bucket = secure_invitation.proposal_s3_bucket
        filename = secure_invitation.proposal_filename

        if not storage_key:
            raise UserError(_("La propuesta todavía no tiene un PDF almacenado."))

        try:
            return CunS3Service(self.env).generate_download_url(
                storage_key,
                bucket=storage_bucket or None,
                filename=filename or None,
            )
        except CunS3Error as error:
            raise UserError(
                _("No fue posible generar el enlace temporal del PDF: %s") % error
            ) from error

    def _cun_get_proposal_pdf_content(self):
        """Read the proposal PDF from S3 server-side for the internal viewer."""
        self.ensure_one()
        secure_invitation = self.sudo()
        storage_key = secure_invitation.proposal_storage_key
        storage_bucket = secure_invitation.proposal_s3_bucket
        filename = secure_invitation.proposal_filename or _("Propuesta.pdf")
        mime_type = secure_invitation.proposal_mime_type or "application/pdf"

        if not storage_key:
            raise UserError(_("La propuesta todavía no tiene un PDF almacenado."))

        try:
            content = CunS3Service(self.env).download_bytes(
                storage_key,
                bucket=storage_bucket or None,
            )
        except CunS3Error as error:
            raise UserError(
                _("No fue posible leer el PDF almacenado en AWS S3: %s") % error
            ) from error

        if not content.startswith(b"%PDF-"):
            raise UserError(_("El archivo almacenado no corresponde a un PDF válido."))

        return content, filename, mime_type

    def _cun_extract_text_from_pdf_bytes(self, content):
        """Extract text from arbitrary PDF bytes without changing proposal state."""
        self.ensure_one()
        if PdfReader is None:
            raise UserError(
                _(
                    "No está disponible la librería PDF requerida por Odoo. "
                    "Verifique PyPDF2/pypdf en el entorno."
                )
            )
        if not content or not content.startswith(b"%PDF-"):
            raise UserError(_("El archivo no corresponde a un PDF válido."))
        try:
            reader = PdfReader(io.BytesIO(content))
            page_texts = []
            for page in reader.pages:
                try:
                    page_texts.append(page.extract_text() or "")
                except Exception:
                    page_texts.append("")
            return "\n".join(page_texts).strip()
        except Exception as error:
            raise UserError(_("No fue posible extraer texto del PDF: %s") % error) from error

    def _cun_extract_pdf_text(self):
        self.ensure_one()
        content, _filename, _mime_type = self._cun_get_proposal_pdf_content()
        return self._cun_extract_text_from_pdf_bytes(content)

    def _cun_extract_line_price_from_text(self, request_line, raw_text):
        """Best-effort extraction based on supplier-facing descriptions.

        Internal Odoo product references (default_code) are deliberately ignored:
        suppliers are not expected to know or reproduce them in their PDFs.
        """
        normalized_lines = [
            _cun_normalize_pdf_text(line)
            for line in (raw_text or "").splitlines()
            if _cun_normalize_pdf_text(line)
        ]
        external_label = _cun_external_product_label(request_line)
        product_name = _cun_strip_internal_product_code(request_line.product_id.name or "")
        candidates = []
        for candidate in (external_label, product_name):
            normalized = _cun_normalize_pdf_text(candidate)
            if normalized and normalized not in candidates:
                candidates.append(normalized)

        match_index = None
        match_score = 0.0
        for index, line in enumerate(normalized_lines):
            score = max(
                (_cun_description_similarity(line, candidate) for candidate in candidates),
                default=0.0,
            )
            if score > match_score:
                match_index = index
                match_score = score

        # A single generic shared word (e.g. ESCRITORIO) must not be enough.
        if match_index is None or match_score < 0.60:
            return {"price_unit": 0.0, "tax_percent": 0.0, "confidence": 0.0, "matched": False}

        # Stop before the next requested product description, without relying on
        # internal Odoo codes. This keeps totals from neighbouring rows out.
        other_candidates = []
        for line in request_line.approval_request_id.product_line_ids:
            if line == request_line:
                continue
            for candidate in (
                _cun_external_product_label(line),
                _cun_strip_internal_product_code(line.product_id.name or ""),
            ):
                normalized = _cun_normalize_pdf_text(candidate)
                if normalized and normalized not in other_candidates:
                    other_candidates.append(normalized)

        end_index = min(len(normalized_lines), match_index + 8)
        for index in range(match_index + 1, min(len(normalized_lines), match_index + 10)):
            if max(
                (_cun_description_similarity(normalized_lines[index], candidate) for candidate in other_candidates),
                default=0.0,
            ) >= 0.68:
                end_index = index
                break
        block_lines = normalized_lines[match_index:end_index]
        block = " | ".join(block_lines)

        money_pattern = r"(?:COP\s*)?\$?\s*([0-9]{1,3}(?:[.,][0-9]{3})+(?:[.,][0-9]{1,2})?|[0-9]+(?:[.,][0-9]{1,2})?)"
        labeled_patterns = [
            r"(?:PRECIO\s*UNITARIO|VALOR\s*UNITARIO|VR\.?\s*UNITARIO|P\.?\s*UNITARIO|P\.?U\.?)\s*[:\-]?\s*" + money_pattern,
        ]
        price_unit = None
        price_labeled = False
        for pattern in labeled_patterns:
            match = re.search(pattern, block, flags=re.IGNORECASE)
            if match:
                price_unit = _cun_parse_pdf_number(match.group(1))
                if price_unit and price_unit > 0:
                    price_labeled = True
                    break

        tax_match = re.search(r"(?:IVA|IMPUESTO)?\s*[:\-]?\s*([0-9]{1,2}(?:[.,][0-9]+)?)\s*%", block)
        tax_percent = _cun_parse_pdf_number(tax_match.group(1)) if tax_match else None

        if price_unit is None:
            clean_block = block
            for candidate in candidates:
                clean_block = clean_block.replace(candidate, " ")
            numeric_tokens = re.findall(money_pattern, clean_block, flags=re.IGNORECASE)
            numeric_values = []
            for token in numeric_tokens:
                number = _cun_parse_pdf_number(token)
                if number is None or number <= 0:
                    continue
                if abs(number - (request_line.quantity or 0.0)) < 0.000001:
                    continue
                if tax_percent is not None and abs(number - tax_percent) < 0.000001 and number <= 100:
                    continue
                if number <= 100:
                    continue
                numeric_values.append(number)
            if numeric_values:
                price_unit = numeric_values[0]

        if tax_percent is None:
            tax_percent = 0.0

        confidence = min(match_score * 0.65, 0.65)
        if price_unit and price_unit > 0:
            confidence += 0.20 if price_labeled else 0.15
        if tax_match:
            confidence += 0.15
        confidence = min(confidence, 1.0)

        return {
            "price_unit": price_unit or 0.0,
            "tax_percent": tax_percent or 0.0,
            "confidence": confidence,
            "matched": bool(price_unit and price_unit > 0),
        }

    def _cun_extract_prices_from_pdf(self, force=False):
        for invitation in self:
            invitation.request_id._cun_check_can_manage_quotation()
            if not invitation.proposal_pdf_available:
                continue

            # New portal proposals already contain exact structured values.
            # The generated PDF remains the official evidence, while the
            # comparator consumes the submitted database values directly.
            if invitation.proposal_source == "structured":
                if (
                    not force
                    and invitation.proposal_extracted_version == invitation.proposal_version
                    and invitation.proposal_extraction_state == "success"
                ):
                    continue
                invitation._cun_ensure_proposal_lines()
                complete = True
                for proposal_line in invitation.proposal_line_ids:
                    complete = complete and proposal_line.provider_price_unit > 0
                    proposal_line.with_context(cun_proposal_system_write=True).write(
                        {
                            "price_unit": proposal_line.provider_price_unit,
                            "tax_percent": proposal_line.provider_tax_percent,
                        }
                    )
                state = "success" if complete and invitation.proposal_line_ids else "partial"
                message = _(
                    "Valores tomados directamente del formulario estructurado CUN: %(count)s ítems."
                ) % {"count": len(invitation.proposal_line_ids)}
                invitation.with_context(cun_invitation_system_write=True).sudo().write(
                    {
                        "proposal_extraction_state": state,
                        "proposal_extraction_message": message,
                        "proposal_extraction_confidence": 100.0 if complete else 0.0,
                        "proposal_extracted_at": fields.Datetime.now(),
                        "proposal_extracted_version": invitation.proposal_version,
                    }
                )
                continue
            if (
                not force
                and invitation.proposal_extracted_version == invitation.proposal_version
                and invitation.proposal_extraction_state in ("success", "partial")
            ):
                continue

            invitation._cun_ensure_proposal_lines()
            try:
                raw_text = invitation._cun_extract_pdf_text()
                if not raw_text.strip():
                    raise UserError(
                        _(
                            "El PDF no contiene texto extraíble. Puede ser un PDF escaneado; "
                            "los valores deberán revisarse manualmente."
                        )
                    )

                extracted = 0
                confidence_values = []
                missing_names = []
                for proposal_line in invitation.proposal_line_ids:
                    result = invitation._cun_extract_line_price_from_text(
                        proposal_line.request_line_id, raw_text
                    )
                    if result["matched"]:
                        proposal_line.with_context(cun_proposal_system_write=True).write(
                            {
                                "price_unit": result["price_unit"],
                                "tax_percent": result["tax_percent"],
                            }
                        )
                        extracted += 1
                        confidence_values.append(result["confidence"])
                    else:
                        proposal_line.with_context(cun_proposal_system_write=True).write(
                            {"price_unit": 0.0, "tax_percent": 0.0}
                        )
                        missing_names.append(
                            proposal_line.request_line_id.cun_external_description
                            or proposal_line.description
                        )

                total = len(invitation.proposal_line_ids)
                state = "success" if total and extracted == total else "partial"
                if not extracted:
                    state = "error"
                average_confidence = (
                    sum(confidence_values) / len(confidence_values) * 100.0
                    if confidence_values
                    else 0.0
                )
                if state == "success":
                    message = _("Se extrajeron %(count)s de %(total)s ítems.") % {
                        "count": extracted,
                        "total": total,
                    }
                else:
                    message = _("Se extrajeron %(count)s de %(total)s ítems. No detectados: %(missing)s") % {
                        "count": extracted,
                        "total": total,
                        "missing": ", ".join(missing_names) or _("todos"),
                    }

                invitation.with_context(cun_invitation_system_write=True).sudo().write(
                    {
                        "proposal_extraction_state": state,
                        "proposal_extraction_message": message,
                        "proposal_extraction_confidence": average_confidence,
                        "proposal_extracted_at": fields.Datetime.now(),
                        "proposal_extracted_version": invitation.proposal_version,
                    }
                )
            except Exception as error:
                invitation.with_context(cun_invitation_system_write=True).sudo().write(
                    {
                        "proposal_extraction_state": "error",
                        "proposal_extraction_message": str(error),
                        "proposal_extraction_confidence": 0.0,
                        "proposal_extracted_at": fields.Datetime.now(),
                        "proposal_extracted_version": invitation.proposal_version,
                    }
                )
        return True

    def action_view_proposal_pdf(self):
        self.ensure_one()
        self.request_id._cun_check_can_view_adjudication()
        if not self.proposal_pdf_available:
            raise UserError(_("La propuesta todavía no tiene un PDF almacenado."))

        viewer = self.env["cun.requisition.pdf.viewer.wizard"].create(
            {
                "invitation_id": self.id,
                "invitation_pdf_kind": "official",
            }
        )
        return {
            "name": _("PDF oficial CUN - %s") % (self.name or _("Proveedor")),
            "type": "ir.actions.act_window",
            "res_model": "cun.requisition.pdf.viewer.wizard",
            "view_mode": "form",
            "res_id": viewer.id,
            "view_id": self.env.ref(
                "cun_erp_provider_management.view_cun_requisition_pdf_viewer_wizard_form"
            ).id,
            "target": "new",
        }

    def _cun_build_proposal_received_email_chatter_card(
        self, subject, quoting_user, delivered=True, error_detail=False
    ):
        self.ensure_one()
        request_record = self.request_id
        logo_url = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param(
                "cun_erp_provider_management.cun_email_logo_url",
                "https://cun-repo-registrocalificado.s3.us-east-1.amazonaws.com/cun_logo.png",
            )
        )
        status_label = (
            _("Correo enviado correctamente")
            if delivered
            else _("Error al enviar el correo")
        )
        status_color = "#198754" if delivered else "#dc3545"
        error_block = Markup("")
        if error_detail:
            error_block = Markup(
                """
                <div style="margin-top:18px;padding:12px 14px;background:#fff3f3;
                            border-left:4px solid #dc3545;">
                  <strong>Detalle técnico:</strong> {}
                </div>
                """
            ).format(escape(str(error_detail)))

        return Markup(
            """
            <div style="font-family:Arial,sans-serif;color:#263238;
                        max-width:700px;margin:0 auto;border:1px solid #dfe7eb;
                        border-radius:8px;overflow:hidden;">
              <div style="text-align:center;padding:20px 0;
                          border-bottom:3px solid #17659b;background:#f8fbfc;">
                <img src="{}" alt="CUN" style="max-width:210px;"/>
              </div>
              <div style="padding:26px 22px;">
                <h2 style="color:#17659b;margin-top:0;">
                  Propuesta de cotización recibida
                </h2>
                <p>Se notificó al Cotizador que existe una nueva propuesta para
                   la Requisición <strong>{}</strong>.</p>
                <table style="width:100%;border-collapse:collapse;margin:18px 0;">
                  <tr><td style="padding:7px 0;font-weight:bold;width:34%;">Destinatario:</td>
                      <td style="padding:7px 0;">{} ({})</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">Proveedor / candidato:</td>
                      <td style="padding:7px 0;">{}</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">PDF:</td>
                      <td style="padding:7px 0;">{}</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">Asunto:</td>
                      <td style="padding:7px 0;">{}</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">Estado correo:</td>
                      <td style="padding:7px 0;color:{};font-weight:bold;">{}</td></tr>
                </table>
                {}
              </div>
              <div style="background:#f1f5f7;padding:16px;text-align:center;
                          font-size:12px;">
                Este correo fue generado automáticamente por el Centro de Asistencia CUN.
              </div>
            </div>
            """
        ).format(
            escape(logo_url),
            escape(request_record.name or ""),
            escape(quoting_user.display_name or ""),
            escape(quoting_user.email or ""),
            escape(self.name or ""),
            escape(self.proposal_filename or _("Propuesta PDF")),
            escape(subject or ""),
            escape(status_color),
            escape(status_label),
            error_block,
        )

    def _cun_log_proposal_received_email(
        self, subject, quoting_user, delivered=True, error_detail=False
    ):
        self.ensure_one()
        self.request_id.sudo().message_post(
            subject=subject,
            body=self._cun_build_proposal_received_email_chatter_card(
                subject, quoting_user, delivered=delivered, error_detail=error_detail
            ),
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )

    def _cun_notify_proposal_received(self):
        self.ensure_one()
        request_record = self.request_id
        quoting_user = request_record.cun_quoting_user_id
        version_label = self.proposal_version or 1

        request_record.message_post(
            body=Markup(
                "<p><strong>Propuesta de cotización recibida.</strong></p>"
                "<p>Proveedor/candidato: <strong>{}</strong></p>"
                "<p>Versión: {}</p>"
                "<p>PDF recibido: <strong>{}</strong></p>"
                "<p>La revisión económica y comercial se realizará sobre el PDF "
                "adjunto por el proveedor.</p>"
            ).format(
                escape(self.name or ""),
                escape(str(version_label)),
                escape(self.proposal_filename or "Propuesta PDF"),
            ),
            partner_ids=quoting_user.partner_id.ids if quoting_user else [],
            message_type="notification",
            subtype_xmlid="mail.mt_note",
        )

        if quoting_user:
            summary = _("Revisar propuesta de %s") % self.name
            request_record._cun_schedule_flow_activity(
                "review_proposal",
                quoting_user,
                summary,
                _(
                    "Se recibió una propuesta para la requisición %s. "
                    "Revise la pestaña Cotización."
                )
                % request_record.name,
                unique_by_summary=True,
            )

            if quoting_user.email:
                try:
                    subject = _("Propuesta recibida - %s - %s") % (
                        request_record.name,
                        self.name,
                    )
                    logo_url = (
                        self.env["ir.config_parameter"]
                        .sudo()
                        .get_param(
                            "cun_erp_provider_management.cun_email_logo_url",
                            "https://cun-repo-registrocalificado.s3.us-east-1.amazonaws.com/cun_logo.png",
                        )
                    )
                    mail = self.env["mail.mail"].sudo().create(
                        {
                            "subject": subject,
                            "email_from": (
                                request_record.company_id.partner_id.email_formatted
                                or self.env.user.email_formatted
                                or self.env.user.email
                            ),
                            "email_to": quoting_user.email,
                            "body_html": Markup(
                                """
                                <div style="font-family:Arial,sans-serif;color:#263238;
                                            max-width:700px;margin:0 auto;border:1px solid #dfe7eb;
                                            border-radius:8px;overflow:hidden;">
                                  <div style="text-align:center;padding:20px 0;
                                              border-bottom:3px solid #17659b;background:#f8fbfc;">
                                    <img src="{}" alt="CUN" style="max-width:210px;"/>
                                  </div>
                                  <div style="padding:26px 22px;">
                                    <h2 style="color:#17659b;margin-top:0;">
                                      Propuesta de cotización recibida
                                    </h2>
                                    <p>Se recibió una propuesta de <strong>{}</strong>
                                       para la requisición <strong>{}</strong>.</p>
                                    <p>PDF recibido: <strong>{}</strong>.</p>
                                    <p>Revísela en <strong>Compras → Requisiciones de compras</strong>.</p>
                                  </div>
                                  <div style="background:#f1f5f7;padding:16px;text-align:center;
                                              font-size:12px;">
                                    Este correo fue generado automáticamente por el Centro de Asistencia CUN.
                                  </div>
                                </div>
                                """
                            ).format(
                                escape(logo_url),
                                escape(self.name),
                                escape(request_record.name),
                                escape(self.proposal_filename or "Propuesta PDF"),
                            ),
                            "auto_delete": False,
                        }
                    )
                    mail.send(raise_exception=True)
                    self._cun_log_proposal_received_email(
                        subject, quoting_user, delivered=True
                    )
                except Exception as error:
                    failed_subject = locals().get(
                        "subject",
                        _("Propuesta recibida - %s - %s")
                        % (request_record.name, self.name),
                    )
                    self._cun_log_proposal_received_email(
                        failed_subject,
                        quoting_user,
                        delivered=False,
                        error_detail=error,
                    )

    def _cun_issue_access_token(self, scope="all"):
        """Issue a secure URL token without ever storing the raw token.

        ``all`` is used for the initial email + WhatsApp delivery so both channels
        carry the same URL.  Channel-specific retries rotate only that channel's
        digest, keeping the already delivered link from the other channel valid.
        """
        self.ensure_one()
        if scope not in ("all", "email", "whatsapp"):
            raise ValueError("Unsupported quotation token scope: %s" % scope)
        raw_token = secrets.token_urlsafe(32)
        digest = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        values = {"access_token_issued_at": fields.Datetime.now()}
        if scope in ("all", "email"):
            values["access_token_digest"] = digest
        if scope in ("all", "whatsapp"):
            values["whatsapp_access_token_digest"] = digest
        self.with_context(cun_invitation_system_write=True).sudo().write(values)
        return raw_token

    def _cun_build_invitation_url(self, raw_token):
        self.ensure_one()
        return CunUrlService(self.env).portal_url(
            "/proveedores/cotizacion/%s" % quote(raw_token, safe="")
        )

    def _cun_build_email_body(self, invitation_url):
        self.ensure_one()
        request = self.request_id
        logo_url = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param(
                "cun_erp_provider_management.cun_email_logo_url",
                "https://cun-repo-registrocalificado.s3.us-east-1.amazonaws.com/cun_logo.png",
            )
        )

        products = Markup("").join(
            Markup(
                "<li>{} — Cantidad: {} {}</li>"
            ).format(
                escape(line.cun_external_description or _cun_external_product_label(line)),
                escape(str(line.quantity or 0)),
                escape(line.product_uom_id.display_name or ""),
            )
            for line in request.product_line_ids
        )

        provider_label = escape(self.name or "")
        deadline = escape(
            fields.Datetime.to_string(request.cun_quotation_deadline)
            if request.cun_quotation_deadline
            else "—"
        )
        url = escape(invitation_url)

        return Markup(
            """
            <div style="font-family:Arial,sans-serif;color:#263238;max-width:700px;margin:0 auto;">
              <div style="text-align:center;padding:20px 0;border-bottom:3px solid #17659b;">
                <img src="{}" alt="CUN" style="max-width:210px;"/>
              </div>
              <div style="padding:26px 18px;">
                <h2 style="color:#17659b;">Solicitud de cotización CUN</h2>
                <p>Señores <strong>{}</strong>,</p>
                <p>
                  La CUN le invita a presentar una propuesta para la requisición
                  <strong>{}</strong>.
                </p>
                <p><strong>Fecha límite:</strong> {}</p>
                <p><strong>Ítems solicitados:</strong></p>
                <ul>{}</ul>
                <p>
                  Consulte la solicitud mediante el siguiente acceso seguro:
                </p>
                <p style="text-align:center;margin:28px 0;">
                  <a href="{}"
                     style="background:#17659b;color:white;text-decoration:none;
                            padding:12px 22px;border-radius:4px;display:inline-block;">
                    Consultar solicitud de cotización
                  </a>
                </p>
                <p style="font-size:12px;color:#607d8b;">
                  Este enlace es personal. No lo comparta con terceros.
                </p>
              </div>
              <div style="background:#f1f5f7;padding:16px;text-align:center;font-size:12px;">
                Este correo fue generado automáticamente por el Centro de Asistencia CUN.
              </div>
            </div>
            """
        ).format(
            escape(logo_url),
            provider_label,
            escape(request.name or ""),
            deadline,
            products,
            url,
        )

    def _cun_build_invitation_chatter_card(self, subject):
        """Copia visual interna del correo, sin exponer la URL/token seguro."""
        self.ensure_one()
        request = self.request_id
        logo_url = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param(
                "cun_erp_provider_management.cun_email_logo_url",
                "https://cun-repo-registrocalificado.s3.us-east-1.amazonaws.com/cun_logo.png",
            )
        )
        items = Markup("").join(
            Markup("<li>{} — Cantidad: {} {}</li>").format(
                escape(line.cun_external_description or _cun_external_product_label(line)),
                escape(str(line.quantity or 0)),
                escape(line.product_uom_id.display_name or ""),
            )
            for line in request.product_line_ids
        )
        deadline = escape(
            fields.Datetime.to_string(request.cun_quotation_deadline)
            if request.cun_quotation_deadline
            else "—"
        )

        return Markup(
            """
            <div style="font-family:Arial,sans-serif;color:#263238;
                        max-width:700px;margin:0 auto;border:1px solid #dfe7eb;
                        border-radius:8px;overflow:hidden;">
              <div style="text-align:center;padding:20px 0;
                          border-bottom:3px solid #17659b;background:#f8fbfc;">
                <img src="{}" alt="CUN" style="max-width:210px;"/>
              </div>
              <div style="padding:26px 22px;">
                <h2 style="color:#17659b;margin-top:0;">
                  Solicitud de cotización enviada
                </h2>
                <p>
                  La solicitud de cotización de la requisición
                  <strong>{}</strong> fue enviada correctamente.
                </p>
                <table style="width:100%;border-collapse:collapse;margin:18px 0;">
                  <tr>
                    <td style="padding:7px 0;font-weight:bold;width:34%;">
                      Proveedor / candidato:
                    </td>
                    <td style="padding:7px 0;">{}</td>
                  </tr>
                  <tr>
                    <td style="padding:7px 0;font-weight:bold;">Correo:</td>
                    <td style="padding:7px 0;">{}</td>
                  </tr>
                  <tr>
                    <td style="padding:7px 0;font-weight:bold;">Asunto:</td>
                    <td style="padding:7px 0;">{}</td>
                  </tr>
                  <tr>
                    <td style="padding:7px 0;font-weight:bold;">Fecha límite:</td>
                    <td style="padding:7px 0;">{}</td>
                  </tr>
                  <tr>
                    <td style="padding:7px 0;font-weight:bold;">Estado:</td>
                    <td style="padding:7px 0;color:#198754;font-weight:bold;">
                      Correo enviado correctamente
                    </td>
                  </tr>
                </table>
                <p><strong>Ítems enviados:</strong></p>
                <ul>{}</ul>
                <div style="margin-top:20px;padding:12px 14px;
                            background:#eef6fb;border-left:4px solid #17659b;">
                  El acceso seguro personal fue incluido únicamente en el correo
                  del proveedor/candidato. El token no se muestra en el chatter.
                </div>
              </div>
              <div style="background:#f1f5f7;padding:16px;text-align:center;
                          font-size:12px;">
                Este correo fue generado automáticamente por el Centro de
                Asistencia CUN.
              </div>
            </div>
            """
        ).format(
            escape(logo_url),
            escape(request.name or ""),
            escape(self.name or ""),
            escape(self.email or ""),
            escape(subject or ""),
            deadline,
            items,
        )

    def _cun_log_invitation_email_in_chatter(self, subject, mail_id=None):
        self.ensure_one()
        self.request_id.sudo().message_post(
            subject=_("Solicitud de cotización enviada - %s") % (self.name or ""),
            body=self._cun_build_invitation_chatter_card(subject),
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )


    def _cun_send_invitation_email(self, invitation_url=None):
        """Send only the email channel; channel orchestration lives separately."""
        self.ensure_one()
        self.request_id._cun_check_can_manage_quotation()
        self._cun_validate_identity()

        if not invitation_url:
            raw_token = self._cun_issue_access_token(scope="email")
            invitation_url = self._cun_build_invitation_url(raw_token)

        email_from = (
            self.request_id.company_id.partner_id.email_formatted
            or self.env.user.email_formatted
            or self.env.user.email
        )
        values = {
            "subject": _("Solicitud de cotización CUN - %s") % self.request_id.name,
            "email_from": email_from,
            "email_to": self.email,
            "body_html": self._cun_build_email_body(invitation_url),
            "auto_delete": False,
        }

        try:
            mail = self.env["mail.mail"].sudo().create(values)
            if not mail:
                raise UserError(_("No fue posible crear el correo de invitación."))
            self.with_context(cun_invitation_system_write=True).sudo().write(
                {
                    "mail_id": mail.id,
                    "email_state": "sent",
                    "email_error": False,
                }
            )
            mail.send(raise_exception=True)
            if mail.state != "sent":
                raise UserError(
                    _("Odoo no confirmó el envío del correo. Estado técnico: %s")
                    % (mail.state or _("desconocido"))
                )
            self.with_context(cun_invitation_system_write=True).sudo().write(
                {
                    "email_state": "delivered",
                    "email_error": False,
                }
            )
            self._cun_log_invitation_email_in_chatter(values["subject"], mail.id)
            return True
        except Exception as exc:
            self.with_context(cun_invitation_system_write=True).sudo().write(
                {"email_state": "error", "email_error": str(exc)}
            )
            return False

    @api.model
    def _cun_get_whatsapp_quotation_template(self):
        """Return the approved native Odoo WhatsApp template configured for CUN.

        No account/template database id is hardcoded.  Operations can replace the
        Meta template later by changing the system parameter while preserving code.
        """
        Template = self.env["whatsapp.template"].sudo()
        technical_name = (
            self.env["ir.config_parameter"].sudo().get_param(
                "cun_erp_provider_management.whatsapp_quotation_template_name",
                "odoo_prue",
            )
            or "odoo_prue"
        ).strip()
        domain = []
        if "status" in Template._fields:
            domain.append(("status", "=", "approved"))
        if "template_name" in Template._fields:
            domain.append(("template_name", "=", technical_name))
        else:
            domain.append(("name", "ilike", technical_name.replace("_", " ")))

        language_code = (
            self.env["ir.config_parameter"].sudo().get_param(
                "cun_erp_provider_management.whatsapp_quotation_language",
                "es_MX",
            )
            or "es_MX"
        ).strip()
        if "lang_code" in Template._fields and language_code:
            localized = Template.search(
                domain + [("lang_code", "=", language_code)],
                order="id desc",
                limit=1,
            )
            if localized:
                return localized
        return Template.search(domain, order="id desc", limit=1)

    def _cun_whatsapp_template_context_record(self, template):
        """Resolve a safe Odoo record used only as template rendering context.

        The approved Meta template is currently mapped to Contact.  Existing CUN
        providers use their real partner.  External candidates deliberately do not
        get a fake res.partner before onboarding approval; for them the company
        partner is only a technical rendering context while ``phone`` and all four
        free-text variables carry the real recipient data.
        """
        self.ensure_one()
        model_name = False
        if "model_id" in template._fields and template.model_id:
            model_name = template.model_id.model
        elif "model" in template._fields:
            model_name = template.model

        if model_name in (False, "cun.requisition.quotation.vendor"):
            return self
        if model_name == "approval.request":
            return self.request_id
        if model_name == "res.partner":
            return self.partner_id or self.request_id.company_id.partner_id
        raise UserError(
            _(
                "La plantilla WhatsApp %(template)s está vinculada al modelo %(model)s. "
                "Para cotizaciones CUN debe aplicar a Contacto, Requisición o Proveedor "
                "invitado a cotización CUN."
            ),
            template=template.display_name,
            model=model_name,
        )

    def _cun_whatsapp_deadline_text(self):
        self.ensure_one()
        deadline = self.request_id.cun_quotation_deadline
        if not deadline:
            return "—"
        localized = fields.Datetime.context_timestamp(self, deadline)
        return localized.strftime("%d/%m/%Y %H:%M")

    def _cun_build_whatsapp_chatter_card(self, template, delivered=True, error_detail=False):
        self.ensure_one()
        status_label = _("WhatsApp enviado correctamente") if delivered else _("Error al enviar WhatsApp")
        status_color = "#198754" if delivered else "#b42318"
        detail = Markup("")
        if error_detail:
            detail = Markup(
                "<tr><td style='padding:7px 0;font-weight:bold;'>Detalle:</td>"
                "<td style='padding:7px 0;'>{}</td></tr>"
            ).format(escape(str(error_detail)))
        return Markup(
            """
            <div style="font-family:Arial,sans-serif;color:#263238;max-width:700px;
                        margin:0 auto;border:1px solid #dfe7eb;border-radius:8px;overflow:hidden;">
              <div style="padding:22px;">
                <h2 style="color:#17659b;margin-top:0;">Invitación de cotización por WhatsApp</h2>
                <table style="width:100%;border-collapse:collapse;">
                  <tr><td style="padding:7px 0;font-weight:bold;width:34%;">Requisición:</td>
                      <td style="padding:7px 0;">{}</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">Proveedor / candidato:</td>
                      <td style="padding:7px 0;">{}</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">Teléfono:</td>
                      <td style="padding:7px 0;">{}</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">Plantilla:</td>
                      <td style="padding:7px 0;">{}</td></tr>
                  <tr><td style="padding:7px 0;font-weight:bold;">Estado:</td>
                      <td style="padding:7px 0;color:{};font-weight:bold;">{}</td></tr>
                  {}
                </table>
                <div style="margin-top:18px;padding:12px 14px;background:#eef6fb;
                            border-left:4px solid #17659b;">
                  El mismo acceso seguro de la invitación se envía por WhatsApp.
                  El token nunca se publica en el chatter.
                </div>
              </div>
            </div>
            """
        ).format(
            escape(self.request_id.name or ""),
            escape(self.name or ""),
            escape(self.phone or ""),
            escape(getattr(template, "template_name", False) or template.name or ""),
            status_color,
            escape(status_label),
            detail,
        )

    def _cun_log_invitation_whatsapp_in_chatter(self, template, delivered=True, error_detail=False):
        self.ensure_one()
        self.request_id.sudo().message_post(
            subject=_("WhatsApp de cotización - %s") % (self.name or ""),
            body=self._cun_build_whatsapp_chatter_card(
                template, delivered=delivered, error_detail=error_detail
            ),
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )

    def _cun_send_invitation_whatsapp(self, invitation_url=None):
        """Send the approved Meta template through Odoo's native WhatsApp app."""
        self.ensure_one()
        self.request_id._cun_check_can_manage_quotation()
        self._cun_validate_identity()

        template = self._cun_get_whatsapp_quotation_template()
        if not template:
            self.with_context(cun_invitation_system_write=True).sudo().write(
                {
                    "whatsapp_state": "not_configured",
                    "whatsapp_error": _(
                        "No se encontró una plantilla WhatsApp aprobada para cotizaciones CUN."
                    ),
                }
            )
            return False

        if not invitation_url:
            raw_token = self._cun_issue_access_token(scope="whatsapp")
            invitation_url = self._cun_build_invitation_url(raw_token)

        try:
            context_record = self._cun_whatsapp_template_context_record(template)
            Composer = self.env["whatsapp.composer"].sudo()
            composer_fields = Composer._fields
            values = {"wa_template_id": template.id}
            if "res_model" in composer_fields:
                values["res_model"] = context_record._name
            if "res_ids" in composer_fields:
                values["res_ids"] = str(context_record.ids)
            elif "res_id" in composer_fields:
                values["res_id"] = context_record.id
            # Do not rewrite the CUN/provider phone field.  WhatsApp receives an
            # E.164 destination only for this delivery (e.g. 3202579404 ->
            # +573202579404 for Colombia).
            whatsapp_phone = _cun_whatsapp_e164(self.phone, default_region="CO")
            if "phone" in composer_fields:
                values["phone"] = whatsapp_phone
            elif "mobile_number" in composer_fields:
                values["mobile_number"] = whatsapp_phone

            variable_values = [
                self.name or "",
                self.request_id.name or "",
                self._cun_whatsapp_deadline_text(),
                invitation_url,
            ]
            required_free_text_fields = ["free_text_%s" % index for index in range(1, 5)]
            missing_free_text_fields = [
                field_name for field_name in required_free_text_fields
                if field_name not in composer_fields
            ]
            if missing_free_text_fields:
                raise UserError(
                    _(
                        "El compositor WhatsApp instalado no expone las cuatro variables "
                        "libres requeridas por la plantilla odoo_prue: %s"
                    ) % ", ".join(missing_free_text_fields)
                )
            for index, value in enumerate(variable_values, start=1):
                values["free_text_%s" % index] = value

            composer = Composer.with_context(
                active_model=context_record._name,
                active_id=context_record.id,
                active_ids=context_record.ids,
            ).create(values)
            if hasattr(composer, "_send_whatsapp_template"):
                composer._send_whatsapp_template()
            elif hasattr(composer, "action_send_whatsapp_template"):
                composer.action_send_whatsapp_template()
            else:
                raise UserError(
                    _("La versión instalada de WhatsApp no expone un método de envío compatible.")
                )

            self.with_context(cun_invitation_system_write=True).sudo().write(
                {
                    "whatsapp_state": "sent",
                    "whatsapp_error": False,
                    "whatsapp_sent_at": fields.Datetime.now(),
                }
            )
            self._cun_log_invitation_whatsapp_in_chatter(template, delivered=True)
            return True
        except Exception as exc:
            # Never persist or publish the secure invitation URL/token in an
            # exception coming from the provider/API stack.
            safe_error = str(exc)
            if invitation_url:
                safe_error = safe_error.replace(invitation_url, "[URL SEGURA OCULTA]")
            self.with_context(cun_invitation_system_write=True).sudo().write(
                {"whatsapp_state": "error", "whatsapp_error": safe_error}
            )
            self._cun_log_invitation_whatsapp_in_chatter(
                template, delivered=False, error_detail=safe_error
            )
            return False

    def _cun_send_invitation_channels(self):
        """Send/retry email and WhatsApp independently, sharing one URL initially."""
        self.ensure_one()
        template = self._cun_get_whatsapp_quotation_template()
        needs_email = self.email_state in ("pending", "error") or (
            self.invitation_state == "draft" and self.email_state != "delivered"
        )
        needs_whatsapp = bool(template) and self.whatsapp_state in ("pending", "error", "not_configured")

        email_ok = self.email_state == "delivered"
        whatsapp_ok = self.whatsapp_state == "sent"
        email_failed = False
        whatsapp_failed = False

        shared_url = False
        if needs_email and needs_whatsapp:
            raw_token = self._cun_issue_access_token(scope="all")
            shared_url = self._cun_build_invitation_url(raw_token)

        if needs_email:
            email_ok = self._cun_send_invitation_email(invitation_url=shared_url or None)
            email_failed = not email_ok

        if needs_whatsapp:
            whatsapp_ok = self._cun_send_invitation_whatsapp(invitation_url=shared_url or None)
            whatsapp_failed = not whatsapp_ok
        elif not template and self.whatsapp_state == "pending":
            self.with_context(cun_invitation_system_write=True).sudo().write(
                {
                    "whatsapp_state": "not_configured",
                    "whatsapp_error": _(
                        "La plantilla WhatsApp CUN aún no está configurada o aprobada."
                    ),
                }
            )

        if email_ok or whatsapp_ok:
            values = {"invitation_state": "sent"}
            if not self.invitation_sent_at:
                values["invitation_sent_at"] = fields.Datetime.now()
        else:
            values = {"invitation_state": "draft"}
        self.with_context(cun_invitation_system_write=True).sudo().write(values)

        return {
            "email_ok": email_ok,
            "whatsapp_ok": whatsapp_ok,
            "email_failed": email_failed,
            "whatsapp_failed": whatsapp_failed,
        }

    @api.model
    def cun_find_by_raw_token(self, raw_token):
        if not raw_token:
            return self.browse()
        digest = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        return self.sudo().search(
            [
                "|",
                ("access_token_digest", "=", digest),
                ("whatsapp_access_token_digest", "=", digest),
                ("invitation_state", "in", ["sent", "opened", "expired", "closed"]),
            ],
            limit=1,
        )


class CunRequisitionQuotationLine(models.Model):
    _name = "cun.requisition.quotation.line"
    _description = "Línea de propuesta de cotización CUN"
    _order = "id"

    invitation_id = fields.Many2one(
        "cun.requisition.quotation.vendor",
        string="Invitación",
        required=True,
        ondelete="cascade",
        index=True,
    )
    request_line_id = fields.Many2one(
        "approval.product.line",
        string="Línea de requisición",
        required=True,
        ondelete="restrict",
        index=True,
    )
    description = fields.Char(
        string="Descripción",
        required=True,
        readonly=True,
    )
    external_description = fields.Char(
        string="Descripción para proveedor",
        compute="_compute_external_description",
        readonly=True,
    )
    quantity = fields.Float(
        string="Cantidad",
        required=True,
        readonly=True,
    )
    uom_id = fields.Many2one(
        "uom.uom",
        string="Unidad",
        required=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        "res.currency",
        related="invitation_id.proposal_currency_id",
        readonly=True,
    )
    price_unit = fields.Monetary(
        string="Precio unitario",
        currency_field="currency_id",
        default=0.0,
    )
    tax_percent = fields.Float(
        string="Impuesto (%)",
        default=0.0,
    )
    provider_price_unit = fields.Monetary(
        string="Precio unitario presentado",
        currency_field="currency_id",
        default=0.0,
        readonly=True,
        copy=False,
    )
    provider_tax_percent = fields.Float(
        string="IVA presentado (%)",
        default=0.0,
        readonly=True,
        copy=False,
    )
    provider_tax_id = fields.Many2one(
        "account.tax",
        string="Impuesto Odoo presentado",
        readonly=True,
        copy=False,
        help=(
            "Impuesto estándar de Odoo que estaba habilitado para proveedores CUN "
            "cuando se presentó esta propuesta. Se conserva para trazabilidad aunque "
            "posteriormente Compras desactive el impuesto para nuevas cotizaciones."
        ),
    )
    draft_price_unit = fields.Monetary(
        string="Precio unitario borrador",
        currency_field="currency_id",
        default=0.0,
        copy=False,
    )
    draft_tax_percent = fields.Float(
        string="IVA borrador (%)",
        default=19.0,
        copy=False,
    )
    subtotal_untaxed = fields.Monetary(
        string="Subtotal",
        currency_field="currency_id",
        compute="_compute_amounts",
        store=True,
    )
    tax_amount = fields.Monetary(
        string="Impuesto",
        currency_field="currency_id",
        compute="_compute_amounts",
        store=True,
    )
    total_amount = fields.Monetary(
        string="Total",
        currency_field="currency_id",
        compute="_compute_amounts",
        store=True,
    )

    @api.depends("description")
    def _compute_external_description(self):
        for line in self:
            line.external_description = _cun_strip_internal_product_code(line.description or "") or _("Ítem")

    @api.depends("quantity", "price_unit", "tax_percent")
    def _compute_amounts(self):
        for line in self:
            base = (line.quantity or 0.0) * (line.price_unit or 0.0)
            tax = base * ((line.tax_percent or 0.0) / 100.0)
            line.subtotal_untaxed = base
            line.tax_amount = tax
            line.total_amount = base + tax

    @api.constrains(
        "price_unit", "tax_percent",
        "provider_price_unit", "provider_tax_percent",
        "draft_price_unit", "draft_tax_percent",
    )
    def _check_values(self):
        for line in self:
            if line.price_unit < 0 or line.provider_price_unit < 0 or line.draft_price_unit < 0:
                raise ValidationError(_("El precio unitario no puede ser negativo."))
            for percentage in (
                line.tax_percent,
                line.provider_tax_percent,
                line.draft_tax_percent,
            ):
                if percentage < 0 or percentage > 100:
                    raise ValidationError(
                        _("El porcentaje de impuesto debe estar entre 0 y 100.")
                    )
        # La pertenencia al catálogo activo se valida al guardar/enviar desde
        # el Portal. Los valores ya presentados permanecen históricos aunque
        # posteriormente un IVA sea archivado por Compras.

    def _cun_check_line_access(self):
        for line in self:
            invitation = line.invitation_id
            invitation.request_id._cun_check_can_manage_quotation()

    @api.model_create_multi
    def create(self, vals_list):
        system_write = self.env.context.get("cun_proposal_system_write")
        if not system_write:
            invitation_ids = {
                vals.get("invitation_id") for vals in vals_list if vals.get("invitation_id")
            }
            for invitation in self.env["cun.requisition.quotation.vendor"].browse(
                list(invitation_ids)
            ):
                invitation.request_id._cun_check_can_manage_quotation()
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.context.get("cun_proposal_system_write"):
            self._cun_check_line_access()
        return super().write(vals)

    def unlink(self):
        if not self.env.context.get("cun_proposal_system_write"):
            self._cun_check_line_access()
        return super().unlink()



class ApprovalProductLineAdjudication(models.Model):
    _inherit = "approval.product.line"

    cun_external_description = fields.Char(
        string="Descripción para proveedor",
        compute="_compute_cun_external_description",
        readonly=True,
    )

    @api.depends("description", "product_id", "product_id.name")
    def _compute_cun_external_description(self):
        for line in self:
            line.cun_external_description = _cun_external_product_label(line)

    cun_awarded_price_unit = fields.Monetary(
        string="Precio unitario adjudicado",
        currency_field="cun_currency_id",
        default=0.0,
        copy=False,
    )
    cun_awarded_tax_ids = fields.Many2many(
        "account.tax",
        "cun_approval_product_line_award_tax_rel",
        "line_id",
        "tax_id",
        string="Impuestos adjudicados",
        copy=False,
        domain=(
            "[('company_id', '=', company_id), "
            "('type_tax_use', 'in', ['purchase', 'none'])]"
        ),
        help=(
            "Impuestos estándar de Odoo para compras. Si necesita crear uno, "
            "hágalo en Contabilidad/Facturación > Configuración > Impuestos, "
            "con Ámbito del impuesto = Compras y la misma compañía."
        ),
    )
    cun_awarded_untaxed_amount = fields.Monetary(
        string="Subtotal adjudicado",
        currency_field="cun_currency_id",
        compute="_compute_cun_awarded_amounts",
        store=True,
    )
    cun_awarded_tax_amount = fields.Monetary(
        string="Impuestos",
        currency_field="cun_currency_id",
        compute="_compute_cun_awarded_amounts",
        store=True,
    )
    cun_awarded_total_amount = fields.Monetary(
        string="Total adjudicado",
        currency_field="cun_currency_id",
        compute="_compute_cun_awarded_amounts",
        store=True,
    )

    @api.depends(
        "quantity",
        "cun_awarded_price_unit",
        "cun_awarded_tax_ids",
    )
    def _compute_cun_awarded_amounts(self):
        for line in self:
            price_unit = line.cun_awarded_price_unit or 0.0
            quantity = line.quantity or 0.0
            currency = line.cun_currency_id or line.company_id.currency_id
            taxes = line.cun_awarded_tax_ids

            if taxes:
                totals = taxes.compute_all(
                    price_unit,
                    currency=currency,
                    quantity=quantity,
                    product=line.product_id or None,
                    partner=None,
                )
                line.cun_awarded_untaxed_amount = totals["total_excluded"]
                line.cun_awarded_total_amount = totals["total_included"]
                line.cun_awarded_tax_amount = (
                    totals["total_included"] - totals["total_excluded"]
                )
            else:
                subtotal = price_unit * quantity
                line.cun_awarded_untaxed_amount = subtotal
                line.cun_awarded_tax_amount = 0.0
                line.cun_awarded_total_amount = subtotal

    @api.constrains("cun_awarded_price_unit")
    def _check_cun_awarded_price_unit(self):
        for line in self:
            if line.cun_awarded_price_unit < 0:
                raise ValidationError(
                    _("El precio unitario adjudicado no puede ser negativo.")
                )

    def write(self, vals):
        award_fields = {
            "cun_awarded_price_unit",
            "cun_awarded_tax_ids",
            "cun_awarded_vendor_id",
        }
        touched_award = bool(award_fields & set(vals))
        user = self.env.user
        is_quoting_only = (
            user.has_group(
                "cun_erp_provider_management.group_cun_requisition_quoting_user"
            )
            and not user.has_group("purchase.group_purchase_manager")
            and not user.has_group("base.group_system")
        )

        if is_quoting_only and not self.env.context.get("cun_adjudication_system_write"):
            if set(vals) - award_fields:
                raise AccessError(
                    _(
                        "El Cotizador solo puede modificar Precio unitario e "
                        "Impuestos dentro de los datos finales de adjudicación."
                    )
                )

        if touched_award and not self.env.context.get("cun_adjudication_system_write"):
            for line in self:
                request = line.approval_request_id
                request._cun_check_can_manage_quotation()
                if request.cun_adjudication_state not in (
                    "draft",
                    "correction_required",
                ):
                    raise UserError(
                        _(
                            "Los datos económicos no pueden modificarse mientras "
                            "la adjudicación está en validación o aprobada."
                        )
                    )
                if request.cun_award_mode != "product" and not request.cun_proposed_winner_invitation_id:
                    raise UserError(
                        _(
                            "Seleccione primero el proveedor propuesto antes de "
                            "diligenciar los datos económicos."
                        )
                    )

        return super().write(vals)


class CunProviderApplicationAdjudicationHook(models.Model):
    _inherit = "cun.erp.provider.application"

    def _cun_release_waiting_requisitions_after_provider_approval(self):
        Request = self.env["approval.request"].sudo()
        for application in self.filtered(lambda record: record.state == "approved"):
            partner = application._get_approved_partner()
            if not partner:
                continue

            # Product-level awards can have multiple independent winners and
            # already-created OCs. Their explicit invitation link takes
            # precedence over the single-winner waiting-state/VAT fallback.
            requisition = application.cun_adjudication_request_id
            invitation = application.cun_adjudication_invitation_id
            if requisition and requisition.cun_award_mode == 'product':
                if not invitation:
                    raise ValidationError(_(
                        "El registro de un ganador por producto no conserva "
                        "la invitación original; revise el vínculo antes de aprobar."
                    ))
                requisition._cun_link_approved_product_winner_partner(
                    invitation, partner, application
                )
                continue

            vat = _normalized_vat(application.vat)

            # New adjudication onboardings carry an explicit CPE relation. Use
            # it as the authoritative link so another requisition with the same
            # NIT can never be released accidentally. VAT remains as fallback
            # only for historical applications created before that relation.
            if application.cun_adjudication_request_id:
                matches = application.cun_adjudication_request_id.sudo().filtered(
                    lambda request: (
                        request.cun_procurement_state == "waiting_provider_registration"
                        and request.cun_adjudication_state == "approved"
                        and request.cun_proposed_winner_invitation_id
                        and _normalized_vat(
                            request.cun_proposed_winner_invitation_id.vat
                        ) == vat
                    )
                )
            else:
                requests = Request.search(
                    [
                        ("cun_procurement_state", "=", "waiting_provider_registration"),
                        ("cun_adjudication_state", "=", "approved"),
                    ]
                )
                matches = requests.filtered(
                    lambda request: (
                        request.cun_proposed_winner_invitation_id
                        and _normalized_vat(
                            request.cun_proposed_winner_invitation_id.vat
                        ) == vat
                    )
                )

            for request in matches:
                request._cun_link_approved_winner_partner(
                    partner, application=application
                )
        return True

    def _cun_return_waiting_requisitions_after_provider_rejection(self):
        Request = self.env["approval.request"].sudo()

        for application in self.filtered(lambda record: record.state == "rejected"):
            requisition = application.cun_adjudication_request_id
            invitation = application.cun_adjudication_invitation_id
            if requisition and requisition.cun_award_mode == 'product':
                if invitation and invitation.request_id == requisition:
                    invitation.sudo().with_context(cun_invitation_system_write=True).write({
                        'access_token_digest': False,
                        'whatsapp_access_token_digest': False,
                        'access_token_issued_at': False,
                    })
                    requisition.message_post(body=_('Registro de proveedor %s rechazado; su OC permanece bloqueada. Las demás OC no se modifican.') % (application.name or ''))
                continue
            # Prefer the explicit link created by the secure adjudication
            # onboarding. Fall back to NIT for historical registrations.
            if application.cun_adjudication_request_id:
                requests = application.cun_adjudication_request_id.sudo()
            else:
                vat = _normalized_vat(application.vat)
                requests = Request.search(
                    [
                        ("cun_procurement_state", "=", "waiting_provider_registration"),
                        ("cun_adjudication_state", "=", "approved"),
                    ]
                ).filtered(
                    lambda request: (
                        request.cun_proposed_winner_invitation_id
                        and _normalized_vat(
                            request.cun_proposed_winner_invitation_id.vat
                        ) == vat
                    )
                )

            for request in requests:
                request._cun_handle_winner_provider_rejection(application)

        return True

    def action_approve(self):
        result = super().action_approve()
        self._cun_release_waiting_requisitions_after_provider_approval()
        return result

    def action_reject(self, rejection_reason=None):
        result = super().action_reject(rejection_reason=rejection_reason)
        self._cun_return_waiting_requisitions_after_provider_rejection()
        return result

    def action_retry_approval_sync(self):
        result = super().action_retry_approval_sync()
        self._cun_release_waiting_requisitions_after_provider_approval()
        return result
