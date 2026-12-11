from markupsafe import Markup, escape

from odoo import _, Command, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import is_html_empty

from ..services.url_service import CunUrlService


CPE_CATEGORY_XMLID = "cun_erp_provider_management.approval_category_cun_goods_services"


class ApprovalRequest(models.Model):
    _inherit = "approval.request"

    # ------------------------------------------------------------------
    # Actividades del flujo CUN
    # ------------------------------------------------------------------
    # New activities are tagged through mail.activity.cun_flow_code so they
    # can be completed automatically without touching manual chatter tasks.
    # The summary fallbacks are intentionally kept for open activities
    # created by versions prior to v116; no migration is required.
    _CUN_ACTIVITY_LEGACY_PREFIXES = {
        "assign_quoting": ("Asignar Cotizador CUN",),
        "manage_quotation": ("Gestionar cotización de requisición",),
        "review_proposal": ("Revisar propuesta de ",),
        "prepare_adjudication": ("Preparar adjudicación CUN - ",),
        "validate_adjudication": ("Validar adjudicación CUN - ",),
        "correct_adjudication": ("Corregir adjudicación CUN - ",),
        "provider_rejection_review": (
            "Revisar adjudicación por rechazo de proveedor - ",
        ),
        "provider_registration_wait": ("Proveedor ganador pendiente de registro - ",),
        "purchase_review": ("Revisar y confirmar OC ",),
        "purchase_send": ("Enviar OC CUN - ",),
        "purchase_act_sign": ("Firmar Actas CUN - ",),
        "purchase_act_provider": ("Esperar firma proveedor - ",),
        "purchase_receive": ("Registrar recepción - ",),
        "purchase_invoice": ("Crear factura proveedor - ",),
        "purchase_retry": (
            "Reintentar preparación OC - ",
            "Reintentar generación RFQ",
        ),
        "purchase_reissue": (
            "Preparar nueva OC - ",
            "Generar nueva RFQ",
        ),
    }

    def _cun_activity_matches_code(self, activity, code):
        self.ensure_one()
        if getattr(activity, "cun_flow_code", False) == code:
            return True
        summary = (activity.summary or "").strip()
        return any(
            summary.startswith(prefix)
            for prefix in self._CUN_ACTIVITY_LEGACY_PREFIXES.get(code, ())
        )

    def _cun_get_flow_activities(self, *codes):
        self.ensure_one()
        if not codes:
            return self.env["mail.activity"]
        return self.activity_ids.sudo().filtered(
            lambda activity: any(
                self._cun_activity_matches_code(activity, code) for code in codes
            )
        )

    def _cun_complete_flow_activities(self, *codes, feedback=None):
        """Complete only CUN-owned flow activities and preserve chatter trace."""
        self.ensure_one()
        activities = self._cun_get_flow_activities(*codes)
        if not activities:
            return False
        completion_feedback = feedback or _(
            "Actividad completada automáticamente al avanzar la Requisición CUN."
        )
        # action_feedback/_action_done is the native Odoo activity lifecycle:
        # the open activity disappears and its completion remains in chatter.
        for activity in activities:
            activity.sudo().action_feedback(feedback=completion_feedback)
        self.invalidate_recordset(["activity_ids"])
        return True

    def _cun_schedule_flow_activity(
        self, code, user, summary, note, *, unique_by_summary=False
    ):
        """Schedule an idempotent activity owned by the CUN workflow.

        Most phases allow a single open activity per responsible user. Proposal
        reviews are the exception: one activity per received provider proposal
        is preserved by using ``unique_by_summary=True``.
        """
        self.ensure_one()
        if not user:
            return self.env["mail.activity"]
        existing = self._cun_get_flow_activities(code).filtered(
            lambda activity: activity.user_id == user
            and (not unique_by_summary or activity.summary == summary)
        )
        if existing:
            return existing[:1]
        return self.activity_schedule(
            "mail.mail_activity_data_todo",
            user_id=user.id,
            summary=summary,
            note=note,
            cun_flow_code=code,
        )

    cun_is_cpe_request = fields.Boolean(
        string="Es requerimiento CPE-FO02",
        compute="_compute_cun_is_cpe_request",
    )

    # UI-only permission indicator: a system administrator is not automatically
    # entitled to use the exceptional Integral CUN flow (v134 decision).
    # No approval workflow, role assignment, or ACL is changed by this field.
    cun_user_is_integral_manager = fields.Boolean(
        string="Usuario con rol Gestor integral CUN",
        compute="_compute_cun_user_is_integral_manager",
    )

    # Indicador visual, NO es una restricción ORM ni required en la vista.
    # Permite guardar borradores y ejecutar integraciones que completan datos
    # por etapas; la obligatoriedad se comprueba solo en action_confirm().
    cun_reason_missing = fields.Boolean(
        string="Justificación CUN pendiente",
        compute="_compute_cun_reason_missing",
    )

    # ------------------------------------------------------------------
    # Encabezado / Solicitante
    # ------------------------------------------------------------------
    cun_goods = fields.Boolean(string="Bienes", tracking=True)
    cun_services = fields.Boolean(string="Servicios", tracking=True)
    # Legacy combined field kept only for backward compatibility with
    # requisitions created in previous versions.
    cun_site_location = fields.Char(
        string="Sede / CUNAD / CeCo (legado)",
        tracking=True,
        copy=False,
    )
    cun_request_date = fields.Datetime(
        string="Fecha de creación",
        default=fields.Datetime.now,
        readonly=True,
        copy=False,
        tracking=True,
        help=(
            "Fecha y hora en que se crea la Requisición de compras. "
            "Se asigna automáticamente y el solicitante no la diligencia."
        ),
    )
    cun_filing_date = fields.Datetime(
        string="Fecha de radicación",
        readonly=True,
        copy=False,
        tracking=True,
        help=(
            "Fecha y hora de la primera radicación de la Requisición, "
            "registrada automáticamente cuando el solicitante pulsa Enviar. "
            "Si la solicitud vuelve para corrección, se conserva la radicación "
            "original."
        ),
    )
    cun_site = fields.Char(
        string="Sede (legado)",
        tracking=True,
        copy=False,
        help=(
            "Nombre histórico de la sede. Las nuevas requisiciones usan directamente "
            "las Ubicaciones de trabajo estándar de Empleados."
        ),
    )
    cun_site_id = fields.Many2one(
        "hr.work.location",
        string="Sede",
        tracking=True,
        copy=False,
        check_company=True,
        domain="[('company_id', 'in', [False, company_id]), ('active', '=', True)]",
        help=(
            "Ubicación de trabajo estándar de Odoo. Se administra desde "
            "Empleados > Configuración > Ubicaciones de trabajo."
        ),
    )
    cun_cunad = fields.Char(
        string="CUNAD",
        tracking=True,
    )
    cun_request_cost_center_id = fields.Many2one(
        "account.analytic.account",
        string="CeCo",
        tracking=True,
        check_company=True,
        domain="[('company_id', 'in', [False, company_id])]",
        help=(
            "Centro de costo general de la requisición. Usa Contabilidad "
            "Analítica estándar de Odoo."
        ),
    )
    cun_phone_extension = fields.Char(
        string="Teléfono o extensión",
        tracking=True,
    )
    cun_requester_employee_id = fields.Many2one(
        "hr.employee",
        string="Empleado solicitante",
        copy=False,
        tracking=True,
        help=(
            "Puede registrar la requisición a nombre de otro empleado de la "
            "empresa. El jefe inmediato y la Vicerrectoría se determinarán "
            "a partir de su organigrama; quien registra conserva la autoría "
            "de la solicitud."
        ),
    )
    cun_requester_department_id = fields.Many2one(
        "hr.department",
        string="Dirección",
        readonly=True,
        copy=False,
    )
    cun_manager_employee_id = fields.Many2one(
        "hr.employee",
        string="Jefe inmediato",
        readonly=True,
        copy=False,
    )
    cun_vicerrectory_department_id = fields.Many2one(
        "hr.department",
        string="Vicerrectoría",
        domain="[('company_id', '=', company_id)]",
        tracking=True,
    )
    cun_vicerrector_employee_id = fields.Many2one(
        "hr.employee",
        string="Vicerrector(a)",
        readonly=True,
        copy=False,
        help=(
            "Gerente de la Vicerrectoría detectada en el organigrama estándar "
            "del solicitante. No usa usuarios ni IDs quemados."
        ),
    )

    # ------------------------------------------------------------------
    # Validación técnica
    # ------------------------------------------------------------------
    cun_requires_technical_validation = fields.Boolean(
        string="Requiere validación técnica",
        tracking=True,
        help=(
            "Indicador informativo. La validación técnica debe haberse realizado "
            "antes de radicar la Requisición y no agrega aprobadores al flujo."
        ),
    )
    # Legacy field retained only for compatibility with requisitions created
    # before v138. It is no longer used to derive approvers or displayed in
    # new CPE requisitions.
    cun_technical_department_ids = fields.Many2many(
        "hr.department",
        "cun_approval_request_technical_department_rel",
        "request_id",
        "department_id",
        string="Áreas técnicas (legado)",
        domain="[('company_id', '=', company_id)]",
        tracking=True,
        copy=False,
    )
    cun_technical_marketing = fields.Boolean(
        string="Mercadeo",
        tracking=True,
        copy=False,
    )
    cun_technical_technology = fields.Boolean(
        string="Tecnología",
        tracking=True,
        copy=False,
    )
    cun_technical_infrastructure = fields.Boolean(
        string="Infraestructura",
        tracking=True,
        copy=False,
    )
    cun_technical_validation_justification = fields.Text(
        string="Justificación / resultado de la validación técnica",
        tracking=True,
        copy=False,
        help=(
            "Explique brevemente la validación técnica que ya fue realizada. "
            "Puede usarse como evidencia cuando no se adjunta un soporte."
        ),
    )
    cun_technical_validation_support = fields.Binary(
        string="Soporte de validación técnica",
        attachment=True,
        copy=False,
        help=(
            "Documento o evidencia de la validación técnica realizada antes "
            "de radicar la Requisición."
        ),
    )
    cun_technical_validation_support_filename = fields.Char(
        string="Nombre del soporte técnico",
        copy=False,
    )

    # ------------------------------------------------------------------
    # Vista previa segura de aprobadores automáticos.
    # No crea approval.approver durante onchange: evita el singleton de
    # Odoo estándar. Las líneas reales se crean al pulsar Enviar.
    # ------------------------------------------------------------------
    cun_manager_approver_user_id = fields.Many2one(
        "res.users",
        string="Jefe inmediato (requerido)",
        compute="_compute_cun_approver_preview",
        compute_sudo=True,
    )
    cun_integral_approver_user_id = fields.Many2one(
        "res.users",
        string="Gestor integral CUN (aprobador único)",
        compute="_compute_cun_approver_preview",
        compute_sudo=True,
        help=(
            "Cuando el solicitante tiene el rol Gestor integral CUN, esta "
            "persona sustituye exclusivamente la cadena inicial Jefe/Vicerrector "
            "para permitir un flujo integral de una sola persona."
        ),
    )
    cun_vicerrector_approver_user_id = fields.Many2one(
        "res.users",
        string="Vicerrector(a) (requerido)",
        compute="_compute_cun_approver_preview",
        compute_sudo=True,
    )
    cun_technical_approver_user_ids = fields.Many2many(
        "res.users",
        string="Validadores técnicos (requeridos)",
        compute="_compute_cun_approver_preview",
        compute_sudo=True,
    )
    cun_admin_approver_user_ids = fields.Many2many(
        "res.users",
        string="Aprobadores adicionales configurados por administrador",
        compute="_compute_cun_approver_preview",
        compute_sudo=True,
    )

    # ------------------------------------------------------------------
    # Ayudas de bandeja de Requisiciones
    # ------------------------------------------------------------------
    cun_pending_approver_user_ids = fields.Many2many(
        "res.users",
        "cun_approval_request_pending_user_rel",
        "request_id",
        "user_id",
        string="Usuarios pendientes de aprobar",
        compute="_compute_cun_approval_user_sets",
        store=True,
        copy=False,
    )
    cun_approved_approver_user_ids = fields.Many2many(
        "res.users",
        "cun_approval_request_approved_user_rel",
        "request_id",
        "user_id",
        string="Usuarios que ya aprobaron",
        compute="_compute_cun_approval_user_sets",
        store=True,
        copy=False,
    )


    cun_my_action_state = fields.Selection(
        [
            ("required", "Requiere mi acción"),
            ("waiting", "Esperando gestión externa"),
            ("completed", "Finalizada"),
            ("none", "Sin acción pendiente"),
        ],
        string="Mi acción",
        compute="_compute_cun_my_action_state",
        search="_search_cun_my_action_state",
    )

    @api.depends_context("uid")
    @api.depends(
        "request_status",
        "request_owner_id",
        "cun_pending_approver_user_ids",
        "cun_quoting_user_id",
        "cun_adjudication_validator_user_id",
        "cun_adjudication_state",
        "cun_procurement_state",
    )
    def _compute_cun_my_action_state(self):
        user = self.env.user
        provider_group = user.has_group(
            "cun_erp_provider_management.group_cun_erp_provider_approver"
        )
        accounting_group = user.has_group("cun_erp_provider_management.group_cun_accounting_flow_user")
        purchase_operator_group = user.has_group(
            "cun_erp_provider_management.group_cun_purchase_operator"
        ) or user.has_group(
            "cun_erp_provider_management.group_cun_integral_flow_manager"
        )
        operator_queue_states = (
            "quotation_management",
            "proposal_evaluation",
            "ready_for_rfq",
            "rfq_created",
            "purchase_order",
            "receipt_partial",
            "receipt_completed",
        )
        provider_requests = set()
        if provider_group and self.ids:
            # Provider approval is an exceptional shortcut only while the CPE
            # is explicitly waiting for onboarding. It must never interfere
            # with requesters/approvers during creation or earlier phases.
            applications = self.env["cun.erp.provider.application"].sudo().search([
                ("cun_adjudication_request_id", "in", self.ids),
                ("cun_adjudication_request_id.cun_procurement_state", "=", "waiting_provider_registration"),
                ("state", "in", ["sent", "under_review", "sync_error"]),
            ])
            provider_requests = set(applications.mapped("cun_adjudication_request_id").ids)

        for request in self:
            state = "none"
            if not request.cun_is_cpe_request:
                request.cun_my_action_state = state
                continue

            if request.cun_procurement_state in ("paid", "cancelled") or request.request_status == "refused":
                state = "completed"
            elif user in request.cun_pending_approver_user_ids:
                state = "required"
            elif request.request_status == "new" and request.request_owner_id == user:
                state = "required"
            elif (
                request.cun_adjudication_validator_user_id == user
                and request.cun_adjudication_state == "pending_validation"
            ):
                state = "required"
            elif (
                request.cun_quoting_user_id == user
                and request.cun_procurement_state
                in ("quotation_management", "proposal_evaluation", "ready_for_rfq", "rfq_created", "purchase_order", "receipt_partial")
            ):
                state = "required"
            elif request.id in provider_requests:
                state = "required"
            elif (
                purchase_operator_group
                and request.cun_procurement_state in operator_queue_states
            ):
                # The unified Purchase Operator role works as an operational
                # queue after initial approval. Showing these requisitions in
                # "Requiere mi acción" keeps the common purchase inbox useful
                # after the role simplification, without granting integral
                # approval powers to administrators who do not hold that role.
                state = "required"
            elif (
                accounting_group
                and request.cun_procurement_state
                in (
                    "purchase_order",
                    "receipt_partial",
                    "receipt_completed",
                    "vendor_bill_draft",
                    "vendor_bill_posted",
                    "payment_in_process",
                    "payment_partial",
                )
            ):
                # From the confirmed PO onward the accounting user must keep
                # the CPE in the default work queue. Some milestones (for
                # example a partial receipt) may be executed by Logistics, but
                # the accountant still needs continuous visibility to know
                # which purchases are approaching invoicing/payment.
                state = "required"
            elif request.request_status in ("pending", "approved") and request.cun_procurement_state not in ("paid", "cancelled"):
                state = "waiting"

            request.cun_my_action_state = state

    @api.model
    def _search_cun_my_action_state(self, operator, value):
        if operator not in ("=", "!="):
            raise UserError(_("El filtro Mi acción solo admite igualdad o diferencia."))

        category = self.env.ref(CPE_CATEGORY_XMLID, raise_if_not_found=False)
        if not category:
            return [("id", "=", 0)] if operator == "=" else []

        records = self.search([("category_id", "=", category.id)])
        matching = records.filtered(lambda rec: rec.cun_my_action_state == value)
        domain = [("id", "in", matching.ids)]
        if operator == "!=":
            domain = [("id", "not in", matching.ids)]
        return domain

    # ------------------------------------------------------------------
    # Gestión de Compras / Cotización
    # ------------------------------------------------------------------
    cun_procurement_state = fields.Selection(
        [
            ("waiting_assignment", "Pendiente de asignación de cotizador"),
            ("quotation_management", "Asignada a cotizador"),
            ("quotation_sent", "Solicitud de cotización enviada"),
            ("waiting_proposals", "En recepción de propuestas"),
            ("proposal_evaluation", "En evaluación de ofertas"),
            ("waiting_provider_registration", "Pendiente de registro de proveedor"),
            ("ready_for_rfq", "Lista para generar RFQ"),
            ("rfq_created", "Orden lista para confirmar"),
            ("purchase_order", "Orden de compra confirmada"),
            ("oc_cancelled_reaward", "OC cancelada - Requiere nueva adjudicación"),
            ("receipt_partial", "Recepción parcial"),
            ("receipt_completed", "Recepción completada"),
            ("vendor_bill_draft", "Factura de proveedor creada"),
            ("vendor_bill_posted", "Factura de proveedor contabilizada"),
            ("payment_in_process", "Pago registrado / en proceso"),
            ("payment_partial", "Pago parcial"),
            ("paid", "Pagada"),
            ("cancelled", "Requisición cancelada"),
        ],
        string="Estado técnico de compras",
        tracking=False,
        copy=False,
        index=True,
    )
    cun_procurement_display_state = fields.Selection(
        [
            ("waiting_assignment", "Pendiente de asignación"),
            ("quotation", "Gestión de cotización"),
            ("adjudication_preparation", "Preparación de adjudicación"),
            ("adjudication_validation", "Validación de adjudicación"),
            ("waiting_provider_registration", "Pendiente de registro de proveedor"),
            ("ready_for_rfq", "Lista para compra"),
            ("rfq_created", "Orden lista para confirmar"),
            ("purchase_order", "Orden de compra confirmada"),
            ("oc_cancelled_reaward", "OC cancelada - Requiere nueva adjudicación"),
            ("receipt_partial", "Recepción parcial"),
            ("receipt_completed", "Recepción completada"),
            ("vendor_bill_draft", "Factura de proveedor creada"),
            ("vendor_bill_posted", "Factura de proveedor contabilizada"),
            ("payment_in_process", "Pago registrado / en proceso"),
            ("payment_partial", "Pago parcial"),
            ("paid", "Pagada"),
            ("cancelled", "Cancelada"),
        ],
        string="Estado de compras",
        compute="_compute_cun_procurement_display_state",
        store=True,
        tracking=True,
        copy=False,
        index=True,
    )

    @api.depends("cun_procurement_state", "cun_adjudication_state")
    def _compute_cun_procurement_display_state(self):
        quotation_states = {
            "quotation_management",
            "quotation_sent",
            "waiting_proposals",
        }
        for request in self:
            state = request.cun_procurement_state
            if state in quotation_states:
                request.cun_procurement_display_state = "quotation"
            elif state == "proposal_evaluation":
                if request.cun_adjudication_state == "pending_validation":
                    request.cun_procurement_display_state = "adjudication_validation"
                else:
                    request.cun_procurement_display_state = "adjudication_preparation"
            elif state in {
                "waiting_assignment",
                "waiting_provider_registration",
                "ready_for_rfq",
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
                "cancelled",
            }:
                request.cun_procurement_display_state = state
            else:
                request.cun_procurement_display_state = False

    cun_quoting_user_id = fields.Many2one(
        "res.users",
        string="Cotizador CUN",
        tracking=True,
        copy=False,
        domain="[('active', '=', True), ('share', '=', False)]",
        help=(
            "Responsable único de la gestión de cotización. Se asigna "
            "automáticamente por Round-Robin al completar la aprobación."
        ),
    )
    cun_quoting_assigned_at = fields.Datetime(
        string="Fecha de asignación a cotizador",
        readonly=True,
        copy=False,
    )

    # ------------------------------------------------------------------
    # Descripción / cierre
    # ------------------------------------------------------------------
    cun_observations = fields.Text(
        string="Observaciones del solicitante",
        tracking=True,
    )
    cun_commercial_conditions = fields.Text(
        string="Condiciones comerciales especiales",
        tracking=True,
    )

    cun_currency_id = fields.Many2one(
        "res.currency",
        string="Moneda CUN",
        related="company_id.currency_id",
        readonly=True,
    )
    cun_total_approved_budget = fields.Monetary(
        string="Total presupuesto para compra",
        currency_field="cun_currency_id",
        compute="_compute_cun_total_approved_budget",
        store=True,
    )

    cun_can_return_for_correction = fields.Boolean(
        compute="_compute_cun_can_return_for_correction",
    )

    @api.depends_context("uid")
    def _compute_cun_user_is_integral_manager(self):
        is_integral = self.env.user.has_group(
            "cun_erp_provider_management.group_cun_integral_flow_manager"
        )
        for request in self:
            request.cun_user_is_integral_manager = is_integral

    @api.depends("category_id")
    def _compute_cun_is_cpe_request(self):
        category = self.env.ref(CPE_CATEGORY_XMLID, raise_if_not_found=False)
        category_id = category.id if category else False
        for request in self:
            request.cun_is_cpe_request = bool(
                category_id and request.category_id.id == category_id
            )

    @api.depends("reason")
    def _compute_cun_reason_missing(self):
        """Trata como vacío un HTML que solo contenga etiquetas o espacios."""
        for request in self:
            request.cun_reason_missing = is_html_empty(request.reason or "")

    @api.depends("product_line_ids.cun_approved_budget_vat")
    def _compute_cun_total_approved_budget(self):
        for request in self:
            request.cun_total_approved_budget = sum(
                request.product_line_ids.mapped("cun_approved_budget_vat")
            )

    @api.depends(
        "approver_ids.user_id",
        "approver_ids.status",
        "category_id",
    )
    def _compute_cun_approval_user_sets(self):
        """Store exact approver sets for the single Purchase work queue."""
        for request in self:
            if not request.cun_is_cpe_request:
                request.cun_pending_approver_user_ids = [(5, 0, 0)]
                request.cun_approved_approver_user_ids = [(5, 0, 0)]
                continue

            pending_users = request.approver_ids.filtered(
                lambda approver: approver.status == "pending"
            ).mapped("user_id")
            approved_users = request.approver_ids.filtered(
                lambda approver: approver.status == "approved"
            ).mapped("user_id")

            request.cun_pending_approver_user_ids = pending_users
            request.cun_approved_approver_user_ids = approved_users

    @api.depends("approver_ids.user_id", "approver_ids.status", "request_status")
    def _compute_cun_can_return_for_correction(self):
        user = self.env.user
        for request in self:
            request.cun_can_return_for_correction = bool(
                request.cun_is_cpe_request
                and request.request_status == "pending"
                and request.approver_ids.filtered(
                    lambda approver: (
                        approver.user_id == user
                        and approver.status == "pending"
                    )
                )
            )

    def _cun_get_integral_flow_user(self):
        """Return the request owner when the CPE is explicitly in integral mode.

        Integral mode is opt-in. It only applies when the request owner holds
        the Gestor integral CUN role; it never turns other users' CPEs into
        self-approved requests.
        """
        self.ensure_one()
        owner = self.request_owner_id
        if not owner or not owner.active or owner.share:
            return self.env["res.users"]

        group = self.env.ref(
            "cun_erp_provider_management.group_cun_integral_flow_manager",
            raise_if_not_found=False,
        )
        if not group or group not in owner.sudo().all_group_ids:
            return self.env["res.users"]

        if self.company_id and self.company_id not in owner.company_ids:
            return self.env["res.users"]

        # Registering a request on behalf of another employee must never
        # inherit the creator's exceptional one-person approval shortcut.
        # A target without an Odoo user also follows the normal HR chain.
        requester = self.cun_requester_employee_id
        if requester and requester.user_id != owner:
            return self.env["res.users"]

        return owner

    @api.depends(
        "request_owner_id",
        "cun_requester_employee_id",
        "cun_requester_employee_id.parent_id",
        "cun_requester_employee_id.department_id",
        "company_id",
        "category_id",
        "category_id.approver_ids.user_id",
    )
    def _compute_cun_approver_preview(self):
        """Preview the dynamic approval chain without creating NewId approvers."""
        for request in self:
            request.cun_manager_approver_user_id = False
            request.cun_integral_approver_user_id = False
            request.cun_vicerrector_approver_user_id = False
            request.cun_technical_approver_user_ids = [(5, 0, 0)]
            request.cun_admin_approver_user_ids = [(5, 0, 0)]

            if not request.cun_is_cpe_request:
                continue

            integral_user = request._cun_get_integral_flow_user()
            if integral_user:
                request.cun_integral_approver_user_id = integral_user
                continue

            employee = request._cun_get_requester_employee()
            manager_user = (
                employee.parent_id.user_id
                if employee and employee.parent_id and employee.parent_id.user_id
                else self.env["res.users"]
            )
            request.cun_manager_approver_user_id = manager_user

            vice_department = (
                request._cun_find_vicerrectory(employee)
                or request.cun_vicerrectory_department_id
            )
            vice_employee = vice_department.manager_id if vice_department else self.env["hr.employee"]
            vice_user = (
                vice_employee.user_id
                if vice_employee and vice_employee.user_id
                else self.env["res.users"]
            )
            request.cun_vicerrector_approver_user_id = vice_user

            # Technical validation is informational from v138 onward. It is
            # evidence recorded on the requisition and never generates an
            # approval.approver row. Historical technical approvers remain in
            # their already-submitted requests, but new drafts do not derive
            # users from technical validation.
            request.cun_technical_approver_user_ids = [(5, 0, 0)]

            if request.category_id:
                admin_users = request.category_id.approver_ids.mapped("user_id")
                # Do not visually duplicate people already derived from the
                # organigram. They may still exist as category rules; Submit
                # reuses/deduplicates the same approval.approver row.
                if manager_user:
                    admin_users -= manager_user
                if vice_user:
                    admin_users -= vice_user
                request.cun_admin_approver_user_ids = admin_users

    # ------------------------------------------------------------------
    # Solicitante / RR. HH.
    # ------------------------------------------------------------------
    def _cun_get_requester_employee(self):
        """HR identity of the selected requester, not necessarily the creator.

        Preserve the previous behavior for old requests and when no employee
        was selected: the native request owner (creator) supplies the default.
        """
        self.ensure_one()
        selected = self.cun_requester_employee_id
        if selected:
            return selected.sudo()

        owner = self.request_owner_id or self.env.user
        if not owner:
            return self.env["hr.employee"]

        domain = [("user_id", "=", owner.id)]
        if self.company_id:
            domain.append(("company_id", "=", self.company_id.id))
        return self.env["hr.employee"].sudo().search(domain, limit=1)

    def _cun_find_vicerrectory(self, employee):
        """Informational vicerrectory from standard HR department hierarchy.

        The top department is the organizational root (Presidencia in the
        current CUN structure). The child directly below the root, on the
        employee branch, is treated as the Vicerrectoría.
        """
        self.ensure_one()
        if not employee or not employee.department_id:
            return self.env["hr.department"]

        chain = []
        department = employee.department_id
        visited = set()
        while department and department.id not in visited:
            visited.add(department.id)
            chain.append(department)
            department = department.parent_id

        return chain[-2] if len(chain) >= 2 else self.env["hr.department"]

    def _cun_prefill_from_employee(self, force_location=False, is_onchange=False):
        """Refresh the CUN header from the employee actually requesting.

        Changing the requester deliberately refreshes the site and contact
        details too, so information from the previously selected employee
        does not survive accidentally. Manual site edits remain possible.
        """
        self.ensure_one()
        employee = self._cun_get_requester_employee()
        if not employee:
            return
        if self.company_id and employee.company_id != self.company_id:
            raise ValidationError(_(
                "El solicitante seleccionado debe pertenecer a la empresa "
                "de esta requisición."
            ))

        auto_vice_department = self._cun_find_vicerrectory(employee)
        vice_department = (
            auto_vice_department
            if force_location
            else (auto_vice_department or self.cun_vicerrectory_department_id)
        )
        work_location = getattr(employee, "work_location_id", False)
        work_phone = getattr(employee, "work_phone", False)
        purchase_site = self.env["hr.work.location"]
        if (
            work_location
            and work_location.active
            and (not work_location.company_id or work_location.company_id == self.company_id)
        ):
            # v151: la fuente oficial es la Ubicación de trabajo estándar de RR. HH.
            # No se duplica ni se busca en un catálogo CUN paralelo.
            purchase_site = work_location

        vals = {
            "cun_requester_employee_id": employee.id,
            "cun_requester_department_id": employee.department_id.id,
            "cun_manager_employee_id": employee.parent_id.id,
            "cun_vicerrectory_department_id": (
                vice_department.id if vice_department else False
            ),
            "cun_vicerrector_employee_id": (
                vice_department.manager_id.id if vice_department else False
            ),
        }
        if force_location:
            vals["cun_site_id"] = purchase_site.id if purchase_site else False
            vals["cun_site"] = purchase_site.display_name if purchase_site else False
            vals["cun_phone_extension"] = work_phone or False
        else:
            if purchase_site and not self.cun_site_id:
                vals["cun_site_id"] = purchase_site.id
                vals["cun_site"] = purchase_site.display_name
            if work_phone and not self.cun_phone_extension:
                vals["cun_phone_extension"] = work_phone

        # During onchange `self` is virtual and normal field assignment is
        # required. On a persisted request, use one protected write.
        if self._origin and self._origin.id and not is_onchange:
            self.with_context(cun_skip_draft_approver_sync=True).write(vals)
        else:
            for field_name, value in vals.items():
                setattr(self, field_name, value)

    @api.onchange("request_owner_id")
    def _onchange_cun_request_owner(self):
        # Do not mutate approval.approver here. Odoo standard computes
        # user_status during onchange and expects one approver row per user.
        for request in self.filtered("cun_is_cpe_request"):
            request._cun_prefill_from_employee(is_onchange=True)

    @api.onchange("cun_requester_employee_id")
    def _onchange_cun_selected_requester(self):
        # Derive the entire HR header from the employee selected by the user,
        # not from the logged-in creator. Leave approver row creation to Save.
        for request in self.filtered("cun_is_cpe_request"):
            request._cun_prefill_from_employee(
                force_location=True, is_onchange=True,
            )

    @api.onchange("cun_site_id")
    def _onchange_cun_site_id(self):
        for request in self.filtered("cun_is_cpe_request"):
            request.cun_site = request.cun_site_id.display_name if request.cun_site_id else False

    @api.onchange("cun_vicerrectory_department_id")
    def _onchange_cun_vicerrectory_department_id(self):
        for request in self.filtered("cun_is_cpe_request"):
            department = request.cun_vicerrectory_department_id
            request.cun_vicerrector_employee_id = (
                department.manager_id if department else False
            )

    @api.onchange("category_id")
    def _onchange_cun_category(self):
        # request_owner_id is normally already populated by Odoo before the
        # category is chosen. Refresh the HR route when the CPE category is
        # selected so Vicerrectoría/Vicerrector do not remain empty.
        for request in self.filtered("cun_is_cpe_request"):
            request._cun_prefill_from_employee(is_onchange=True)

    @api.onchange("cun_requires_technical_validation")
    def _onchange_cun_technical_validation(self):
        # From v138 technical validation is evidence/information only. It never
        # participates in the approval chain. Clearing the indicator also
        # clears draft-only evidence so hidden stale data is not submitted.
        for request in self.filtered("cun_is_cpe_request"):
            if not request.cun_requires_technical_validation:
                request.cun_technical_department_ids = [Command.clear()]
                request.cun_technical_marketing = False
                request.cun_technical_technology = False
                request.cun_technical_infrastructure = False
                request.cun_technical_validation_justification = False
                request.cun_technical_validation_support = False
                request.cun_technical_validation_support_filename = False

    # ------------------------------------------------------------------
    # Aprobadores
    # ------------------------------------------------------------------
    def _cun_get_auto_approver_specs(self):
        """Return dynamic CPE approvers from the standard organigram.

        Required automatic approvers:
        - direct manager of requester;
        - manager of requester's Vicerrectoría.

        Technical validation is informational from v138 onward and therefore
        never creates an approval.approver row.

        Category approvers configured by an administrator are additional and
        remain supported, but the Vicerrector is NOT hardcoded there.
        """
        self.ensure_one()
        specs = []

        employee = self._cun_get_requester_employee()
        integral_user = self._cun_get_integral_flow_user()
        if integral_user:
            return [
                {
                    "user": integral_user,
                    "role": "integral",
                    "department": employee.department_id if employee else False,
                }
            ]

        if employee and employee.parent_id and employee.parent_id.user_id:
            specs.append(
                {
                    "user": employee.parent_id.user_id,
                    "role": "manager",
                    "department": employee.department_id,
                }
            )

        vice_department = (
            self._cun_find_vicerrectory(employee)
            or self.cun_vicerrectory_department_id
        )
        vice_employee = vice_department.manager_id if vice_department else False
        if vice_employee and vice_employee.user_id:
            specs.append(
                {
                    "user": vice_employee.user_id,
                    "role": "vicerrector",
                    "department": vice_department,
                }
            )

        # Deduplicate in business order: direct manager and vicerrector.
        # A person occupying more than one role approves once.
        result = []
        seen = set()
        for spec in specs:
            if spec["user"].id in seen:
                continue
            seen.add(spec["user"].id)
            result.append(spec)
        return result

    def _cun_deduplicate_approvers(self):
        """Guarantee at most one approval.approver row per user.

        Odoo standard approval.request._compute_user_status expects this
        invariant. If a user is both an administrator-configured approver and
        an automatic CPE approver, keep the existing/manual row and mark it as
        required instead of creating another one.
        """
        self.ensure_one()
        by_user = {}
        for line in self.approver_ids.sorted(key=lambda item: item.id):
            if not line.user_id:
                continue

            current = by_user.get(line.user_id.id)
            if not current:
                by_user[line.user_id.id] = line
                continue

            # Prefer a non-CPE/manual/category row over an automatic CPE row.
            keep = current
            remove = line
            if current.cun_auto_cpe and not line.cun_auto_cpe:
                keep = line
                remove = current
                by_user[line.user_id.id] = line

            if current.required or line.required:
                keep.sudo().write({"required": True})

            remove.sudo().unlink()

    def _cun_sync_auto_approvers_persisted(self):
        """Persist CPE automatic approvers without duplicate users."""
        self.ensure_one()

        # First normalize any duplicates that may already exist from a previous
        # failed draft or category/manual configuration.
        self._cun_deduplicate_approvers()

        desired_specs = self._cun_get_auto_approver_specs()
        desired_user_ids = {spec["user"].id for spec in desired_specs}

        # Remove obsolete automatic lines only.
        obsolete_auto = self.approver_ids.filtered(
            lambda line: line.cun_auto_cpe
            and line.user_id.id not in desired_user_ids
        )
        obsolete_auto.sudo().unlink()

        # Refresh because unlink changed the one2many.
        existing_by_user = {
            line.user_id.id: line
            for line in self.approver_ids
            if line.user_id
        }

        Approver = self.env["approval.approver"].sudo()

        for spec in desired_specs:
            existing = existing_by_user.get(spec["user"].id)
            if existing:
                vals = {"required": True}
                # Keep manual/category lines as manual; only update origin data
                # on rows that are already CPE automatic.
                if existing.cun_auto_cpe:
                    vals.update(
                        {
                            "cun_auto_role": spec["role"],
                            "cun_technical_department_id": (
                                spec["department"].id
                                if spec["department"]
                                else False
                            ),
                        }
                    )
                existing.sudo().write(vals)
                continue

            created = Approver.create(
                {
                    "request_id": self.id,
                    "user_id": spec["user"].id,
                    "required": True,
                    "status": "new",
                    "cun_auto_cpe": True,
                    "cun_auto_role": spec["role"],
                    "cun_technical_department_id": (
                        spec["department"].id
                        if spec["department"]
                        else False
                    ),
                }
            )
            existing_by_user[spec["user"].id] = created

        self._cun_deduplicate_approvers()

    def _cun_enforce_integral_single_approver(self):
        """Keep exactly one required approver for an integral CPE."""
        self.ensure_one()
        integral_user = self._cun_get_integral_flow_user()
        if not integral_user:
            return False

        other_lines = self.approver_ids.filtered(
            lambda line: line.user_id != integral_user
        )
        if other_lines:
            other_lines.sudo().unlink()

        integral_line = self.approver_ids.filtered(
            lambda line: line.user_id == integral_user
        )[:1]
        employee = self._cun_get_requester_employee()
        values = {
            "required": True,
            "status": "pending",
            "cun_auto_cpe": True,
            "cun_auto_role": "integral",
            "cun_technical_department_id": (
                employee.department_id.id
                if employee and employee.department_id
                else False
            ),
        }
        if integral_line:
            integral_line.sudo().write(values)
        else:
            self.env["approval.approver"].sudo().create(
                {
                    "request_id": self.id,
                    "user_id": integral_user.id,
                    **values,
                }
            )

        self._cun_deduplicate_approvers()
        return True

    # ------------------------------------------------------------------
    # Validación CPE
    # ------------------------------------------------------------------
    # `cun_goods` / `cun_services` are legacy fields retained for historical
    # requisitions. Since v138 they are not shown and do not participate in
    # validation or routing.

    def _cun_validate_cpe(self):
        self.ensure_one()
        errors = []

        if not self.cun_request_date:
            errors.append(_("no fue posible determinar la Fecha de creación"))
        if not self.cun_site_id and not self.cun_site:
            # Existing historical requisitions keep their legacy text value.
            # New requests use cun_site_id because the legacy field is hidden.
            errors.append(_("seleccionar una Ubicación de trabajo activa"))
        if is_html_empty(self.reason or ""):
            errors.append(_("registrar la Justificación"))
        if not self.product_line_ids:
            errors.append(_("agregar al menos una línea de producto o servicio"))
        else:
            for index, line in enumerate(self.product_line_ids, start=1):
                if not line.product_id:
                    errors.append(
                        _("Línea %s: seleccionar un Producto/Servicio habilitado para Compras")
                        % index
                    )
                elif not line.product_id.purchase_ok:
                    errors.append(
                        _(
                            "Línea %(line)s: el producto %(product)s no está habilitado "
                            "para Compras en Odoo"
                        )
                        % {
                            "line": index,
                            "product": line.product_id.display_name,
                        }
                    )
                if line.cun_approved_budget_vat <= 0:
                    product_name = line.product_id.display_name or line.description or _("línea %s") % index
                    errors.append(
                        _(
                            "registrar el Presupuesto aprobado incluido IVA en %(product)s "
                            "con un valor mayor que cero"
                        )
                        % {"product": product_name}
                    )

        employee = self._cun_get_requester_employee()
        if employee and self.company_id and employee.company_id != self.company_id:
            errors.append(_(
                "el empleado solicitante pertenece a otra empresa"
            ))
        integral_user = self._cun_get_integral_flow_user()
        if not integral_user:
            if not employee:
                errors.append(_("el solicitante debe tener un empleado Odoo asociado"))
            elif not employee.parent_id:
                errors.append(_("el empleado solicitante debe tener Jefe inmediato"))
            elif not employee.parent_id.user_id:
                errors.append(_("el Jefe inmediato debe tener usuario interno Odoo"))

            vice_department = (
                (self._cun_find_vicerrectory(employee) if employee else False)
                or self.cun_vicerrectory_department_id
            )
            if employee and not vice_department:
                errors.append(_("no fue posible identificar la Vicerrectoría del solicitante"))
            elif vice_department and not vice_department.manager_id:
                errors.append(
                    _("la Vicerrectoría %s debe tener Gerente")
                    % vice_department.display_name
                )
            elif (
                vice_department
                and vice_department.manager_id
                and not vice_department.manager_id.user_id
            ):
                errors.append(
                    _("el Vicerrector(a) %s debe tener usuario interno Odoo")
                    % vice_department.manager_id.display_name
                )

        if self.cun_requires_technical_validation:
            if not (
                self.cun_technical_marketing
                or self.cun_technical_technology
                or self.cun_technical_infrastructure
            ):
                errors.append(
                    _(
                        "indicar al menos una validación técnica realizada: "
                        "Mercadeo, Tecnología o Infraestructura"
                    )
                )
            if not (
                (self.cun_technical_validation_justification or "").strip()
                or self.cun_technical_validation_support
            ):
                errors.append(
                    _(
                        "adjuntar un soporte o registrar una justificación / "
                        "resultado de la validación técnica"
                    )
                )

        for index, line in enumerate(self.product_line_ids, start=1):
            prefix = _("Línea %s") % index

            # Since v19.52 every CUN requisition line must reference a product
            # explicitly enabled for Purchases. This prevents the process from
            # reaching quotation/adjudication with a non-purchasable item.
            if not (line.description or "").strip():
                errors.append(_("%s: informar la descripción del bien/servicio") % prefix)
            if not line.product_uom_id:
                errors.append(_("%s: seleccionar la unidad de compra") % prefix)
            if not line.quantity or line.quantity <= 0:
                errors.append(_("%s: cantidad debe ser mayor a cero") % prefix)


        if errors:
            raise ValidationError(
                _("Complete la información del CPE-FO02:\n- %s")
                % "\n- ".join(errors)
            )

    @api.model
    def action_cun_open_my_purchase_requisitions(self):
        """Single Purchase work queue for CUN requisitions.

        Purchase managers see all CPE requisitions. Other users only see
        requisitions they created, must approve, or have been assigned to quote.
        """
        category = self.env.ref(CPE_CATEGORY_XMLID)
        user = self.env.user

        purchase_operator_group = user.has_group(
            "cun_erp_provider_management.group_cun_purchase_operator"
        ) or user.has_group(
            "cun_erp_provider_management.group_cun_integral_flow_manager"
        )

        if user.has_group("purchase.group_purchase_manager") or user.has_group("base.group_system"):
            domain = [("category_id", "=", category.id)]
        else:
            role_terms = [
                ("request_owner_id", "=", user.id),
                ("approver_ids.user_id", "=", user.id),
                ("cun_quoting_user_id", "=", user.id),
                ("cun_adjudication_validator_user_id", "=", user.id),
            ]

            # Exceptional provider-approval shortcut: only users with the
            # explicit Provider Approver role can receive a CPE in their
            # purchase work queue, and only while that CPE is waiting for a
            # provider application that actually requires review. This does
            # not grant provider ACLs to requesters or other purchase roles.
            if user.has_group(
                "cun_erp_provider_management.group_cun_erp_provider_approver"
            ):
                applications = self.env["cun.erp.provider.application"].sudo().search([
                    ("cun_adjudication_request_id.category_id", "=", category.id),
                    ("cun_adjudication_request_id.cun_procurement_state", "=", "waiting_provider_registration"),
                    ("state", "in", ["sent", "under_review", "sync_error"]),
                ])
                provider_request_ids = applications.mapped(
                    "cun_adjudication_request_id"
                ).ids
                if provider_request_ids:
                    role_terms.append(("id", "in", provider_request_ids))

            if purchase_operator_group:
                role_terms.append((
                    "cun_procurement_state",
                    "in",
                    [
                        "quotation_management",
                        "proposal_evaluation",
                        "ready_for_rfq",
                        "rfq_created",
                        "purchase_order",
                        "receipt_partial",
                        "receipt_completed",
                    ],
                ))

            if user.has_group(
                "cun_erp_provider_management.group_cun_accounting_flow_user"
            ):
                role_terms.append((
                    "cun_procurement_state",
                    "in",
                    [
                        "purchase_order",
                        "receipt_partial",
                        "receipt_completed",
                        "vendor_bill_draft",
                        "vendor_bill_posted",
                        "payment_in_process",
                        "payment_partial",
                        "paid",
                    ],
                ))

            domain = [("category_id", "=", category.id)]
            if len(role_terms) > 1:
                domain += ["|"] * (len(role_terms) - 1)
            domain += role_terms

        list_view = self.env.ref(
            "cun_erp_provider_management.cun_purchase_requisition_view_list"
        )
        search_view = self.env.ref(
            "cun_erp_provider_management.cun_purchase_requisition_view_search"
        )

        return {
            "type": "ir.actions.act_window",
            "name": _("Requisiciones de compras"),
            "res_model": "approval.request",
            "view_mode": "list,form,activity",
            "views": [
                (list_view.id, "list"),
                (False, "form"),
                (False, "activity"),
            ],
            "search_view_id": search_view.id,
            "domain": domain,
            "context": {
                "default_category_id": category.id,
                "default_request_owner_id": user.id,
                # v146: one common entry queue for multi-role users. The computed
                # "Requiere mi acción" state already combines approvals, quoting,
                # adjudication, provider onboarding and accounting milestones.
                # Role-specific filters remain available manually in the search view.
                # La bandeja de requisiciones CUN SIEMPRE se abre con
                # "Requiere mi acción" activo para todos los usuarios.
                # La unificación de roles no debe modificar este valor:
                # los usuarios pueden quitarlo manualmente para consultar
                # el resto de las requisiciones que sus permisos permitan.
                "search_default_cun_requires_my_action": 1,
                "search_default_cun_accounting_pending": 0,
            },
        }

    @api.model
    def action_cun_open_my_purchase_requisition_approvals(self):
        """Open CPE requisitions where the current user is an approver.

        This is only a Purchase navigation alias to the same approval.request
        records used by the standard Approvals application.
        """
        category = self.env.ref(CPE_CATEGORY_XMLID)
        return {
            "type": "ir.actions.act_window",
            "name": _("Aprobaciones de requisiciones"),
            "res_model": "approval.request",
            "view_mode": "list,kanban,form,activity",
            "domain": [
                ("category_id", "=", category.id),
                ("approver_ids.user_id", "=", self.env.user.id),
            ],
            "context": {},
        }

    def _cun_get_active_quoting_users(self):
        """Return eligible quoting users, including implied roles (Odoo 19)."""
        group = self.env.ref(
            "cun_erp_provider_management.group_cun_requisition_quoting_user",
            raise_if_not_found=False,
        )
        if not group:
            return self.env["res.users"]

        return self.env["res.users"].sudo().search(
            [
                ("active", "=", True),
                ("share", "=", False),
                ("all_group_ids", "in", group.id),
            ],
            order="id",
        )

    def _cun_pick_round_robin_quoting_user(self):
        self.ensure_one()
        users = self._cun_get_active_quoting_users()
        if not users:
            return self.env["res.users"]

        sequence_value = (
            self.env["ir.sequence"]
            .sudo()
            .next_by_code("cun.erp.requisition.quoting.round_robin")
        )
        try:
            turn = int(sequence_value or "1")
        except (TypeError, ValueError):
            turn = 1

        return users[(max(turn, 1) - 1) % len(users)]

    def _cun_schedule_quoting_activity(self, user):
        self.ensure_one()
        self._cun_schedule_flow_activity(
            "manage_quotation",
            user,
            _("Gestionar cotización de requisición"),
            _(
                "La requisición %s fue aprobada y asignada para iniciar "
                "la gestión de cotización."
            )
            % self.name,
        )

    def _cun_notify_quoting_assignment(self, user):
        self.ensure_one()

        self.message_post(
            body=Markup(
                "<p><strong>Requisición asignada a Cotizador CUN.</strong></p>"
                "<p><strong>Cotizador:</strong> {}<br/>"
                "<strong>Estado de compras:</strong> Gestión de cotización.</p>"
            ).format(
                escape(user.display_name or "")
            ),
            partner_ids=[user.partner_id.id],
            message_type="notification",
            subtype_xmlid="mail.mt_note",
        )

        template = self.env.ref(
            "cun_erp_provider_management.mail_template_cun_requisition_quoting_assignment",
            raise_if_not_found=False,
        )
        if template and user.email:
            try:
                template.sudo().send_mail(self.id, force_send=False)
            except Exception as exc:
                # Mail failure must never roll back the approved requisition.
                self.message_post(
                    body=_(
                        "La requisición fue asignada correctamente, pero no fue "
                        "posible generar el correo al Cotizador. Error: %s"
                    )
                    % str(exc),
                    subtype_xmlid="mail.mt_note",
                )

    def _cun_notify_missing_quoting_user(self):
        self.ensure_one()
        managers_group = self.env.ref(
            "purchase.group_purchase_manager",
            raise_if_not_found=False,
        )
        managers = (
            managers_group.user_ids.filtered(lambda user: user.active and not user.share)
            if managers_group
            else self.env["res.users"]
        )

        partner_ids = managers.mapped("partner_id").ids
        self.message_post(
            body=Markup(
                "<p><strong>Requisición aprobada pendiente de Cotizador.</strong></p>"
                "<p>No existen usuarios activos con el rol "
                "<strong>Cotizador CUN</strong>. Asigne el rol y utilice "
                "<strong>Reintentar asignación</strong>.</p>"
            ),
            partner_ids=partner_ids,
            message_type="notification",
            subtype_xmlid="mail.mt_note",
        )

        for manager in managers:
            self._cun_schedule_flow_activity(
                "assign_quoting",
                manager,
                _("Asignar Cotizador CUN"),
                _(
                    "La requisición %s está aprobada, pero no existe "
                    "Cotizador CUN activo para asignarla."
                )
                % self.name,
            )

    def _cun_start_procurement_after_approval(self):
        """Start the post-approval procurement stage idempotently."""
        for request in self:
            if not request.cun_is_cpe_request or request.request_status != "approved":
                continue

            # Never rotate/reassign a request that already has an owner.
            if request.cun_quoting_user_id:
                if request.cun_procurement_state != "quotation_management":
                    request.with_context(
                        cun_skip_procurement_transition=True
                    ).sudo().write(
                        {"cun_procurement_state": "quotation_management"}
                    )
                continue

            integral_user = request._cun_get_integral_flow_user()
            quoting_user = integral_user or request._cun_pick_round_robin_quoting_user()
            if not quoting_user:
                first_time = request.cun_procurement_state != "waiting_assignment"
                request.with_context(
                    cun_skip_procurement_transition=True
                ).sudo().write(
                    {
                        "cun_procurement_state": "waiting_assignment",
                        "cun_quoting_assigned_at": False,
                    }
                )
                if first_time:
                    request._cun_notify_missing_quoting_user()
                continue

            procurement_values = {
                "cun_quoting_user_id": quoting_user.id,
                "cun_quoting_assigned_at": fields.Datetime.now(),
                "cun_procurement_state": "quotation_management",
            }
            if integral_user:
                procurement_values["cun_adjudication_validator_user_id"] = integral_user.id

            request.with_context(
                cun_skip_procurement_transition=True
            ).sudo().write(procurement_values)
            request._cun_complete_flow_activities(
                "assign_quoting",
                feedback=_(
                    "Actividad completada automáticamente: se asignó el Cotizador CUN %s."
                )
                % quoting_user.display_name,
            )
            request._cun_schedule_quoting_activity(quoting_user)
            request._cun_notify_quoting_assignment(quoting_user)

    def action_cun_retry_quoting_assignment(self):
        self.ensure_one()
        if not self.env.user.has_group("purchase.group_purchase_manager"):
            raise UserError(
                _("Solo un Administrador de Compras puede reintentar la asignación.")
            )
        if not self.cun_is_cpe_request or self.request_status != "approved":
            raise UserError(_("La requisición debe estar aprobada."))
        if self.cun_quoting_user_id:
            raise UserError(_("La requisición ya tiene un Cotizador asignado."))

        self._cun_start_procurement_after_approval()
        if not self.cun_quoting_user_id:
            raise UserError(
                _("No existen usuarios activos con el rol Cotizador CUN.")
            )
        return True

    def copy(self, default=None):
        """Extend the *native* Duplicate action only for CUN requisitions.

        Odoo does not duplicate One2many records by default.  For our CUN
        category we explicitly provide new product lines to the standard ORM
        copy(), preserving their business description, quantities, budget and
        cost center.  Every other Approval category retains native behavior.

        Do not copy supplier selections, adjudication prices, invitations,
        purchase orders, contracts, activities or historical approvals: those
        belong to the original procurement and must start from scratch.
        """
        self.ensure_one()
        if not self.cun_is_cpe_request:
            return super().copy(default=default)

        copy_defaults = dict(default or {})
        if "product_line_ids" not in copy_defaults:
            copy_defaults["product_line_ids"] = [
                Command.create({
                    "product_id": line.product_id.id or False,
                    "description": line.description or False,
                    "product_uom_id": line.product_uom_id.id or False,
                    "quantity": line.quantity,
                    "cun_approved_budget_vat": line.cun_approved_budget_vat,
                    "cun_cost_center_id": line.cun_cost_center_id.id or False,
                })
                for line in self.product_line_ids
            ]
        # The HTML justification is the Description tab in the CUN form.
        copy_defaults.setdefault("reason", self.reason or False)
        return super().copy(default=copy_defaults)

    @api.model_create_multi
    def create(self, vals_list):
        WorkLocation = self.env["hr.work.location"]
        for vals in vals_list:
            site_id = vals.get("cun_site_id")
            if site_id and not vals.get("cun_site"):
                site = WorkLocation.browse(site_id).exists()
                if site:
                    vals["cun_site"] = site.display_name
        records = super().create(vals_list)
        for request in records.filtered("cun_is_cpe_request"):
            # The request already exists in DB here: it is safe to create real
            # approval.approver rows. This is intentionally NOT done in onchange.
            request.with_context(cun_skip_draft_approver_sync=True)._cun_prefill_from_employee()
            request._cun_sync_auto_approvers_persisted()
        return records

    def write(self, vals):
        """Keep CPE approvers synchronized and detect standard approval completion."""
        vals = dict(vals)
        if "cun_requester_employee_id" in vals:
            target_id = vals.get("cun_requester_employee_id") or False
            for request in self.filtered("cun_is_cpe_request"):
                if (request.request_status != "new"
                        and (request.cun_requester_employee_id.id or False) != target_id):
                    raise UserError(_(
                        "El solicitante solo puede modificarse mientras la "
                        "requisición esté en borrador."
                    ))
        if "cun_site_id" in vals and "cun_site" not in vals:
            site = self.env["hr.work.location"].browse(vals.get("cun_site_id")).exists()
            vals["cun_site"] = site.display_name if site else False
        previous_status = {
            request.id: request.request_status
            for request in self
            if request.id
        }

        result = super().write(vals)

        if not self.env.context.get("cun_skip_draft_approver_sync"):
            relevant_fields = {
                "request_owner_id",
                "cun_requester_employee_id",
                "category_id",
            }
            if relevant_fields & set(vals):
                for request in self.filtered(
                    lambda rec: rec.cun_is_cpe_request
                    and rec.request_status == "new"
                ):
                    if {"request_owner_id", "cun_requester_employee_id", "category_id"} & set(vals):
                        request.with_context(
                            cun_skip_draft_approver_sync=True
                        )._cun_prefill_from_employee(
                            force_location="cun_requester_employee_id" in vals,
                        )
                    request._cun_sync_auto_approvers_persisted()

        # Secondary hook: some standard flows write request_status directly.
        if (
            not self.env.context.get("cun_skip_procurement_transition")
            and "request_status" in vals
        ):
            for request in self.filtered("cun_is_cpe_request"):
                if (
                    previous_status.get(request.id) != "approved"
                    and request.request_status == "approved"
                ):
                    request._cun_start_procurement_after_approval()

        return result

    # ------------------------------------------------------------------
    # Correos de aprobación inicial CUN
    # ------------------------------------------------------------------
    def _cun_approval_email_user(self):
        self.ensure_one()
        user_id = self.env.context.get("cun_approval_recipient_id")
        return self.env["res.users"].sudo().browse(user_id).exists() if user_id else self.env["res.users"]

    def _cun_approval_email_recipient_name(self):
        user = self._cun_approval_email_user()
        return user.display_name if user else "Aprobador CUN"

    def _cun_approval_email_recipient_email(self):
        user = self._cun_approval_email_user()
        return user.email or "" if user else ""

    def _cun_approval_email_role_label(self):
        self.ensure_one()
        return self.env.context.get("cun_approval_role_label") or _("Aprobador de requisición")

    def _cun_backend_request_url(self):
        self.ensure_one()
        return CunUrlService(self.env).internal_url(
            "/odoo/approval.request/%s" % self.id
        )

    def _cun_initial_approval_role_label(self, approver):
        role_map = {
            "manager": _("Jefe inmediato"),
            "technical": _("Validación técnica"),
            "vicerrector": _("Vicerrector(a)"),
            "integral": _("Gestor integral CUN"),
        }
        return role_map.get(approver.cun_auto_role) or _("Aprobador adicional")

    def _cun_initial_approval_chatter_card(self, approver, status="sent", error=None):
        self.ensure_one()
        user = approver.user_id
        role = self._cun_initial_approval_role_label(approver)
        state_color = "#198754" if status == "sent" else "#dc3545"
        state_text = _("Correo enviado/encolado correctamente") if status == "sent" else _("Error al generar el correo")
        error_html = Markup("")
        if error:
            error_html = Markup("<p style='color:#dc3545;'><strong>Error:</strong> {}</p>").format(escape(str(error)))
        return Markup(
            "<div style='font-family:Arial,sans-serif;border:1px solid #dfe6ea;border-radius:8px;overflow:hidden;max-width:680px;'>"
            "<div style='padding:16px 18px;border-bottom:3px solid #17659b;background:#f8fafb;'>"
            "<strong style='color:#17659b;font-size:18px;'>Aprobación inicial requerida</strong>"
            "</div>"
            "<div style='padding:18px;'>"
            "<p>Se notificó la Requisición <strong>{}</strong> para aprobación.</p>"
            "<table style='width:100%;border-collapse:collapse;'>"
            "<tr><td style='padding:5px 0;font-weight:bold;'>Aprobador:</td><td>{}</td></tr>"
            "<tr><td style='padding:5px 0;font-weight:bold;'>Rol:</td><td>{}</td></tr>"
            "<tr><td style='padding:5px 0;font-weight:bold;'>Correo:</td><td>{}</td></tr>"
            "<tr><td style='padding:5px 0;font-weight:bold;'>Estado:</td><td style='color:{};font-weight:bold;'>{}</td></tr>"
            "</table>{}"
            "</div>"
            "<div style='background:#f1f5f7;padding:12px;text-align:center;font-size:12px;color:#607d8b;'>"
            "Este correo fue generado automáticamente por el Centro de Asistencia CUN."
            "</div></div>"
        ).format(
            escape(self.name or ""),
            escape(user.display_name or ""),
            escape(role),
            escape(user.email or _("Sin correo configurado")),
            escape(state_color),
            escape(state_text),
            error_html,
        )

    def _cun_notify_initial_approvers(self):
        """Email each pending initial approver without changing Approvals logic."""
        template = self.env.ref(
            "cun_erp_provider_management.mail_template_cun_initial_approval_required",
            raise_if_not_found=False,
        )
        for request in self.filtered("cun_is_cpe_request"):
            pending = request.approver_ids.filtered(
                lambda line: line.status == "pending" and line.required and line.user_id
            )
            seen_users = set()
            for approver in pending:
                user = approver.user_id
                if user.id in seen_users:
                    continue
                seen_users.add(user.id)
                role_label = request._cun_initial_approval_role_label(approver)
                if not user.email:
                    request.message_post(
                        body=request._cun_initial_approval_chatter_card(
                            approver, status="error", error=_("El aprobador no tiene correo configurado.")
                        ),
                        subtype_xmlid="mail.mt_note",
                    )
                    continue
                try:
                    if not template:
                        raise UserError(_("No se encontró la plantilla de aprobación inicial CUN."))
                    template.with_context(
                        cun_approval_recipient_id=user.id,
                        cun_approval_role_label=role_label,
                    ).sudo().send_mail(request.id, force_send=False)
                    request.message_post(
                        body=request._cun_initial_approval_chatter_card(approver),
                        subtype_xmlid="mail.mt_note",
                    )
                except Exception as exc:
                    # A mail problem must never roll back the approval request.
                    request.message_post(
                        body=request._cun_initial_approval_chatter_card(
                            approver, status="error", error=exc
                        ),
                        subtype_xmlid="mail.mt_note",
                    )

    def action_confirm(self):
        cpe_requests = self.filtered("cun_is_cpe_request")
        for request in cpe_requests:
            request._cun_prefill_from_employee()

            # The standard Approval category still requires its native `date`.
            # For CUN requisitions it is an internal compatibility field only:
            # the requester never types it manually.
            if not request.date:
                request.sudo().write(
                    {
                        "date": request.cun_request_date
                        or fields.Datetime.now(),
                    }
                )

            request._cun_validate_cpe()
            request._cun_sync_auto_approvers_persisted()

        # Keep the complete standard Odoo lifecycle.
        result = super().action_confirm()

        # The first successful Submit is the formal filing/radication moment.
        # It is intentionally not replaced on a later resubmission after
        # "Devolver para corrección".
        filing_now = fields.Datetime.now()
        for request in cpe_requests:
            if not request.cun_filing_date:
                request.sudo().write({"cun_filing_date": filing_now})

        # Standard Submit can refresh category approvers. Normalize again using
        # the same single-row-per-user rule and ensure CPE automatic users exist.
        for request in cpe_requests:
            if request._cun_get_integral_flow_user():
                request._cun_enforce_integral_single_approver()
            else:
                request._cun_sync_auto_approvers_persisted()

            # Newly added rows after Submit must be pending to participate in
            # the current standard approval request.
            request.approver_ids.filtered(
                lambda line: (
                    line.cun_auto_cpe
                    and line.status == "new"
                )
            ).sudo().write({"status": "pending"})

            integral_user = request._cun_get_integral_flow_user()
            approval_route_html = (
                Markup(
                    "<p><strong>Modo integral CUN activo.</strong> "
                    "{} es el aprobador único de esta Requisición y podrá "
                    "continuar las etapas posteriores del flujo CUN.</p>"
                ).format(escape(integral_user.display_name or ""))
                if integral_user
                else Markup(
                    "<p>El jefe inmediato y el Vicerrector(a) derivado del "
                    "organigrama quedaron como aprobadores automáticos. La "
                    "validación técnica, cuando aplique, es únicamente "
                    "informativa y no agrega aprobadores al flujo.</p>"
                )
            )
            request.message_post(
                body=Markup(
                    "<p><strong>CPE-FO02 radicado.</strong></p>"
                    "<p><strong>Fecha de creación:</strong> {}<br/>"
                    "<strong>Fecha de radicación:</strong> {}</p>{}"
                ).format(
                    escape(fields.Datetime.to_string(request.cun_request_date)),
                    escape(fields.Datetime.to_string(request.cun_filing_date)),
                    approval_route_html,
                )
            )

            if request.cun_requires_technical_validation:
                validation_labels = []
                if request.cun_technical_marketing:
                    validation_labels.append(_("Mercadeo"))
                if request.cun_technical_technology:
                    validation_labels.append(_("Tecnología"))
                if request.cun_technical_infrastructure:
                    validation_labels.append(_("Infraestructura"))
                request.message_post(
                    body=Markup(
                        "<p><strong>Validación técnica informativa registrada.</strong></p>"
                        "<p><strong>Validaciones realizadas:</strong> {}<br/>"
                        "<strong>Soporte adjunto:</strong> {}<br/>"
                        "<strong>Justificación / resultado:</strong> {}</p>"
                        "<p>Esta información no genera aprobadores ni etapas "
                        "adicionales en el flujo de aprobación.</p>"
                    ).format(
                        escape(", ".join(validation_labels)),
                        escape(_("Sí") if request.cun_technical_validation_support else _("No")),
                        escape(
                            (request.cun_technical_validation_justification or "").strip()
                            or _("Soporte adjunto como evidencia")
                        ),
                    )
                )

        cpe_requests._cun_notify_initial_approvers()

        return result

    def action_cun_integral_approve_request(self):
        """Exceptional supervisory approval for a CPE owned by another user.

        This action exists only for Gestor integral CUN. It does not reassign
        the requester or any configured approver. It marks the still-pending
        approval rows as approved and leaves an explicit chatter trace of who
        exercised the exceptional authority.
        """
        self.ensure_one()
        user = self.env.user

        if not user.has_group(
            "cun_erp_provider_management.group_cun_integral_flow_manager"
        ):
            raise AccessError(
                _("Solo un Gestor integral CUN puede usar esta aprobación excepcional.")
            )
        if not self.cun_is_cpe_request:
            raise UserError(
                _("La aprobación integral solo aplica a Requisiciones de compras CUN.")
            )
        if self.request_status != "pending":
            raise UserError(
                _("La Requisición debe estar pendiente de aprobación.")
            )

        pending_lines = self.approver_ids.filtered(
            lambda line: line.status in ("new", "pending")
        )
        if not pending_lines:
            raise UserError(
                _("La Requisición no tiene aprobaciones pendientes.")
            )

        pending_names = ", ".join(
            pending_lines.mapped("user_id").mapped("display_name")
        ) or _("Sin aprobadores identificados")

        # v150 record rule + ACL grant this write only to the integral role.
        # Do not sudo here: write_uid must preserve the real operator.
        pending_lines.write({"status": "approved"})
        self.invalidate_recordset(["request_status"])

        self.message_post(
            body=Markup(
                "<div style='border-left:4px solid #875A7B;padding:12px 16px;'>"
                "<p><strong>Aprobación excepcional por Gestor integral CUN.</strong></p>"
                "<p><strong>Ejecutada por:</strong> {}<br/>"
                "<strong>Aprobadores pendientes al momento de la intervención:</strong> {}</p>"
                "<p>Las asignaciones originales se conservaron para trazabilidad; "
                "el Gestor integral utilizó la excepción operativa de continuidad.</p>"
                "</div>"
            ).format(
                escape(user.display_name or ""),
                escape(pending_names),
            ),
            subtype_xmlid="mail.mt_note",
        )

        # Normally ApprovalApprover.write triggers this already when the final
        # pending line becomes approved. This second call is intentionally
        # idempotent and protects the exceptional path if the standard module
        # recalculates request_status after the write.
        if self.request_status == "approved":
            self._cun_start_procurement_after_approval()

        return {"type": "ir.actions.client", "tag": "reload"}

    def action_refuse(self):
        """Require a reason for CUN requisitions, keep Odoo Approvals native.

        Other Approval categories use the unmodified standard refuse action.
        The context carries the wizard-validated reason to the same action,
        without bypassing Odoo's native permission/state checks.
        """
        pending_cun = self.filtered(
            lambda req: req.cun_is_cpe_request and req.request_status == "pending"
        )
        reason = (self.env.context.get("cun_cpe_refusal_reason") or "").strip()
        if pending_cun and not reason:
            if len(self) != 1:
                raise UserError(_(
                    "Rechace las requisiciones CUN individualmente para "
                    "registrar el motivo de cada solicitud."
                ))
            return {
                "type": "ir.actions.act_window",
                "name": _("Confirmar rechazo de requisición"),
                "res_model": "cun.approval.refusal.wizard",
                "view_mode": "form",
                "view_id": self.env.ref(
                    "cun_erp_provider_management.cun_approval_refusal_wizard_view_form"
                ).id,
                "target": "new",
                "context": {"default_request_id": self.id},
            }

        result = super().action_refuse()
        if pending_cun:
            pending_cun.invalidate_recordset(["request_status"])
            for request in pending_cun.filtered(lambda req: req.request_status == "refused"):
                requester = request.request_owner_id.partner_id
                request.message_post(
                    body=Markup(
                        "<p><strong>Requisición rechazada.</strong></p>"
                        "<p><strong>Aprobador:</strong> {}<br/>"
                        "<strong>Motivo del rechazo:</strong> {}</p>"
                    ).format(
                        escape(self.env.user.display_name or ""),
                        escape(reason),
                    ),
                    partner_ids=requester.ids if requester else [],
                    message_type="comment",
                    subtype_xmlid="mail.mt_comment",
                )
        return result

    def action_cun_return_for_correction(self):
        self.ensure_one()
        if not self.cun_can_return_for_correction:
            raise UserError(
                _("Usted no tiene una aprobación pendiente para devolver esta solicitud.")
            )

        return {
            "type": "ir.actions.act_window",
            "name": _("Devolver para corrección"),
            "res_model": "cun.approval.correction.wizard",
            "view_mode": "form",
            "view_id": self.env.ref(
                "cun_erp_provider_management.cun_approval_correction_wizard_view_form"
            ).id,
            "target": "new",
            "context": {
                "default_request_id": self.id,
            },
        }

    def _cun_return_for_correction(self, reason):
        self.ensure_one()
        if not self.cun_can_return_for_correction:
            raise UserError(
                _("Usted no tiene una aprobación pendiente para devolver esta solicitud.")
            )

        self.approver_ids.sudo().write({"status": "new"})
        self.sudo().with_context(cun_skip_procurement_transition=True).write(
            {
                "request_status": "new",
                "cun_procurement_state": False,
                "cun_quoting_user_id": False,
                "cun_quoting_assigned_at": False,
            }
        )
        self.message_post(
            body=Markup(
                "<p><strong>Solicitud devuelta para corrección.</strong></p>"
                "<p><strong>Aprobador:</strong> {}<br/>"
                "<strong>Motivo:</strong> {}</p>"
            ).format(
                escape(self.env.user.display_name or ""),
                escape(reason or ""),
            )
        )
        return True


