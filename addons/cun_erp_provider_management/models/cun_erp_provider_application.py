import re

from markupsafe import Markup, escape

from odoo import api, fields, models, Command
from odoo.tools import email_normalize
from stdnum.co import nit as co_nit
from odoo.exceptions import UserError, ValidationError
from ..services.url_service import CunUrlService


class CunErpProviderApplication(models.Model):
    _name = "cun.erp.provider.application"
    _description = "CUN Provider Application"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    active = fields.Boolean(
        string="Activo",
        default=True,
        index=True,
    )

    name = fields.Char(
        string="Solicitud",
        required=True,
        readonly=True,
        copy=False,
        default="New",
        tracking=True,
    )
    provider_name = fields.Char(string="Nombre / razón social")
    identification_type_id = fields.Many2one(
        "l10n_latam.identification.type",
        string="Tipo de identificación",
        required=True,
    )
    vat = fields.Char(string="Número de identificación", required=True, index=True)
    is_company = fields.Boolean(string="Persona jurídica", required=True)
    provider_person_type = fields.Selection(
        [
            ("natural", "Persona natural"),
            ("legal", "Persona jurídica"),
        ],
        string="Tipo de persona",
        compute="_compute_provider_person_type",
        inverse="_inverse_provider_person_type",
    )
    email = fields.Char()
    phone = fields.Char()
    street = fields.Char()
    street2 = fields.Char()
    zip = fields.Char()
    country_id = fields.Many2one("res.country", string="País")
    state_id = fields.Many2one("res.country.state", string="Departamento")
    city_id = fields.Many2one("res.city", string="Ciudad")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    approved_partner_id = fields.Many2one(
        "res.partner",
        string="Proveedor Odoo vinculado",
        readonly=True,
        copy=False,
        index=True,
        tracking=True,
        help=(
            "Proveedor estándar de Odoo asociado a esta solicitud aprobada. "
            "La vinculación se conserva para sincronizar ambos registros."
        ),
    )
    cun_adjudication_request_id = fields.Many2one(
        "approval.request",
        string="Requisición origen",
        readonly=True,
        copy=False,
        index=True,
        tracking=True,
        ondelete="set null",
        help=(
            "Requisición CUN que originó este onboarding cuando el solicitante "
            "fue un candidato nuevo adjudicado."
        ),
    )
    cun_adjudication_invitation_id = fields.Many2one(
        "cun.requisition.quotation.vendor",
        string="Candidato adjudicado origen",
        readonly=True,
        copy=False,
        index=True,
        ondelete="set null",
        help=(
            "Registro técnico de cotización que originó este onboarding. "
            "Se conserva para trazabilidad entre cotización y proveedor."
        ),
    )
    economic_sector_id = fields.Many2one(
        "cun.erp.economic.sector", string="Sector económico"
    )
    category_ids = fields.Many2many(
        "res.partner.category",
        "cun_provider_application_category_rel",
        "application_id",
        "category_id",
        string="Subcategorías de proveedor",
        domain=[
            ("cun_is_provider_category", "=", True),
            ("parent_id", "!=", False),
        ],
    )
    document_ids = fields.One2many(
        "cun.erp.provider.document",
        "application_id",
        string="Documentos",
        readonly=True,
    )

    major_contributor = fields.Selection(
        [
            ("yes", "Sí"),
            ("no", "No"),
        ],
        string="Gran contribuyente",
        default="no",
        required=True,
    )
    self_retainer = fields.Selection(
        [
            ("yes", "Sí"),
            ("no", "No"),
        ],
        string="Autorretenedor",
        default="no",
        required=True,
    )
    tax_company_type = fields.Selection(
        [
            ("Común", "Común"),
            ("Régimen de tributación simple", "Régimen de tributación simple"),
            ("Sin ánimo de lucro", "Sin ánimo de lucro"),
        ],
        string="Tipo de empresa",
        default="Común",
        required=True,
    )
    vat_regime = fields.Selection(
        [
            ("Común", "Común"),
            ("Simplificado", "Simplificado"),
            ("Ninguno", "Ninguno"),
        ],
        string="Régimen de IVA",
        default="Común",
        required=True,
    )

    bank_id = fields.Many2one(
        "res.bank",
        string="Entidad bancaria",
        domain=[("cun_is_financial_portal_bank", "=", True), ("active", "=", True)],
    )
    bank_account_number = fields.Char(string="Número de cuenta")
    bank_account_type = fields.Selection(
        [
            ("Ahorros", "Ahorros"),
            ("Corriente", "Corriente"),
        ],
        string="Tipo de cuenta",
    )
    bank_account_name = fields.Char(string="Nombre de la cuenta")

    is_public_registration = fields.Boolean(
        string="Registro público",
        compute="_compute_is_public_registration",
        store=False,
    )

    state = fields.Selection(
        [
            ("draft", "Borrador"),
            ("sent", "Enviada"),
            ("under_review", "En revisión"),
            ("approved", "Aprobada"),
            ("rejected", "Rechazada"),
            ("sync_error", "Error de sincronización"),
        ],
        default="draft",
        required=True,
        tracking=True,
        index=True,
    )
    submitted_at = fields.Datetime(readonly=True)
    submission_email_state = fields.Selection(
        [("pending", "Pendiente"), ("sent", "Enviado"), ("error", "Error")],
        string="Estado correo a aprobadores",
        default="pending",
        readonly=True,
    )
    submission_email_error = fields.Text(
        string="Error correo a aprobadores",
        readonly=True,
    )
    submission_email_sent_at = fields.Datetime(
        string="Correo a aprobadores enviado el",
        readonly=True,
    )
    submission_activity_state = fields.Selection(
        [("pending", "Pendiente"), ("created", "Creada"), ("error", "Error")],
        string="Estado actividad a aprobadores",
        default="pending",
        readonly=True,
    )
    submission_activity_error = fields.Text(
        string="Error actividad a aprobadores",
        readonly=True,
    )
    review_started_at = fields.Datetime(readonly=True)
    rejected_at = fields.Datetime(readonly=True)
    rejected_by_id = fields.Many2one("res.users", readonly=True, tracking=True)
    rejection_reason = fields.Text()
    rejection_email_state = fields.Selection(
        [("pending", "Pendiente"), ("sent", "Enviado"), ("error", "Error")],
        default="pending",
        readonly=True,
    )
    rejection_email_error = fields.Text(readonly=True)
    rejection_email_sent_at = fields.Datetime(readonly=True)

    @api.depends("create_uid")
    def _compute_is_public_registration(self):
        for record in self:
            record.is_public_registration = bool(
                record.create_uid and record.create_uid._is_public()
            )

    @api.depends("is_company")
    def _compute_provider_person_type(self):
        for record in self:
            record.provider_person_type = "legal" if record.is_company else "natural"

    def _inverse_provider_person_type(self):
        for record in self:
            record.is_company = record.provider_person_type == "legal"

    _name_unique = models.Constraint(
        "UNIQUE(name)",
        "The application number must be unique.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        sequence = self.env.ref(
            "cun_erp_provider_management.seq_cun_erp_provider_application"
        )
        for vals in vals_list:
            if vals.get("vat"):
                vals["vat"] = "".join((vals["vat"] or "").split()).upper()
            if vals.get("name", "New") == "New":
                vals["name"] = sequence.next_by_id()
        records = super().create(vals_list)
        records._check_active_duplicate()
        return records

    @api.constrains("identification_type_id", "vat", "country_id", "state")
    def _check_active_duplicate(self):
        active_states = {"draft", "sent", "under_review", "approved", "sync_error"}
        for record in self:
            if not record.identification_type_id or not record.vat or record.state not in active_states:
                continue
            domain = [
                ("id", "!=", record.id),
                ("identification_type_id", "=", record.identification_type_id.id),
                ("vat", "=", record._normalized_vat()),
                ("country_id", "=", record.country_id.id or False),
                ("state", "in", list(active_states)),
            ]
            if self.search_count(domain):
                raise ValidationError(
                    self.env._(
                        "There is already an active provider application with the same identification."
                    )
                )

    def _normalized_vat(self):
        self.ensure_one()
        return "".join((self.vat or "").split()).upper()

    def _identification_document_code(self):
        self.ensure_one()
        identification_type = self.identification_type_id
        if not identification_type:
            return False

        if "l10n_co_document_code" in identification_type._fields:
            code = identification_type.l10n_co_document_code
            if code:
                return code

        # Fallback defensivo por nombre, sin crear campos ni depender del idioma.
        name = (identification_type.name or "").strip().lower()
        if name == "nit":
            return "rut"
        if "cédula de ciudadanía" in name or "cedula de ciudadania" in name:
            return "national_citizen_id"
        return False

    def _normalize_colombian_nit(self):
        self.ensure_one()
        raw_vat = (self.vat or "").strip()
        compact_input = re.sub(r"[.\s]", "", raw_vat)

        # CUN: el DV es obligatorio. No se calcula ni se completa por el usuario.
        # El valor debe corresponder al NIT informado en el RUT.
        if not re.fullmatch(r"[0-9]{9,10}-[0-9]", compact_input):
            raise ValidationError(
                self.env._(
                    "El NIT debe tener 9 o 10 cifras antes del guion y "
                    "un dígito de verificación después. Ejemplo: 213123432-1."
                )
            )

        base_number, check_digit = compact_input.split("-", 1)
        candidate = f"{base_number}{check_digit}"
        if not co_nit.is_valid(candidate):
            raise ValidationError(
                self.env._(
                    "El dígito de verificación del NIT no es válido. "
                    "Revise el NIT exactamente como aparece en el RUT."
                )
            )

        compact_nit = co_nit.compact(candidate)
        return f"{compact_nit[:-1]}-{compact_nit[-1]}"

    @api.model
    def cun_normalize_colombian_nit_with_dv(self, vat):
        """Validate/canonicalize a Colombian NIT with mandatory DV.

        Used by the public provider form and by external quotation candidates,
        so both entry points enforce the same identity rule.
        """
        virtual = self.new(
            {
                "vat": vat,
                "provider_name": "Validación NIT",
                "email": "validacion-nit@invalid.local",
            }
        )
        return virtual._normalize_colombian_nit()

    def _normalize_colombian_citizen_id(self):
        self.ensure_one()
        compact_vat = re.sub(r"[.\s]", "", (self.vat or "").strip())
        if not re.fullmatch(r"[1-9][0-9]*", compact_vat):
            raise ValidationError(
                self.env._(
                    "La Cédula de ciudadanía debe contener únicamente números "
                    "y no puede iniciar en cero."
                )
            )
        return compact_vat

    def _validate_identification_rules(self, normalize=False):
        """Valida antes de Enviar/Aprobar las reglas del Portal CUN.

        - NIT -> Persona jurídica.
        - NIT -> formato + dígito de verificación compatible con Odoo Colombia.
        - CC  -> formato numérico del contrato actual del Portal.
        """
        for record in self:
            if not record.identification_type_id or not record.vat:
                continue

            document_code = record._identification_document_code()
            normalized_vat = record.vat

            if document_code == "rut":
                if not record.is_company:
                    raise ValidationError(
                        self.env._(
                            "El tipo de identificación NIT corresponde a "
                            "Persona jurídica. Cambie el tipo de persona o "
                            "seleccione Cédula de ciudadanía."
                        )
                    )
                normalized_vat = record._normalize_colombian_nit()

            elif document_code == "national_citizen_id":
                normalized_vat = record._normalize_colombian_citizen_id()

            if normalize and normalized_vat != record.vat:
                record.write({"vat": normalized_vat})

        return True

    @api.model
    def cun_public_validate_identification(
        self,
        identification_type_id,
        vat,
        is_company,
        company_id,
        country_id=False,
    ):
        """Validate public identification without creating database records.

        The public wizard keeps its in-progress data only in the HTTP session.
        A `cun.erp.provider.application` is created only on the final submit.
        """
        identification_type = self.env[
            "l10n_latam.identification.type"
        ].browse(int(identification_type_id)).exists()
        company = self.env["res.company"].browse(int(company_id)).exists()
        country = (
            self.env["res.country"].browse(int(country_id)).exists()
            if country_id
            else self.env["res.country"]
        )

        if not identification_type:
            raise ValidationError(
                self.env._("El tipo de identificación no es válido.")
            )
        if not company:
            raise ValidationError(
                self.env._("La compañía CUN no está disponible.")
            )
        if not vat:
            raise ValidationError(
                self.env._("Ingrese el número de identificación.")
            )

        virtual = self.new(
            {
                "identification_type_id": identification_type.id,
                "vat": vat,
                "is_company": bool(is_company),
                "company_id": company.id,
                "country_id": country.id or False,
                # required=True fields are supplied only to build a virtual
                # record; nothing is written to PostgreSQL.
                "provider_name": "Validación pública",
                "email": "validacion-publica@invalid.local",
                "economic_sector_id": self.env[
                    "cun.erp.economic.sector"
                ].search([], limit=1).id,
            }
        )
        virtual._validate_identification_rules(normalize=False)

        document_code = virtual._identification_document_code()
        if document_code == "rut":
            normalized_vat = virtual._normalize_colombian_nit()
        elif document_code == "national_citizen_id":
            normalized_vat = virtual._normalize_colombian_citizen_id()
        else:
            normalized_vat = virtual._normalized_vat()

        Partner = self.env["res.partner"].sudo().with_context(active_test=False)
        approved_partner = Partner.search(
            [
                ("vat", "=", normalized_vat),
                ("supplier_rank", ">", 0),
            ],
            limit=1,
        )
        if approved_partner:
            return {
                "status": "approved",
                "partner_id": approved_partner.id,
                "normalized_vat": normalized_vat,
                "identification_type_id": identification_type.id,
                "country_id": country.id or False,
            }

        applications = self.sudo().with_context(active_test=False).search(
            [
                ("identification_type_id", "=", identification_type.id),
                ("vat", "=", normalized_vat),
                ("country_id", "=", country.id or False),
            ],
            order="create_date desc, id desc",
        )

        approved_application = applications.filtered(
            lambda application: application.state == "approved"
        )[:1]
        if approved_application:
            return {
                "status": "approved",
                "application_id": approved_application.id,
                "application_name": approved_application.name,
                "normalized_vat": normalized_vat,
                "identification_type_id": identification_type.id,
                "country_id": country.id or False,
            }

        in_process = applications.filtered(
            lambda application: application.active
            and application.state in {"sent", "under_review", "sync_error"}
        )[:1]
        if in_process:
            return {
                "status": "in_process",
                "application_id": in_process.id,
                "application_name": in_process.name,
                "application_state": in_process.state,
                "normalized_vat": normalized_vat,
                "identification_type_id": identification_type.id,
                "country_id": country.id or False,
            }

        internal_draft = applications.filtered(
            lambda application: application.active
            and application.state == "draft"
            and not application.is_public_registration
        )[:1]
        if internal_draft:
            return {
                "status": "internal_draft",
                "application_id": internal_draft.id,
                "application_name": internal_draft.name,
                "normalized_vat": normalized_vat,
                "identification_type_id": identification_type.id,
                "country_id": country.id or False,
            }

        return {
            "status": "available",
            "normalized_vat": normalized_vat,
            "identification_type_id": identification_type.id,
            "country_id": country.id or False,
        }

    def _cun_basic_sync_snapshot(self):
        self.ensure_one()
        return {
            "provider_name": self.provider_name or "",
            "email": self.email or "",
            "phone": self.phone or "",
            "street": self.street or "",
            "street2": self.street2 or "",
            "zip": self.zip or "",
            "country_id": (
                self.country_id.id or False,
                self.country_id.display_name or "",
            ),
            "state_id": (
                self.state_id.id or False,
                self.state_id.display_name or "",
            ),
            "city_id": (
                self.city_id.id or False,
                self.city_id.display_name or "",
            ),
            "economic_sector_id": (
                self.economic_sector_id.id or False,
                self.economic_sector_id.display_name or "",
            ),
        }

    def _cun_sync_display_value(self, value):
        if isinstance(value, tuple):
            return value[1] or "—"
        return value if value not in (False, None, "") else "—"

    def _cun_post_basic_sync_trace(self, partner, before, after, origin):
        self.ensure_one()
        labels = {
            "provider_name": "Nombre / razón social",
            "email": "Correo electrónico",
            "phone": "Teléfono",
            "street": "Dirección",
            "street2": "Complemento de dirección",
            "zip": "Código postal",
            "country_id": "País",
            "state_id": "Departamento",
            "city_id": "Ciudad",
            "economic_sector_id": "Sector económico CUN",
        }
        changes = []
        for field_name, label in labels.items():
            if before.get(field_name) == after.get(field_name):
                continue
            changes.append(
                (
                    label,
                    self._cun_sync_display_value(before.get(field_name)),
                    self._cun_sync_display_value(after.get(field_name)),
                )
            )

        if not changes:
            return

        items = Markup("").join(
            Markup("<li><strong>{}</strong>: {} &rarr; {}</li>").format(
                escape(label),
                escape(str(old)),
                escape(str(new)),
            )
            for label, old, new in changes
        )

        self.message_post(
            body=Markup(
                "<p><strong>Sincronización de datos del proveedor</strong></p>"
                "<ul>{}</ul>"
                "<p><small>Origen: {}</small></p>"
                "<p><small>Proveedor Odoo: {}</small></p>"
            ).format(
                items,
                escape(origin),
                escape(partner.display_name or ""),
            )
        )

        partner.message_post(
            body=Markup(
                "<p><strong>Datos sincronizados desde Proveedores CUN</strong></p>"
                "<ul>{}</ul>"
                "<p><small>Solicitud: {}</small></p>"
                "<p><small>Origen: {}</small></p>"
            ).format(
                items,
                escape(self.name or ""),
                escape(origin),
            )
        )

    def _cun_get_or_link_approved_partner(self):
        self.ensure_one()
        partner = self.approved_partner_id.sudo()
        if partner:
            return partner

        partner = self._find_partner_by_vat()
        if partner:
            super(CunErpProviderApplication, self.with_context(
                cun_skip_partner_sync=True
            )).write({"approved_partner_id": partner.id})
        return partner

    def _cun_sync_partner_basic_data(self, before=False, origin=False):
        self.ensure_one()
        if self.state != "approved":
            return False

        partner = self._cun_get_or_link_approved_partner()
        if not partner:
            raise UserError(
                self.env._(
                    "La solicitud está aprobada pero no se encontró el Proveedor "
                    "Odoo asociado por NIT/documento. Use 'Sincronizar con "
                    "proveedor Odoo' después de verificar la identidad."
                )
            )

        before = before or self._cun_basic_sync_snapshot()

        values = {
            "name": self.provider_name,
            "email": self.email,
            "phone": self.phone,
            "street": self.street,
            "street2": self.street2,
            "zip": self.zip,
            "country_id": self.country_id.id or False,
            "state_id": self.state_id.id or False,
            "cun_economic_sector_id": self.economic_sector_id.id or False,
            "cun_financial_portal_source_data": self._get_partner_source_snapshot(),
        }
        if "city_id" in partner._fields:
            values["city_id"] = self.city_id.id or False
        if "city" in partner._fields:
            values["city"] = self.city_id.name if self.city_id else False

        partner.with_context(
            cun_sync_from_provider_application=True
        ).sudo().write(values)

        after = self._cun_basic_sync_snapshot()
        self._cun_post_basic_sync_trace(
            partner,
            before,
            after,
            origin or self.env._("Solicitud de proveedor CUN"),
        )
        return partner

    def action_sync_approved_partner(self):
        for record in self:
            if record.state != "approved":
                raise UserError(
                    self.env._(
                        "Solo una solicitud Aprobada puede sincronizarse con "
                        "el proveedor estándar de Odoo."
                    )
                )

            before_partner = record._cun_get_or_link_approved_partner()
            if not before_partner:
                raise UserError(
                    self.env._(
                        "No existe un proveedor Odoo con el mismo NIT/documento "
                        "de esta solicitud aprobada."
                    )
                )

            before = {
                "provider_name": before_partner.name or "",
                "email": before_partner.email or "",
                "phone": before_partner.phone or "",
                "street": before_partner.street or "",
                "street2": before_partner.street2 or "",
                "zip": before_partner.zip or "",
                "country_id": (
                    before_partner.country_id.id or False,
                    before_partner.country_id.display_name or "",
                ),
                "state_id": (
                    before_partner.state_id.id or False,
                    before_partner.state_id.display_name or "",
                ),
                "city_id": (
                    before_partner.city_id.id or False,
                    before_partner.city_id.display_name or "",
                ) if "city_id" in before_partner._fields else (False, ""),
                "economic_sector_id": (
                    before_partner.cun_economic_sector_id.id or False,
                    before_partner.cun_economic_sector_id.display_name or "",
                ),
            }

            partner = record._cun_sync_partner_basic_data(
                before=False,
                origin=self.env._("Sincronización manual desde Proveedores CUN"),
            )

            # The generic helper compares application before/after, which is
            # identical for a repair sync. Post a specific repair trace here.
            partner.message_post(
                body=Markup(
                    "<p><strong>Sincronización manual ejecutada.</strong></p>"
                    "<p>Los datos maestros fueron actualizados desde la solicitud "
                    "<strong>{}</strong>.</p>"
                    "<p><small>Ejecutada por: {}</small></p>"
                ).format(
                    escape(record.name or ""),
                    escape(self.env.user.display_name or ""),
                )
            )
            record.message_post(
                body=Markup(
                    "<p><strong>Proveedor Odoo sincronizado manualmente.</strong></p>"
                    "<p>Proveedor: {} (ID {})</p>"
                    "<p><small>Ejecutada por: {}</small></p>"
                ).format(
                    escape(partner.display_name or ""),
                    escape(str(partner.id)),
                    escape(self.env.user.display_name or ""),
                )
            )

        return {"type": "ir.actions.client", "tag": "reload"}

    def write(self, vals):
        vals = dict(vals)

        identity_fields = {
            "identification_type_id",
            "vat",
            "is_company",
            "provider_person_type",
            "company_id",
        }
        basic_sync_fields = {
            "provider_name",
            "email",
            "phone",
            "street",
            "street2",
            "zip",
            "country_id",
            "state_id",
            "city_id",
            "economic_sector_id",
        }

        if "vat" in vals:
            vals["vat"] = "".join((vals["vat"] or "").split()).upper()

        if not self.env.context.get("cun_allow_approved_identity_write"):
            for record in self.filtered(lambda item: item.state == "approved"):
                if identity_fields & set(vals):
                    raise UserError(
                        self.env._(
                            "La identidad legal de un proveedor aprobado "
                            "(tipo de identificación, NIT/documento, tipo de "
                            "persona y compañía) no puede modificarse. Si cambia "
                            "la identidad jurídica debe realizarse un nuevo "
                            "proceso de registro."
                        )
                    )

        snapshots = {}
        if (
            not self.env.context.get("cun_skip_partner_sync")
            and not self.env.context.get("cun_sync_from_partner")
            and basic_sync_fields & set(vals)
        ):
            for record in self.filtered(lambda item: item.state == "approved"):
                snapshots[record.id] = record._cun_basic_sync_snapshot()

        result = super().write(vals)

        if {"identification_type_id", "vat", "country_id", "state"} & set(vals):
            self._check_active_duplicate()

        if snapshots:
            for record in self.filtered(lambda item: item.id in snapshots):
                record._cun_sync_partner_basic_data(
                    before=snapshots[record.id],
                    origin=self.env._("Edición de Solicitud de proveedor CUN"),
                )

        return result

    def _validate_submission_completeness(self):
        for record in self:
            missing = []

            required_values = [
                (record.identification_type_id, self.env._("Tipo de identificación")),
                (record.vat, self.env._("Número de identificación")),
                (record.provider_name, self.env._("Nombre / razón social")),
                (record.email, self.env._("Email")),
                (record.phone, self.env._("Teléfono")),
                (record.street, self.env._("Dirección")),
                (record.country_id, self.env._("País")),
                (record.state_id, self.env._("Departamento")),
                (record.city_id, self.env._("Ciudad")),
                (record.economic_sector_id, self.env._("Sector económico")),
                (record.major_contributor, self.env._("Gran contribuyente")),
                (record.self_retainer, self.env._("Autorretenedor")),
                (record.tax_company_type, self.env._("Tipo de empresa")),
                (record.vat_regime, self.env._("Régimen de IVA")),
                (record.bank_id, self.env._("Entidad bancaria")),
                (record.bank_account_number, self.env._("Número de cuenta")),
                (record.bank_account_type, self.env._("Tipo de cuenta")),
                (record.bank_account_name, self.env._("Nombre de la cuenta")),
            ]
            for value, label in required_values:
                if not value:
                    missing.append(label)

            subcategories = record.category_ids.filtered(
                lambda category: category.cun_is_provider_category
                and category.parent_id
            )
            if not subcategories:
                missing.append(self.env._("Al menos una subcategoría de proveedor"))

            invalid_categories = record.category_ids.filtered(
                lambda category: not category.parent_id
            )
            if invalid_categories:
                raise ValidationError(
                    self.env._(
                        "Solo se pueden seleccionar subcategorías de proveedor. "
                        "Las categorías principales se determinan automáticamente."
                    )
                )

            document_by_type = {
                document.document_type: document
                for document in record.document_ids.filtered(
                    lambda document: document.upload_state == "uploaded"
                )
            }
            required_documents = [
                ("rut", self.env._("RUT actualizado")),
                ("identity", self.env._("Documento de identidad")),
                ("bank_reference", self.env._("Referencia bancaria")),
            ]
            for document_type, label in required_documents:
                document = document_by_type.get(document_type)
                if not document:
                    missing.append(label)
                    continue
                if (
                    not document.pdf_validated
                    or document.content_validation_state != "valid"
                ):
                    raise ValidationError(
                        self.env._(
                            "El documento %(document)s no supera las reglas documentales CUN. "
                            "Resultado: %(result)s",
                            document=label,
                            result=document.validation_summary or self.env._("Sin validación"),
                        )
                    )

            bank_reference = document_by_type.get("bank_reference")
            if bank_reference:
                bank_reference._check_reference_date()

            if record.identification_type_id and record.vat:
                record._validate_identification_rules(normalize=True)

            if missing:
                raise ValidationError(
                    self.env._(
                        "Complete la información obligatoria antes de enviar la solicitud:\n- %(fields)s",
                        fields="\n- ".join(missing),
                    )
                )
        return True

    def _open_document_upload_wizard(self, document_type):
        self.ensure_one()
        if self.state != "draft":
            raise UserError(
                self.env._(
                    "Los documentos solo pueden cargarse o reemplazarse mientras la solicitud está en Borrador."
                )
            )
        view = self.env.ref(
            "cun_erp_provider_management.cun_erp_provider_document_upload_wizard_view_form"
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Cargar documento"),
            "res_model": "cun.erp.provider.document.upload.wizard",
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "new",
            "context": {
                "default_application_id": self.id,
                "default_document_type": document_type,
            },
        }

    def action_upload_rut(self):
        return self._open_document_upload_wizard("rut")

    def action_upload_identity_document(self):
        return self._open_document_upload_wizard("identity")

    def action_upload_bank_reference(self):
        return self._open_document_upload_wizard("bank_reference")

    def action_archive(self):
        invalid = self.filtered(lambda record: record.state != "rejected")
        if invalid:
            raise UserError(
                self.env._(
                    "Solo las solicitudes rechazadas pueden archivarse."
                )
            )
        return self.write({"active": False})

    def action_unarchive(self):
        return self.write({"active": True})

    def action_submit(self):
        for record in self:
            if record.state != "draft":
                raise UserError(self.env._("Only draft applications can be sent."))
            record._validate_submission_completeness()
            record.write(
                {
                    "state": "sent",
                    "submitted_at": fields.Datetime.now(),
                    "submission_email_state": "pending",
                    "submission_email_error": False,
                    "submission_activity_state": "pending",
                    "submission_activity_error": False,
                }
            )
            record._schedule_approver_activities()
            record._send_submission_email()
        return True

    def action_retry_submission_email(self):
        for record in self:
            if record.state == "draft":
                raise UserError(
                    self.env._("A draft application has not been sent yet.")
                )
            record._send_submission_email()
        return True

    def _get_approver_users(self):
        group = self.env.ref(
            "cun_erp_provider_management.group_cun_erp_provider_approver",
            raise_if_not_found=False,
        )
        if not group:
            return self.env["res.users"]
        return self.env["res.users"].sudo().search(
            [
                ("active", "=", True),
                ("all_group_ids", "in", group.id),
            ]
        )

    def _get_backend_url(self):
        self.ensure_one()
        action = self.env.ref(
            "cun_erp_provider_management.cun_erp_provider_application_action",
            raise_if_not_found=False,
        )
        action_part = f"&action={action.id}" if action else ""
        return CunUrlService(self.env).internal_url(
            f"/web#id={self.id}&model={self._name}&view_type=form{action_part}"
        )

    def _cun_get_provider_review_activities(self):
        self.ensure_one()
        return self.activity_ids.sudo().filtered(
            lambda activity: (
                getattr(activity, "cun_flow_code", False) == "provider_application_review"
                or (activity.summary or "").strip()
                == self.env._("Revisar nueva solicitud de proveedor CUN")
            )
        )

    def _cun_complete_provider_review_activities(self, feedback=None):
        self.ensure_one()
        activities = self._cun_get_provider_review_activities()
        if not activities:
            return False
        completion_feedback = feedback or self.env._(
            "Actividad completada automáticamente al avanzar la solicitud de proveedor CUN."
        )
        for activity in activities:
            activity.sudo().action_feedback(feedback=completion_feedback)
        self.invalidate_recordset(["activity_ids"])
        return True

    def _schedule_approver_activities(self):
        self.ensure_one()
        approvers = self._get_approver_users()
        if not approvers:
            self.write(
                {
                    "submission_activity_state": "error",
                    "submission_activity_error": self.env._(
                        "There are no active users in the Provider Approver group."
                    ),
                }
            )
            return False

        errors = []
        created_count = 0
        for user in approvers:
            try:
                self.activity_schedule(
                    "mail.mail_activity_data_todo",
                    user_id=user.id,
                    summary=self.env._("Revisar nueva solicitud de proveedor CUN"),
                    note=self.env._(
                        "Nueva solicitud %(application)s de %(provider)s "
                        "(documento %(vat)s, sector %(sector)s).",
                        application=self.name,
                        provider=self.provider_name,
                        vat=self.vat,
                        sector=self.economic_sector_id.display_name,
                    ),
                    cun_flow_code="provider_application_review",
                )
                created_count += 1
            except Exception as error:
                errors.append(f"{user.display_name}: {error}")

        if errors:
            self.write(
                {
                    "submission_activity_state": "error",
                    "submission_activity_error": "\n".join(errors),
                }
            )
            return False

        self.write(
            {
                "submission_activity_state": "created",
                "submission_activity_error": False,
            }
        )
        return bool(created_count)

    def _send_submission_email(self):
        self.ensure_one()
        template = self.env.ref(
            "cun_erp_provider_management.mail_template_provider_submission",
            raise_if_not_found=False,
        )
        if not template:
            self.write(
                {
                    "submission_email_state": "error",
                    "submission_email_error": self.env._(
                        "The submission notification email template is missing."
                    ),
                }
            )
            return False

        approvers = self._get_approver_users()
        emails = [
            email
            for email in approvers.mapped("email")
            if email and email.strip()
        ]
        if not emails:
            self.write(
                {
                    "submission_email_state": "error",
                    "submission_email_error": self.env._(
                        "There are no active provider approvers with an email configured."
                    ),
                }
            )
            return False

        try:
            template.send_mail(
                self.id,
                force_send=True,
                raise_exception=True,
                email_values={"email_to": ",".join(sorted(set(emails)))},
            )
        except Exception as error:
            self.write(
                {
                    "submission_email_state": "error",
                    "submission_email_error": str(error),
                }
            )
            return False

        self.write(
            {
                "submission_email_state": "sent",
                "submission_email_error": False,
                "submission_email_sent_at": fields.Datetime.now(),
            }
        )
        return True

    def action_start_review(self):
        for record in self:
            if record.state != "sent":
                raise UserError(self.env._("Only sent applications can start review."))
            record.write(
                {"state": "under_review", "review_started_at": fields.Datetime.now()}
            )
            record._cun_complete_provider_review_activities(
                feedback=self.env._(
                    "Actividad completada automáticamente: la solicitud %s entró En revisión."
                )
                % record.name
            )
            if record.cun_adjudication_request_id:
                record.cun_adjudication_request_id.sudo().message_post(
                    body=Markup(
                        "<div style='border-left:4px solid #17659b;padding:12px 16px;'>"
                        "<p><strong>Solicitud de proveedor en revisión.</strong></p>"
                        "<p><strong>Solicitud:</strong> {}<br/>"
                        "<strong>Proveedor:</strong> {}<br/>"
                        "<strong>Revisión iniciada por:</strong> {}</p>"
                        "<p>La Requisición continuará esperando hasta que el onboarding "
                        "sea aprobado o rechazado.</p>"
                        "</div>"
                    ).format(
                        escape(record.name or ""),
                        escape(record.provider_name or ""),
                        escape(self.env.user.display_name or ""),
                    ),
                    subtype_xmlid="mail.mt_note",
                )
        return True

    # -----------------------------------------------------------------
    # FASE 4 - Implementación schema-safe
    # No agrega columnas persistentes nuevas. Toda la trazabilidad extra
    # se conserva en chatter y en cun_financial_portal_source_data.
    # -----------------------------------------------------------------

    def _find_partner_by_vat(self):
        self.ensure_one()
        vat = self._normalized_vat()
        Partner = self.env["res.partner"].sudo().with_context(active_test=False)

        # Restricted to the trusted historical migration importer. The normal
        # onboarding lookup and identity checks remain unchanged.
        historical_id = self.env.context.get("cun_migration_existing_partner_id")
        if historical_id:
            historical = Partner.browse(historical_id).exists()
            vat_forms = {vat}
            if re.fullmatch(r"[0-9]{9,10}-[0-9]", vat):
                vat_forms.update({vat.rsplit("-", 1)[0], vat.replace("-", "")})
            if historical and (
                re.sub(r"[.\s]", "", historical.vat or "").upper() in vat_forms
                or (
                    "vat_co" in Partner._fields
                    and re.sub(r"[.\s]", "", historical.vat_co or "").upper()
                    in vat_forms
                )
            ):
                return historical

        partner = Partner.search([("vat", "=", vat)], limit=1)
        if partner:
            return partner

        # Fallback controlado para espacios / mayúsculas.
        candidates = Partner.search([("vat", "!=", False)])
        return candidates.filtered(
            lambda item: "".join((item.vat or "").split()).upper() == vat
        )[:1]

    def _get_partner_categories_for_approval(self):
        self.ensure_one()
        categories = self.category_ids
        categories |= self.category_ids.mapped("parent_id")
        return categories

    def _get_partner_source_snapshot(self):
        self.ensure_one()
        return {
            "application": self.name,
            "provider_name": self.provider_name,
            "email": self.email,
            "phone": self.phone,
            "street": self.street,
            "street2": self.street2,
            "zip": self.zip,
            "country_id": self.country_id.id or False,
            "state_id": self.state_id.id or False,
            "city_id": self.city_id.id or False,
            "vat": self.vat,
            "identification_type_id": self.identification_type_id.id,
            "person_type": self.provider_person_type,
            "economic_sector": {
                "id": self.economic_sector_id.id,
                "code": self.economic_sector_id.code,
                "name": self.economic_sector_id.name,
            },
            "subcategories": [
                {
                    "id": category.id,
                    "external_id": category.cun_external_id,
                    "external_code": category.cun_external_code,
                    "name": category.name,
                    "parent": category.parent_id.name,
                }
                for category in self.category_ids
            ],
            "tax": {
                "major_contributor": self.major_contributor,
                "self_retainer": self.self_retainer,
                "type_company": self.tax_company_type,
                "regime_iva": self.vat_regime,
            },
            "bank": {
                "portal_bank_id": self.bank_id.cun_financial_portal_bank_id,
                "bank_id": self.bank_id.id,
                "bank_name": self.bank_id.name,
                "account_number": self.bank_account_number,
                "account_type": self.bank_account_type,
                "account_name": self.bank_account_name,
            },
            "documents": [
                {
                    "type": document.document_type,
                    "storage_key": document.storage_key,
                    "bucket": document.s3_bucket,
                    "filename": document.filename,
                    "expedition_date": (
                        document.expedition_date.isoformat()
                        if document.expedition_date
                        else False
                    ),
                }
                for document in self.document_ids
            ],
        }

    def _apply_colombian_tax_mapping(self, partner):
        """Mapea solo campos estándar realmente disponibles en esta BD.

        El dato original siempre queda conservado en
        cun_financial_portal_source_data.
        """
        self.ensure_one()
        values = {}

        # Odoo 19 Colombia detectado en esta instalación:
        # l10n_co_edi_large_taxpayer
        if "l10n_co_edi_large_taxpayer" in partner._fields:
            values["l10n_co_edi_large_taxpayer"] = self.major_contributor == "yes"

        # No forzar valores no confirmados sobre l10n_co_edi_fiscal_regimen.
        # Se conserva type_company/regime_iva en snapshot CUN.
        if values:
            partner.write(values)
        return True

    def _partner_is_company_from_identification(self):
        """Identification is the source of truth for the partner company type."""
        self.ensure_one()
        document_code = self._identification_document_code()
        if document_code == "rut":
            return True
        if document_code == "national_citizen_id":
            return False
        return bool(self.is_company)

    def _find_or_create_partner(self):
        self.ensure_one()
        self._validate_identification_rules(normalize=True)
        Partner = self.env["res.partner"].sudo().with_context(active_test=False)
        partner = self._find_partner_by_vat()
        vat = self._normalized_vat()
        partner_is_company = self._partner_is_company_from_identification()

        values = {
            "name": self.provider_name,
            "vat": vat,
            "is_company": partner_is_company,
            "company_type": "company" if partner_is_company else "person",
            "email": self.email,
            "phone": self.phone,
            "street": self.street,
            "street2": self.street2,
            "zip": self.zip,
            "country_id": self.country_id.id or False,
            "state_id": self.state_id.id or False,
            "cun_economic_sector_id": self.economic_sector_id.id,
            "cun_financial_portal_source_data": self._get_partner_source_snapshot(),
            "cun_sync_state": "not_synced",
            "cun_sync_error": False,
        }

        if "city_id" in Partner._fields:
            values["city_id"] = self.city_id.id or False

        if "l10n_latam_identification_type_id" in Partner._fields:
            values["l10n_latam_identification_type_id"] = (
                self.identification_type_id.id
            )

        if partner:
            if not partner.active:
                values["active"] = True
            partner.write(values)
        else:
            partner = Partner.create(values)

        categories = self._get_partner_categories_for_approval()
        if categories:
            partner.write(
                {"category_id": [Command.link(category.id) for category in categories]}
            )

        if "supplier_rank" in partner._fields and partner.supplier_rank < 1:
            partner.write({"supplier_rank": 1})

        self._apply_colombian_tax_mapping(partner)
        return partner

    def _find_or_create_bank_account(self, partner):
        self.ensure_one()
        BankAccount = self.env["res.partner.bank"].sudo()

        account = BankAccount.search(
            [
                ("partner_id", "=", partner.id),
                ("bank_id", "=", self.bank_id.id),
                ("acc_number", "=", self.bank_account_number),
            ],
            limit=1,
        )

        values = {
            "partner_id": partner.id,
            "bank_id": self.bank_id.id,
            "acc_number": self.bank_account_number,
        }
        if "acc_holder_name" in BankAccount._fields:
            values["acc_holder_name"] = self.bank_account_name
        # Campos complementarios en la CUENTA NATIVA de Odoo, no en otro catálogo.
        if "cun_account_type" in BankAccount._fields:
            values["cun_account_type"] = self.bank_account_type
        if "cun_source_application_id" in BankAccount._fields:
            values["cun_source_application_id"] = self.id

        if account:
            account.write(values)
        else:
            account = BankAccount.create(values)

        return account

    def _find_portal_user(self, partner):
        self.ensure_one()
        Users = self.env["res.users"].sudo().with_context(active_test=False)
        normalized_email = email_normalize(self.email or "")

        partner_users = partner.with_context(active_test=False).user_ids.sudo()
        portal_user = partner_users.filtered(lambda user: user._is_portal())[:1]
        if portal_user:
            return portal_user

        if normalized_email:
            user = Users.search([("login", "=", normalized_email)], limit=1)
            if user and user.partner_id == partner and not user._is_internal():
                return user

        return Users.browse()

    def _provision_portal_access(self, partner):
        self.ensure_one()
        if not self.email:
            raise UserError(
                self.env._("El proveedor no tiene correo para acceso Portal.")
            )

        normalized_email = email_normalize(self.email)
        if not normalized_email:
            raise UserError(self.env._("El correo del proveedor no es válido."))

        Users = self.env["res.users"].sudo().with_context(active_test=False)
        partner_users = partner.with_context(active_test=False).user_ids.sudo()

        internal_user = partner_users.filtered(lambda user: user._is_internal())[:1]
        if internal_user:
            raise UserError(
                self.env._(
                    "El contacto ya está asociado al usuario interno %(login)s.",
                    login=internal_user.login,
                )
            )

        portal_user = self._find_portal_user(partner)
        if portal_user:
            portal_user.write({"active": True})
            return portal_user, "existing"

        user_by_login = Users.search([("login", "=", normalized_email)], limit=1)
        if user_by_login:
            if user_by_login.partner_id != partner:
                raise UserError(
                    self.env._(
                        "Ya existe un usuario con el correo %(email)s asociado a otro contacto.",
                        email=normalized_email,
                    )
                )
            if user_by_login._is_internal():
                raise UserError(
                    self.env._(
                        "El correo %(email)s pertenece a un usuario interno.",
                        email=normalized_email,
                    )
                )
            user_by_login.write({"active": True})
            return user_by_login, "existing"

        group_portal = self.env.ref("base.group_portal")

        # Crear usuario Portal estándar sin contraseña enviada por correo.
        portal_user = Users.with_context(no_reset_password=True).create(
            {
                "name": partner.name,
                "login": normalized_email,
                "email": normalized_email,
                "partner_id": partner.id,
                "company_id": self.company_id.id,
                "company_ids": [Command.set(self.company_id.ids)],
                "group_ids": [Command.set([group_portal.id])],
                "active": True,
            }
        )

        # Genera token estándar para que el proveedor establezca su contraseña.
        partner.sudo().signup_prepare()
        return portal_user, "new"

    def _get_approved_partner(self):
        self.ensure_one()
        if self.approved_partner_id:
            return self.approved_partner_id
        return self._find_partner_by_vat()

    def _get_portal_access_mode(self):
        self.ensure_one()
        mode = self.env.context.get("cun_portal_access_mode")
        if mode:
            return mode
        partner = self._get_approved_partner()
        if not partner:
            return "existing"
        # En reintentos de correo se usa acceso normal, no se regenera contraseña.
        return "existing"

    def _get_portal_access_url(self):
        self.ensure_one()
        partner = self._get_approved_partner()
        mode = self._get_portal_access_mode()

        if mode == "new" and partner:
            signup_url = partner.sudo()._get_signup_url()
            if signup_url:
                return CunUrlService(self.env).rebase_to_portal(signup_url)

        return CunUrlService(self.env).portal_url("/web/login?redirect=/my")

    def _get_portal_button_label(self):
        self.ensure_one()
        if self._get_portal_access_mode() == "new":
            return self.env._("Crear contraseña e ingresar")
        return self.env._("Ingresar al Portal")

    def _send_approval_email(self, portal_mode="existing"):
        self.ensure_one()
        template = self.env.ref(
            "cun_erp_provider_management.mail_template_provider_approval",
            raise_if_not_found=False,
        )
        if not template:
            self.message_post(
                body=self.env._(
                    "Proveedor aprobado, pero no existe la plantilla CUN de aprobación."
                )
            )
            return False

        try:
            template.with_context(
                cun_portal_access_mode=portal_mode
            ).send_mail(
                self.id,
                force_send=True,
                raise_exception=True,
            )
        except Exception as error:
            self.message_post(
                body=Markup(
                    "<p>Proveedor aprobado, pero falló el correo de aprobación/acceso.</p>"
                    "<p><strong>Detalle:</strong> {}</p>"
                ).format(str(error))
            )
            return False

        self.message_post(
            body=self.env._(
                "Correo CUN de aprobación/acceso enviado correctamente."
            )
        )
        return True

    def _execute_approval_sync(self):
        self.ensure_one()
        partner = self._find_or_create_partner()
        bank_account = self._find_or_create_bank_account(partner)
        portal_user, portal_mode = self._provision_portal_access(partner)

        return {
            "partner": partner,
            "bank_account": bank_account,
            "portal_user": portal_user,
            "portal_mode": portal_mode,
        }

    def action_approve(self):
        for record in self:
            if record.state != "under_review":
                raise UserError(
                    self.env._(
                        "Solo las solicitudes En revisión pueden aprobarse."
                    )
                )

            # Error funcional de identificación: mostrarlo al aprobador
            # sin convertirlo en Error de sincronización.
            record._validate_identification_rules(normalize=True)

            try:
                result = record._execute_approval_sync()
            except Exception as error:
                # state ya existe desde Fase 1/2, no requiere columna nueva.
                record.write({"state": "sync_error"})
                record.message_post(
                    body=Markup(
                        "<p>La aprobación no pudo completarse. "
                        "La solicitud pasó a Error de sincronización.</p>"
                        "<p><strong>Detalle:</strong> {}</p>"
                    ).format(str(error))
                )
                return False

            record.with_context(cun_skip_partner_sync=True).write(
                {
                    "state": "approved",
                    "approved_partner_id": result["partner"].id,
                }
            )
            record.message_post(
                body=Markup(
                    "<p>Proveedor aprobado en Odoo.</p>"
                    "<ul>"
                    "<li><strong>Proveedor:</strong> {} (ID {})</li>"
                    "<li><strong>Cuenta bancaria:</strong> {}</li>"
                    "<li><strong>Usuario Portal:</strong> {}</li>"
                    "<li><strong>Modo Portal:</strong> {}</li>"
                    "</ul>"
                ).format(
                    result["partner"].display_name,
                    result["partner"].id,
                    result["bank_account"].acc_number,
                    result["portal_user"].login,
                    result["portal_mode"],
                )
            )

            # Un fallo de correo NO revierte la aprobación.
            record._send_approval_email(result["portal_mode"])

        return True

    def action_retry_approval_sync(self):
        for record in self:
            if record.state != "sync_error":
                raise UserError(
                    self.env._(
                        "Solo las solicitudes con Error de sincronización pueden reintentarse."
                    )
                )

            # Un dato inválido se corrige en la solicitud y se informa al usuario;
            # no es un fallo técnico de sincronización.
            record._validate_identification_rules(normalize=True)

            try:
                result = record._execute_approval_sync()
            except Exception as error:
                record.message_post(
                    body=Markup(
                        "<p>El reintento de aprobación volvió a fallar.</p>"
                        "<p><strong>Detalle:</strong> {}</p>"
                    ).format(str(error))
                )
                return False

            record.with_context(cun_skip_partner_sync=True).write(
                {
                    "state": "approved",
                    "approved_partner_id": result["partner"].id,
                }
            )
            record.message_post(
                body=self.env._(
                    "Reintento de aprobación completado correctamente."
                )
            )
            record._send_approval_email(result["portal_mode"])

        return True

    def action_retry_approval_email(self):
        for record in self:
            if record.state != "approved":
                raise UserError(
                    self.env._(
                        "Solo una solicitud Aprobada puede reenviar su correo de acceso."
                    )
                )
            record._send_approval_email("existing")
        return True

    def action_open_approved_partner(self):
        self.ensure_one()
        partner = self._get_approved_partner()
        if not partner:
            raise UserError(
                self.env._("No se encontró el proveedor aprobado por VAT.")
            )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Proveedor"),
            "res_model": "res.partner",
            "res_id": partner.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_reject_wizard(self):
        self.ensure_one()
        if self.state != "under_review":
            raise UserError(
                self.env._("Only applications under review can be rejected.")
            )
        view = self.env.ref(
            "cun_erp_provider_management.cun_erp_provider_rejection_wizard_view_form"
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Rechazar solicitud de proveedor"),
            "res_model": "cun.erp.provider.rejection.wizard",
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "new",
            "context": {
                "default_application_id": self.id,
            },
        }

    def action_reject(self, rejection_reason=None):
        for record in self:
            if record.state != "under_review":
                raise UserError(self.env._("Only applications under review can be rejected."))
            reason = rejection_reason or record.rejection_reason
            if not reason or not reason.strip():
                raise ValidationError(self.env._("A rejection reason is required."))
            record.write(
                {
                    "state": "rejected",
                    "rejected_at": fields.Datetime.now(),
                    "rejected_by_id": self.env.user.id,
                    "rejection_reason": reason.strip(),
                    "rejection_email_state": "pending",
                    "rejection_email_error": False,
                }
            )
            record._send_rejection_email()
        return True

    def action_retry_rejection_email(self):
        for record in self:
            if record.state != "rejected":
                raise UserError(self.env._("Only rejected applications can resend notification."))
            record._send_rejection_email()
        return True

    def _send_rejection_email(self):
        self.ensure_one()
        template = self.env.ref(
            "cun_erp_provider_management.mail_template_provider_rejection",
            raise_if_not_found=False,
        )
        if not template:
            self.write(
                {
                    "rejection_email_state": "error",
                    "rejection_email_error": self.env._("The rejection email template is missing."),
                }
            )
            return False
        try:
            template.send_mail(self.id, force_send=True, raise_exception=True)
        except Exception as error:
            self.write(
                {
                    "rejection_email_state": "error",
                    "rejection_email_error": str(error),
                }
            )
            return False
        self.write(
            {
                "rejection_email_state": "sent",
                "rejection_email_error": False,
                "rejection_email_sent_at": fields.Datetime.now(),
            }
        )
        return True
