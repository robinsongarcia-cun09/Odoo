from urllib.parse import quote
import math
import re

from werkzeug.wrappers import Response

from odoo import fields, http
from odoo.exceptions import AccessError, UserError
from odoo.http import request

from ..services.pdf_validation import CunPdfValidationError, validate_pdf_upload


class CunRequisitionQuotationController(http.Controller):

    def _cun_update_invitation_access_state(self, invitation):
        """Update invitation/request status after an authorized view."""
        invitation = invitation.sudo()
        requisition = invitation.request_id.sudo()
        now = fields.Datetime.now()

        if invitation.invitation_state == "closed":
            return True

        expired = bool(
            requisition.cun_quotation_deadline
            and requisition.cun_quotation_deadline < now
        )

        if expired:
            if invitation.invitation_state != "expired":
                invitation.with_context(cun_invitation_system_write=True).write(
                    {"invitation_state": "expired"}
                )
        else:
            if invitation.invitation_state == "sent":
                invitation.with_context(cun_invitation_system_write=True).write(
                    {
                        "invitation_state": "opened",
                        "invitation_opened_at": now,
                    }
                )
            if requisition.cun_procurement_state == "quotation_sent":
                requisition.with_context(
                    cun_skip_procurement_transition=True
                ).write(
                    {"cun_procurement_state": "waiting_proposals"}
                )

        return expired

    def _cun_current_portal_provider(self):
        user = request.env.user
        if user._is_public() or not user.has_group("base.group_portal"):
            return request.env["res.partner"]
        partner = user.partner_id.sudo()
        if not partner.cun_is_operational_supplier:
            return request.env["res.partner"]
        return partner

    def _cun_get_portal_invitation(self, invitation_id):
        partner = self._cun_current_portal_provider()
        if not partner:
            return request.env["cun.requisition.quotation.vendor"]

        invitation = (
            request.env["cun.requisition.quotation.vendor"]
            .sudo()
            .browse(invitation_id)
            .exists()
        )
        if (
            not invitation
            or invitation.provider_type != "existing"
            or not invitation.partner_id
            or invitation.partner_id.commercial_partner_id
            != partner.commercial_partner_id
        ):
            return request.env["cun.requisition.quotation.vendor"]
        return invitation

    def _cun_proposal_page_values(
        self,
        invitation,
        token=False,
        error=False,
        saved=False,
        draft_saved=False,
        pdf_prefilled=False,
    ):
        invitation = invitation.sudo()
        invitation._cun_ensure_proposal_lines()
        invitation._cun_prepare_structured_draft()
        requisition = invitation.request_id.sudo()
        return {
            "invitation": invitation,
            "requisition": requisition,
            "product_lines": invitation.proposal_line_ids.sudo(),
            "token": token,
            "error": error,
            "saved": saved,
            "draft_saved": draft_saved,
            "pdf_prefilled": pdf_prefilled,
            "expired": not invitation._cun_proposal_is_open(),
            "payment_terms": request.env["account.payment.term"].sudo().search(
                [
                    ("active", "=", True),
                    ("company_id", "in", [False, invitation.company_id.id]),
                ],
                order="sequence, id",
            ),
        }

    def _cun_read_source_pdf(self, required=True):
        upload = request.httprequest.files.get("proposal_source_pdf")
        if not upload or not upload.filename:
            if required:
                raise ValueError("Seleccione un PDF del proveedor para cargar sus datos.")
            return False, False
        filename = upload.filename.strip()
        content = upload.read()
        try:
            validate_pdf_upload(
                filename,
                content,
                label="Propuesta del proveedor",
                max_bytes=None,
            )
        except CunPdfValidationError as error:
            raise ValueError(str(error)) from error
        return filename, content

    def _cun_store_source_pdf_if_present(self, invitation, required=False):
        filename, content = self._cun_read_source_pdf(required=required)
        if filename and content:
            invitation.sudo()._cun_upload_source_pdf(filename, content)
            return True
        return False

    def _cun_prefill_from_source_pdf(self, invitation, post):
        # Preserve everything already typed before reloading the page.
        draft_post = dict(post)
        draft_post["proposal_action"] = "draft"
        self._cun_save_proposal(invitation, draft_post)

        self._cun_store_source_pdf_if_present(invitation, required=True)
        invitation.sudo()._cun_prefill_draft_from_source_pdf()
        return "pdf_prefilled"

    def _cun_parse_nonnegative_float(self, value, label):
        # Evita notación científica, NaN, infinito, +/-, separadores de miles,
        # símbolos monetarios y caracteres especiales, incluso vía HTTP directo.
        raw = str(value if value not in (None, False, "") else "0").strip()
        if not re.fullmatch(r"[0-9]+(?:[.,][0-9]+)?", raw):
            raise ValueError(
                f"{label}: ingrese solo números no negativos, con coma o punto "
                "decimal opcional; no utilice símbolos ni separadores de miles."
            )
        number = float(raw.replace(",", "."))
        if not math.isfinite(number):
            raise ValueError(f"{label}: número fuera de rango.")
        return number

    def _cun_parse_tax_percentage(self, value, label):
        number = self._cun_parse_nonnegative_float(value, label)
        if number > 100:
            raise ValueError(f"{label}: el porcentaje debe estar entre 0 y 100.")
        return number

    def _cun_parse_nonnegative_int(self, value, label):
        raw = str(value if value not in (None, False, "") else "0").strip()
        if not re.fullmatch(r"[0-9]+", raw):
            raise ValueError(f"{label}: ingrese solo números enteros no negativos.")
        return int(raw)

    def _cun_parse_yes_no(self, value, label, required=False):
        normalized = (value or "").strip().lower()
        if normalized in {"yes", "no"}:
            return normalized
        if required:
            raise ValueError(f"{label}: seleccione Sí o No.")
        return False

    def _cun_save_proposal(self, invitation, post):
        """Save a structured provider quotation and generate the official CUN PDF.

        Draft values are isolated from the last submitted proposal.  This keeps
        the comparator and current PDF stable until the provider explicitly
        presses *Enviar propuesta*.
        """
        invitation = invitation.sudo()
        invitation._cun_ensure_proposal_lines()
        invitation._cun_prepare_structured_draft()

        if not invitation._cun_proposal_is_open():
            raise ValueError(
                "La recepción de propuestas está cerrada. "
                "Comuníquese con Compras si requiere una reapertura."
            )

        action = (post.get("proposal_action") or "submit").strip().lower()
        if action not in {"draft", "submit"}:
            action = "submit"

        tax_model = request.env["account.tax"]
        line_values = []
        for line in invitation.proposal_line_ids:
            label = line.external_description or line.description or "Ítem"
            price = self._cun_parse_nonnegative_float(
                post.get(f"price_unit_{line.id}"), f"Precio unitario de {label}"
            )
            tax = self._cun_parse_tax_percentage(
                post.get(f"tax_percent_{line.id}"), f"IVA de {label}"
            )
            line_values.append((line, price, tax, label))

        notes = (post.get("proposal_notes") or "").strip()
        validity_days = self._cun_parse_nonnegative_int(
            post.get("proposal_validity_days"), "Validez de la oferta"
        )
        delivery_days = self._cun_parse_nonnegative_int(
            post.get("proposal_delivery_days"), "Plazo de entrega"
        )
        warranty_months = self._cun_parse_nonnegative_int(
            post.get("proposal_warranty_months"), "Garantía ofrecida"
        )
        payment_term_id = self._cun_parse_nonnegative_int(
            post.get("proposal_payment_term_id"), "Forma de pago"
        ) if post.get("proposal_payment_term_id") else 0
        payment_term = request.env["account.payment.term"].sudo().browse(payment_term_id).exists()
        if payment_term and payment_term.company_id and payment_term.company_id != invitation.company_id:
            raise ValueError("La forma de pago seleccionada no corresponde a la compañía CUN.")

        # Las condiciones comerciales son opcionales salvo que la CUN haya
        # definido explícitamente un mínimo para la Requisición. No todas las
        # compras requieren transporte, garantía, centro de servicio, etc.
        transport_included = self._cun_parse_yes_no(
            post.get("proposal_transport_included"),
            "Transporte, cargue y descargue",
            required=False,
        )
        preventive_maintenance = self._cun_parse_yes_no(
            post.get("proposal_preventive_maintenance"),
            "Mantenimiento preventivo",
            required=False,
        )
        authorized_distributor = self._cun_parse_yes_no(
            post.get("proposal_authorized_distributor"),
            "Distribuidor autorizado",
            required=False,
        )
        warranty_coverage = (post.get("proposal_warranty_coverage") or "").strip()
        service_center_city = (post.get("proposal_service_center_city") or "").strip()
        service_center_address = (post.get("proposal_service_center_address") or "").strip()
        # Los campos de ubicación no admiten caracteres ajenos al dato, pero
        # conservan tildes y la nomenclatura colombiana de direcciones.
        if service_center_city and not (
            all(c.isalpha() or c in " ,.'-’" for c in service_center_city)
            and any(c.isalpha() for c in service_center_city)
        ):
            raise ValueError(
                "Centro de servicio técnico - ciudad: use letras, espacios, "
                "comas, puntos, apóstrofos o guiones; no números ni símbolos especiales."
            )
        allowed_address_signs = " #,./°ºª&():'’-"
        if service_center_address and not all(
            c.isalnum() or c in allowed_address_signs for c in service_center_address
        ):
            raise ValueError(
                "Centro de servicio técnico - dirección: use letras, números "
                "y signos habituales de direcciones (#, -, /, punto, coma)."
            )
        warranty_type = (post.get("proposal_warranty_type") or "").strip()
        allowed_warranty_types = dict(
            invitation._fields["proposal_warranty_type"].selection
        )
        if warranty_type and warranty_type not in allowed_warranty_types:
            raise ValueError("Tipo de garantía no válido.")
        warranty_type_other = (post.get("proposal_warranty_type_other") or "").strip()
        # Topes coherentes con el formulario (guardar borrador y envío); no se
        # aplican a otras operaciones ni al flujo de creación del proveedor.
        text_limits = (
            ("Cobertura de la garantía", warranty_coverage, 1000),
            ("Centro de servicio técnico - ciudad", service_center_city, 120),
            ("Centro de servicio técnico - dirección", service_center_address, 240),
            ("Observaciones", notes, 2000),
            ("Otro tipo de garantía", warranty_type_other, 160),
        )
        for label, value, maximum in text_limits:
            if len(value) > maximum:
                raise ValueError(
                    f"{label}: máximo {maximum} caracteres; "
                    f"el texto ingresado tiene {len(value)}."
                )
        now = fields.Datetime.now()

        # Persist the editable draft first. If a later PDF/S3 operation fails,
        # the provider does not lose what was typed.
        for line, price, tax, _label in line_values:
            line.with_context(cun_proposal_system_write=True).write(
                {
                    "draft_price_unit": price,
                    "draft_tax_percent": tax,
                }
            )
        invitation.with_context(cun_invitation_system_write=True).write(
            {
                "proposal_draft_notes": notes,
                "proposal_draft_validity_days": validity_days,
                "proposal_draft_payment_term_id": payment_term.id if payment_term else False,
                "proposal_draft_delivery_days": delivery_days,
                "proposal_draft_transport_included": transport_included,
                "proposal_draft_warranty_months": warranty_months,
                "proposal_draft_warranty_coverage": warranty_coverage,
                "proposal_draft_service_center_city": service_center_city,
                "proposal_draft_service_center_address": service_center_address,
                "proposal_draft_preventive_maintenance": preventive_maintenance,
                "proposal_draft_authorized_distributor": authorized_distributor,
                "proposal_draft_warranty_type": warranty_type or False,
                "proposal_draft_warranty_type_other": warranty_type_other,
                "proposal_draft_saved_at": now,
                "proposal_draft_base_version": invitation.proposal_version,
            }
        )

        if action == "draft":
            return "draft"

        # Todas las condiciones comerciales son opcionales.
        # Los valores configurados por la CUN son referencias informativas y
        # no bloquean el envío de la propuesta.
        #
        # Única dependencia: si se selecciona "Otra" como tipo de garantía,
        # debe indicarse cuál.
        if warranty_type == "other" and not warranty_type_other:
            raise ValueError(
                "Describa el otro tipo de garantía seleccionado."
            )

        missing = [label for _line, price, _tax, label in line_values if price <= 0]
        if missing:
            raise ValueError(
                "Complete un precio unitario mayor que cero para: %s."
                % ", ".join(missing)
            )

        pdf_content, filename, submitted_at = invitation._cun_generate_structured_proposal_pdf()
        uploaded = invitation._cun_upload_proposal_pdf(filename, pdf_content)
        old_key = invitation.proposal_storage_key
        old_bucket = invitation.proposal_s3_bucket
        new_version = invitation.proposal_version + 1

        try:
            with request.env.cr.savepoint():
                for line, price, tax, _label in line_values:
                    tax_record = tax_model.cun_supplier_get_or_create_tax(
                        invitation.company_id,
                        tax,
                    )
                    line.with_context(cun_proposal_system_write=True).write(
                        {
                            # Immutable provider-submitted source values.
                            "provider_price_unit": price,
                            "provider_tax_percent": tax,
                            "provider_tax_id": tax_record.id,
                            # Working comparator values start exactly from the
                            # submitted proposal and can later be corrected by CUN.
                            "price_unit": price,
                            "tax_percent": tax,
                        }
                    )

                invitation.with_context(cun_invitation_system_write=True).write(
                    {
                        "proposal_currency_id": invitation.request_id.company_id.currency_id.id,
                        "proposal_validity_date": False,
                        "proposal_validity_days": validity_days,
                        "proposal_payment_term_id": payment_term.id if payment_term else False,
                        "proposal_delivery_days": delivery_days,
                        "proposal_transport_included": transport_included,
                        "proposal_warranty_months": warranty_months,
                        "proposal_warranty_coverage": warranty_coverage,
                        "proposal_service_center_city": service_center_city,
                        "proposal_service_center_address": service_center_address,
                        "proposal_preventive_maintenance": preventive_maintenance,
                        "proposal_authorized_distributor": authorized_distributor,
                        "proposal_warranty_type": warranty_type or False,
                        "proposal_warranty_type_other": warranty_type_other,
                        "proposal_notes": notes,
                        "proposal_source": "structured",
                        "proposal_version": new_version,
                        "proposal_submitted_at": submitted_at,
                        "proposal_storage_key": uploaded["storage_key"],
                        "proposal_s3_custom_name": uploaded["custom_name"],
                        "proposal_s3_bucket": uploaded["bucket"],
                        "proposal_filename": uploaded["filename"],
                        "proposal_mime_type": uploaded["mime_type"],
                        "proposal_size": uploaded["size"],
                        "proposal_s3_response_data": uploaded["response_data"],
                        "proposal_state": "received",
                        # Structured input needs no OCR/text interpretation.
                        "proposal_extraction_state": "success",
                        "proposal_extraction_message": (
                            "Valores recibidos mediante el formulario estructurado CUN."
                        ),
                        "proposal_extraction_confidence": 100.0,
                        "proposal_extracted_at": submitted_at,
                        "proposal_extracted_version": new_version,
                        "proposal_draft_saved_at": submitted_at,
                        "proposal_draft_base_version": new_version,
                    }
                )
        except Exception:
            invitation._cun_delete_s3_key(
                uploaded["storage_key"],
                uploaded.get("bucket"),
                raise_exception=False,
            )
            raise

        if old_key and old_key != uploaded["storage_key"]:
            if not invitation._cun_delete_s3_key(
                old_key, old_bucket, raise_exception=False
            ):
                invitation.request_id.sudo().message_post(
                    body=(
                        "La nueva propuesta fue registrada, pero no fue posible "
                        "eliminar de S3 el PDF anterior."
                    ),
                    subtype_xmlid="mail.mt_note",
                )

        invitation._cun_notify_proposal_received()
        return "submitted"

    @http.route(
        "/proveedores/cotizacion/<string:token>",
        type="http",
        auth="public",
        methods=["GET"],
        csrf=False,
        website=True,
        sitemap=False,
    )
    def cun_requisition_quotation_invitation(self, token, **kwargs):
        Invitation = request.env["cun.requisition.quotation.vendor"]
        invitation = Invitation.cun_find_by_raw_token(token)

        if not invitation:
            return request.render(
                "cun_erp_provider_management.cun_quotation_invitation_access_v148",
                {
                    "page_title": "Solicitud de cotización CUN",
                    "status": "invalid",
                    "message": "El enlace de cotización no es válido o fue reemplazado.",
                },
            )

        requisition = invitation.request_id.sudo()

        # Existing CUN providers always continue inside their authenticated Portal.
        if invitation.provider_type == "existing":
            if request.env.user._is_public():
                current_path = "/proveedores/cotizacion/%s" % quote(token, safe="")
                return request.redirect(
                    "/web/login?redirect=%s" % quote(current_path, safe="")
                )

            current_partner = request.env.user.partner_id.commercial_partner_id
            invited_partner = invitation.partner_id.commercial_partner_id
            if current_partner != invited_partner:
                return request.render(
                    "cun_erp_provider_management.cun_quotation_invitation_access_v148",
                    {
                        "page_title": "Solicitud de cotización CUN",
                        "status": "forbidden",
                        "message": (
                            "El usuario autenticado no corresponde al proveedor "
                            "invitado a esta cotización."
                        ),
                    },
                    status=403,
                )

            # Use one coherent Portal experience after authentication.
            return request.redirect("/my/cotizaciones/%s" % invitation.id)

        # External candidate: token itself authorizes read-only Q2A access.
        expired = self._cun_update_invitation_access_state(invitation)

        values = self._cun_proposal_page_values(
            invitation,
            token=token,
            saved=bool(kwargs.get("saved")),
            draft_saved=bool(kwargs.get("draft_saved")),
            pdf_prefilled=bool(kwargs.get("pdf_prefilled")),
        )
        values.update(
            {
                "page_title": "Solicitud de cotización CUN",
                "status": "expired" if expired else "open",
                "message": False,
            }
        )
        return request.render(
            "cun_erp_provider_management.cun_quotation_invitation_access_v148",
            values,
        )

    @http.route(
        "/proveedores/cotizacion/<string:token>/propuesta",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=True,
        website=True,
        sitemap=False,
    )
    def cun_external_submit_proposal(self, token, **post):
        invitation = request.env[
            "cun.requisition.quotation.vendor"
        ].cun_find_by_raw_token(token)

        if not invitation or invitation.provider_type != "candidate":
            return request.not_found()

        try:
            action = (post.get("proposal_action") or "submit").strip().lower()
            if action == "extract_pdf":
                result = self._cun_prefill_from_source_pdf(invitation, post)
            else:
                result = self._cun_save_proposal(invitation, post)
                self._cun_store_source_pdf_if_present(invitation, required=False)
        except Exception as error:
            values = self._cun_proposal_page_values(
                invitation,
                token=token,
                error=str(error),
            )
            values.update(
                {
                    "page_title": "Solicitud de cotización CUN",
                    "status": "open",
                    "message": False,
                }
            )
            return request.render(
                "cun_erp_provider_management.cun_quotation_invitation_access_v148",
                values,
            )

        if result == "pdf_prefilled":
            flag = "pdf_prefilled=1"
        else:
            flag = "draft_saved=1" if result == "draft" else "saved=1"
        return request.redirect(
            "/proveedores/cotizacion/%s?%s" % (quote(token, safe=""), flag)
        )

    @http.route(
        "/proveedores/cotizacion/<string:token>/pdf",
        type="http",
        auth="public",
        methods=["GET"],
        csrf=False,
        website=True,
        sitemap=False,
    )
    def cun_external_proposal_pdf(self, token, **kwargs):
        invitation = request.env[
            "cun.requisition.quotation.vendor"
        ].cun_find_by_raw_token(token)
        if (
            not invitation
            or invitation.provider_type != "candidate"
            or not invitation.proposal_pdf_available
        ):
            return request.not_found()

        # The target is an external AWS S3 presigned URL. `local=False` is
        # mandatory; otherwise Odoo may transform the target into a local
        # Website path such as /cotizaciones/... and produce a false 404.
        return request.redirect(
            invitation._cun_get_proposal_pdf_url(),
            code=302,
            local=False,
        )

    @http.route(
        "/proveedores/cotizacion/<string:token>/pdf-proveedor",
        type="http",
        auth="public",
        methods=["GET"],
        csrf=False,
        website=True,
        sitemap=False,
    )
    def cun_external_source_pdf(self, token, **kwargs):
        invitation = request.env[
            "cun.requisition.quotation.vendor"
        ].cun_find_by_raw_token(token)
        if (
            not invitation
            or invitation.provider_type != "candidate"
            or not invitation.proposal_source_pdf_available
        ):
            return request.not_found()
        return request.redirect(
            invitation._cun_get_source_pdf_url(),
            code=302,
            local=False,
        )

    @http.route(
        ["/cun/compras/propuesta/<int:invitation_id>/pdf-proveedor"],
        type="http",
        auth="user",
        methods=["GET"],
        csrf=False,
        website=False,
        sitemap=False,
    )
    def cun_internal_source_pdf(self, invitation_id, **kwargs):
        invitation = (
            request.env["cun.requisition.quotation.vendor"]
            .browse(invitation_id)
            .exists()
        )
        if not invitation:
            return request.not_found()

        try:
            invitation.request_id._cun_check_can_view_adjudication()
        except AccessError:
            return Response(
                "No tiene permisos para consultar este documento.",
                status=403,
                content_type="text/plain; charset=utf-8",
            )

        if not invitation.proposal_source_pdf_available:
            return request.not_found()

        try:
            content, filename, _mime_type = invitation._cun_get_source_pdf_content()
        except UserError:
            return Response(
                "No fue posible recuperar el PDF original del proveedor.",
                status=502,
                content_type="text/plain; charset=utf-8",
            )

        safe_filename = (filename or "propuesta_proveedor.pdf").replace("\r", "").replace("\n", "")
        encoded_filename = quote(safe_filename, safe="")
        return Response(
            content,
            status=200,
            content_type="application/pdf",
            headers=[
                ("Content-Disposition", f"inline; filename*=UTF-8''{encoded_filename}"),
                ("Cache-Control", "private, no-store, max-age=0"),
                ("Pragma", "no-cache"),
                ("X-Content-Type-Options", "nosniff"),
                ("Content-Security-Policy", "frame-ancestors 'self'"),
            ],
        )

    @http.route(
        ["/cun/compras/propuesta/<int:invitation_id>/pdf"],
        type="http",
        auth="user",
        methods=["GET"],
        csrf=False,
        website=False,
        sitemap=False,
    )
    def cun_internal_proposal_pdf(self, invitation_id, **kwargs):
        """Serve a proposal inline to authorized internal users.

        The browser receives only this Odoo route. S3 bucket/key metadata stays
        server-side and is resolved under sudo only after business permission
        checks have succeeded.
        """
        invitation = (
            request.env["cun.requisition.quotation.vendor"]
            .browse(invitation_id)
            .exists()
        )
        if not invitation:
            return request.not_found()

        try:
            invitation.request_id._cun_check_can_view_adjudication()
        except AccessError:
            return Response(
                "No tiene permisos para consultar esta propuesta.",
                status=403,
                content_type="text/plain; charset=utf-8",
            )

        if not invitation.proposal_pdf_available:
            return request.not_found()

        try:
            content, filename, _mime_type = invitation._cun_get_proposal_pdf_content()
        except UserError:
            return Response(
                "No fue posible recuperar el PDF de la propuesta.",
                status=502,
                content_type="text/plain; charset=utf-8",
            )

        safe_filename = (filename or "propuesta.pdf").replace("\r", "").replace("\n", "")
        encoded_filename = quote(safe_filename, safe="")
        return Response(
            content,
            status=200,
            content_type="application/pdf",
            headers=[
                ("Content-Disposition", f"inline; filename*=UTF-8''{encoded_filename}"),
                ("Cache-Control", "private, no-store, max-age=0"),
                ("Pragma", "no-cache"),
                ("X-Content-Type-Options", "nosniff"),
                ("Content-Security-Policy", "frame-ancestors 'self'"),
            ],
        )

    @http.route(
        ["/my/cotizaciones"],
        type="http",
        auth="user",
        website=True,
        sitemap=False,
    )
    def cun_portal_quotations(self, **kwargs):
        partner = self._cun_current_portal_provider()
        if not partner:
            return request.redirect("/my")

        invitations = (
            request.env["cun.requisition.quotation.vendor"]
            .sudo()
            .search(
                [
                    ("provider_type", "=", "existing"),
                    (
                        "partner_id",
                        "child_of",
                        partner.commercial_partner_id.id,
                    ),
                ],
                order="invitation_sent_at desc, id desc",
            )
        )

        return request.render(
            "cun_erp_provider_management.portal_cun_quotation_list",
            {
                "page_name": "cun_quotations",
                "partner": partner,
                "invitations": invitations,
            },
        )

    @http.route(
        ["/my/cotizaciones/<int:invitation_id>/propuesta"],
        type="http",
        auth="user",
        methods=["POST"],
        csrf=True,
        website=True,
        sitemap=False,
    )
    def cun_portal_submit_proposal(self, invitation_id, **post):
        invitation = self._cun_get_portal_invitation(invitation_id)
        if not invitation:
            return request.not_found()

        try:
            action = (post.get("proposal_action") or "submit").strip().lower()
            if action == "extract_pdf":
                result = self._cun_prefill_from_source_pdf(invitation, post)
            else:
                result = self._cun_save_proposal(invitation, post)
                self._cun_store_source_pdf_if_present(invitation, required=False)
        except Exception as error:
            values = self._cun_proposal_page_values(
                invitation,
                error=str(error),
            )
            values.update(
                {
                    "page_name": "cun_quotation_detail",
                    "partner": request.env.user.partner_id.sudo(),
                }
            )
            return request.render(
                "cun_erp_provider_management.portal_cun_quotation_detail_v148",
                values,
            )

        if result == "pdf_prefilled":
            flag = "pdf_prefilled=1"
        else:
            flag = "draft_saved=1" if result == "draft" else "saved=1"
        return request.redirect(
            "/my/cotizaciones/%s?%s" % (invitation.id, flag)
        )

    @staticmethod
    def _cun_provider_pdf_response(content, filename, download=False):
        """Same-origin viewer for an already authorized provider; never expose S3 URL."""
        if not content or not content.startswith(b"%PDF-"):
            return Response("Documento PDF no disponible.", status=404, content_type="text/plain")
        safe_name = (filename or "Documento_CUN.pdf").replace("\r", "").replace("\n", "")
        disposition = "attachment" if str(download).lower() in ("1", "true", "yes") else "inline"
        return Response(
            content, status=200, content_type="application/pdf",
            headers=[
                ("Content-Disposition", "%s; filename*=UTF-8''%s" % (disposition, quote(safe_name, safe=""))),
                ("Cache-Control", "private, no-store, max-age=0"),
                ("X-Content-Type-Options", "nosniff"),
                ("Content-Security-Policy", "frame-ancestors 'self'"),
            ],
        )

    @http.route(
        ["/my/cotizaciones/<int:invitation_id>/pdf-proveedor"],
        type="http",
        auth="user",
        methods=["GET"],
        website=True,
        sitemap=False,
    )
    def cun_portal_source_pdf(self, invitation_id, download=False, **kwargs):
        invitation = self._cun_get_portal_invitation(invitation_id)
        if not invitation or not invitation.proposal_source_pdf_available:
            return request.not_found()
        try:
            content, filename, _mime = invitation._cun_get_source_pdf_content()
        except UserError:
            return Response("No fue posible recuperar el PDF original.", status=502, content_type="text/plain")
        return self._cun_provider_pdf_response(content, filename, download=download)

    @http.route(
        ["/my/cotizaciones/<int:invitation_id>/pdf"],
        type="http",
        auth="user",
        methods=["GET"],
        website=True,
        sitemap=False,
    )
    def cun_portal_proposal_pdf(self, invitation_id, download=False, **kwargs):
        invitation = self._cun_get_portal_invitation(invitation_id)
        if not invitation or not invitation.proposal_pdf_available:
            return request.not_found()
        try:
            content, filename, _mime = invitation._cun_get_proposal_pdf_content()
        except UserError:
            return Response("No fue posible recuperar el PDF de la propuesta.", status=502, content_type="text/plain")
        return self._cun_provider_pdf_response(content, filename, download=download)

    @http.route(
        ["/my/cotizaciones/<int:invitation_id>"],
        type="http",
        auth="user",
        website=True,
        sitemap=False,
    )
    def cun_portal_quotation_detail(self, invitation_id, **kwargs):
        invitation = self._cun_get_portal_invitation(invitation_id)
        if not invitation:
            return request.not_found()

        expired = self._cun_update_invitation_access_state(invitation)
        requisition = invitation.request_id.sudo()

        values = self._cun_proposal_page_values(
            invitation,
            saved=bool(kwargs.get("saved")),
            draft_saved=bool(kwargs.get("draft_saved")),
            pdf_prefilled=bool(kwargs.get("pdf_prefilled")),
        )
        values.update(
            {
                "page_name": "cun_quotation_detail",
                "partner": request.env.user.partner_id.sudo(),
                "expired": expired,
            }
        )
        return request.render(
            "cun_erp_provider_management.portal_cun_quotation_detail_v148",
            values,
        )
