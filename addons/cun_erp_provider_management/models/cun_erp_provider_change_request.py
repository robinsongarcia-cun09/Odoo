
from markupsafe import Markup, escape

from odoo import api, fields, models, Command
from odoo.exceptions import UserError, ValidationError

from ..services.s3_service import CunS3Error, CunS3Service
from ..services.url_service import CunUrlService


class CunErpProviderChangeRequest(models.Model):
    _name = "cun.erp.provider.change.request"
    _description = "CUN Provider Profile Change Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    name = fields.Char(
        string="Solicitud de cambio",
        required=True,
        readonly=True,
        copy=False,
        default="New",
        tracking=True,
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Proveedor",
        required=True,
        index=True,
        tracking=True,
        ondelete="restrict",
    )
    application_id = fields.Many2one(
        "cun.erp.provider.application",
        string="Solicitud de proveedor aprobada",
        required=True,
        readonly=True,
        index=True,
        ondelete="restrict",
    )
    requested_by_id = fields.Many2one(
        "res.users",
        string="Solicitado por",
        default=lambda self: self.env.user,
        readonly=True,
    )

    state = fields.Selection(
        [
            ("draft", "Borrador"),
            ("sent", "Enviada"),
            ("under_review", "En revisión"),
            ("approved", "Aprobada"),
            ("rejected", "Rechazada"),
        ],
        default="draft",
        required=True,
        tracking=True,
        index=True,
    )

    request_type = fields.Selection(
        [
            ("categories", "Categorías"),
            ("tax", "Información tributaria"),
            ("bank", "Información bancaria"),
            ("documents", "Documentos"),
            ("mixed", "Solicitud histórica múltiple"),
        ],
        string="Tipo de solicitud",
        tracking=True,
        index=True,
        copy=False,
        help=(
            "Desde v157 cada solicitud nueva corresponde a una sola sección "
            "del Perfil de proveedor CUN."
        ),
    )

    change_categories = fields.Boolean(string="Modificar categorías")
    proposed_category_ids = fields.Many2many(
        "res.partner.category",
        "cun_provider_change_category_rel",
        "change_request_id",
        "category_id",
        string="Subcategorías propuestas",
        domain=[
            ("cun_is_provider_category", "=", True),
            ("parent_id", "!=", False),
        ],
    )

    change_tax = fields.Boolean(string="Modificar información tributaria")
    proposed_major_contributor = fields.Selection(
        [("yes", "Sí"), ("no", "No")],
        string="Gran contribuyente propuesto",
    )
    proposed_self_retainer = fields.Selection(
        [("yes", "Sí"), ("no", "No")],
        string="Autorretenedor propuesto",
    )
    proposed_tax_company_type = fields.Selection(
        [
            ("Común", "Común"),
            ("Régimen de tributación simple", "Régimen de tributación simple"),
            ("Sin ánimo de lucro", "Sin ánimo de lucro"),
        ],
        string="Tipo de empresa propuesto",
    )
    proposed_vat_regime = fields.Selection(
        [
            ("Común", "Común"),
            ("Simplificado", "Simplificado"),
            ("Ninguno", "Ninguno"),
        ],
        string="Régimen IVA propuesto",
    )

    change_bank = fields.Boolean(string="Modificar información bancaria")
    proposed_bank_id = fields.Many2one(
        "res.bank",
        string="Banco propuesto",
        domain=[("cun_is_financial_portal_bank", "=", True), ("active", "=", True)],
    )
    proposed_bank_account_number = fields.Char(string="Número de cuenta propuesto")
    proposed_bank_account_type = fields.Selection(
        [("Ahorros", "Ahorros"), ("Corriente", "Corriente")],
        string="Tipo de cuenta propuesto",
    )
    proposed_bank_account_name = fields.Char(string="Nombre de la cuenta propuesto")

    change_documents = fields.Boolean(string="Modificar documentos")
    pending_document_ids = fields.One2many(
        "cun.erp.provider.change.document",
        "request_id",
        string="Documentos pendientes",
        readonly=True,
    )

    submitted_at = fields.Datetime(readonly=True)
    review_started_at = fields.Datetime(readonly=True)
    approved_at = fields.Datetime(readonly=True)
    approved_by_id = fields.Many2one("res.users", readonly=True)
    rejected_at = fields.Datetime(readonly=True)
    rejected_by_id = fields.Many2one("res.users", readonly=True)
    rejection_reason = fields.Text(readonly=True)

    submission_email_state = fields.Selection(
        [("pending", "Pendiente"), ("sent", "Enviado"), ("error", "Error")],
        default="pending",
        readonly=True,
    )
    submission_email_error = fields.Text(readonly=True)
    submission_activity_state = fields.Selection(
        [("pending", "Pendiente"), ("created", "Creada"), ("error", "Error")],
        default="pending",
        readonly=True,
    )
    submission_activity_error = fields.Text(readonly=True)

    decision_email_state = fields.Selection(
        [("pending", "Pendiente"), ("sent", "Enviado"), ("error", "Error")],
        default="pending",
        readonly=True,
    )
    decision_email_error = fields.Text(readonly=True)

    @api.model
    def _request_type_from_values(self, vals):
        selected = []
        mapping = [
            ("change_categories", "categories"),
            ("change_tax", "tax"),
            ("change_bank", "bank"),
            ("change_documents", "documents"),
        ]
        for flag, request_type in mapping:
            if vals.get(flag):
                selected.append(request_type)
        return selected[0] if len(selected) == 1 else "mixed"

    @api.model
    def _apply_request_type_flags(self, vals):
        request_type = vals.get("request_type")
        mapping = {
            "categories": "change_categories",
            "tax": "change_tax",
            "bank": "change_bank",
            "documents": "change_documents",
        }
        if request_type in mapping:
            for flag in mapping.values():
                vals[flag] = flag == mapping[request_type]
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        sequence = self.env.ref(
            "cun_erp_provider_management.seq_cun_erp_provider_change_request"
        )
        normalized = []
        for incoming in vals_list:
            vals = dict(incoming)
            if vals.get("name", "New") == "New":
                vals["name"] = sequence.next_by_id()
            if not vals.get("request_type"):
                vals["request_type"] = self._request_type_from_values(vals)
            vals = self._apply_request_type_flags(vals)
            normalized.append(vals)

        records = super().create(normalized)
        records._check_single_active_request()
        return records

    def write(self, vals):
        values = dict(vals)
        if values.get("request_type"):
            values = self._apply_request_type_flags(values)
        result = super().write(values)
        if {"partner_id", "state", "request_type"} & set(values):
            self._check_single_active_request()
        return result

    @api.constrains("partner_id", "state", "request_type")
    def _check_single_active_request(self):
        """Allow one active request per provider AND per profile section."""
        active_states = {"draft", "sent", "under_review"}
        managed_types = {"categories", "tax", "bank", "documents"}

        for record in self:
            if (
                not record.partner_id
                or record.state not in active_states
                or record.request_type not in managed_types
            ):
                continue

            duplicate = self.search_count(
                [
                    ("id", "!=", record.id),
                    ("partner_id", "=", record.partner_id.id),
                    ("request_type", "=", record.request_type),
                    ("state", "in", list(active_states)),
                ]
            )
            if duplicate:
                label = dict(self._fields["request_type"].selection).get(
                    record.request_type,
                    record.request_type,
                )
                raise ValidationError(
                    "El proveedor ya tiene una solicitud activa para %s." % label
                )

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
            "cun_erp_provider_management.cun_erp_provider_change_request_action",
            raise_if_not_found=False,
        )
        action_part = f"&action={action.id}" if action else ""
        return CunUrlService(self.env).internal_url(
            f"/web#id={self.id}&model={self._name}&view_type=form{action_part}"
        )

    def _get_portal_url(self):
        self.ensure_one()
        return CunUrlService(self.env).portal_url(
            f"/my/proveedor/cambios/{self.id}"
        )

    def _selected_blocks(self):
        self.ensure_one()
        labels = {
            "categories": "Categorías",
            "tax": "Información tributaria",
            "bank": "Información bancaria",
            "documents": "Documentos",
        }
        if self.request_type in labels:
            return [labels[self.request_type]]

        # Backward compatibility for historical multi-block requests.
        blocks = []
        if self.change_categories:
            blocks.append("Categorías")
        if self.change_tax:
            blocks.append("Información tributaria")
        if self.change_bank:
            blocks.append("Información bancaria")
        if self.change_documents:
            blocks.append("Documentos")
        return blocks

    def _validate_request(self):
        for record in self:
            if not any(
                [
                    record.change_categories,
                    record.change_tax,
                    record.change_bank,
                    record.change_documents,
                ]
            ):
                raise ValidationError(
                    "Seleccione al menos un bloque para solicitar modificación."
                )

            if record.change_categories:
                categories = record.proposed_category_ids.filtered(
                    lambda category: category.cun_is_provider_category
                    and category.parent_id
                )
                if not categories:
                    raise ValidationError(
                        "Seleccione al menos una subcategoría propuesta."
                    )
                if len(categories) != len(record.proposed_category_ids):
                    raise ValidationError(
                        "Solo se permiten subcategorías válidas de proveedor."
                    )

            if record.change_tax:
                missing = []
                for value, label in [
                    (record.proposed_major_contributor, "Gran contribuyente"),
                    (record.proposed_self_retainer, "Autorretenedor"),
                    (record.proposed_tax_company_type, "Tipo de empresa"),
                    (record.proposed_vat_regime, "Régimen IVA"),
                ]:
                    if not value:
                        missing.append(label)
                if missing:
                    raise ValidationError(
                        "Complete la información tributaria propuesta: "
                        + ", ".join(missing)
                    )

            if record.change_bank:
                missing = []
                for value, label in [
                    (record.proposed_bank_id, "Banco"),
                    (record.proposed_bank_account_number, "Número de cuenta"),
                    (record.proposed_bank_account_type, "Tipo de cuenta"),
                    (record.proposed_bank_account_name, "Nombre de la cuenta"),
                ]:
                    if not value:
                        missing.append(label)
                if missing:
                    raise ValidationError(
                        "Complete la información bancaria propuesta: "
                        + ", ".join(missing)
                    )
                if not record.proposed_bank_id.cun_is_financial_portal_bank or not record.proposed_bank_id.active:
                    raise ValidationError(
                        "El banco propuesto no pertenece al catálogo CUN."
                    )

            if record.change_documents:
                pending = record.pending_document_ids.filtered(
                    lambda document: document.s3_state == "pending"
                )
                if not pending:
                    raise ValidationError(
                        "Cargue al menos un documento para solicitar modificación."
                    )
                bank_reference = pending.filtered(
                    lambda document: document.document_type == "bank_reference"
                )[:1]
                if bank_reference:
                    if not bank_reference.expedition_date:
                        raise ValidationError(
                            "La Referencia bancaria requiere fecha de expedición."
                        )
                    today = fields.Date.context_today(record)
                    delta = (today - bank_reference.expedition_date).days
                    if delta < 0:
                        raise ValidationError(
                            "La fecha de la Referencia bancaria no puede ser futura."
                        )
                    if delta > 30:
                        raise ValidationError(
                            "La Referencia bancaria no puede tener más de 30 días."
                        )
        return True

    def _schedule_approver_activities(self):
        self.ensure_one()
        approvers = self._get_approver_users()
        if not approvers:
            self.write(
                {
                    "submission_activity_state": "error",
                    "submission_activity_error": (
                        "No hay usuarios activos en el grupo Aprobador de proveedores."
                    ),
                }
            )
            return False

        errors = []
        for user in approvers:
            try:
                self.activity_schedule(
                    "mail.mail_activity_data_todo",
                    user_id=user.id,
                    summary="Revisar solicitud de cambio de proveedor CUN",
                    note=(
                        f"{self.name} - {self.partner_id.display_name}. "
                        f"Bloques: {', '.join(self._selected_blocks())}."
                    ),
                )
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
        return True

    def _send_submission_email(self):
        self.ensure_one()
        template = self.env.ref(
            "cun_erp_provider_management.mail_template_provider_change_submission",
            raise_if_not_found=False,
        )
        approvers = self._get_approver_users()
        emails = [email for email in approvers.mapped("email") if email]

        if not template or not emails:
            self.write(
                {
                    "submission_email_state": "error",
                    "submission_email_error": (
                        "Falta plantilla o aprobadores con correo configurado."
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
            }
        )
        return True

    def _send_decision_email(self):
        self.ensure_one()
        xmlid = (
            "cun_erp_provider_management.mail_template_provider_change_approved"
            if self.state == "approved"
            else "cun_erp_provider_management.mail_template_provider_change_rejected"
        )
        template = self.env.ref(xmlid, raise_if_not_found=False)
        if not template:
            self.write(
                {
                    "decision_email_state": "error",
                    "decision_email_error": "No se encontró la plantilla de decisión.",
                }
            )
            return False
        try:
            template.send_mail(self.id, force_send=True, raise_exception=True)
        except Exception as error:
            self.write(
                {
                    "decision_email_state": "error",
                    "decision_email_error": str(error),
                }
            )
            return False

        self.write(
            {
                "decision_email_state": "sent",
                "decision_email_error": False,
            }
        )
        return True

    def action_submit(self):
        for record in self:
            if record.state != "draft":
                raise UserError("Solo una solicitud en Borrador puede enviarse.")
            record._validate_request()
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
            record.message_post(
                body=Markup(
                    "<p>Solicitud de cambio enviada desde Portal.</p>"
                    "<p><strong>Bloques:</strong> {}</p>"
                ).format(escape(", ".join(record._selected_blocks())))
            )
        return True

    def action_start_review(self):
        for record in self:
            if record.state != "sent":
                raise UserError(
                    "Solo las solicitudes Enviadas pueden iniciar revisión."
                )
            record.write(
                {
                    "state": "under_review",
                    "review_started_at": fields.Datetime.now(),
                }
            )
        return True

    def _snapshot_for_trace(self):
        self.ensure_one()
        application = self.application_id
        return {
            "categories": sorted(
                (
                    f"{category.parent_id.name} / {category.name}"
                    if category.parent_id
                    else category.name
                )
                for category in application.category_ids.filtered(
                    lambda category: category.parent_id
                    and category.cun_is_provider_category
                )
            ),
            "tax": {
                "Gran contribuyente": application.major_contributor,
                "Autorretenedor": application.self_retainer,
                "Tipo de empresa": application.tax_company_type,
                "Régimen IVA": application.vat_regime,
            },
            "bank": {
                "Banco": application.bank_id.display_name or "",
                "Número de cuenta": application.bank_account_number or "",
                "Tipo de cuenta": application.bank_account_type or "",
                "Nombre de la cuenta": application.bank_account_name or "",
            },
            "documents": sorted(
                application.document_ids.filtered(
                    lambda document: document.upload_state == "uploaded"
                ).mapped("document_type")
            ),
        }

    def _apply_categories(self):
        self.ensure_one()
        application = self.application_id.sudo()
        partner = self.partner_id.sudo()

        new_subcategories = self.proposed_category_ids.sudo().filtered(
            lambda category: category.cun_is_provider_category and category.parent_id
        )
        new_partner_categories = new_subcategories | new_subcategories.mapped("parent_id")

        old_cun_categories = partner.category_id.filtered(
            lambda category: category.cun_is_provider_category
        )

        commands = [Command.unlink(category.id) for category in old_cun_categories]
        commands += [Command.link(category.id) for category in new_partner_categories]
        partner.write({"category_id": commands})
        application.with_context(cun_skip_partner_sync=True).write({"category_ids": [Command.set(new_subcategories.ids)]})

    def _apply_tax(self):
        self.ensure_one()
        application = self.application_id.sudo()
        application.with_context(cun_skip_partner_sync=True).write(
            {
                "major_contributor": self.proposed_major_contributor,
                "self_retainer": self.proposed_self_retainer,
                "tax_company_type": self.proposed_tax_company_type,
                "vat_regime": self.proposed_vat_regime,
            }
        )
        application._apply_colombian_tax_mapping(self.partner_id.sudo())

    def _apply_bank(self):
        self.ensure_one()
        application = self.application_id.sudo()
        partner = self.partner_id.sudo()
        BankAccount = self.env["res.partner.bank"].sudo()

        old_account = BankAccount.search(
            [
                ("partner_id", "=", partner.id),
                ("bank_id", "=", application.bank_id.id),
                ("acc_number", "=", application.bank_account_number),
            ],
            limit=1,
        )

        target_account = BankAccount.search(
            [
                ("partner_id", "=", partner.id),
                ("bank_id", "=", self.proposed_bank_id.id),
                ("acc_number", "=", self.proposed_bank_account_number),
            ],
            limit=1,
        )

        values = {
            "partner_id": partner.id,
            "bank_id": self.proposed_bank_id.id,
            "acc_number": self.proposed_bank_account_number,
        }
        if "acc_holder_name" in BankAccount._fields:
            values["acc_holder_name"] = self.proposed_bank_account_name
        if "cun_account_type" in BankAccount._fields:
            values["cun_account_type"] = self.proposed_bank_account_type

        if target_account:
            target_account.write(values)
        elif old_account:
            old_account.write(values)
            target_account = old_account
        else:
            target_account = BankAccount.create(values)

        application.with_context(cun_skip_partner_sync=True).write(
            {
                "bank_id": self.proposed_bank_id.id,
                "bank_account_number": self.proposed_bank_account_number,
                "bank_account_type": self.proposed_bank_account_type,
                "bank_account_name": self.proposed_bank_account_name,
            }
        )
        return target_account

    def _delete_s3_key_best_effort(self, storage_key, bucket=False):
        if not storage_key:
            return True
        try:
            CunS3Service(self.env).delete(storage_key, bucket=bucket or None)
            return True
        except CunS3Error as error:
            self.message_post(
                body=Markup(
                    "<p><strong>Advertencia S3:</strong> no se pudo eliminar "
                    "el archivo oficial anterior.</p><p>{}</p>"
                ).format(escape(str(error)))
            )
            return False

    def _apply_documents(self):
        self.ensure_one()
        Document = self.env["cun.erp.provider.document"].sudo()
        application = self.application_id.sudo()

        for pending in self.pending_document_ids.sudo().filtered(
            lambda document: document.s3_state == "pending"
        ):
            official = application.document_ids.filtered(
                lambda document: document.document_type == pending.document_type
            )[:1]
            old_storage_key = official.storage_key if official else False
            old_s3_bucket = official.s3_bucket if official else False

            values = {
                "application_id": application.id,
                "document_type": pending.document_type,
                "storage_key": pending.storage_key,
                "s3_custom_name": pending.s3_custom_name,
                "s3_bucket": pending.s3_bucket,
                "filename": pending.filename,
                "mime_type": pending.mime_type,
                "size": pending.size,
                "expedition_date": pending.expedition_date,
                "upload_state": "uploaded",
                "error_message": False,
                "uploaded_at": pending.uploaded_at,
                "s3_response_data": pending.s3_response_data,
            }

            if official:
                official.write(values)
            else:
                official = Document.create(values)

            pending.write(
                {
                    "s3_state": "applied",
                    "applied_document_id": official.id,
                }
            )

            if old_storage_key and old_storage_key != pending.storage_key:
                self._delete_s3_key_best_effort(old_storage_key, old_s3_bucket)

    def _post_partner_approval_trace(self, before, after):
        self.ensure_one()
        items = []

        if self.change_categories and before["categories"] != after["categories"]:
            items.append(
                (
                    "Categorías / subcategorías",
                    ", ".join(before["categories"]) or "—",
                    ", ".join(after["categories"]) or "—",
                )
            )

        if self.change_tax:
            for label in before["tax"]:
                if before["tax"][label] != after["tax"][label]:
                    items.append(
                        (
                            label,
                            before["tax"][label] or "—",
                            after["tax"][label] or "—",
                        )
                    )

        if self.change_bank:
            for label in before["bank"]:
                if before["bank"][label] != after["bank"][label]:
                    items.append(
                        (
                            label,
                            before["bank"][label] or "—",
                            after["bank"][label] or "—",
                        )
                    )

        if self.change_documents:
            pending_types = self.pending_document_ids.filtered(
                lambda document: document.s3_state == "applied"
            ).mapped("document_type")
            labels = dict(
                self.env["cun.erp.provider.change.document"]._fields[
                    "document_type"
                ].selection
            )
            if pending_types:
                items.append(
                    (
                        "Documentos reemplazados",
                        "Documento oficial anterior",
                        ", ".join(labels.get(item, item) for item in pending_types),
                    )
                )

        html_items = Markup("").join(
            Markup("<li><strong>{}</strong>: {} &rarr; {}</li>").format(
                escape(label),
                escape(str(old)),
                escape(str(new)),
            )
            for label, old, new in items
        )

        self.partner_id.message_post(
            body=Markup(
                "<p><strong>Cambios de proveedor aprobados - {}</strong></p>"
                "<ul>{}</ul>"
                "<p><small>Solicitud: {}</small></p>"
                "<p><small>Aprobado por: {}</small></p>"
            ).format(
                escape(self.name),
                html_items,
                escape(self.name),
                escape(self.env.user.display_name),
            )
        )

    def action_approve(self):
        for record in self:
            if record.state != "under_review":
                raise UserError(
                    "Solo una solicitud En revisión puede aprobarse."
                )

            record._validate_request()
            before = record._snapshot_for_trace()

            # Each block is isolated only to produce a precise functional
            # message. Any exception still rolls back the whole Odoo request,
            # so no partial approval is committed.
            try:
                if record.change_categories:
                    record._apply_categories()
            except Exception as error:
                raise UserError(
                    f"No fue posible aplicar Categorías / subcategorías: {error}"
                ) from error

            try:
                if record.change_tax:
                    record._apply_tax()
            except Exception as error:
                raise UserError(
                    f"No fue posible aplicar Información tributaria: {error}"
                ) from error

            try:
                if record.change_bank:
                    record._apply_bank()
            except Exception as error:
                raise UserError(
                    f"No fue posible aplicar Información bancaria: {error}"
                ) from error

            try:
                if record.change_documents:
                    record._apply_documents()
            except Exception as error:
                raise UserError(
                    f"No fue posible aplicar Documentos: {error}"
                ) from error

            try:
                partner_sudo = record.partner_id.sudo()
                application_sudo = record.application_id.sudo()
                partner_sudo.write(
                    {
                        "cun_financial_portal_source_data": (
                            application_sudo._get_partner_source_snapshot()
                        )
                    }
                )
            except Exception as error:
                raise UserError(
                    f"Los cambios se calcularon, pero falló la actualización "
                    f"de la trazabilidad del contacto: {error}"
                ) from error

            after = record._snapshot_for_trace()
            record.write(
                {
                    "state": "approved",
                    "approved_at": fields.Datetime.now(),
                    "approved_by_id": self.env.user.id,
                    "decision_email_state": "pending",
                    "decision_email_error": False,
                }
            )
            if record.application_id.cun_origin == "migration":
                record.application_id._cun_sync_migration_completion()
            record._post_partner_approval_trace(before, after)
            record.message_post(
                body=Markup(
                    "<p>Solicitud de cambio aprobada y aplicada automáticamente.</p>"
                    "<p><strong>Proveedor:</strong> {}</p>"
                ).format(escape(record.partner_id.display_name))
            )
            record._send_decision_email()
        return True

    def _cleanup_rejected_documents(self):
        self.ensure_one()
        errors = []
        for document in self.pending_document_ids.filtered(
            lambda item: item.s3_state in {"pending", "cleanup_error"}
        ):
            try:
                document._delete_from_s3(raise_exception=False)
                if document.s3_state == "cleanup_error":
                    errors.append(document.cleanup_error or document.filename)
            except Exception as error:
                errors.append(str(error))
        if errors:
            self.message_post(
                body=Markup(
                    "<p><strong>Advertencia:</strong> la solicitud fue rechazada, "
                    "pero quedaron errores de limpieza S3.</p><p>{}</p>"
                ).format(escape(" | ".join(errors)))
            )

    def action_open_reject_wizard(self):
        self.ensure_one()
        if self.state != "under_review":
            raise UserError(
                "Solo una solicitud En revisión puede rechazarse."
            )
        view = self.env.ref(
            "cun_erp_provider_management.cun_erp_provider_change_rejection_wizard_view_form"
        )
        return {
            "type": "ir.actions.act_window",
            "name": "Rechazar solicitud de cambio",
            "res_model": "cun.erp.provider.change.rejection.wizard",
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "new",
            "context": {"default_change_request_id": self.id},
        }

    def action_reject(self, reason):
        for record in self:
            if record.state != "under_review":
                raise UserError(
                    "Solo una solicitud En revisión puede rechazarse."
                )
            if not reason or not reason.strip():
                raise ValidationError("El motivo de rechazo es obligatorio.")

            record._cleanup_rejected_documents()
            record.write(
                {
                    "state": "rejected",
                    "rejected_at": fields.Datetime.now(),
                    "rejected_by_id": self.env.user.id,
                    "rejection_reason": reason.strip(),
                    "decision_email_state": "pending",
                    "decision_email_error": False,
                }
            )
            record.message_post(
                body=Markup(
                    "<p>Solicitud de cambio rechazada.</p>"
                    "<p><strong>Motivo:</strong> {}</p>"
                ).format(escape(reason.strip()))
            )
            record._send_decision_email()
        return True

    def action_open_partner(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Proveedor",
            "res_model": "res.partner",
            "res_id": self.partner_id.id,
            "view_mode": "form",
            "target": "current",
        }
