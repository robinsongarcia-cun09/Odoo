import json

from markupsafe import Markup, escape

from odoo import api, fields, models, Command
from odoo.exceptions import UserError


class ResPartner(models.Model):
    _inherit = "res.partner"

    cun_financial_portal_id = fields.Char(string="ID Portal Financiero", index=True)
    cun_financial_portal_status = fields.Char(string="Estado Portal Financiero")
    cun_sync_state = fields.Selection(
        [
            ("not_synced", "No sincronizado"),
            ("pending", "Pendiente"),
            ("synced", "Sincronizado"),
            ("error", "Error"),
        ],
        string="Estado de sincronización",
        default="not_synced",
        required=True,
    )
    cun_last_sync_at = fields.Datetime(string="Última sincronización")
    cun_sync_error = fields.Text(string="Error de sincronización")
    cun_economic_sector_id = fields.Many2one(
        "cun.erp.economic.sector", string="Sector económico CUN"
    )
    cun_financial_portal_source_data = fields.Json(
        string="Snapshot Portal Financiero",
        help="Datos originales conservados para auditoría y conciliación.",
    )
    cun_financial_portal_source_data_pretty = fields.Html(
        string="Snapshot Portal Financiero formateado",
        compute="_compute_cun_financial_portal_source_data_pretty",
        sanitize=False,
        compute_sudo=True,
    )
    cun_provider_application_id = fields.Many2one(
        "cun.erp.provider.application",
        string="Expediente CUN vinculado",
        compute="_compute_cun_provider_application_id",
        compute_sudo=True,
        store=False,
    )

    cun_is_operational_supplier = fields.Boolean(
        string="Proveedor operativo",
        compute="_compute_cun_is_operational_supplier",
        store=False,
        help=(
            "Proveedor activo del maestro nativo de Odoo. "
            "No depende de haber sido creado por el Gestor de Proveedores CUN."
        ),
    )

    cun_is_approved_provider = fields.Boolean(
        string="Proveedor CUN aprobado",
        compute="_compute_cun_is_approved_provider",
        store=False,
        help=(
            "Indica que además del alta nativa existe un expediente CUN aprobado. "
            "Se conserva para trazabilidad del onboarding, no para limitar compras."
        ),
    )

    cun_provider_document_ids = fields.Many2many(
        "cun.erp.provider.document",
        string="Documentos de proveedor CUN",
        compute="_compute_cun_provider_document_ids",
        store=False,
    )

    @api.depends("cun_financial_portal_source_data")
    def _compute_cun_financial_portal_source_data_pretty(self):
        for record in self:
            payload = record.cun_financial_portal_source_data
            if payload in (False, None, ""):
                record.cun_financial_portal_source_data_pretty = Markup(
                    '<div class="o_cun_json_empty text-muted">Sin snapshot técnico disponible.</div>'
                )
                continue
            try:
                pretty = json.dumps(
                    payload,
                    ensure_ascii=False,
                    indent=2,
                    sort_keys=True,
                    default=str,
                )
            except (TypeError, ValueError):
                pretty = str(payload)
            record.cun_financial_portal_source_data_pretty = Markup(
                '<pre class="o_cun_json_pretty">{}</pre>'
            ).format(escape(pretty))

    @api.depends("vat", "supplier_rank")
    def _compute_cun_provider_application_id(self):
        for record in self:
            record.cun_provider_application_id = record._cun_find_approved_application()

    @api.depends("active", "supplier_rank")
    def _compute_cun_is_operational_supplier(self):
        for partner in self:
            partner.cun_is_operational_supplier = bool(
                partner.id
                and partner.active
                and getattr(partner, "supplier_rank", 0) > 0
            )

    def _compute_cun_is_approved_provider(self):
        """A CUN approved provider is identified by its approved legal identity.

        Email can legitimately change; the legal NIT/document is the stable
        identity used to keep Provider Application and res.partner connected.
        """
        Application = self.env["cun.erp.provider.application"].sudo()

        for partner in self:
            partner.cun_is_approved_provider = False

            if (
                not partner.id
                or not partner.vat
                or getattr(partner, "supplier_rank", 0) < 1
            ):
                continue

            normalized_vat = "".join((partner.vat or "").split()).upper()
            application = Application.search(
                [
                    ("state", "=", "approved"),
                    "|",
                    ("approved_partner_id", "=", partner.id),
                    ("vat", "=", normalized_vat),
                ],
                limit=1,
            )
            partner.cun_is_approved_provider = bool(application)

    def _cun_identification_type_for_management(self):
        self.ensure_one()
        if (
            "l10n_latam_identification_type_id" in self._fields
            and self.l10n_latam_identification_type_id
        ):
            return self.l10n_latam_identification_type_id.sudo()

        Identification = self.env["l10n_latam.identification.type"].sudo()
        domain = []
        if self.country_id:
            domain.append(("country_id", "in", [False, self.country_id.id]))

        # Colombia: NIT para empresa, CC para persona. Mantiene fallback por
        # nombre para bases donde el código de localización no esté disponible.
        target_code = "rut" if self.is_company else "national_citizen_id"
        if "l10n_co_document_code" in Identification._fields:
            candidate = Identification.search(
                domain + [("l10n_co_document_code", "=", target_code)],
                limit=1,
            )
            if candidate:
                return candidate

        name_terms = ["NIT"] if self.is_company else ["Cédula de ciudadanía", "Cedula de ciudadania"]
        for term in name_terms:
            candidate = Identification.search(domain + [("name", "ilike", term)], limit=1)
            if candidate:
                return candidate
        return Identification

    def _cun_management_application_values(self):
        """Build a governance baseline from the native Odoo supplier.

        This does NOT approve a new supplier. The supplier already exists in the
        native Odoo master. The generated application is only the baseline that
        allows controlled CUN profile-change requests.
        """
        self.ensure_one()
        identification_type = self._cun_identification_type_for_management()
        if not identification_type:
            raise UserError(
                self.env._(
                    "No fue posible determinar el tipo de identificación del proveedor. "
                    "Configure el tipo de identificación en el contacto antes de habilitar la gestión CUN."
                )
            )

        snapshot = self.cun_financial_portal_source_data
        snapshot = snapshot if isinstance(snapshot, dict) else {}
        tax = snapshot.get("tax") if isinstance(snapshot.get("tax"), dict) else {}
        bank_snapshot = snapshot.get("bank") if isinstance(snapshot.get("bank"), dict) else {}

        def allowed(value, options, default):
            return value if value in options else default

        categories = self.category_id.filtered(
            lambda category: category.cun_is_provider_category and category.parent_id
        )
        bank_account = self.bank_ids[:1] if "bank_ids" in self._fields else self.env["res.partner.bank"]
        bank = bank_account.bank_id if bank_account else self.env["res.bank"]
        if not bank and bank_snapshot.get("bank_id"):
            bank = self.env["res.bank"].sudo().browse(int(bank_snapshot["bank_id"])).exists()

        major_default = "yes" if (
            "l10n_co_edi_large_taxpayer" in self._fields
            and bool(self.l10n_co_edi_large_taxpayer)
        ) else "no"

        values = {
            "provider_name": self.name,
            "identification_type_id": identification_type.id,
            "vat": "".join((self.vat or "").split()).upper(),
            "is_company": bool(self.is_company),
            "email": self.email,
            "phone": self.phone,
            "street": self.street,
            "street2": self.street2,
            "zip": self.zip,
            "country_id": self.country_id.id or False,
            "state_id": self.state_id.id or False,
            "company_id": (self.company_id or self.env.company).id,
            "approved_partner_id": self.id,
            "economic_sector_id": self.cun_economic_sector_id.id or False,
            "category_ids": [Command.set(categories.ids)],
            "major_contributor": allowed(
                tax.get("major_contributor"), {"yes", "no"}, major_default
            ),
            "self_retainer": allowed(
                tax.get("self_retainer"), {"yes", "no"}, "no"
            ),
            "tax_company_type": allowed(
                tax.get("type_company"),
                {"Común", "Régimen de tributación simple", "Sin ánimo de lucro"},
                "Común",
            ),
            "vat_regime": allowed(
                tax.get("regime_iva"), {"Común", "Simplificado", "Ninguno"}, "Común"
            ),
            "bank_id": bank.id or False,
            "bank_account_number": (
                bank_snapshot.get("account_number")
                or (bank_account.acc_number if bank_account else False)
            ),
            "bank_account_type": allowed(
                bank_snapshot.get("account_type")
                or (bank_account.cun_account_type if bank_account and "cun_account_type" in bank_account._fields else False),
                {"Ahorros", "Corriente"},
                False,
            ),
            "bank_account_name": bank_snapshot.get("account_name") or False,
            "state": "approved",
            "submitted_at": fields.Datetime.now(),
        }
        if "city_id" in self._fields:
            values["city_id"] = self.city_id.id or False
        return values

    def _cun_create_management_application(self, origin=False):
        """Create/link an approved *management baseline* for a native vendor.

        The provider is already operational in Odoo. This record is not a new
        supplier approval; it only enables the controlled change-request flow.
        """
        self.ensure_one()
        if not self.cun_is_operational_supplier:
            raise UserError(self.env._("El contacto debe ser un proveedor activo de Odoo."))
        if not self.vat:
            raise UserError(
                self.env._("El proveedor debe tener NIT/documento antes de habilitar la gestión CUN.")
            )

        approved = self._cun_find_approved_application()
        if approved:
            if not approved.approved_partner_id:
                approved.with_context(cun_skip_partner_sync=True).sudo().write(
                    {"approved_partner_id": self.id}
                )
            return approved

        normalized_vat = "".join((self.vat or "").split()).upper()
        Application = self.env["cun.erp.provider.application"].sudo().with_context(active_test=False)
        active = Application.search(
            [
                ("vat", "=", normalized_vat),
                ("state", "in", ["draft", "sent", "under_review", "sync_error"]),
            ],
            order="create_date desc, id desc",
            limit=1,
        )
        if active:
            raise UserError(
                self.env._(
                    "Ya existe la solicitud %s en estado '%s'. Resuélvala antes de crear "
                    "el expediente base para cambios."
                )
                % (active.name, dict(active._fields["state"].selection).get(active.state, active.state))
            )

        application = Application.with_context(
            cun_skip_partner_sync=True,
            cun_management_bootstrap=True,
        ).create(self._cun_management_application_values())

        source_label = origin or self.env._("Proveedor nativo de Odoo")
        application.message_post(
            body=Markup(
                "<p><strong>Expediente base de gestión CUN creado.</strong></p>"
                "<p>Este proveedor ya existía en el maestro nativo de Odoo. "
                "El expediente se creó únicamente para habilitar solicitudes controladas "
                "de actualización.</p><p><small>Origen: {}</small></p>"
            ).format(escape(source_label)),
            subtype_xmlid="mail.mt_note",
        )
        self.message_post(
            body=Markup(
                "<p><strong>Gestión CUN habilitada.</strong></p>"
                "<p>Proveedor vinculado al expediente <strong>{}</strong>.</p>"
                "<p><small>No se creó un proveedor nuevo; se reutilizó este contacto nativo.</small></p>"
            ).format(escape(application.name or "")),
            subtype_xmlid="mail.mt_note",
        )
        return application

    def action_cun_open_management_application(self):
        self.ensure_one()
        application = self._cun_find_approved_application()
        if not application:
            raise UserError(self.env._("Este proveedor todavía no tiene un expediente CUN vinculado."))
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Expediente CUN - %s") % (self.display_name or ""),
            "res_model": "cun.erp.provider.application",
            "view_mode": "form",
            "res_id": application.id,
            "target": "current",
        }

    def action_cun_create_management_application(self):
        self.ensure_one()
        if not (
            self.env.user.has_group("cun_erp_provider_management.group_cun_erp_provider_approver")
            or self.env.user.has_group("base.group_system")
        ):
            raise UserError(self.env._("No tiene permisos para habilitar la gestión CUN."))
        application = self._cun_create_management_application(
            origin=self.env._("Habilitación manual desde Proveedor Odoo")
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Expediente CUN - %s") % (self.display_name or ""),
            "res_model": "cun.erp.provider.application",
            "view_mode": "form",
            "res_id": application.id,
            "target": "current",
        }

    def _cun_basic_sync_snapshot(self):
        self.ensure_one()

        def m2o(field_name):
            record = self[field_name] if field_name in self._fields else self.env["res.partner"]
            return (
                record.id or False,
                record.display_name or "",
            ) if record else (False, "")

        return {
            "name": self.name or "",
            "email": self.email or "",
            "phone": self.phone or "",
            "street": self.street or "",
            "street2": self.street2 or "",
            "zip": self.zip or "",
            "country_id": m2o("country_id"),
            "state_id": m2o("state_id"),
            "city_id": m2o("city_id"),
            "cun_economic_sector_id": m2o("cun_economic_sector_id"),
        }

    def _cun_find_approved_application(self):
        self.ensure_one()
        if not self.vat:
            return self.env["cun.erp.provider.application"]

        normalized_vat = "".join((self.vat or "").split()).upper()
        Application = self.env["cun.erp.provider.application"].sudo()
        return Application.search(
            [
                ("state", "=", "approved"),
                "|",
                ("approved_partner_id", "=", self.id),
                ("vat", "=", normalized_vat),
            ],
            order="write_date desc, id desc",
            limit=1,
        )

    def _cun_sync_application_from_partner(self, before, origin):
        self.ensure_one()
        application = self._cun_find_approved_application()
        if not application:
            return False

        values = {
            "provider_name": self.name,
            "email": self.email,
            "phone": self.phone,
            "street": self.street,
            "street2": self.street2,
            "zip": self.zip,
            "country_id": self.country_id.id or False,
            "state_id": self.state_id.id or False,
            "economic_sector_id": self.cun_economic_sector_id.id or False,
            "approved_partner_id": self.id,
        }
        if "city_id" in self._fields:
            values["city_id"] = self.city_id.id or False

        application.with_context(
            cun_sync_from_partner=True,
            cun_skip_partner_sync=True,
        ).sudo().write(values)

        after = self._cun_basic_sync_snapshot()
        labels = {
            "name": "Nombre / razón social",
            "email": "Correo electrónico",
            "phone": "Teléfono",
            "street": "Dirección",
            "street2": "Complemento de dirección",
            "zip": "Código postal",
            "country_id": "País",
            "state_id": "Departamento",
            "city_id": "Ciudad",
            "cun_economic_sector_id": "Sector económico CUN",
        }

        def display(value):
            if isinstance(value, tuple):
                return value[1] or "—"
            return value if value not in (False, None, "") else "—"

        changes = []
        for field_name, label in labels.items():
            if before.get(field_name) == after.get(field_name):
                continue
            changes.append(
                (
                    label,
                    display(before.get(field_name)),
                    display(after.get(field_name)),
                )
            )

        if changes:
            items = Markup("").join(
                Markup("<li><strong>{}</strong>: {} &rarr; {}</li>").format(
                    escape(label),
                    escape(str(old)),
                    escape(str(new)),
                )
                for label, old, new in changes
            )

            application.message_post(
                body=Markup(
                    "<p><strong>Datos sincronizados desde Proveedor Odoo</strong></p>"
                    "<ul>{}</ul>"
                    "<p><small>Origen: {}</small></p>"
                    "<p><small>Proveedor Odoo: {}</small></p>"
                ).format(
                    items,
                    escape(origin),
                    escape(self.display_name or ""),
                )
            )

            self.message_post(
                body=Markup(
                    "<p><strong>Sincronización con Proveedores CUN</strong></p>"
                    "<ul>{}</ul>"
                    "<p><small>Solicitud: {}</small></p>"
                    "<p><small>Origen: {}</small></p>"
                ).format(
                    items,
                    escape(application.name or ""),
                    escape(origin),
                )
            )

        return application

    def write(self, vals):
        vals = dict(vals)
        basic_fields = {
            "name",
            "email",
            "phone",
            "street",
            "street2",
            "zip",
            "country_id",
            "state_id",
            "city_id",
            "cun_economic_sector_id",
        }

        snapshots = {}
        if (
            not self.env.context.get("cun_sync_from_provider_application")
            and not self.env.context.get("cun_skip_application_sync")
            and basic_fields & set(vals)
        ):
            for record in self:
                if record._cun_find_approved_application():
                    snapshots[record.id] = record._cun_basic_sync_snapshot()

        result = super().write(vals)

        if snapshots:
            origin = self.env.context.get(
                "cun_sync_origin",
                self.env._("Edición del proveedor estándar de Odoo"),
            )
            for record in self.filtered(lambda item: item.id in snapshots):
                record._cun_sync_application_from_partner(
                    snapshots[record.id],
                    origin,
                )

        return result

    def _compute_cun_provider_document_ids(self):
        Document = self.env["cun.erp.provider.document"]
        for partner in self:
            if not partner.vat:
                partner.cun_provider_document_ids = Document.browse()
                continue
            normalized_vat = "".join((partner.vat or "").split()).upper()
            documents = Document.search(
                [
                    ("application_id.vat", "=", normalized_vat),
                    ("application_id.state", "=", "approved"),
                ]
            )
            partner.cun_provider_document_ids = documents

