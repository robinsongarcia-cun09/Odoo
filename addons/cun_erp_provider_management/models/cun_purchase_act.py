import base64
import binascii
import logging
import re

from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..services.s3_service import CunS3Error, CunS3Service
from ..services.url_service import CunUrlService


_logger = logging.getLogger(__name__)


# Revision used to invalidate only non-final PDFs generated with an older
# rendering strategy.  Final documents already signed by both parties are
# deliberately never regenerated automatically.
_CUN_PDF_RENDER_REVISION = 3


class CunPurchaseOrderAct(models.Model):
    _name = "cun.purchase.order.act"
    _description = "Acta de Orden de compra CUN"
    _order = "order_id desc, sequence, id"

    order_id = fields.Many2one(
        "purchase.order",
        string="Orden de compra",
        required=True,
        ondelete="cascade",
        index=True,
        check_company=True,
    )
    company_id = fields.Many2one(
        related="order_id.company_id",
        store=True,
        readonly=True,
        index=True,
    )
    po_sent_at = fields.Datetime(
        related="order_id.cun_po_sent_at",
        string="OC CUN enviada",
        readonly=True,
    )
    sequence = fields.Integer(default=10)
    act_type = fields.Selection(
        [("initial", "Acta Inicial"), ("final", "Acta Final")],
        string="Tipo de acta",
        required=True,
        default="initial",
        index=True,
    )
    state = fields.Selection(
        [
            ("pending_cun", "Pendiente firma CUN"),
            ("pending_provider", "Pendiente firma proveedor"),
            ("signed", "Firmada"),
            ("cancelled", "Cancelada"),
        ],
        string="Estado",
        required=True,
        default="pending_cun",
        index=True,
    )

    # Snapshot de ubicación / ciudad utilizado por el documento.
    work_location_id = fields.Many2one(
        "hr.work.location",
        string="Ubicación de trabajo",
        readonly=True,
        copy=False,
    )
    city_name = fields.Char(string="Ciudad", readonly=True, copy=False)

    # Evidencia de firma CUN. La imagen de firma NO se guarda como binario en
    # PostgreSQL: solo se conserva su clave S3 y el snapshot textual.
    cun_signed_by_user_id = fields.Many2one(
        "res.users",
        string="Firmado CUN por",
        readonly=True,
        copy=False,
    )
    cun_signed_by_name = fields.Char(string="Nombre firmante CUN", readonly=True, copy=False)
    cun_signed_document = fields.Char(string="Documento firmante CUN", readonly=True, copy=False)
    cun_signed_position = fields.Char(string="Cargo firmante CUN", readonly=True, copy=False)
    cun_signed_at = fields.Datetime(string="Fecha firma CUN", readonly=True, copy=False)
    cun_signature_storage_key = fields.Char(
        string="S3 firma CUN",
        readonly=True,
        copy=False,
        groups="base.group_system",
    )
    cun_signature_s3_bucket = fields.Char(
        string="Bucket firma CUN",
        readonly=True,
        copy=False,
        groups="base.group_system",
    )

    # Evidencia de firma de la contraparte/proveedor.
    provider_signed_by_user_id = fields.Many2one(
        "res.users",
        string="Usuario Portal firmante",
        readonly=True,
        copy=False,
        help="Usuario Portal autenticado que realizó la firma de la contraparte.",
    )
    provider_signed_by_name = fields.Char(
        string="Nombre representante proveedor",
        readonly=True,
        copy=False,
    )
    provider_signed_document = fields.Char(
        string="Documento representante proveedor",
        readonly=True,
        copy=False,
    )
    provider_signed_position = fields.Char(
        string="Cargo representante proveedor",
        readonly=True,
        copy=False,
    )
    provider_signed_at = fields.Datetime(
        string="Fecha firma proveedor",
        readonly=True,
        copy=False,
    )
    provider_invited_at = fields.Datetime(
        string="Fecha envío al proveedor", readonly=True, copy=False
    )
    provider_invited_by_user_id = fields.Many2one(
        "res.users", string="Enviado al proveedor por", readonly=True, copy=False
    )
    provider_invited_email = fields.Char(
        string="Correo de envío", readonly=True, copy=False
    )
    provider_signature_storage_key = fields.Char(
        string="S3 firma proveedor",
        readonly=True,
        copy=False,
        groups="base.group_system",
    )
    provider_signature_s3_bucket = fields.Char(
        string="Bucket firma proveedor",
        readonly=True,
        copy=False,
        groups="base.group_system",
    )

    # Versiones PDF. Todo el documento vive en S3; Odoo conserva metadata.
    draft_storage_key = fields.Char(
        string="S3 borrador",
        readonly=True,
        copy=False,
        groups="base.group_system",
    )
    draft_s3_bucket = fields.Char(
        string="Bucket borrador",
        readonly=True,
        copy=False,
        groups="base.group_system",
    )
    cun_signed_storage_key = fields.Char(
        string="S3 firmado CUN",
        readonly=True,
        copy=False,
        groups="base.group_system",
    )
    cun_signed_s3_bucket = fields.Char(
        string="Bucket firmado CUN",
        readonly=True,
        copy=False,
        groups="base.group_system",
    )
    final_storage_key = fields.Char(
        string="S3 final firmado",
        readonly=True,
        copy=False,
        groups="base.group_system",
    )
    final_s3_bucket = fields.Char(
        string="Bucket final",
        readonly=True,
        copy=False,
        groups="base.group_system",
    )
    pdf_render_revision = fields.Integer(
        string="Revisión técnica PDF",
        default=0,
        readonly=True,
        copy=False,
        groups="base.group_system",
        help=(
            "Versión interna del renderizado del Acta. Se usa para regenerar "
            "de forma controlada borradores o documentos firmados solo por CUN "
            "cuando cambia el tratamiento de codificación del PDF."
        ),
    )

    order_cancelled = fields.Boolean(
        string="OC cancelada", readonly=True, copy=False, index=True
    )
    cancelled_at = fields.Datetime(string="Fecha cancelación", readonly=True, copy=False)
    cancelled_by_user_id = fields.Many2one(
        "res.users", string="Cancelada por", readonly=True, copy=False
    )
    cancelled_previous_state = fields.Selection(
        [
            ("pending_cun", "Pendiente firma CUN"),
            ("pending_provider", "Pendiente firma proveedor"),
            ("signed", "Firmada"),
        ],
        string="Estado previo a cancelación",
        readonly=True,
        copy=False,
    )
    is_required = fields.Boolean(
        string="Requerida", compute="_compute_is_required", store=True, index=True
    )

    @api.depends("order_id.cun_require_initial_act", "order_id.cun_require_final_act", "act_type")
    def _compute_is_required(self):
        for act in self:
            act.is_required = bool(
                (act.act_type == "initial" and act.order_id.cun_require_initial_act)
                or (act.act_type == "final" and act.order_id.cun_require_final_act)
            )

    def _cun_act_label(self):
        self.ensure_one()
        return dict(self._fields["act_type"].selection).get(self.act_type, _("Acta"))

    document_filename = fields.Char(
        string="Nombre del documento",
        compute="_compute_document_filename",
    )

    _cun_unique_initial_act = models.Constraint(
        "UNIQUE(order_id, act_type)",
        "Ya existe un acta de este tipo para la Orden de compra.",
    )

    @api.depends("order_id.name", "act_type", "state")
    def _compute_document_filename(self):
        for act in self:
            order_name = re.sub(r"[^A-Za-z0-9_-]+", "_", act.order_id.name or "OC")
            suffix = {
                "pending_cun": "BORRADOR",
                "pending_provider": "FIRMADA_CUN",
                "signed": "FIRMADA",
                "cancelled": "CANCELADA",
            }.get(act.state, "ACTA")
            prefix = "ACTA_FINAL" if act.act_type == "final" else "ACTA_INICIAL"
            act.document_filename = f"{prefix}_{order_name}_{suffix}.pdf"

    def _cun_current_pdf_metadata(self):
        self.ensure_one()
        secure = self.sudo()
        if secure.final_storage_key:
            return secure.final_storage_key, secure.final_s3_bucket, secure.document_filename
        if secure.cun_signed_storage_key:
            filename = secure.document_filename.replace("_FIRMADA.pdf", "_FIRMADA_CUN.pdf").replace("_CANCELADA.pdf", "_FIRMADA_CUN.pdf")
            return secure.cun_signed_storage_key, secure.cun_signed_s3_bucket, filename
        if secure.draft_storage_key:
            filename = secure.document_filename.replace("_FIRMADA_CUN.pdf", "_BORRADOR.pdf").replace("_FIRMADA.pdf", "_BORRADOR.pdf").replace("_CANCELADA.pdf", "_BORRADOR.pdf")
            return secure.draft_storage_key, secure.draft_s3_bucket, filename
        return False, False, secure.document_filename

    def _cun_current_pdf_content(self):
        self.ensure_one()
        secure = self.sudo()

        # PDFs generados antes de la revisión UTF-8 pueden contener mojibake
        # (p. ej. "VersiÃ³n").  Solo regeneramos automáticamente versiones que
        # todavía NO son el documento final firmado por ambas partes.
        if (
            secure.pdf_render_revision < _CUN_PDF_RENDER_REVISION
            and secure.state in ("pending_cun", "pending_provider")
        ):
            version = "cun_signed" if secure.state == "pending_provider" else "draft"
            secure._cun_store_pdf_version(version)

        key, bucket, filename = secure._cun_current_pdf_metadata()
        if not key:
            # Backfill/lazy generation for historical OCs upgraded to v151.
            secure._cun_store_pdf_version("draft")
            key, bucket, filename = secure._cun_current_pdf_metadata()
        try:
            content = CunS3Service(self.env).download_bytes(key, bucket=bucket or None)
        except CunS3Error as error:
            raise UserError(_("No fue posible recuperar el Acta desde AWS S3: %s") % error) from error
        if not content.startswith(b"%PDF-"):
            raise UserError(_("El archivo almacenado del Acta no corresponde a un PDF válido."))
        return content, filename or "Acta_CUN.pdf", "application/pdf"

    def _cun_signature_data_uri(self, side):
        """Return signature from S3 as a data URI for QWeb rendering."""
        self.ensure_one()
        secure = self.sudo()
        if side == "cun":
            key = secure.cun_signature_storage_key
            bucket = secure.cun_signature_s3_bucket
        else:
            key = secure.provider_signature_storage_key
            bucket = secure.provider_signature_s3_bucket
        if not key:
            return False
        try:
            content = CunS3Service(self.env).download_bytes(key, bucket=bucket or None)
        except CunS3Error as error:
            _logger.warning("No fue posible recuperar firma %s del acta %s: %s", side, self.id, error)
            return False
        return "data:image/png;base64,%s" % base64.b64encode(content).decode("ascii")

    def _cun_report_date(self):
        self.ensure_one()
        value = fields.Datetime.to_datetime(
            self.cun_signed_at or self.order_id.date_approve or fields.Datetime.now()
        )
        company_tz = getattr(self.order_id.company_id.partner_id, "tz", False)
        localized = fields.Datetime.context_timestamp(
            self.with_context(tz=company_tz or self.env.user.tz),
            value,
        )
        return localized.date()

    def _cun_report_date_text(self):
        self.ensure_one()
        value = self._cun_report_date()
        months = {
            1: "enero", 2: "febrero", 3: "marzo", 4: "abril",
            5: "mayo", 6: "junio", 7: "julio", 8: "agosto",
            9: "septiembre", 10: "octubre", 11: "noviembre", 12: "diciembre",
        }
        return f"{value.day} de {months[value.month]} de {value.year}"

    @api.model
    def _cun_work_location_city(self, location):
        """Resolve the Act city from the standard HR Work Location.

        The Work Location name is the primary business source requested by CUN
        (e.g. ARMENIA SEDE, BGA SEDE, BOGOTA SEDE A). Its address is only a
        fallback because several historical locations may share a company
        address that does not represent the actual campus city.
        """
        if not location:
            return _("Ciudad no informada")

        raw_name = re.sub(r"^CUN\s*-\s*", "", location.name or "", flags=re.I).strip()
        upper_name = raw_name.upper()

        prefix_aliases = (
            ("BOGOTA", "Bogotá"),
            ("BOGOTÁ", "Bogotá"),
            ("BGA", "Bucaramanga"),
            ("BUCARAMANGA", "Bucaramanga"),
            ("BQUILLA", "Barranquilla"),
            ("BARRANQUILLA", "Barranquilla"),
            ("CAD LETICIA", "Leticia"),
            ("LETICIA", "Leticia"),
            ("IBAGUE", "Ibagué"),
            ("IBAGUÉ", "Ibagué"),
            ("MONTERIA", "Montería"),
            ("MONTERÍA", "Montería"),
            ("MEDELLIN", "Medellín"),
            ("MEDELLÍN", "Medellín"),
            ("CHIA", "Chía"),
            ("CHÍA", "Chía"),
        )
        for prefix, city in prefix_aliases:
            if upper_name == prefix or upper_name.startswith(prefix + " "):
                return city

        # Standard pattern used by CUN work locations: "<CITY> SEDE ...".
        match = re.match(r"^(.*?)\s+SEDE(?:\s+.*)?$", raw_name, flags=re.I)
        if match and match.group(1).strip():
            city = match.group(1).strip()
            return city.title()

        address = location.address_id
        if address:
            city_id = getattr(address, "city_id", False)
            city = (city_id.name if city_id else False) or address.city
            if city:
                return city

        return raw_name or _("Ciudad no informada")

    def _cun_get_work_location_snapshot(self):
        self.ensure_one()
        request_record = self.order_id.cun_requisition_id
        location = request_record.cun_site_id if request_record else self.env["hr.work.location"]
        return location, self._cun_work_location_city(location)

    @api.model
    def _cun_decode_signature(self, signature_data):
        value = (signature_data or "").strip()
        prefix = "data:image/png;base64,"
        if not value.startswith(prefix):
            raise ValidationError(_("La firma debe generarse desde el recuadro de firma."))
        payload = value[len(prefix):]
        try:
            content = base64.b64decode(payload, validate=True)
        except (ValueError, binascii.Error) as error:
            raise ValidationError(_("La firma recibida no es válida.")) from error
        if not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValidationError(_("La firma debe enviarse como imagen PNG."))
        if len(content) > 2 * 1024 * 1024:
            raise ValidationError(_("La firma supera el tamaño máximo permitido de 2 MB."))
        return content

    def _cun_render_pdf(self):
        self.ensure_one()
        try:
            content, _report_type = (
                self.env["ir.actions.report"]
                .sudo()
                .with_context(
                    force_report_rendering=True,
                    cun_force_utf8_wkhtml=True,
                )
                ._render_qweb_pdf(
                    "cun_erp_provider_management.action_report_cun_purchase_initial_act",
                    [self.id],
                )
            )
        except Exception as error:
            raise UserError(_("No fue posible generar el PDF del Acta CUN: %s") % error) from error
        if not content or not content.startswith(b"%PDF-"):
            raise UserError(_("Odoo no generó un PDF válido para el Acta CUN."))
        return content

    def _cun_store_pdf_version(self, version):
        self.ensure_one()
        if version not in {"draft", "cun_signed", "final"}:
            raise ValidationError(_("Versión documental de Acta no soportada."))

        content = self._cun_render_pdf()
        order_name = self.order_id.name or f"PO_{self.order_id.id}"
        version_label = {
            "draft": "borrador",
            "cun_signed": "firmada_cun",
            "final": "firmada",
        }[version]
        service = CunS3Service(self.env)
        partner = self.order_id.partner_id.commercial_partner_id
        if partner:
            entity_id = service.opaque_entity_id("partner", "res.partner", partner.id)
        else:
            entity_id = service.opaque_entity_id(
                "purchase", "purchase.order", self.order_id.id
            )
        key = service.build_cun_object_key(
            entity_id=entity_id,
            role="proveedor",
            module_code="actas_cun",
            request_id=order_name,
            object_name=f"acta_{self.act_type}_{version_label}.pdf",
        )
        try:
            payload = service.upload_bytes(
                key,
                content,
                content_type="application/pdf",
                metadata={
                    "source": "odoo-cun-purchase-act",
                    "purchase_order": order_name,
                    "requisition": self.order_id.cun_requisition_id.name or "",
                    "act_type": self.act_type,
                    "version": version,
                },
            )
        except CunS3Error as error:
            raise UserError(_("No fue posible guardar el Acta CUN en AWS S3: %s") % error) from error

        vals = {
            f"{version}_storage_key" if version != "cun_signed" else "cun_signed_storage_key": key,
            f"{version}_s3_bucket" if version != "cun_signed" else "cun_signed_s3_bucket": payload.get("bucket"),
            "pdf_render_revision": _CUN_PDF_RENDER_REVISION,
        }
        # Avoid tracking technical S3 metadata in normal business UI.
        self.sudo().write(vals)
        return content

    def _cun_upload_signature(self, side, content):
        self.ensure_one()
        if side not in {"cun", "provider"}:
            raise ValidationError(_("Tipo de firmante no soportado."))
        service = CunS3Service(self.env)
        partner = self.order_id.partner_id.commercial_partner_id
        if partner:
            entity_id = service.opaque_entity_id("partner", "res.partner", partner.id)
        else:
            entity_id = service.opaque_entity_id(
                "purchase", "purchase.order", self.order_id.id
            )
        key = service.build_cun_object_key(
            entity_id=entity_id,
            role="proveedor",
            module_code="actas_cun",
            request_id=self.order_id.name or f"po_{self.order_id.id}",
            object_name=f"firma_{side}.png",
        )
        try:
            payload = service.upload_bytes(
                key,
                content,
                content_type="image/png",
                metadata={
                    "source": "odoo-cun-purchase-act-signature",
                    "purchase_order": self.order_id.name or "",
                    "side": side,
                },
            )
        except CunS3Error as error:
            raise UserError(_("No fue posible guardar la firma en AWS S3: %s") % error) from error
        return key, payload.get("bucket")

    def _cun_check_internal_read_access(self):
        self.ensure_one()
        user = self.env.user
        if user.has_group("base.group_system"):
            return True
        # The PO access check remains standard; signer/integral roles are extra.
        if not (
            user.has_group("purchase.group_purchase_user")
            or user.has_group("cun_erp_provider_management.group_cun_act_signer")
            or user.has_group("cun_erp_provider_management.group_cun_integral_flow_manager")
        ):
            raise AccessError(_("No tiene permisos para consultar Actas de compra CUN."))
        self.order_id.check_access("read")
        return True

    def _cun_check_can_sign_cun(self):
        self.ensure_one()
        user = self.env.user
        if not (
            user.has_group("cun_erp_provider_management.group_cun_act_signer")
            or user.has_group("cun_erp_provider_management.group_cun_integral_flow_manager")
            or user.has_group("base.group_system")
        ):
            raise AccessError(_("Solo un Firmante de Actas CUN puede realizar esta firma."))
        if self.order_cancelled or self.order_id.state == "cancel":
            raise UserError(_("La Orden de compra está cancelada; el Acta queda solo como histórico."))
        if not self.is_required:
            raise UserError(_("Esta Acta no está seleccionada como requerida en la Orden de compra."))
        if self.state != "pending_cun":
            raise UserError(_("El Acta ya no está pendiente de firma CUN."))
        if self.act_type == 'final' and not self.order_id._cun_receipt_is_fully_accepted():
            raise UserError(_(
                'El Acta Final se firma después de completar la recepción de bienes '
                'y/o servicios. Valide primero el recibido correspondiente.'
            ))
        return True

    def _cun_default_internal_signer_values(self):
        self.ensure_one()
        user = self.env.user
        employees = self.env["hr.employee"].sudo().search(
            [("user_id", "=", user.id)],
            order="id desc",
        )
        employee = employees.filtered(
            lambda item: item.company_id == self.order_id.company_id
        )[:1] or employees[:1]

        partner = user.partner_id.sudo()
        request_record = self.order_id.cun_requisition_id.sudo()
        related_employees = self.env["hr.employee"]
        if request_record:
            for field_name in (
                "cun_requester_employee_id",
                "cun_vicerrector_employee_id",
                "cun_manager_employee_id",
            ):
                candidate = getattr(request_record, field_name, False)
                if candidate and getattr(candidate, "user_id", False) == user:
                    related_employees |= candidate.sudo()
        identity_employee = employee or related_employees[:1]

        document = (
            (getattr(identity_employee, "identification_id", False) if identity_employee else False)
            or getattr(partner, "vat", False)
            or (
                getattr(identity_employee.work_contact_id, "vat", False)
                if identity_employee and identity_employee.work_contact_id
                else False
            )
            or ""
        )
        position = (
            (getattr(identity_employee, "job_title", False) if identity_employee else False)
            or (identity_employee.job_id.name if identity_employee and identity_employee.job_id else "")
            or getattr(partner, "function", False)
            or ""
        )
        signer_name = (
            (identity_employee.name if identity_employee else False)
            or user.display_name
            or ""
        )
        return {
            "name": signer_name,
            "document": document,
            "position": position,
        }

    @staticmethod
    def _cun_validate_signer_fields(name, document, position):
        """Validate new signatures only; do not modify previously signed acts."""
        if not name or not document or not position:
            raise ValidationError(_(
                'Nombre, número de documento y cargo del firmante son obligatorios.'
            ))
        if len(name) > 120:
            raise ValidationError(_('El nombre del firmante admite máximo 120 caracteres.'))
        if not re.fullmatch(r'[0-9]{1,20}', document):
            raise ValidationError(_(
                'El documento del firmante debe contener solo números (máximo 20 dígitos), sin puntos ni guiones.'
            ))
        if len(position) > 100:
            raise ValidationError(_('El cargo del firmante admite máximo 100 caracteres.'))

    def action_sign_cun_from_form(self, signature_data, name, document, position):
        self.ensure_one()
        self._cun_check_can_sign_cun()
        content = self._cun_decode_signature(signature_data)
        name = (name or "").strip()
        document = (document or "").strip()
        position = (position or "").strip()
        self._cun_validate_signer_fields(name, document, position)

        key = bucket = False
        try:
            key, bucket = self._cun_upload_signature("cun", content)
            location, city = self._cun_get_work_location_snapshot()
            self.sudo().write(
                {
                    "state": "pending_provider",
                    "work_location_id": location.id if location else False,
                    "city_name": city,
                    "cun_signed_by_user_id": self.env.user.id,
                    "cun_signed_by_name": name,
                    "cun_signed_document": document,
                    "cun_signed_position": position,
                    "cun_signed_at": fields.Datetime.now(),
                    "cun_signature_storage_key": key,
                    "cun_signature_s3_bucket": bucket,
                }
            )
            self._cun_store_pdf_version("cun_signed")
        except Exception:
            if key:
                try:
                    CunS3Service(self.env).delete(key, bucket=bucket or None)
                except Exception:
                    pass
            raise

        secure_order = self.order_id.sudo()
        secure_order.message_post(
            body=Markup(
                "<p><strong>{} firmada por la CUN.</strong></p>"
                "<p><strong>Firmante:</strong> {}<br/>"
                "<strong>Documento:</strong> {}<br/>"
                "<strong>Cargo:</strong> {}<br/>"
                "<strong>Ciudad:</strong> {}</p>"
                "<p>El Acta queda pendiente de firma del proveedor. "
                "Para el Acta Inicial, esta firma permite avanzar hacia el envío de la OC; "
                "el Acta Final certifica la recepción ya realizada.</p>"
            ).format(
                escape(self._cun_act_label()),
                escape(name),
                escape(document),
                escape(position),
                escape(city),
            ),
            subtype_xmlid="mail.mt_note",
        )
        requisition = secure_order.cun_requisition_id.sudo() if secure_order.cun_requisition_id else False
        if requisition:
            requisition.message_post(
                body=Markup(
                    "<p>{} de la Orden <strong>{}</strong> fue firmada por "
                    "la CUN por <strong>{}</strong>. Queda pendiente la firma del proveedor.</p>"
                ).format(escape(self._cun_act_label()), escape(self.order_id.name or ""), escape(name)),
                subtype_xmlid="mail.mt_note",
            )

        # Flujo acordado: la firma CUN dispara inmediatamente la invitación
        # al proveedor. Si el correo falla, la firma se conserva y queda
        # disponible el botón manual de reenvío para no obligar a firmar otra vez.
        try:
            self.action_send_to_provider()
        except Exception as exc:  # firma válida aunque falle una integración de correo
            _logger.exception(
                "Automatic provider Act delivery failed for CUN act %s", self.id
            )
            secure_order.message_post(
                body=Markup(
                    "<p><strong>La firma CUN quedó registrada, pero el envío automático "
                    "del Acta al proveedor falló.</strong></p>"
                    "<p>{}</p><p>Use la acción de envío del Acta para reintentar; "
                    "no es necesario volver a firmar.</p>"
                ).format(escape(str(exc))),
                subtype_xmlid="mail.mt_note",
            )
        self.order_id._cun_sync_act_flow_activities()
        return True

    def _cun_check_can_sign_provider(self):
        self.ensure_one()
        secure = self.sudo()
        user = self.env.user
        if not user.has_group("base.group_portal"):
            raise AccessError(_("La firma de contraparte debe realizarse desde un usuario Portal del proveedor."))
        if secure.order_cancelled or secure.order_id.state == "cancel":
            raise AccessError(_("La Orden de compra fue cancelada y el enlace de firma ya no está disponible."))
        if not secure.provider_invited_at:
            raise AccessError(_("El Acta todavía no ha sido enviada al proveedor para firma."))
        user_partner = user.partner_id.sudo().commercial_partner_id
        order_partner = secure.order_id.sudo().partner_id.commercial_partner_id
        if not user_partner or user_partner.id != order_partner.id:
            raise AccessError(_("No tiene permisos para firmar el Acta de esta Orden de compra."))
        if secure.state != "pending_provider":
            raise UserError(_("El Acta no está pendiente de firma del proveedor."))
        return True

    def action_sign_provider_from_form(self, signature_data, name, document, position):
        self.ensure_one()
        self._cun_check_can_sign_provider()
        content = self._cun_decode_signature(signature_data)
        name = (name or "").strip()
        document = (document or "").strip()
        position = (position or "").strip()
        self._cun_validate_signer_fields(name, document, position)

        key = bucket = False
        try:
            key, bucket = self._cun_upload_signature("provider", content)
            self.sudo().write(
                {
                    "state": "signed",
                    "provider_signed_by_user_id": self.env.user.id,
                    "provider_signed_by_name": name,
                    "provider_signed_document": document,
                    "provider_signed_position": position,
                    "provider_signed_at": fields.Datetime.now(),
                    "provider_signature_storage_key": key,
                    "provider_signature_s3_bucket": bucket,
                }
            )
            self._cun_store_pdf_version("final")
        except Exception:
            if key:
                try:
                    CunS3Service(self.env).delete(key, bucket=bucket or None)
                except Exception:
                    pass
            raise

        secure_order = self.order_id.sudo()
        all_required_complete = bool(secure_order.cun_required_acts_complete)
        if all_required_complete:
            # Contractual acts do NOT certify that a service was delivered.
            # Signed service receipts update manual received quantities separately.
            secure_order.invalidate_recordset(["invoice_status"])

        if all_required_complete:
            completion_message = _(
                "Todas las Actas requeridas están firmadas. Para servicios, registre "
                "y firme el Recibido de servicio CUN antes de facturar. Los bienes "
                "continúan con la Recepción nativa de Inventario."
            )
        else:
            completion_message = _(
                "Esta Acta quedó firmada por ambas partes. Consulte el estado de la Orden "
                "para continuar con envío, recepción o facturación según corresponda."
            )

        # The legal signature + final PDF above are the critical transaction.
        # Chatter/activity synchronization must never turn an already valid
        # supplier signature into a HTTP 500.
        try:
            secure_order.message_post(
                body=Markup(
                    "<p><strong>{} firmada por el proveedor.</strong></p>"
                    "<p><strong>Usuario Portal:</strong> {}<br/>"
                    "<strong>Representante:</strong> {}<br/>"
                    "<strong>Documento:</strong> {}<br/>"
                    "<strong>Cargo:</strong> {}</p>"
                    "<p>{}</p>"
                ).format(
                    escape(self._cun_act_label()),
                    escape(self.env.user.display_name or ""),
                    escape(name),
                    escape(document),
                    escape(position),
                    escape(completion_message),
                ),
                subtype_xmlid="mail.mt_note",
            )
            requisition = (
                secure_order.cun_requisition_id.sudo()
                if secure_order.cun_requisition_id
                else False
            )
            if requisition:
                requisition.message_post(
                    body=Markup(
                        "<p>El proveedor completó la firma de {} de la Orden "
                        "<strong>{}</strong>. El documento final quedó almacenado en AWS S3.</p>"
                    ).format(
                        escape(self._cun_act_label()),
                        escape(secure_order.name or ""),
                    ),
                    subtype_xmlid="mail.mt_note",
                )
        except Exception:
            _logger.exception(
                "Post-sign chatter failed for provider Act %s; signature remains valid",
                self.id,
            )

        try:
            secure_order._cun_sync_act_flow_activities()
        except Exception:
            _logger.exception(
                "Post-sign activity synchronization failed for provider Act %s; signature remains valid",
                self.id,
            )
        return True

    def _cun_provider_signature_url(self):
        self.ensure_one()
        secure = self.sudo()
        return CunUrlService(self.env).portal_url(
            "/my/purchase/%s/actas/%s/firmar" % (
                secure.order_id.id,
                secure.id,
            )
        )

    def action_send_to_provider(self):
        """Send one already CUN-signed Act to the provider for Portal signature."""
        self.ensure_one()
        self._cun_check_internal_read_access()
        secure = self.sudo()
        order = secure.order_id

        if secure.order_cancelled or order.state == "cancel":
            raise UserError(_("La Orden de compra está cancelada; el Acta queda solo como histórico."))
        if not secure.is_required:
            raise UserError(_("Esta Acta no está seleccionada como requerida en la Orden de compra."))
        if secure.state != "pending_provider":
            raise UserError(
                _("Primero firme el Acta por la CUN. Solo las Actas pendientes de firma del proveedor pueden enviarse.")
            )
        email = (order.partner_id.email or "").strip()
        if not email:
            raise UserError(_("El proveedor no tiene un correo configurado."))

        template = self.env.ref(
            "cun_erp_provider_management.mail_template_cun_purchase_act_signature_v165",
            raise_if_not_found=False,
        )
        if not template:
            raise UserError(_("No se encontró la plantilla de correo para firma de Actas CUN."))

        content, filename, _mime = secure._cun_current_pdf_content()
        try:
            template.sudo().send_mail(
                secure.id,
                force_send=True,
                email_values={
                    "email_to": email,
                    "attachments": [(filename, base64.b64encode(content))],
                },
            )
        except Exception as exc:
            order.sudo().message_post(
                body=Markup(
                    "<p><strong>No fue posible enviar {} al proveedor.</strong></p>"
                    "<p><strong>Correo:</strong> {}<br/><strong>Error:</strong> {}</p>"
                ).format(
                    escape(secure._cun_act_label()),
                    escape(email),
                    escape(str(exc)),
                ),
                subtype_xmlid="mail.mt_note",
            )
            raise UserError(
                _("No fue posible enviar el Acta al proveedor. Error: %s") % str(exc)
            ) from exc

        now = fields.Datetime.now()
        secure.write(
            {
                "provider_invited_at": now,
                "provider_invited_by_user_id": self.env.user.id,
                "provider_invited_email": email,
            }
        )
        order.sudo().message_post(
            body=Markup(
                "<p><strong>{} enviada al proveedor para firma.</strong></p>"
                "<p><strong>Correo:</strong> {}<br/>"
                "<strong>Estado:</strong> Pendiente firma proveedor.</p>"
            ).format(escape(secure._cun_act_label()), escape(email)),
            subtype_xmlid="mail.mt_note",
        )
        requisition = order.cun_requisition_id.sudo() if order.cun_requisition_id else False
        if requisition:
            requisition.message_post(
                body=Markup(
                    "<p>{} de la Orden <strong>{}</strong> fue enviada al proveedor "
                    "para completar su firma en el Portal.</p>"
                ).format(escape(secure._cun_act_label()), escape(order.name or "")),
                subtype_xmlid="mail.mt_note",
            )
        order._cun_sync_act_flow_activities()
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_view_pdf(self):
        self.ensure_one()
        self._cun_check_internal_read_access()
        return {
            "name": _("%s - %s") % (self._cun_act_label(), self.order_id.name or ""),
            "type": "ir.actions.act_window",
            "res_model": "cun.requisition.pdf.viewer.wizard",
            "view_mode": "form",
            "view_id": self.env.ref(
                "cun_erp_provider_management.view_cun_requisition_pdf_viewer_wizard_form"
            ).id,
            "target": "new",
            "context": {
                "default_purchase_act_id": self.id,
                "active_model": self._name,
                "active_id": self.id,
            },
        }

    def action_download_pdf(self):
        self.ensure_one()
        self._cun_check_internal_read_access()
        return {
            "type": "ir.actions.act_url",
            "url": "/cun/compras/acta/%s/pdf?download=1" % self.id,
            "target": "new",
        }

    def action_open_cun_signature(self):
        self.ensure_one()
        self._cun_check_can_sign_cun()
        return {
            "type": "ir.actions.act_url",
            "url": "/cun/compras/acta/%s/firmar" % self.id,
            "target": "new",
        }


    @api.model
    def _cun_repair_mojibake(self, value):
        """Repair common UTF-8 text accidentally decoded as latin1/cp1252.

        The report then converts every non-ASCII character to a numeric HTML
        entity, so wkhtmltopdf never has to guess the source encoding.
        """
        text = str(value or "")
        if not text:
            return text

        markers = ("Ã", "Â", "â€", "â€™", "â€œ", "â€\u009d", "â€“", "â€”")

        def artifact_count(candidate):
            return sum(candidate.count(marker) for marker in markers)

        current_count = artifact_count(text)
        if current_count:
            for source_encoding in ("latin1", "cp1252"):
                try:
                    repaired = text.encode(source_encoding).decode("utf-8")
                except (UnicodeEncodeError, UnicodeDecodeError):
                    continue
                if artifact_count(repaired) < current_count:
                    text = repaired
                    current_count = artifact_count(text)
                    if not current_count:
                        break
        return text

    def _cun_report_markup(self, value):
        """Return safe ASCII-only HTML to avoid wkhtmltopdf mojibake."""
        self.ensure_one()
        repaired = self._cun_repair_mojibake(value)
        escaped = str(escape(repaired))
        return Markup("".join(
            char if ord(char) < 128 else "&#%d;" % ord(char)
            for char in escaped
        ))

    def _cun_report_label(self, key):
        self.ensure_one()
        labels = {
            "years": "A\u00d1OS",
            "date": "Fecha",
            "code": "C\u00f3digo",
            "page": "P\u00e1gina",
            "initial_title": "Formato Acta de Inicio",
            "final_title": "Formato Acta de Recibo Final",
            "identification": "Identificaci\u00f3n del contrato, convenio u orden de servicio",
            "contractor_identification": "Identificaci\u00f3n del Contratista, contraparte o aliado",
            "initial_intro_a": "En la Ciudad de",
            "initial_intro_b": "el d\u00eda",
            "initial_intro_c": "se reunieron de una parte",
            "initial_intro_d": "representante de la contraparte del contrato y/u orden de compra de la referencia y por la otra",
            "initial_intro_e": "en calidad de supervisor y/o delegado de la CORPORACI\u00d3N UNIFICADA NACIONAL DE EDUCACI\u00d3N SUPERIOR a efectos de dar inicio a la ejecuci\u00f3n del contrato y/u orden ya referido.",
            "initial_body": "La contraparte manifiesta que es su deber y obligaci\u00f3n atender todas las solicitudes y requerimientos del contrato y/u orden de compra y que en todo se sujeta a las validaciones de la CORPORACI\u00d3N UNIFICADA NACIONAL DE EDUCACI\u00d3N SUPERIOR respecto del aporte y aprobaci\u00f3n de anexos tales como cotizaciones y aportes al sistema general de seguridad social, p\u00f3lizas de seguro y garant\u00edas contractuales entre otros.",
            "cun_party": "Por la CUN",
            "counterparty": "Por la Contraparte",
            "requester_name": "Nombre solicitante",
            "representative_name": "Nombre representante",
            "document": "Documento",
            "position": "Cargo",
            "change_control": "Control de cambios",
            "version": "Versi\u00f3n",
            "change_description": "Descripci\u00f3n del cambio",
            "change_text": "Se ajusta los cuadros de vigencia o cuadro de firmas, seg\u00fan la operaci\u00f3n actual y procedimiento.",
            "reference": "Referencia",
            "description": "Nombre / descripci\u00f3n",
            "unit": "Unidad",
            "quantity": "Cantidad",
            "unit_value": "Valor Unidad",
            "total_value": "Valor Total",
            "subtotal": "Subtotal",
            "tax": "IVA",
            "total": "Total",
            "final_intro_a": "En la Ciudad de",
            "final_intro_b": "el d\u00eda",
            "final_intro_c": "se reunieron de una parte",
            "final_intro_d": "representante de la contraparte del contrato y/o convenio y/u orden de compra de la referencia y por la otra",
            "final_intro_e": "en calidad de supervisor y/o delegado de la CORPORACI\u00d3N UNIFICADA NACIONAL DE EDUCACI\u00d3N SUPERIOR a efectos de consignar el recibo final por parte de la CORPORACI\u00d3N UNIFICADA NACIONAL DE EDUCACI\u00d3N SUPERIOR DE LOS SIGUIENTES BIENES Y SERVICIOS:",
            "final_body": "La presente acta da constancia del recibo de todos los bienes y/o servicios contratados y que respecto de estas obligaciones contractuales se predica cumplimiento por parte del contratista y/o proveedor, ya respecto del pleno cumplimiento de obligaciones contractuales y paz y salvo deber\u00e1 expedirse la correspondiente acta de liquidaci\u00f3n.",
            "footnote1": "Coloque el consecutivo asignado por la Secretar\u00eda General para contratos y convenios, para \u00f3rdenes de servicio coloque el n\u00famero dado por la Direcci\u00f3n de Log\u00edstica y Compras o la Unidad que haga sus veces.",
            "footnote2": "Coloque el nombre del contratista persona natural o la raz\u00f3n social del contratista persona jur\u00eddica.",
        }
        return self._cun_report_markup(labels.get(key, key))

    def _cun_report_contract_reference(self):
        self.ensure_one()
        order = self.order_id
        # 20.38: the legal contract is an attachment of the PO, not a separate
        # business object. Use its filename as reference when available.
        filename = getattr(order, 'cun_contract_document_filename', False)
        if filename:
            return filename
        return order.name