class ApprovalApprover(models.Model):
    _inherit = "approval.approver"

    def write(self, vals):
        """Detect the final standard approval without changing Approvals logic."""
        requests = self.mapped("request_id").filtered("cun_is_cpe_request")
        previous_status = {
            request.id: request.request_status
            for request in requests
            if request.id
        }

        result = super().write(vals)

        for request in requests.exists():
            if (
                previous_status.get(request.id) != "approved"
                and request.request_status == "approved"
            ):
                request._cun_start_procurement_after_approval()

        return result

    cun_auto_cpe = fields.Boolean(
        string="Aprobador automático CPE",
        default=False,
        readonly=True,
        copy=False,
    )
    cun_auto_role = fields.Selection(
        [
            ("manager", "Jefe inmediato"),
            ("technical", "Validación técnica"),
            ("vicerrector", "Vicerrector(a)"),
            ("integral", "Gestor integral CUN"),
        ],
        string="Origen CPE",
        readonly=True,
        copy=False,
    )
    cun_technical_department_id = fields.Many2one(
        "hr.department",
        string="Área técnica CPE",
        readonly=True,
        copy=False,
    )


class ApprovalProductLine(models.Model):
    _inherit = "approval.product.line"

    cun_currency_id = fields.Many2one(
        "res.currency",
        string="Moneda CUN",
        related="approval_request_id.company_id.currency_id",
        readonly=True,
    )
    cun_approved_budget_vat = fields.Monetary(
        string="Presupuesto aprobado incluido IVA",
        currency_field="cun_currency_id",
        default=0.0,
    )
    cun_cost_center_id = fields.Many2one(
        "account.analytic.account",
        string="Centro de costo",
        domain="[('company_id', 'in', [False, company_id])]",
    )

    _CUN_PRODUCT_EDIT_STATES = {
        "quotation_management",
        "quotation_sent",
        "waiting_proposals",
        "proposal_evaluation",
    }

    _CUN_PRODUCT_TRACE_FIELDS = {
        "product_id",
        "description",
        "product_uom_id",
        "quantity",
        "cun_approved_budget_vat",
        "cun_cost_center_id",
    }

    def _cun_check_business_line_edit(self, request):
        if self.env.context.get("cun_product_line_system_write"):
            return True
        if not request or not request.cun_is_cpe_request:
            return True
        if request.request_status == "new":
            return True
        if (
            request.request_status == "approved"
            and request.cun_procurement_state in self._CUN_PRODUCT_EDIT_STATES
            and request.cun_adjudication_state in ("draft", "correction_required")
        ):
            request._cun_check_can_manage_quotation()
            return True
        raise UserError(
            _(
                "Los productos de la Requisición CUN ya no pueden modificarse "
                "porque la adjudicación fue enviada a validación o el proceso avanzó."
            )
        )

    def _cun_validate_purchase_enabled_product(self, request, product):
        """Only purchase-enabled products may enter a CUN requisition."""
        if self.env.context.get("cun_product_line_system_write"):
            return True
        if not request or not request.cun_is_cpe_request or not product:
            return True
        if not product.purchase_ok:
            raise ValidationError(
                _(
                    "El producto %(product)s no está habilitado para Compras en Odoo. "
                    "Active la opción de compra en el maestro de productos o seleccione "
                    "otro Producto/Servicio."
                )
                % {"product": product.display_name}
            )
        return True

    def _cun_validate_positive_budget_on_save(self, request, budget_value, product_name=False):
        """Do not allow a CUN requisition product line to persist without budget."""
        if self.env.context.get("cun_product_line_system_write"):
            return True
        if not request or not request.cun_is_cpe_request:
            return True
        try:
            budget = float(budget_value or 0.0)
        except (TypeError, ValueError):
            budget = 0.0
        if budget <= 0:
            raise ValidationError(
                _(
                    "El producto %(product)s no puede guardarse sin Presupuesto "
                    "aprobado incluido IVA. Registre un valor mayor que cero."
                )
                % {"product": product_name or _("seleccionado")}
            )
        return True

    def _cun_sync_invitation_snapshot(self):
        """Keep secure quotation links aligned with Cotizador corrections."""
        Snapshot = self.env["cun.requisition.quotation.line"].sudo()
        for line in self:
            request = line.approval_request_id
            if not request or not request.cun_is_cpe_request:
                continue
            # New request lines must appear in every existing invitation, even
            # if the invitation email was already sent. No round is restarted.
            request.cun_quotation_vendor_ids.sudo()._cun_ensure_proposal_lines()
            snapshots = Snapshot.search([("request_line_id", "=", line.id)])
            if snapshots:
                snapshots.with_context(cun_proposal_system_write=True).write(
                    {
                        "description": line.description or line.product_id.display_name or _("Ítem"),
                        "quantity": line.quantity,
                        "uom_id": line.product_uom_id.id,
                    }
                )
            # The PDF did not change, but the requisition lines did. Force the
            # comparison assistant to analyse the current line set again the next
            # time it is opened instead of reusing stale extraction results.
            invitations_with_pdf = request.cun_quotation_vendor_ids.filtered(
                "proposal_pdf_available"
            )
            if invitations_with_pdf:
                invitations_with_pdf.with_context(
                    cun_invitation_system_write=True
                ).sudo().write(
                    {
                        "proposal_extraction_state": "pending",
                        "proposal_extraction_message": False,
                        "proposal_extraction_confidence": 0.0,
                        "proposal_extracted_at": False,
                        "proposal_extracted_version": 0,
                    }
                )

    def _cun_trace_product_change(self, request, title, details):
        if not request or request.request_status != "approved" or not details:
            return
        request.message_post(
            body=Markup(
                "<div style='border-left:4px solid #17659b;padding:10px 14px;'>"
                "<p><strong>{}</strong></p>"
                "<p><strong>Actualizado por:</strong> {}</p>"
                "<ul>{}</ul>"
                "<p>La cotización conserva su flujo actual; el cambio queda registrado para trazabilidad.</p>"
                "</div>"
            ).format(
                escape(title),
                escape(self.env.user.display_name or ""),
                Markup("".join("<li>%s</li>" % escape(item) for item in details)),
            ),
            subtype_xmlid="mail.mt_note",
        )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            request = self.env["approval.request"].browse(vals.get("approval_request_id")).exists()
            if request:
                self._cun_check_business_line_edit(request)
                product = self.env["product.product"].browse(vals.get("product_id")).exists()
                self._cun_validate_purchase_enabled_product(request, product)
                product_name = (
                    product.display_name
                    if product
                    else vals.get("description") or _("seleccionado")
                )
                self._cun_validate_positive_budget_on_save(
                    request,
                    vals.get("cun_approved_budget_vat", 0.0),
                    product_name=product_name,
                )
        records = super().create(vals_list)
        records._cun_sync_invitation_snapshot()
        for line in records:
            request = line.approval_request_id
            if request and request.request_status == "approved":
                line._cun_trace_product_change(
                    request,
                    _("Producto agregado a la cotización CUN"),
                    [
                        _("Producto: %s") % (line.product_id.display_name or line.description or _("Ítem")),
                        _("Cantidad: %s %s") % (line.quantity, line.product_uom_id.display_name or ""),
                        _("Presupuesto incluido IVA: %s") % line.cun_approved_budget_vat,
                    ],
                )
        return records

    def write(self, vals):
        trace = bool(self._CUN_PRODUCT_TRACE_FIELDS & set(vals))
        before = {}
        if trace:
            for line in self:
                request = line.approval_request_id
                self._cun_check_business_line_edit(request)
                target_budget = vals.get(
                    "cun_approved_budget_vat", line.cun_approved_budget_vat
                )
                target_product = line.product_id
                if vals.get("product_id"):
                    target_product = self.env["product.product"].browse(
                        vals["product_id"]
                    ).exists()
                self._cun_validate_purchase_enabled_product(request, target_product)
                self._cun_validate_positive_budget_on_save(
                    request,
                    target_budget,
                    product_name=(
                        target_product.display_name
                        if target_product
                        else vals.get("description") or line.description or _("seleccionado")
                    ),
                )
                before[line.id] = {
                    "product": line.product_id.display_name or "",
                    "description": line.description or "",
                    "uom": line.product_uom_id.display_name or "",
                    "quantity": line.quantity,
                    "budget": line.cun_approved_budget_vat,
                }
        result = super().write(vals)
        if trace:
            self._cun_sync_invitation_snapshot()
            for line in self:
                request = line.approval_request_id
                old = before.get(line.id, {})
                details = []
                current = {
                    "product": line.product_id.display_name or "",
                    "description": line.description or "",
                    "uom": line.product_uom_id.display_name or "",
                    "quantity": line.quantity,
                    "budget": line.cun_approved_budget_vat,
                }
                labels = {
                    "product": _("Producto"),
                    "description": _("Descripción"),
                    "uom": _("Unidad"),
                    "quantity": _("Cantidad"),
                    "budget": _("Presupuesto incluido IVA"),
                }
                for key, old_value in old.items():
                    new_value = current.get(key)
                    if old_value != new_value:
                        details.append(_("%s: %s → %s") % (labels[key], old_value, new_value))
                line._cun_trace_product_change(
                    request, _("Producto corregido en la cotización CUN"), details
                )
        return result

    def unlink(self):
        stored = []
        Snapshot = self.env["cun.requisition.quotation.line"].sudo()
        for line in self:
            request = line.approval_request_id
            self._cun_check_business_line_edit(request)
            stored.append(
                (
                    request,
                    line.product_id.display_name or line.description or _("Ítem"),
                    line.quantity,
                    line.product_uom_id.display_name or "",
                )
            )
            snapshots = Snapshot.search([("request_line_id", "=", line.id)])
            if snapshots:
                snapshots.with_context(cun_proposal_system_write=True).unlink()
            invitations_with_pdf = request.cun_quotation_vendor_ids.filtered(
                "proposal_pdf_available"
            )
            if invitations_with_pdf:
                invitations_with_pdf.with_context(
                    cun_invitation_system_write=True
                ).sudo().write(
                    {
                        "proposal_extraction_state": "pending",
                        "proposal_extraction_message": False,
                        "proposal_extraction_confidence": 0.0,
                        "proposal_extracted_at": False,
                        "proposal_extracted_version": 0,
                    }
                )
        result = super().unlink()
        for request, name, quantity, uom in stored:
            if request.exists() and request.request_status == "approved":
                request.message_post(
                    body=Markup(
                        "<div style='border-left:4px solid #dc3545;padding:10px 14px;'>"
                        "<p><strong>Producto eliminado de la cotización CUN.</strong></p>"
                        "<p><strong>Eliminado por:</strong> {}<br/>"
                        "<strong>Producto:</strong> {}<br/>"
                        "<strong>Cantidad anterior:</strong> {} {}</p>"
                        "<p>La cotización conserva su flujo actual; el cambio queda registrado para trazabilidad.</p>"
                        "</div>"
                    ).format(
                        escape(self.env.user.display_name or ""),
                        escape(name),
                        escape(str(quantity)),
                        escape(uom),
                    ),
                    subtype_xmlid="mail.mt_note",
                )
        return result
