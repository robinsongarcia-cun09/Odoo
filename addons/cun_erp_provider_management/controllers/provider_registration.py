import hashlib
import os
import re
import uuid

from werkzeug.utils import redirect

from odoo import fields, http
from odoo.exceptions import UserError, ValidationError
from odoo.http import request
from odoo.tools import email_normalize

from ..services.s3_service import CunS3Error, CunS3Service
from ..services.document_validation import CunProviderDocumentValidator
from ..services.pdf_validation import CunPdfValidationError, validate_pdf_upload
from ..services.provider_field_validation import validate_fields


SESSION_KEY = "cun_provider_registration_data"


class CunProviderRegistrationController(http.Controller):

    # ---------------------------------------------------------------
    # Session helpers
    # ---------------------------------------------------------------

    def _get_registration(self):
        data = request.session.get(SESSION_KEY) or {}
        return dict(data) if isinstance(data, dict) else {}

    def _save_registration(self, data):
        # Odoo persists session mutations directly. Its Session object
        # does not expose Flask's `modified` attribute.
        request.session[SESSION_KEY] = dict(data)

    def _clear_registration(self, cleanup_s3=False):
        data = self._get_registration()
        if cleanup_s3:
            for document in (data.get("documents") or {}).values():
                storage_key = (document or {}).get("storage_key")
                if not storage_key:
                    continue
                try:
                    self._delete_s3_document(storage_key, (document or {}).get("s3_bucket"))
                except Exception:
                    # A cleanup failure must never break access to the public form.
                    pass
        request.session.pop(SESSION_KEY, None)

    def _registration_values(self, **extra):
        data = self._get_registration()
        values = {
            "page_title": "Registro de proveedores CUN",
            "status": False,
            "message": False,
            "field_errors": {},
            "portal_url": "/web/login?redirect=/my",
            "from_adjudication": bool(data.get("adjudication_invitation_id")),
            "adjudication_requisition_name": data.get(
                "adjudication_requisition_name", ""
            ),
        }
        values.update(extra)
        return values

    def _get_adjudication_invitation(self, raw_token=False, invitation_id=False):
        Vendor = request.env["cun.requisition.quotation.vendor"].sudo()
        invitation = Vendor.browse()

        if raw_token:
            invitation = Vendor.cun_find_by_raw_token(raw_token)
        elif invitation_id:
            invitation = Vendor.browse(int(invitation_id)).exists()

        if (
            not invitation
            or invitation.provider_type != "candidate"
            or invitation.proposal_state != "winner"
        ):
            return Vendor.browse()

        requisition = invitation.request_id
        if requisition.cun_award_mode == "product":
            # Each selected product may have its own winning candidate. Other
            # suppliers can advance to draft or confirmed OCs while this one
            # must still finish the CUN onboarding. The requisition's global
            # procurement state is therefore NOT a valid registration gate.
            is_selected_winner = any(
                line.cun_awarded_vendor_id.id == invitation.id
                for line in requisition.product_line_ids
            )
            if (
                requisition.request_status != "approved"
                or requisition.cun_adjudication_state != "approved"
                or requisition.cun_procurement_state in ("cancelled", "oc_cancelled_reaward")
                or not is_selected_winner
            ):
                return Vendor.browse()
        elif requisition.cun_procurement_state != "waiting_provider_registration":
            # Keep the original single-winner onboarding rules unchanged.
            return Vendor.browse()
        return invitation

    def _seed_adjudication_registration(self, raw_token):
        invitation = self._get_adjudication_invitation(raw_token=raw_token)
        if not invitation:
            return False

        colombia = self._colombia()
        identification_type = self._identification_type("rut")
        if not colombia or not identification_type:
            return False

        normalized_vat = (
            request.env["cun.erp.provider.application"]
            .sudo()
            .cun_normalize_colombian_nit_with_dv(invitation.vat)
        )

        data = {
            "step": 0,
            "person_type": "legal",
            "document_code": "rut",
            "identification_type_id": identification_type.id,
            "vat": normalized_vat,
            "is_company": True,
            "country_id": colombia.id,
            "company_id": request.env.company.id,
            "provider_name": invitation.name or "",
            "email": (invitation.email or "").strip().lower(),
            "phone": invitation.phone or "",
            "adjudication_invitation_id": invitation.id,
            "adjudication_requisition_name": invitation.request_id.name,
        }
        self._save_registration(data)
        return data

    def _require_step(self, minimum_step):
        data = self._get_registration()
        if int(data.get("step") or 0) < minimum_step:
            return False, data
        return True, data

    # ---------------------------------------------------------------
    # Shared catalogs / validation
    # ---------------------------------------------------------------

    def _colombia(self):
        return request.env.ref("base.co", raise_if_not_found=False)

    def _identification_type(self, document_code):
        return (
            request.env["l10n_latam.identification.type"]
            .sudo()
            .search(
                [("l10n_co_document_code", "=", document_code)],
                limit=1,
            )
        )

    def _basic_catalogs(self):
        colombia = self._colombia()
        states = (
            request.env["res.country.state"]
            .sudo()
            .search(
                [("country_id", "=", colombia.id)],
                order="name",
            )
            if colombia
            else request.env["res.country.state"]
        )
        cities = (
            request.env["res.city"]
            .sudo()
            .search(
                [("country_id", "=", colombia.id)],
                order="name",
            )
            if colombia
            else request.env["res.city"]
        )
        sectors = (
            request.env["cun.erp.economic.sector"]
            .sudo()
            .search([("active", "=", True)], order="code")
        )
        return colombia, states, cities, sectors

    def _category_catalog(self):
        parents = (
            request.env["res.partner.category"]
            .sudo()
            .search(
                [
                    ("cun_is_provider_category", "=", True),
                    ("parent_id", "=", False),
                ],
                order="cun_external_id, name",
            )
        )
        return parents

    def _bank_catalog(self):
        return (
            request.env["res.bank"]
            .sudo()
            .search(
                [("cun_is_financial_portal_bank", "=", True), ("active", "=", True)],
                order="name",
            )
        )

    def _find_email_conflict(self, normalized_email):
        """Return a public-safe description when an email cannot be reused.

        Confirmed rule:
        - Enviada / En revisión / Error de sincronización / Aprobada block reuse.
        - Rechazada does not block reuse.
        - Existing supplier / Odoo login also blocks reuse.
        """
        if not normalized_email:
            return False

        Application = request.env["cun.erp.provider.application"].sudo()
        application = Application.search(
            [
                ("active", "=", True),
                ("email", "=ilike", normalized_email),
                ("state", "in", ["sent", "under_review", "sync_error", "approved"]),
            ],
            order="create_date desc, id desc",
            limit=1,
        )
        if application:
            return {
                "kind": "approved" if application.state == "approved" else "application",
                "application_name": application.name,
            }

        partner = (
            request.env["res.partner"]
            .sudo()
            .with_context(active_test=False)
            .search(
                [
                    ("email", "=ilike", normalized_email),
                    ("supplier_rank", ">", 0),
                    ("active", "=", True),
                ],
                limit=1,
            )
        )
        if partner:
            return {"kind": "approved"}

        user = (
            request.env["res.users"]
            .sudo()
            .with_context(active_test=False)
            .search([("login", "=ilike", normalized_email)], limit=1)
        )
        if user:
            return {"kind": "approved"}

        return False

    # ---------------------------------------------------------------
    # Step 1: Validation
    # ---------------------------------------------------------------

    @http.route(
        "/proveedores/registro",
        type="http",
        auth="public",
        methods=["GET", "POST"],
        csrf=True,
        website=True,
        sitemap=False,
        multilang=False,
    )
    def provider_registration(self, **post):
        if request.httprequest.method == "GET":
            adjudication_token = (post.get("adjudicacion") or "").strip()
            if adjudication_token:
                self._clear_registration(cleanup_s3=True)
                data = self._seed_adjudication_registration(adjudication_token)
                if not data:
                    return request.render(
                        "cun_erp_provider_management.provider_registration_validation",
                        self._registration_values(
                            status="error",
                            message=(
                                "El enlace de registro de la adjudicación no es "
                                "válido, ya fue reemplazado o la Requisición ya "
                                "no está pendiente de registro de proveedor."
                            ),
                            selected_person_type="legal",
                            selected_document_code="rut",
                            document_number="",
                        ),
                    )
            elif post.get("return") == "1":
                data = self._get_registration()
            else:
                # Confirmed requirement: a fresh entry never resumes a
                # previous public wizard.
                self._clear_registration(cleanup_s3=True)
                data = {}

            return request.render(
                "cun_erp_provider_management.provider_registration_validation",
                self._registration_values(
                    selected_person_type=data.get("person_type", "natural"),
                    selected_document_code=data.get(
                        "document_code",
                        "national_citizen_id",
                    ),
                    document_number=data.get("vat", ""),
                ),
            )

        current_data = self._get_registration()
        adjudication_invitation = self._get_adjudication_invitation(
            invitation_id=current_data.get("adjudication_invitation_id")
        )

        if adjudication_invitation:
            person_type = "legal"
            document_code = "rut"
            document_number = adjudication_invitation.vat
        else:
            person_type = (post.get("person_type") or "natural").strip()
            document_code = (
                post.get("document_code") or "national_citizen_id"
            ).strip()
            document_number = (post.get("document_number") or "").strip()

        values = self._registration_values(
            selected_person_type=person_type,
            selected_document_code=document_code,
            document_number=document_number,
        )

        if person_type not in {"natural", "legal"}:
            values.update(
                status="error",
                message="Seleccione un tipo de proveedor válido.",
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_validation",
                values,
            )

        if document_code not in {"national_citizen_id", "rut"}:
            values.update(
                status="error",
                message="Seleccione un tipo de documento válido.",
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_validation",
                values,
            )

        identification_type = self._identification_type(document_code)
        if not identification_type:
            values.update(
                status="error",
                message=(
                    "No se encontró el tipo de identificación colombiano "
                    "configurado en Odoo."
                ),
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_validation",
                values,
            )

        colombia = self._colombia()
        if not colombia:
            values.update(
                status="error",
                message="No se encontró Colombia en la configuración de Odoo.",
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_validation",
                values,
            )

        Application = request.env["cun.erp.provider.application"].sudo()

        try:
            result = Application.cun_public_validate_identification(
                identification_type_id=identification_type.id,
                vat=document_number,
                is_company=person_type == "legal",
                company_id=request.env.company.id,
                country_id=colombia.id,
            )
        except ValidationError as error:
            values.update(status="error", message=str(error))
            return request.render(
                "cun_erp_provider_management.provider_registration_validation",
                values,
            )

        status = result.get("status")
        if status == "approved":
            values.update(
                status="approved",
                message=(
                    "Ya eres proveedor CUN. Puedes ingresar al Portal con tu cuenta."
                ),
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_validation",
                values,
            )

        if status == "in_process":
            values.update(
                status="in_process",
                application_name=result.get("application_name"),
                message=(
                    f"Ya existe una solicitud en proceso "
                    f"{result.get('application_name') or ''}. "
                    "No es necesario crear una nueva."
                ),
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_validation",
                values,
            )

        if status == "internal_draft":
            values.update(
                status="internal_draft",
                application_name=result.get("application_name"),
                message=(
                    f"Existe un borrador interno "
                    f"{result.get('application_name') or ''} para este documento. "
                    "Contacta al equipo CUN antes de iniciar otro registro."
                ),
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_validation",
                values,
            )

        # Una nueva identidad/tipo de persona NO puede heredar datos bancarios,
        # tributarios ni PDF de otra solicitud en la misma sesión del navegador.
        identity_changed = bool(current_data.get("vat")) and (
            current_data.get("vat") != result["normalized_vat"]
            or current_data.get("person_type") != person_type
            or current_data.get("document_code") != document_code
        )
        if identity_changed:
            self._clear_registration(cleanup_s3=True)
            current_data = {}
        data = dict(current_data)
        data.update(
            {
                "step": 1,
                "person_type": person_type,
                "document_code": document_code,
                "identification_type_id": result["identification_type_id"],
                "vat": result["normalized_vat"],
                "is_company": person_type == "legal",
                "country_id": colombia.id,
                "company_id": request.env.company.id,
            }
        )
        self._save_registration(data)
        return request.redirect("/proveedores/registro/datos-basicos")

    # ---------------------------------------------------------------
    # Step 2: Basic data
    # ---------------------------------------------------------------

    @http.route(
        "/proveedores/registro/datos-basicos",
        type="http",
        auth="public",
        methods=["GET", "POST"],
        csrf=True,
        website=True,
        sitemap=False,
        multilang=False,
    )
    def provider_registration_basic_data(self, **post):
        valid, data = self._require_step(1)
        if not valid:
            return request.redirect("/proveedores/registro")

        colombia, states, cities, sectors = self._basic_catalogs()

        values = self._registration_values(
            registration=data,
            states=states,
            cities=cities,
            sectors=sectors,
            provider_name=data.get("provider_name", ""),
            email=data.get("email", ""),
            phone=data.get("phone", ""),
            street=data.get("street", ""),
            street2=data.get("street2", ""),
            zip_code=data.get("zip", ""),
            selected_state_id=data.get("state_id") or False,
            selected_city_id=data.get("city_id") or False,
            selected_sector_id=data.get("economic_sector_id") or False,
        )

        if request.httprequest.method == "GET":
            return request.render(
                "cun_erp_provider_management.provider_registration_basic_data",
                values,
            )

        provider_name = (post.get("provider_name") or "").strip()
        adjudication_invitation = self._get_adjudication_invitation(
            invitation_id=data.get("adjudication_invitation_id")
        )
        if adjudication_invitation:
            email = (adjudication_invitation.email or "").strip()
        else:
            email = (post.get("email") or "").strip()
        phone = (post.get("phone") or "").strip()
        street = (post.get("street") or "").strip()
        street2 = (post.get("street2") or "").strip()
        zip_code = (post.get("zip") or "").strip()

        try:
            state_id = int(post.get("state_id") or 0)
            city_id = int(post.get("city_id") or 0)
            sector_id = int(post.get("economic_sector_id") or 0)
        except (TypeError, ValueError):
            state_id = city_id = sector_id = 0

        values.update(
            provider_name=provider_name,
            email=email,
            phone=phone,
            street=street,
            street2=street2,
            zip_code=zip_code,
            selected_state_id=state_id or False,
            selected_city_id=city_id or False,
            selected_sector_id=sector_id or False,
        )

        missing = []
        for value, label in [
            (provider_name, "Nombre / razón social"),
            (email, "Correo electrónico"),
            (phone, "Teléfono"),
            (street, "Dirección"),
            (state_id, "Departamento"),
            (city_id, "Ciudad"),
            (sector_id, "Sector económico"),
        ]:
            if not value:
                missing.append(label)

        # La validación de formato se repite en servidor: HTML/JS se pueden omitir.
        basic_fields = {
            "provider_name": provider_name, "email": email, "phone": phone,
            "street": street, "street2": street2, "zip": zip_code,
        }
        field_errors = validate_fields(basic_fields, basic_fields)
        # Estos selects son también obligatorios: devolver un error asociado
        # al campo, no solo un aviso genérico que deja al usuario sin pista.
        for field_name, selected_id, label in (
            ("economic_sector_id", sector_id, "sector económico"),
            ("state_id", state_id, "departamento"),
            ("city_id", city_id, "ciudad"),
        ):
            if not selected_id:
                field_errors[field_name] = "Selecciona un %s para continuar." % label
        if field_errors:
            values.update(
                status="error",
                field_errors=field_errors,
                message="Corrige los campos señalados para continuar.",
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_basic_data", values,
            )

        if missing:
            values.update(
                status="error",
                message=(
                    "Completa los campos obligatorios: "
                    + ", ".join(missing)
                    + "."
                ),
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_basic_data",
                values,
            )

        normalized_email = email_normalize(email)
        if not normalized_email:
            values.update(
                status="error",
                message="Ingresa un correo electrónico válido.",
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_basic_data",
                values,
            )

        email_conflict = self._find_email_conflict(normalized_email)
        if email_conflict:
            approved_email = email_conflict.get("kind") == "approved"
            values.update(
                status="duplicate_email",
                duplicate_email=True,
                duplicate_email_approved=approved_email,
                message=(
                    "Este correo ya pertenece a un proveedor CUN activo. "
                    "Utiliza el acceso al Portal."
                    if approved_email
                    else
                    "El correo ingresado ya está registrado en una solicitud activa. "
                    "Utiliza un correo diferente o espera a que la solicitud anterior "
                    "sea rechazada para volver a usar este correo."
                ),
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_basic_data",
                values,
            )

        state = request.env["res.country.state"].sudo().browse(state_id).exists()
        city = request.env["res.city"].sudo().browse(city_id).exists()
        sector = (
            request.env["cun.erp.economic.sector"]
            .sudo()
            .browse(sector_id)
            .exists()
        )

        if not state or not colombia or state.country_id != colombia:
            values.update(
                status="error",
                message="El departamento seleccionado no es válido.",
                field_errors={"state_id": "El departamento seleccionado no es válido."},
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_basic_data",
                values,
            )

        if (
            not city
            or city.country_id != colombia
            or city.state_id != state
        ):
            values.update(
                status="error",
                message=(
                    "La ciudad seleccionada no pertenece al departamento indicado."
                ),
                field_errors={"city_id": "La ciudad no pertenece al departamento seleccionado."},
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_basic_data",
                values,
            )

        if not sector or not sector.active:
            values.update(
                status="error",
                message="El sector económico seleccionado no es válido.",
                field_errors={"economic_sector_id": "El sector económico seleccionado no es válido."},
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_basic_data",
                values,
            )

        data.update(
            {
                "step": max(int(data.get("step") or 0), 2),
                "provider_name": provider_name,
                "email": normalized_email,
                "phone": phone,
                "street": street,
                "street2": street2,
                "zip": zip_code,
                "state_id": state.id,
                "city_id": city.id,
                "economic_sector_id": sector.id,
            }
        )
        self._save_registration(data)
        return request.redirect("/proveedores/registro/categorias")

    # ---------------------------------------------------------------
    # Step 3: Categories
    # ---------------------------------------------------------------

    @http.route(
        "/proveedores/registro/categorias",
        type="http",
        auth="public",
        methods=["GET", "POST"],
        csrf=True,
        website=True,
        sitemap=False,
        multilang=False,
    )
    def provider_registration_categories(self, **post):
        valid, data = self._require_step(2)
        if not valid:
            return request.redirect("/proveedores/registro")

        parents = self._category_catalog()
        selected_ids = set(int(value) for value in data.get("category_ids", []))

        values = self._registration_values(
            registration=data,
            category_parents=parents,
            selected_category_ids=selected_ids,
        )

        if request.httprequest.method == "GET":
            return request.render(
                "cun_erp_provider_management.provider_registration_categories",
                values,
            )

        raw_ids = request.httprequest.form.getlist("category_ids")
        try:
            category_ids = sorted({int(value) for value in raw_ids if value})
        except (TypeError, ValueError):
            category_ids = []

        categories = (
            request.env["res.partner.category"]
            .sudo()
            .search(
                [
                    ("id", "in", category_ids),
                    ("cun_is_provider_category", "=", True),
                    ("parent_id", "!=", False),
                ]
            )
        )

        if not category_ids or len(categories) != len(category_ids):
            values.update(
                status="error",
                message="Selecciona al menos una subcategoría válida.",
                selected_category_ids=set(category_ids),
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_categories",
                values,
            )

        data.update(
            {
                "step": max(int(data.get("step") or 0), 3),
                "category_ids": categories.ids,
            }
        )
        self._save_registration(data)
        return request.redirect("/proveedores/registro/informacion-tributaria")

    # ---------------------------------------------------------------
    # Step 4: Tax
    # ---------------------------------------------------------------

    @http.route(
        "/proveedores/registro/informacion-tributaria",
        type="http",
        auth="public",
        methods=["GET", "POST"],
        csrf=True,
        website=True,
        sitemap=False,
        multilang=False,
    )
    def provider_registration_tax(self, **post):
        valid, data = self._require_step(3)
        if not valid:
            return request.redirect("/proveedores/registro")

        values = self._registration_values(
            registration=data,
            major_contributor=data.get("major_contributor", ""),
            self_retainer=data.get("self_retainer", ""),
            tax_company_type=data.get("tax_company_type", ""),
            vat_regime=data.get("vat_regime", ""),
        )

        if request.httprequest.method == "GET":
            return request.render(
                "cun_erp_provider_management.provider_registration_tax",
                values,
            )

        major_contributor = (post.get("major_contributor") or "").strip()
        self_retainer = (post.get("self_retainer") or "").strip()
        tax_company_type = (post.get("tax_company_type") or "").strip()
        vat_regime = (post.get("vat_regime") or "").strip()

        if major_contributor not in {"yes", "no"}:
            values.update(status="error", message="Selecciona Gran contribuyente.")
        elif self_retainer not in {"yes", "no"}:
            values.update(status="error", message="Selecciona Autorretenedor.")
        elif tax_company_type not in {
            "Común",
            "Régimen de tributación simple",
            "Sin ánimo de lucro",
        }:
            values.update(status="error", message="Selecciona un Tipo de empresa válido.")
        elif vat_regime not in {"Común", "Simplificado", "Ninguno"}:
            values.update(status="error", message="Selecciona un Régimen de IVA válido.")

        if values.get("status") == "error":
            values.update(
                major_contributor=major_contributor,
                self_retainer=self_retainer,
                tax_company_type=tax_company_type,
                vat_regime=vat_regime,
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_tax",
                values,
            )

        data.update(
            {
                "step": max(int(data.get("step") or 0), 4),
                "major_contributor": major_contributor,
                "self_retainer": self_retainer,
                "tax_company_type": tax_company_type,
                "vat_regime": vat_regime,
            }
        )
        self._save_registration(data)
        return request.redirect("/proveedores/registro/informacion-bancaria")

    # ---------------------------------------------------------------
    # Step 5: Banking
    # ---------------------------------------------------------------

    @http.route(
        "/proveedores/registro/informacion-bancaria",
        type="http",
        auth="public",
        methods=["GET", "POST"],
        csrf=True,
        website=True,
        sitemap=False,
        multilang=False,
    )
    def provider_registration_bank(self, **post):
        valid, data = self._require_step(4)
        if not valid:
            return request.redirect("/proveedores/registro")

        banks = self._bank_catalog()
        values = self._registration_values(
            registration=data,
            banks=banks,
            selected_bank_id=data.get("bank_id") or False,
            bank_account_number=data.get("bank_account_number", ""),
            bank_account_type=data.get("bank_account_type", ""),
            bank_account_name=data.get("bank_account_name", ""),
        )

        if request.httprequest.method == "GET":
            return request.render(
                "cun_erp_provider_management.provider_registration_bank",
                values,
            )

        try:
            bank_id = int(post.get("bank_id") or 0)
        except (TypeError, ValueError):
            bank_id = 0

        account_number = (post.get("bank_account_number") or "").strip()
        account_type = (post.get("bank_account_type") or "").strip()
        account_name = (post.get("bank_account_name") or "").strip()

        bank = request.env["res.bank"].sudo().browse(bank_id).exists()

        if (
            not bank
            or not bank.cun_is_financial_portal_bank
            or not bank.active
            or not account_number
            or account_type not in {"Ahorros", "Corriente"}
            or not account_name
        ):
            values.update(
                status="error",
                message="Completa correctamente toda la información bancaria.",
                selected_bank_id=bank_id or False,
                bank_account_number=account_number,
                bank_account_type=account_type,
                bank_account_name=account_name,
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_bank",
                values,
            )

        bank_errors = validate_fields(
            {"bank_account_number": account_number, "bank_account_name": account_name},
            ("bank_account_number", "bank_account_name"),
        )
        if bank_errors:
            values.update(status="error", field_errors=bank_errors,
                          message="Corrige los datos bancarios señalados.",
                          selected_bank_id=bank_id or False,
                          bank_account_number=account_number,
                          bank_account_type=account_type,
                          bank_account_name=account_name)
            return request.render("cun_erp_provider_management.provider_registration_bank", values)

        data.update(
            {
                "step": max(int(data.get("step") or 0), 5),
                "bank_id": bank.id,
                "bank_account_number": account_number,
                "bank_account_type": account_type,
                "bank_account_name": account_name,
            }
        )
        self._save_registration(data)
        return request.redirect("/proveedores/registro/documentos")

    # ---------------------------------------------------------------
    # Step 6: Documents stored temporarily in S3
    # ---------------------------------------------------------------

    def _read_pdf_upload(self, field_name, label):
        upload = request.httprequest.files.get(field_name)
        if not upload or not upload.filename:
            raise ValidationError(f"Adjunta el documento: {label}.")

        filename = os.path.basename(upload.filename.strip())
        if not filename.lower().endswith(".pdf"):
            raise ValidationError(f"{label}: solo se aceptan archivos PDF.")

        content = upload.read()
        size = len(content)
        try:
            validate_pdf_upload(filename, content, label=label)
        except CunPdfValidationError as error:
            raise ValidationError(str(error)) from error

        return {
            "filename": filename,
            "content": content,
            "size": size,
            "sha256": hashlib.sha256(content).hexdigest(),
            "pdf_validated": True,
        }

    def _document_validation_context(self, data, expedition_date=False):
        country = (
            request.env["res.country"].sudo().browse(int(data.get("country_id") or 0)).exists()
            if data.get("country_id")
            else request.env["res.country"]
        )
        bank = (
            request.env["res.bank"].sudo().browse(int(data.get("bank_id") or 0)).exists()
            if data.get("bank_id")
            else request.env["res.bank"]
        )
        return {
            "vat": data.get("vat") or "",
            "provider_name": data.get("provider_name") or "",
            "person_type": data.get("person_type") or ("legal" if data.get("is_company") else "natural"),
            "is_company": bool(data.get("is_company")),
            "country_code": country.code if country else "CO",
            "bank_name": bank.name if bank else "",
            "bank_account_number": data.get("bank_account_number") or "",
            "bank_account_type": data.get("bank_account_type") or "",
            "bank_account_name": data.get("bank_account_name") or "",
            "expedition_date": expedition_date or data.get("bank_reference_date") or False,
        }

    def _validate_document_content(self, document_type, file_info, data, expedition_date=False):
        result = CunProviderDocumentValidator(request.env).validate(
            document_type,
            file_info["content"],
            self._document_validation_context(
                data,
                expedition_date=expedition_date,
            ),
        )
        file_info.update(result)
        if result.get("validation_state") == "rejected":
            raise ValidationError(result.get("validation_summary") or "El documento no supera la validación documental CUN.")
        return file_info

    def _validate_bank_reference_date(self, raw_date):
        if not raw_date:
            raise ValidationError(
                "La Referencia bancaria requiere fecha de expedición."
            )
        try:
            expedition_date = fields.Date.to_date(raw_date)
        except Exception as error:
            raise ValidationError(
                "La fecha de expedición de la Referencia bancaria no es válida."
            ) from error

        today = fields.Date.today()
        delta = (today - expedition_date).days
        if delta < 0:
            raise ValidationError(
                "La fecha de expedición de la Referencia bancaria no puede ser futura."
            )
        if delta > 30:
            raise ValidationError(
                "La Referencia bancaria no puede tener más de 30 días de expedición."
            )
        return expedition_date

    def _upload_document_to_s3(self, vat, document_type, file_info, expedition_date=False):
        object_names = {
            "rut": "rut.pdf",
            "identity": "documento_identidad.pdf",
            "bank_reference": "certificacion_bancaria.pdf",
        }
        data = self._get_registration()
        entity_id = (data.get("s3_entity_id") or "").strip()
        if not entity_id:
            entity_id = f"proc_{uuid.uuid4().hex[:12]}"
            data["s3_entity_id"] = entity_id
            self._save_registration(data)
        request_id = (
            data.get("adjudication_requisition_name")
            or f"registro_{entity_id.split('_', 1)[-1]}"
        )
        service = CunS3Service(request.env)
        storage_key = service.build_cun_object_key(
            entity_id=entity_id,
            role="proveedor",
            module_code="documentos_proveedor",
            request_id=request_id,
            object_name=object_names[document_type],
        )
        try:
            payload = service.upload_bytes(
                storage_key,
                file_info["content"],
                content_type="application/pdf",
                metadata={"source": "odoo-public-registration", "document_type": document_type},
            )
        except CunS3Error as error:
            raise UserError(f"No fue posible cargar {file_info['filename']} en AWS S3: {error}") from error
        return {
            "document_type": document_type,
            "storage_key": storage_key,
            "s3_custom_name": storage_key,
            "s3_bucket": payload.get("bucket"),
            "filename": file_info["filename"],
            "mime_type": "application/pdf",
            "size": file_info["size"],
            "pdf_validated": bool(file_info.get("pdf_validated")),
            "sha256": file_info.get("sha256"),
            "content_validation_state": file_info.get("validation_state"),
            "document_class": file_info.get("document_class"),
            "validation_summary": file_info.get("validation_summary"),
            "validation_engine": file_info.get("validation_engine"),
            "validation_data": file_info.get("validation_data") or {},
            "content_validated_at": fields.Datetime.to_string(fields.Datetime.now()),
            "ai_agent_used": bool(file_info.get("ai_agent_used")),
            "ai_provider": file_info.get("ai_provider") or False,
            "ai_model": file_info.get("ai_model") or False,
            "ai_decision": file_info.get("ai_decision") or False,
            "ai_confidence": float(file_info.get("ai_confidence") or 0.0),
            "ai_response_id": file_info.get("ai_response_id") or False,
            "ai_validation_reason": file_info.get("ai_validation_reason") or False,
            "expedition_date": fields.Date.to_string(expedition_date) if document_type == "bank_reference" and expedition_date else False,
            "upload_state": "uploaded",
            "error_message": False,
            "uploaded_at": fields.Datetime.to_string(fields.Datetime.now()),
            "s3_response_data": payload,
        }

    def _delete_s3_document(self, storage_key, bucket=False):
        if not storage_key:
            return True
        try:
            return CunS3Service(request.env).delete(storage_key, bucket=bucket or None)
        except CunS3Error as error:
            raise UserError(f"No fue posible eliminar el documento temporal de AWS S3: {error}") from error

    def _get_s3_download_url(self, storage_key, bucket=False, filename=False):
        if not storage_key:
            raise UserError("No existe una clave S3 para visualizar el documento.")
        try:
            return CunS3Service(request.env).generate_download_url(
                storage_key,
                bucket=bucket or None,
                filename=filename or None,
            )
        except CunS3Error as error:
            raise UserError(f"No fue posible generar el enlace temporal del documento: {error}") from error

    def _document_page_values(self, data, **extra):
        documents = dict(data.get("documents") or {})
        values = self._registration_values(
            registration=data,
            documents=documents,
            bank_reference_date=data.get("bank_reference_date", ""),
            documents_ready=all(
                (documents.get(document_type) or {}).get("storage_key")
                and (documents.get(document_type) or {}).get("pdf_validated")
                and (documents.get(document_type) or {}).get("content_validation_state") == "valid"
                for document_type in ("rut", "identity", "bank_reference")
            ) and bool(data.get("bank_reference_date")),
        )
        values.update(extra)
        return values

    def _validate_final_registration_data(self, data):
        required_keys = [
            "identification_type_id",
            "vat",
            "provider_name",
            "email",
            "phone",
            "street",
            "country_id",
            "state_id",
            "city_id",
            "economic_sector_id",
            "category_ids",
            "major_contributor",
            "self_retainer",
            "tax_company_type",
            "vat_regime",
            "bank_id",
            "bank_account_number",
            "bank_account_type",
            "bank_account_name",
        ]
        missing = [key for key in required_keys if not data.get(key)]
        if missing:
            raise ValidationError(
                "El registro público está incompleto. Vuelve al paso correspondiente."
            )

        # Revalidar la dirección de la sesión antes de crear la solicitud.
        # Evita que una sesión iniciada antes de actualizar el módulo, o un
        # POST manipulado, eluda las reglas del paso Datos básicos.
        address_errors = validate_fields(data, ("street", "street2"))
        if address_errors:
            raise ValidationError(
                "La dirección del proveedor no es válida: "
                + "; ".join(address_errors.values())
                + " Regresa a Datos básicos para corregirla."
            )

        documents = data.get("documents") or {}
        for document_type in ("rut", "identity", "bank_reference"):
            document = documents.get(document_type) or {}
            if not document.get("storage_key") or not document.get("pdf_validated"):
                raise ValidationError(
                    "Debes cargar y validar técnicamente los tres PDF antes de finalizar el registro."
                )
            if document.get("content_validation_state") != "valid":
                raise ValidationError(
                    "Los tres documentos deben superar las reglas documentales CUN antes de finalizar el registro. Revisa los resultados en Documentos."
                )
        self._validate_bank_reference_date(data.get("bank_reference_date"))

        identification_type = (
            request.env["l10n_latam.identification.type"]
            .sudo()
            .browse(int(data["identification_type_id"]))
            .exists()
        )
        state = (
            request.env["res.country.state"]
            .sudo()
            .browse(int(data["state_id"]))
            .exists()
        )
        city = request.env["res.city"].sudo().browse(int(data["city_id"])).exists()
        sector = (
            request.env["cun.erp.economic.sector"]
            .sudo()
            .browse(int(data["economic_sector_id"]))
            .exists()
        )
        bank = request.env["res.bank"].sudo().browse(int(data["bank_id"])).exists()
        categories = (
            request.env["res.partner.category"]
            .sudo()
            .search(
                [
                    ("id", "in", data["category_ids"]),
                    ("cun_is_provider_category", "=", True),
                    ("parent_id", "!=", False),
                ]
            )
        )
        colombia = self._colombia()

        if (
            not identification_type
            or not state
            or not city
            or not sector
            or not bank
            or not colombia
            or state.country_id != colombia
            or city.country_id != colombia
            or city.state_id != state
            or not sector.active
            or not bank.cun_is_financial_portal_bank
            or not bank.active
            or len(categories) != len(set(data["category_ids"]))
        ):
            raise ValidationError(
                "Uno de los catálogos seleccionados ya no es válido."
            )

        normalized_email = email_normalize(data["email"])
        if not normalized_email:
            raise ValidationError("El correo electrónico no es válido.")

        email_conflict = self._find_email_conflict(normalized_email)
        if email_conflict:
            if email_conflict.get("kind") == "approved":
                raise ValidationError(
                    "El correo ya pertenece a un proveedor CUN activo."
                )
            raise ValidationError(
                "El correo ya está registrado en una solicitud activa."
            )

        validation = (
            request.env["cun.erp.provider.application"]
            .sudo()
            .cun_public_validate_identification(
                identification_type_id=identification_type.id,
                vat=data["vat"],
                is_company=bool(data["is_company"]),
                company_id=request.env.company.id,
                country_id=colombia.id,
            )
        )
        if validation.get("status") != "available":
            if validation.get("status") == "approved":
                raise ValidationError("El proveedor ya está aprobado en Odoo.")
            if validation.get("status") == "in_process":
                raise ValidationError(
                    "Ya existe una solicitud Enviada, En revisión o con Error de sincronización para este documento."
                )
            if validation.get("status") == "internal_draft":
                raise ValidationError(
                    "Existe un borrador interno para este documento."
                )

        return {
            "identification_type": identification_type,
            "state": state,
            "city": city,
            "sector": sector,
            "bank": bank,
            "categories": categories,
            "colombia": colombia,
            "normalized_email": normalized_email,
        }

    @http.route(
        "/proveedores/registro/documentos",
        type="http",
        auth="public",
        methods=["GET", "POST"],
        csrf=True,
        website=True,
        sitemap=False,
        multilang=False,
    )
    def provider_registration_documents(self, **post):
        valid, data = self._require_step(5)
        if not valid:
            return request.redirect("/proveedores/registro")

        if request.httprequest.method == "GET":
            status = False
            message = False
            if post.get("uploaded"):
                uploaded_type = post.get("uploaded")
                uploaded = (data.get("documents") or {}).get(uploaded_type) or {}
                if uploaded.get("content_validation_state") == "observed":
                    status = "warning"
                    message = uploaded.get("validation_summary") or "Documento observado; debe reemplazarlo antes de continuar."
                else:
                    status = "success"
                    message = uploaded.get("validation_summary") or "Documento cargado y validado con reglas documentales CUN."
            elif post.get("deleted"):
                status = "success"
                message = "Documento eliminado correctamente de S3."
            elif post.get("view_error"):
                status = "error"
                message = "No fue posible generar la vista temporal del documento."
            return request.render(
                "cun_erp_provider_management.provider_registration_documents",
                self._document_page_values(data, status=status, message=message),
            )

        action = (post.get("action") or "").strip()
        documents = dict(data.get("documents") or {})
        upload_map = {
            "upload_rut": ("rut", "rut_file", "RUT actualizado"),
            "upload_identity": (
                "identity",
                "identity_file",
                "Documento de identidad",
            ),
            "upload_bank_reference": (
                "bank_reference",
                "bank_reference_file",
                "Referencia bancaria",
            ),
        }
        delete_map = {
            "delete_rut": "rut",
            "delete_identity": "identity",
            "delete_bank_reference": "bank_reference",
        }

        try:
            if action in upload_map:
                document_type, field_name, label = upload_map[action]
                expedition_date = False
                if document_type == "bank_reference":
                    expedition_date = self._validate_bank_reference_date(
                        (post.get("bank_reference_date") or "").strip()
                    )

                file_info = self._read_pdf_upload(field_name, label)
                file_info = self._validate_document_content(
                    document_type,
                    file_info,
                    data,
                    expedition_date=expedition_date,
                )
                new_document = self._upload_document_to_s3(
                    data["vat"],
                    document_type,
                    file_info,
                    expedition_date=expedition_date,
                )

                previous = documents.get(document_type) or {}
                if previous.get("storage_key"):
                    try:
                        self._delete_s3_document(previous["storage_key"], previous.get("s3_bucket"))
                    except Exception:
                        try:
                            self._delete_s3_document(new_document["storage_key"], new_document.get("s3_bucket"))
                        except Exception:
                            pass
                        raise UserError(
                            "No fue posible reemplazar el documento porque el archivo anterior no pudo eliminarse de S3."
                        )

                documents[document_type] = new_document
                data["documents"] = documents
                if document_type == "bank_reference":
                    data["bank_reference_date"] = fields.Date.to_string(
                        expedition_date
                    )
                self._save_registration(data)
                return request.redirect(
                    f"/proveedores/registro/documentos?uploaded={document_type}"
                )

            if action in delete_map:
                document_type = delete_map[action]
                current = documents.get(document_type) or {}
                if current.get("storage_key"):
                    self._delete_s3_document(current["storage_key"], current.get("s3_bucket"))
                documents.pop(document_type, None)
                data["documents"] = documents
                if document_type == "bank_reference":
                    data.pop("bank_reference_date", None)
                self._save_registration(data)
                return request.redirect(
                    f"/proveedores/registro/documentos?deleted={document_type}"
                )

            if action == "continue":
                missing = [
                    document_type
                    for document_type in ("rut", "identity", "bank_reference")
                    if not (documents.get(document_type) or {}).get("storage_key")
                ]
                if missing:
                    raise ValidationError(
                        "Carga los tres documentos antes de continuar."
                    )
                invalid = [
                    document_type
                    for document_type in ("rut", "identity", "bank_reference")
                    if (documents.get(document_type) or {}).get("content_validation_state") != "valid"
                ]
                if invalid:
                    raise ValidationError(
                        "Todos los documentos deben estar validados documentalmente antes de continuar. Reemplace los documentos observados."
                    )
                self._validate_bank_reference_date(
                    data.get("bank_reference_date")
                )
                data["step"] = max(int(data.get("step") or 0), 6)
                self._save_registration(data)
                return request.redirect("/proveedores/registro/finalizacion")

            raise ValidationError("Acción de documentos no reconocida.")

        except (ValidationError, UserError) as error:
            return request.render(
                "cun_erp_provider_management.provider_registration_documents",
                self._document_page_values(
                    data,
                    status="error",
                    message=str(error),
                ),
            )

    @http.route(
        "/proveedores/registro/documentos/ver/<string:document_type>",
        type="http",
        auth="public",
        methods=["GET"],
        website=True,
        sitemap=False,
        multilang=False,
    )
    def provider_registration_document_view(self, document_type, **kwargs):
        valid, data = self._require_step(5)
        if not valid or document_type not in {"rut", "identity", "bank_reference"}:
            return request.redirect("/proveedores/registro")

        document = (data.get("documents") or {}).get(document_type) or {}
        try:
            url = self._get_s3_download_url(document.get("storage_key"), document.get("s3_bucket"), document.get("filename"))
        except UserError:
            return request.redirect(
                "/proveedores/registro/documentos?view_error=1"
            )
        return redirect(url)

    # ---------------------------------------------------------------
    # Step 7: Finalization / database creation
    # ---------------------------------------------------------------

    @http.route(
        "/proveedores/registro/finalizacion",
        type="http",
        auth="public",
        methods=["GET", "POST"],
        csrf=True,
        website=True,
        sitemap=False,
        multilang=False,
    )
    def provider_registration_finalization(self, **post):
        valid, data = self._require_step(6)
        if not valid:
            return request.redirect("/proveedores/registro")

        policy_url = (
            "https://cun.edu.co/politica-de-privacidad-y-manejo-de-datos/"
        )
        values = self._registration_values(
            registration=data,
            policy_url=policy_url,
            accept_terms=False,
        )

        if request.httprequest.method == "GET":
            return request.render(
                "cun_erp_provider_management.provider_registration_finalization",
                values,
            )

        accepted = (post.get("accept_terms") or "") == "1"
        values["accept_terms"] = accepted
        if not accepted:
            values.update(
                status="error",
                message=(
                    "Debes aceptar la política de privacidad y confirmar que "
                    "la información suministrada es veraz."
                ),
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_finalization",
                values,
            )

        try:
            validated = self._validate_final_registration_data(data)
            documents = data.get("documents") or {}

            Application = request.env["cun.erp.provider.application"].sudo()
            Document = request.env["cun.erp.provider.document"].sudo()

            legacy_public_drafts = (
                Application.with_context(active_test=False)
                .search(
                    [
                        ("identification_type_id", "=", validated["identification_type"].id),
                        ("vat", "=", data["vat"]),
                        ("country_id", "=", validated["colombia"].id),
                        ("state", "=", "draft"),
                        ("active", "=", True),
                    ]
                )
                .filtered(lambda application: application.is_public_registration)
            )

            with request.env.cr.savepoint():
                if legacy_public_drafts:
                    legacy_public_drafts.write({"active": False})

                adjudication_invitation = self._get_adjudication_invitation(
                    invitation_id=data.get("adjudication_invitation_id")
                )

                application = Application.create(
                    {
                        "provider_name": data["provider_name"],
                        "identification_type_id": validated["identification_type"].id,
                        "vat": data["vat"],
                        "is_company": bool(data["is_company"]),
                        "email": validated["normalized_email"],
                        "phone": data["phone"],
                        "street": data["street"],
                        "street2": data.get("street2") or False,
                        "zip": data.get("zip") or False,
                        "country_id": validated["colombia"].id,
                        "state_id": validated["state"].id,
                        "city_id": validated["city"].id,
                        "company_id": request.env.company.id,
                        "economic_sector_id": validated["sector"].id,
                        "category_ids": [(6, 0, validated["categories"].ids)],
                        "major_contributor": data["major_contributor"],
                        "self_retainer": data["self_retainer"],
                        "tax_company_type": data["tax_company_type"],
                        "vat_regime": data["vat_regime"],
                        "bank_id": validated["bank"].id,
                        "bank_account_number": data["bank_account_number"],
                        "bank_account_type": data["bank_account_type"],
                        "bank_account_name": data["bank_account_name"],
                        "cun_adjudication_request_id": (
                            adjudication_invitation.request_id.id
                            if adjudication_invitation
                            else False
                        ),
                        "cun_adjudication_invitation_id": (
                            adjudication_invitation.id
                            if adjudication_invitation
                            else False
                        ),
                    }
                )

                for document_type in ("rut", "identity", "bank_reference"):
                    document_values = dict(documents[document_type])
                    Document.create(
                        {
                            **document_values,
                            "application_id": application.id,
                        }
                    )

                application.message_post(
                    body=(
                        "Registro público finalizado. El proveedor aceptó la política "
                        f"de privacidad y manejo de datos publicada en {policy_url} y "
                        "confirmó la veracidad de la información suministrada."
                    )
                )

                if adjudication_invitation:
                    requisition = adjudication_invitation.request_id.sudo()
                    application.message_post(
                        body=(
                            "Registro originado por adjudicación de la Requisición "
                            f"{requisition.name}. NIT de enlace: {data['vat']}."
                        )
                    )
                    requisition.message_post(
                        body=(
                            f"El proveedor ganador finalizó el registro público "
                            f"{application.name}. La Requisición continuará "
                            "automáticamente cuando la solicitud sea aprobada."
                        ),
                        subtype_xmlid="mail.mt_note",
                    )

                application.action_submit()

        except (ValidationError, UserError) as error:
            values.update(status="error", message=str(error))
            return request.render(
                "cun_erp_provider_management.provider_registration_finalization",
                values,
            )
        except Exception as error:
            values.update(
                status="error",
                message=(
                    "No fue posible finalizar el registro. "
                    f"Detalle técnico: {error}"
                ),
            )
            return request.render(
                "cun_erp_provider_management.provider_registration_finalization",
                values,
            )

        application_name = application.name
        provider_name = application.provider_name
        self._clear_registration(cleanup_s3=False)
        return request.render(
            "cun_erp_provider_management.provider_registration_success",
            self._registration_values(
                status="success",
                application_name=application_name,
                provider_name=provider_name,
            ),
        )