class PurchaseOrderCunActs(models.Model):
    _inherit = "purchase.order"

    cun_act_ids = fields.One2many(
        "cun.purchase.order.act", "order_id", string="Actas", copy=False
    )
    cun_require_initial_act = fields.Boolean(
        string="Acta Inicial", copy=False,
        help="Después de enviar la OC, exige firma CUN y proveedor del Acta Inicial antes de recibir o facturar.",
    )
    cun_require_final_act = fields.Boolean(
        string="Acta Final", copy=False,
        help="Se firma por la CUN al completar el recibido y se remite al proveedor para firma.",
    )
    cun_initial_act_id = fields.Many2one(
        "cun.purchase.order.act", string="Acta Inicial",
        compute="_compute_cun_act_status", store=True,
    )
    cun_final_act_id = fields.Many2one(
        "cun.purchase.order.act", string="Acta Final",
        compute="_compute_cun_act_status", store=True,
    )
    cun_initial_act_state = fields.Selection(
        related="cun_initial_act_id.state", string="Estado Acta Inicial", readonly=True, store=True
    )
    cun_final_act_state = fields.Selection(
        related="cun_final_act_id.state", string="Estado Acta Final", readonly=True, store=True
    )
    cun_initial_act_exists = fields.Boolean(compute="_compute_cun_act_status", store=True)
    cun_final_act_exists = fields.Boolean(compute="_compute_cun_act_status", store=True)
    cun_has_required_acts = fields.Boolean(compute="_compute_cun_act_status", store=True)
    cun_required_acts_cun_signed = fields.Boolean(compute="_compute_cun_act_status", store=True)
    cun_required_acts_complete = fields.Boolean(compute="_compute_cun_act_status", store=True)
    cun_final_receipt_complete = fields.Boolean(
        compute='_compute_cun_final_receipt_complete', string='Recepción completa para Acta Final',
    )

    @api.depends('cun_po_sent_at', 'state', 'order_line.qty_received',
                 'order_line.product_id.type', 'order_line.product_qty',
                 'cun_service_receipt_ids.state', 'cun_service_movement_ids.line_ids.quantity')
    def _compute_cun_final_receipt_complete(self):
        for order in self:
            order.cun_final_receipt_complete = order._cun_receipt_is_fully_accepted()
    # Compatibility field used by older views/code.
    cun_act_fully_signed = fields.Boolean(compute="_compute_cun_act_status", store=True)
    def _cun_act_selection_is_locked(self):
        """Return True once the Act selection becomes part of an executed flow.

        The selected Act set is configuration only while the formalization stage is
        open.  Once the required Acts are fully signed, any receipt is registered,
        or a vendor bill exists, changing the selection would alter the evidence of
        an already executed purchase process.
        """
        self.ensure_one()
        if not self.cun_requisition_id:
            return False
        if self.cun_required_acts_complete:
            return True
        if getattr(self, "cun_has_received_qty", False):
            return True
        if "invoice_ids" in self._fields:
            bills = self.invoice_ids.filtered(lambda move: move.state != "cancel")
            if bills:
                return True
        return self.invoice_status == "invoiced"

    @api.depends(
        "cun_act_ids.act_type", "cun_act_ids.state", "cun_act_ids.order_cancelled",
        "cun_require_initial_act", "cun_require_final_act",
    )
    def _compute_cun_act_status(self):
        for order in self:
            initial = order.cun_act_ids.filtered(lambda act: act.act_type == "initial")[:1]
            final = order.cun_act_ids.filtered(lambda act: act.act_type == "final")[:1]
            order.cun_initial_act_id = initial
            order.cun_final_act_id = final
            order.cun_initial_act_exists = bool(initial)
            order.cun_final_act_exists = bool(final)
            order.cun_has_required_acts = bool(
                order.cun_require_initial_act or order.cun_require_final_act
            )
            required = self.env["cun.purchase.order.act"]
            if order.cun_require_initial_act and initial:
                required |= initial
            if order.cun_require_final_act and final:
                required |= final
            expected = int(bool(order.cun_require_initial_act)) + int(bool(order.cun_require_final_act))
            if expected:
                order.cun_required_acts_cun_signed = bool(
                    expected == len(required)
                    and all(
                        act.state in ("pending_provider", "signed")
                        and not act.order_cancelled
                        for act in required
                    )
                )
                order.cun_required_acts_complete = bool(
                    expected == len(required)
                    and all(
                        act.state == "signed" and not act.order_cancelled
                        for act in required
                    )
                )
            else:
                # A CUN purchase order cannot advance with zero Acts selected.
                # Standard Odoo purchase orders are outside this custom gate.
                order.cun_required_acts_cun_signed = not bool(order.cun_requisition_contract_required)
                order.cun_required_acts_complete = not bool(order.cun_requisition_contract_required)
            order.cun_act_fully_signed = order.cun_required_acts_complete

    def _cun_require_act_selection(self):
        """Block the CUN purchase flow until at least one Act is selected.

        Acta Inicial and Acta Final are independent choices. Both may be selected,
        but a CUN purchase order must have at least one of them before confirmation,
        sending, receipt or invoicing.
        """
        self.ensure_one()
        if self.cun_requisition_id and not (
            self.cun_require_initial_act or self.cun_require_final_act
        ):
            raise UserError(
                _(
                    "Seleccione al menos un Acta CUN para continuar: "
                    "Acta Inicial, Acta Final o ambas."
                )
            )
        return True

    def _cun_is_act_type_required(self, act_type):
        self.ensure_one()
        return bool(
            (act_type == "initial" and self.cun_require_initial_act)
            or (act_type == "final" and self.cun_require_final_act)
        )

    def _cun_ensure_act(self, act_type, generate_draft=True):
        self.ensure_one()
        if act_type not in {"initial", "final"}:
            raise ValidationError(_("Tipo de Acta CUN no soportado."))
        if not self.cun_requisition_id:
            return self.env["cun.purchase.order.act"]
        act = self.cun_act_ids.filtered(lambda item: item.act_type == act_type)[:1]
        if not act:
            request_record = self.cun_requisition_id.sudo()
            location = request_record.cun_site_id
            city = self.env["cun.purchase.order.act"]._cun_work_location_city(location)
            act = self.env["cun.purchase.order.act"].sudo().create(
                {
                    "order_id": self.id,
                    "act_type": act_type,
                    "state": "pending_cun",
                    "work_location_id": location.id if location else False,
                    "city_name": city,
                    "sequence": 10 if act_type == "initial" else 20,
                }
            )
            self.sudo().message_post(
                body=Markup(
                    "<p><strong>{} preparada.</strong></p>"
                    "<p>Estado: <strong>Pendiente firma CUN</strong>.</p>"
                ).format(escape(act._cun_act_label())),
                subtype_xmlid="mail.mt_note",
            )
        if generate_draft and not act.sudo().draft_storage_key:
            act.sudo()._cun_store_pdf_version("draft")
        return act

    def _cun_ensure_required_acts(self, generate_draft=False):
        self.ensure_one()
        acts = self.env["cun.purchase.order.act"]
        if self.cun_require_initial_act:
            acts |= self._cun_ensure_act("initial", generate_draft=generate_draft)
        if self.cun_require_final_act:
            acts |= self._cun_ensure_act("final", generate_draft=generate_draft)
        return acts

    def _cun_ensure_initial_act(self, generate_draft=True):
        self.ensure_one()
        return self._cun_ensure_act("initial", generate_draft=generate_draft)

    def action_cun_prepare_initial_act(self):
        self.ensure_one()
        if not self.cun_require_initial_act:
            raise UserError(_("Seleccione primero Acta Inicial como requerida."))
        self._cun_ensure_act("initial", generate_draft=True)
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_cun_prepare_final_act(self):
        self.ensure_one()
        if not self.cun_require_final_act:
            raise UserError(_("Seleccione primero Acta Final como requerida."))
        self._cun_ensure_act("final", generate_draft=True)
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_open_cun_initial_act_signature(self):
        self.ensure_one()
        return self._cun_ensure_act("initial", generate_draft=False).action_open_cun_signature()

    def action_open_cun_final_act_signature(self):
        self.ensure_one()
        return self._cun_ensure_act("final", generate_draft=False).action_open_cun_signature()

    def action_cun_send_initial_act_to_provider(self):
        self.ensure_one()
        if not self.cun_require_initial_act:
            raise UserError(_("Seleccione primero Acta Inicial como requerida."))
        act = self._cun_ensure_act("initial", generate_draft=True)
        return act.action_send_to_provider()

    def action_cun_send_final_act_to_provider(self):
        self.ensure_one()
        if not self.cun_require_final_act:
            raise UserError(_("Seleccione primero Acta Final como requerida."))
        act = self._cun_ensure_act("final", generate_draft=True)
        return act.action_send_to_provider()

    def _cun_has_acts_ready_for_provider(self):
        """Whether fully signed selected Acts can accompany the PO email."""
        self.ensure_one()
        return bool(self._cun_acts_ready_for_email())

    def _cun_required_acts(self, generate_draft=False):
        self.ensure_one()
        return self._cun_ensure_required_acts(generate_draft=generate_draft)

    def _cun_acts_ready_for_email(self):
        """Attach only Acts already signed by BOTH parties.

        Enviar OC CUN never starts an Act signature flow. Each Act is signed and
        sent to the provider using its own explicit actions. If an Act happens
        to be fully signed when the PO is sent/re-sent, it travels as evidence.
        """
        self.ensure_one()
        return self.cun_act_ids.filtered(
            lambda act: act.is_required
            and not act.order_cancelled
            and act.state == "signed"
        )

    def _cun_require_required_acts_cun_signed(self):
        """Require every selected Act to have at least the CUN signature.

        Kept as a compatibility/helper check. Receipt/invoice use the stricter
        both-parties check; normal PO email uses _cun_acts_ready_for_email().
        """
        self.ensure_one()
        self._cun_require_act_selection()
        acts = self._cun_required_acts(generate_draft=True)
        pending = acts.filtered(
            lambda act: act.state == "pending_cun" or act.order_cancelled
        )
        if pending:
            raise UserError(
                _(
                    "Debe firmar por la CUN todas las Actas requeridas antes de continuar: %s"
                )
                % ", ".join(act._cun_act_label() for act in pending)
            )
        return acts

    def _cun_require_initial_act_before_receipt(self):
        """Initial Act is the contractual prerequisite; Final Act certifies delivery."""
        self.ensure_one()
        if not self.cun_requisition_contract_required:
            return True
        self._cun_validate_contract_document()
        initial = self._cun_ensure_act('initial', generate_draft=False)
        if not initial or initial.order_cancelled or initial.state != 'signed':
            raise UserError(_(
                'Antes de enviar la OC o registrar un recibido, complete la firma '
                'CUN y proveedor del Acta Inicial. El Acta Final se firma después '
                'de recibir a satisfacción.'
            ))
        return True

    def _cun_receipt_is_fully_accepted(self):
        """Never generate a Final Act merely for a partial native receipt."""
        self.ensure_one()
        return bool(
            self.cun_po_sent_at
            and self.state in ('purchase', 'done')
            and self.cun_stock_receipt_complete
            and (not self.cun_has_service_lines or self.cun_service_receipt_signed)
        )

    def _cun_sign_final_act_on_acceptance(self, signature, name=None, document=None, position=None):
        """Use this authenticated receiver's signature to complete Final CUN Act.

        It is never signed by sudo or on behalf of a different user.  If the
        receiver lacks the CUN signer role, the physical receipt remains valid
        and the Act waits for a separately authorized signature.
        """
        self.ensure_one()
        if not (self.cun_requisition_contract_required and self.cun_require_final_act):
            return False
        if not self._cun_receipt_is_fully_accepted():
            return False
        allowed = any(self.env.user.has_group(group) for group in (
            'cun_erp_provider_management.group_cun_act_signer',
            'cun_erp_provider_management.group_cun_integral_flow_manager',
            'base.group_system',
        ))
        if not allowed:
            self.sudo().message_post(body=_(
                'Recepción completada. El Acta Final queda pendiente de firma '
                'por un usuario del grupo Firmante de Actas CUN; no se envió al proveedor.'
            ), subtype_xmlid='mail.mt_note')
            return False
        final = self._cun_ensure_act('final', generate_draft=False)
        if final.state != 'pending_cun':
            return False
        defaults = final._cun_default_internal_signer_values()
        import base64
        if isinstance(signature, bytes):
            signature = signature.decode('ascii')
        payload = (signature or '').strip()
        data_uri = payload if payload.startswith('data:image/png;base64,') else 'data:image/png;base64,' + payload
        try:
            with self.env.cr.savepoint():
                final.action_sign_cun_from_form(
                    data_uri,
                    name or defaults['name'],
                    document or defaults['document'],
                    position or defaults['position'],
                )
        except Exception as exc:
            _logger.exception('Could not sign final CUN Act for PO %s', self.id)
            self.sudo().message_post(
                body=Markup('<p><strong>Recibido válido; firma automática del Acta Final pendiente.</strong></p>'
                            '<p>La entrega NO se pierde. Abra Actas y firme con el usuario autorizado. Detalle: {}</p>').format(
                    escape(str(exc))
                ),
                subtype_xmlid='mail.mt_note',
            )
            return False
        return True

    def _cun_require_required_acts_fully_signed(self):
        self.ensure_one()
        self._cun_require_act_selection()
        acts = self._cun_required_acts(generate_draft=True)
        pending = acts.filtered(lambda act: act.state != "signed" or act.order_cancelled)
        if pending:
            detail = ", ".join(
                "%s (%s)" % (
                    act._cun_act_label(),
                    dict(act._fields["state"].selection).get(act.state, act.state),
                ) for act in pending
            )
            raise UserError(
                _("Complete las firmas de las Actas indicadas: %s")
                % detail
            )
        return acts

    # Compatibility aliases.
    def _cun_require_initial_act_cun_signed(self):
        self.ensure_one()
        if not self.cun_require_initial_act:
            return self.env["cun.purchase.order.act"]
        act = self._cun_ensure_act("initial", generate_draft=True)
        if act.state == "pending_cun":
            raise UserError(_("El Acta Inicial debe estar firmada por la CUN."))
        return act

    def _cun_require_initial_act_fully_signed(self):
        self.ensure_one()
        return self._cun_require_initial_act_before_receipt()

    def _cun_po_acta_portal_url(self):
        self.ensure_one()
        return CunUrlService(self.env).portal_url(
            "%s#cun-actas" % self.get_portal_url()
        )

    def _cun_po_acta_signature_url(self):
        self.ensure_one()
        return self._cun_po_acta_portal_url()

    def _cun_mark_required_acts_sent(self, email_to):
        self.ensure_one()
        acts = self._cun_acts_ready_for_email()
        if acts:
            self.sudo().message_post(
                body=Markup(
                    "<p><strong>Orden de compra CUN enviada al proveedor.</strong></p>"
                    "<p><strong>Actas completamente firmadas adjuntas:</strong> {}<br/>"
                    "<strong>Correo:</strong> {}</p>"
                ).format(
                    escape(", ".join(act._cun_act_label() for act in acts)),
                    escape((email_to or "").strip()),
                ),
                subtype_xmlid="mail.mt_note",
            )
        return acts

    def _cun_mark_initial_act_sent(self, email_to):
        self.ensure_one()
        return self._cun_mark_required_acts_sent(email_to)[:1]

    def _cun_po_acta_email_attachments(self):
        self.ensure_one()
        result = []
        for act in self._cun_acts_ready_for_email():
            content, filename, _mime = act._cun_current_pdf_content()
            result.append((filename, content))
        return result

    def _cun_po_acta_email_attachment(self):
        self.ensure_one()
        attachments = self._cun_po_acta_email_attachments()
        return attachments[0] if attachments else (False, False)

    def _cun_cancel_act_flow(self):
        self.ensure_one()
        now = fields.Datetime.now()
        for act in self.cun_act_ids.sudo():
            vals = {
                "order_cancelled": True,
                "cancelled_at": now,
                "cancelled_by_user_id": self.env.user.id,
                "cancelled_previous_state": act.state if act.state != "cancelled" else act.cancelled_previous_state,
            }
            # A fully signed document remains signed evidence. Pending links are invalidated.
            if act.state != "signed":
                vals["state"] = "cancelled"
            act.write(vals)
        return True

    def button_confirm(self):
        cun_orders = self.filtered("cun_requisition_id")
        # Contract flags are prepared by cun_contract_flow.button_confirm();
        # checking them before super() blocks the contract-upload workflow.
        result = super().button_confirm()

        # La OC contractual espera únicamente las firmas del Acta Inicial
        # antes de enviarse. El Acta Final se certificará tras el recibido.
        if len(self) == 1 and self.cun_requisition_id and self.state in ("purchase", "done"):
            if self.cun_requisition_contract_required:
                # Initial Act must be signed by both parties before PO dispatch;
                # Final Act is signed at acceptance, not at confirmation.
                if self.cun_initial_act_state != 'signed':
                    return {"type": "ir.actions.client", "tag": "reload"}
            return self.action_cun_send_purchase_order()
        return result

    def action_cun_send_purchase_order(self):
        for order in self.filtered("cun_requisition_id"):
            order._cun_require_act_selection()
        return super().action_cun_send_purchase_order()

    def action_cun_create_vendor_bill(self):
        for order in self.filtered("cun_requisition_id"):
            order._cun_require_initial_act_before_receipt()
        return super().action_cun_create_vendor_bill()

    def action_create_invoice(self, attachment_ids=False):
        for order in self.filtered("cun_requisition_id"):
            order._cun_require_initial_act_before_receipt()
        return super().action_create_invoice(attachment_ids=attachment_ids)

    def write(self, vals):
        act_selection_fields = {"cun_require_initial_act", "cun_require_final_act"}
        if act_selection_fields & set(vals) and not self.env.context.get(
            "cun_act_selection_system_write"
        ):
            for order in self.filtered("cun_requisition_id"):
                changed = any(
                    field_name in vals
                    and bool(vals[field_name]) != bool(order[field_name])
                    for field_name in act_selection_fields
                )
                if changed and order._cun_act_selection_is_locked():
                    raise ValidationError(
                        _(
                            "Las Actas CUN de la Orden %(order)s ya están cerradas y no pueden "
                            "agregarse ni quitarse. Las firmas requeridas ya se completaron o la "
                            "Orden avanzó a recepción/facturación. Para conservar la trazabilidad, "
                            "la selección de Actas queda congelada desde ese momento."
                        )
                        % {"order": order.name}
                    )

        # Do not allow removing an Act requirement once the signature flow started.
        for order in self.filtered("cun_requisition_id"):
            for field_name, act_type in (
                ("cun_require_initial_act", "initial"),
                ("cun_require_final_act", "final"),
            ):
                if field_name in vals and not vals[field_name]:
                    act = order.cun_act_ids.filtered(lambda item: item.act_type == act_type)[:1]
                    if act and (act.cun_signed_at or act.provider_invited_at or act.provider_signed_at):
                        raise ValidationError(
                            _("No puede desmarcar %s porque su flujo de firma ya inició.")
                            % act._cun_act_label()
                        )

        previous_states = {order.id: order.state for order in self if order.id and "state" in vals}
        result = super().write(vals)
        for order in self.filtered("cun_requisition_id"):
            before = previous_states.get(order.id)
            if order.state in ("purchase", "done"):
                if before not in ("purchase", "done") or {
                    "cun_require_initial_act", "cun_require_final_act"
                } & set(vals):
                    order._cun_ensure_required_acts(generate_draft=False)
            if order.state == "cancel" and before != "cancel":
                order._cun_cancel_act_flow()
        return result


class StockPickingCunActGate(models.Model):
    _inherit = "stock.picking"

    def _cun_purchase_orders_from_picking(self):
        self.ensure_one()
        lines = self.move_ids.mapped("purchase_line_id") if "purchase_line_id" in self.env["stock.move"]._fields else self.env["purchase.order.line"]
        return lines.mapped("order_id").filtered("cun_requisition_id")

    def button_validate(self):
        for picking in self:
            if picking.return_id:
                continue
            for order in picking._cun_purchase_orders_from_picking():
                # Preserve Inventory's native receipt and add only the CUN gates.
                order._cun_require_ready_for_receipt()
        return super().button_validate()

