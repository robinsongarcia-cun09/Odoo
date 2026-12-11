import logging
import os
import re
import uuid
from urllib.parse import quote, quote_plus, urlencode


from markupsafe import Markup, escape

from odoo import http, fields
from odoo.exceptions import UserError, ValidationError
from odoo.http import request

from ..services.s3_service import CunS3Error, CunS3Service
from ..services.pdf_validation import CunPdfValidationError, validate_pdf_upload

from odoo.addons.account.controllers.portal import PortalAccount


_logger = logging.getLogger(__name__)


class CunProviderPortalAccount(PortalAccount):

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)

        user = request.env.user
        partner = user.partner_id
        if not (
            user.has_group("base.group_portal")
            and partner
            and partner.cun_is_operational_supplier
        ):
            return values

        commercial_partner = partner.commercial_partner_id
        company = request.env.company
        Move = request.env["account.move"].sudo()
        MoveLine = request.env["account.move.line"].sudo()

        # Financial cards represent only bills that belong to the CUN purchase
        # flow, not unrelated accounting documents that the same contact may
        # have in Odoo. A bill is considered CUN when at least one invoice line
        # comes from a purchase.order linked to a CPE requisition.
        bills = Move.search(
            [
                ("move_type", "=", "in_invoice"),
                ("state", "!=", "cancel"),
                ("commercial_partner_id", "=", commercial_partner.id),
                ("company_id", "=", company.id),
                (
                    "invoice_line_ids.purchase_line_id.order_id.cun_requisition_id",
                    "!=",
                    False,
                ),
            ]
        )
        posted_bills = bills.filtered(lambda bill: bill.state == "posted")
        paid_bills = posted_bills.filtered(
            lambda bill: bill.payment_state == "paid"
        )
        pending_posted_bills = posted_bills - paid_bills

        scheduled_payment_count = 0
        if pending_posted_bills:
            # One payable journal item represents one pending installment / due
            # date. This makes the card useful when a bill has payment terms
            # with several installments instead of merely counting invoices.
            scheduled_payment_count = MoveLine.search_count(
                [
                    ("move_id", "in", pending_posted_bills.ids),
                    ("account_id.account_type", "=", "liability_payable"),
                    ("reconciled", "=", False),
                    ("amount_residual", "!=", 0),
                ]
            )

        values.update(
            {
                "cun_provider_invoice_count": len(bills),
                "cun_provider_scheduled_payment_count": scheduled_payment_count,
                "cun_provider_paid_invoice_count": len(paid_bills),
            }
        )
        return values

    def _cun_is_provider_main_account(self, partner_sudo):
        """Return True for a Portal user linked to a native Odoo supplier.

        Provider eligibility is based on the standard Odoo vendor master
        (active ``res.partner`` with ``supplier_rank > 0``). The custom CUN
        application only records onboarding/governance and must not gate the
        operational supplier Portal.
        """
        if not partner_sudo:
            return False

        user = request.env.user
        current_partner = user.partner_id

        return bool(
            user.has_group("base.group_portal")
            and partner_sudo == current_partner
            and partner_sudo.cun_is_operational_supplier
        )

    @http.route(
        ["/my/cun/navigation/context"],
        type="http",
        auth="user",
        methods=["GET"],
        csrf=False,
        website=True,
        sitemap=False,
    )
    def cun_provider_navigation_context(self, **kwargs):
        """Small JSON context used only by the Portal UX shell.

        The shell is enabled for approved CUN provider Portal users. It does
        not expose business data and does not replace any standard Odoo route.
        """
        partner = request.env.user.partner_id.sudo()
        is_provider = self._cun_is_provider_main_account(partner)
        return request.make_json_response(
            {
                "enabled": bool(is_provider),
                "home_url": "/my/home",
                "profile_url": "/my/proveedor",
            }
        )

    def _prepare_address_form_values(
        self,
        partner_sudo,
        address_type="billing",
        use_delivery_as_billing=False,
        callback="",
        **kwargs,
    ):
        values = super()._prepare_address_form_values(
            partner_sudo,
            address_type=address_type,
            use_delivery_as_billing=use_delivery_as_billing,
            callback=callback,
            **kwargs,
        )

        is_provider_account = self._cun_is_provider_main_account(partner_sudo)
        values["cun_portal_provider_account"] = is_provider_account
        values["cun_use_city_catalog"] = False
        values["cun_economic_sectors"] = request.env["cun.erp.economic.sector"]
        values["cun_cities"] = request.env["res.city"]
        values["cun_current_city_id"] = False

        if not is_provider_account:
            return values

        # CUN decision: identification type and number are immutable from Portal.
        # Odoo / l10n_latam renders both fields readonly when can_edit_vat=False.
        values["can_edit_vat"] = False

        values["cun_economic_sectors"] = (
            request.env["cun.erp.economic.sector"]
            .sudo()
            .search([("active", "=", True)], order="code, name")
        )

        country = partner_sudo.country_id
        if country and country.code == "CO" and "city_id" in partner_sudo._fields:
            values["cun_use_city_catalog"] = True
            values["cun_cities"] = (
                request.env["res.city"]
                .sudo()
                .search([("country_id", "=", country.id)], order="name")
            )
            values["cun_current_city_id"] = partner_sudo.city_id.id or False

        return values

    def _cun_snapshot_partner(self, partner):
        def m2o(field_name):
            if field_name not in partner._fields:
                return (False, "")
            record = partner[field_name]
            return (record.id or False, record.display_name or "")

        snapshot = {
            "name": partner.name or "",
            "email": partner.email or "",
            "phone": partner.phone or "",
            "street": partner.street or "",
            "street2": partner.street2 or "",
            "zip": partner.zip or "",
            "city": partner.city or "",
            "state_id": m2o("state_id"),
            "country_id": m2o("country_id"),
            "cun_economic_sector_id": m2o("cun_economic_sector_id"),
        }
        if "city_id" in partner._fields:
            snapshot["city_id"] = m2o("city_id")
        return snapshot

    def _cun_display_value(self, field_name, value):
        if isinstance(value, tuple):
            return value[1] or "—"
        return value or "—"

    def _cun_post_portal_update_trace(self, partner, before, after):
        labels = {
            "name": "Nombre / razón social",
            "email": "Correo electrónico",
            "phone": "Teléfono",
            "street": "Dirección",
            "street2": "Complemento de dirección",
            "zip": "Código postal",
            "city": "Ciudad",
            "city_id": "Ciudad (catálogo Odoo)",
            "state_id": "Departamento",
            "country_id": "País",
            "cun_economic_sector_id": "Sector económico CUN",
        }

        changes = []
        for field_name, label in labels.items():
            if field_name not in before or field_name not in after:
                continue
            if before[field_name] != after[field_name]:
                changes.append(
                    (
                        label,
                        self._cun_display_value(field_name, before[field_name]),
                        self._cun_display_value(field_name, after[field_name]),
                    )
                )

        if not changes:
            return

        items = Markup("").join(
            Markup(
                "<li><strong>{}</strong>: {} &rarr; {}</li>"
            ).format(
                escape(label),
                escape(old_value),
                escape(new_value),
            )
            for label, old_value, new_value in changes
        )

        partner.message_post(
            body=Markup(
                "<p><strong>Datos actualizados desde Portal de Proveedores CUN</strong></p>"
                "<ul>{}</ul>"
                "<p><small>Usuario Portal: {}</small></p>"
                "<p><small>Origen: /my/account</small></p>"
            ).format(
                items,
                escape(request.env.user.login or request.env.user.name or ""),
            )
        )

    def _create_or_update_address(
        self,
        partner_sudo,
        address_type="billing",
        use_delivery_as_billing=False,
        callback="/my/addresses",
        required_fields=False,
        verify_address_values=True,
        **form_data,
    ):
        is_provider_account = self._cun_is_provider_main_account(partner_sudo)
        if not is_provider_account:
            return super()._create_or_update_address(
                partner_sudo,
                address_type=address_type,
                use_delivery_as_billing=use_delivery_as_billing,
                callback=callback,
                required_fields=required_fields,
                verify_address_values=verify_address_values,
                **form_data,
            )

        before = self._cun_snapshot_partner(partner_sudo)

        # Identification is immutable from provider Portal. Odoo's standard
        # portal validation still considers these fields required, so do NOT
        # remove them from form_data. Instead force the current partner values:
        # this both satisfies the standard validator and blocks crafted POSTs.
        form_data["vat"] = partner_sudo.vat or ""
        if "l10n_latam_identification_type_id" in partner_sudo._fields:
            form_data["l10n_latam_identification_type_id"] = (
                partner_sudo.l10n_latam_identification_type_id.id or False
            )

        # CUN decision: the approved email is also part of the validated
        # provider identity/login flow and cannot be changed freely from Portal.
        form_data["email"] = partner_sudo.email or ""

        raw_sector_id = form_data.pop("cun_economic_sector_id", None)
        raw_city_id = form_data.pop("city_id", None)

        sector = request.env["cun.erp.economic.sector"]
        if raw_sector_id:
            try:
                sector_id = int(raw_sector_id)
            except (TypeError, ValueError):
                sector_id = 0
            sector = (
                request.env["cun.erp.economic.sector"]
                .sudo()
                .browse(sector_id)
                .exists()
            )
            if not sector or not sector.active:
                return partner_sudo, {
                    "invalid_fields": ["cun_economic_sector_id"],
                    "messages": ["El sector económico seleccionado no es válido."],
                }

        city = request.env["res.city"]
        if raw_city_id:
            try:
                city_id = int(raw_city_id)
            except (TypeError, ValueError):
                city_id = 0
            city = request.env["res.city"].sudo().browse(city_id).exists()
            if not city:
                return partner_sudo, {
                    "invalid_fields": ["city_id"],
                    "messages": ["La ciudad seleccionada no es válida."],
                }

            selected_country_id = form_data.get("country_id") or partner_sudo.country_id.id
            selected_state_id = form_data.get("state_id") or partner_sudo.state_id.id
            try:
                selected_country_id = int(selected_country_id or 0)
                selected_state_id = int(selected_state_id or 0)
            except (TypeError, ValueError):
                selected_country_id = selected_state_id = 0

            if city.country_id.id != selected_country_id or (
                selected_state_id and city.state_id.id != selected_state_id
            ):
                return partner_sudo, {
                    "invalid_fields": ["city_id"],
                    "messages": [
                        "La ciudad seleccionada no pertenece al departamento indicado."
                    ],
                }

            # Keep Odoo's standard Char city synchronized as well.
            form_data["city"] = city.name

        partner_sudo = partner_sudo.with_context(
            cun_sync_origin="Portal de Proveedores CUN"
        )

        updated_partner, feedback = super()._create_or_update_address(
            partner_sudo,
            address_type=address_type,
            use_delivery_as_billing=use_delivery_as_billing,
            callback=callback,
            required_fields=required_fields,
            verify_address_values=verify_address_values,
            **form_data,
        )

        if feedback.get("messages"):
            return updated_partner, feedback

        custom_values = {}
        if sector:
            custom_values["cun_economic_sector_id"] = sector.id
        if city and "city_id" in updated_partner._fields:
            custom_values["city_id"] = city.id

        if custom_values:
            updated_partner.write(custom_values)

        after = self._cun_snapshot_partner(updated_partner)
        self._cun_post_portal_update_trace(updated_partner, before, after)

        migration_application = self._cun_get_approved_provider_application(updated_partner)
        if migration_application and migration_application.cun_origin == "migration":
            migration_application._cun_sync_migration_completion()

        return updated_partner, feedback


    def _cun_get_approved_provider_application(self, partner):
        if not partner or not partner.vat:
            return request.env["cun.erp.provider.application"]

        normalized_vat = "".join((partner.vat or "").split()).upper()

        # The approved NIT/document is the legal identity. Email is profile
        # data and can change without breaking the provider/application link.
        return (
            request.env["cun.erp.provider.application"]
            .sudo()
            .search(
                [
                    ("state", "=", "approved"),
                    "|",
                    ("approved_partner_id", "=", partner.id),
                    ("vat", "=", normalized_vat),
                ],
                order="write_date desc, id desc",
                limit=1,
            )
        )

    @staticmethod
    def _cun_v154_selection_label(record, field_name, value):
        if not record or field_name not in record._fields:
            return value or "—"
        selection = record._fields[field_name].selection or []
        if callable(selection):
            selection = selection(record.env)
        return dict(selection).get(value, value or "—")

    @staticmethod
    def _cun_v154_page_numbers(page, page_count):
        if page_count <= 1:
            return []
        first = max(1, page - 2)
        last = min(page_count, page + 2)
        if last - first < 4:
            if first == 1:
                last = min(page_count, 5)
            elif last == page_count:
                first = max(1, page_count - 4)
        return list(range(first, last + 1))

    def _cun_v154_provider_tabs(self, active_tab, tab_search="", tab_page=None):
        """Return a compact tab navigator.

        Perfil proveedor CUN is always visible and always first. The remaining
        sections are paginated three at a time. This is server-rendered on
        purpose: no frontend JS is required for the tab search/pager.
        """
        all_tabs = [
            {
                "key": "profile",
                "label": "Perfil proveedor CUN",
                "icon": "fa-user-circle-o",
            },
            {"key": "categories", "label": "Categorías", "icon": "fa-tags"},
            {"key": "tax", "label": "Tributaria", "icon": "fa-file-text-o"},
            {"key": "bank", "label": "Bancaria", "icon": "fa-bank"},
            {"key": "documents", "label": "Documentos", "icon": "fa-folder-open-o"},
            {"key": "acts", "label": "Actas", "icon": "fa-pencil-square-o"},
            {"key": "changes", "label": "Solicitudes de cambio", "icon": "fa-history"},
        ]
        first_tab = all_tabs[0]
        secondary = all_tabs[1:]
        query = (tab_search or "").strip().lower()
        filtered = [
            item for item in secondary
            if not query or query in item["label"].lower()
        ]

        per_page = 3
        page_count = max(1, (len(filtered) + per_page - 1) // per_page)

        # If the caller does not choose a navigation page, automatically open
        # the page containing the active tab.
        try:
            page = int(tab_page) if tab_page not in (None, "", False) else 0
        except (TypeError, ValueError):
            page = 0
        if not page:
            page = 1
            for index, item in enumerate(filtered):
                if item["key"] == active_tab:
                    page = (index // per_page) + 1
                    break
        page = max(1, min(page, page_count))

        visible = filtered[(page - 1) * per_page : page * per_page]

        # Keep the selected section visible even when a tab search excludes it.
        if active_tab != "profile" and not any(
            item["key"] == active_tab for item in visible
        ):
            active = next(
                (item for item in secondary if item["key"] == active_tab),
                None,
            )
            if active:
                visible = [active] + [
                    item for item in visible if item["key"] != active_tab
                ]
                visible = visible[:per_page]

        def tab_url(key):
            params = {"tab": key}
            if query:
                params["tab_search"] = tab_search
            return "/my/proveedor?%s" % urlencode(params)

        tabs = [
            {
                **first_tab,
                "active": active_tab == "profile",
                "url": tab_url("profile"),
            }
        ]
        tabs.extend(
            {
                **item,
                "active": item["key"] == active_tab,
                "url": tab_url(item["key"]),
            }
            for item in visible
        )

        def nav_url(target_page):
            params = {
                "tab": active_tab,
                "tab_page": target_page,
            }
            if tab_search:
                params["tab_search"] = tab_search
            return "/my/proveedor?%s" % urlencode(params)

        return {
            "tabs": tabs,
            "search": tab_search or "",
            "page": page,
            "page_count": page_count,
            "has_prev": page > 1,
            "has_next": page < page_count,
            "prev_url": nav_url(page - 1) if page > 1 else "",
            "next_url": nav_url(page + 1) if page < page_count else "",
        }

    def _cun_v154_basic_profile_values(self, partner):
        """Use the same data sources that powered the working pre-v152 page."""
        application = self._cun_get_approved_provider_application(partner)

        categories = request.env["res.partner.category"]
        documents = request.env["cun.erp.provider.document"]
        bank_account = request.env["res.partner.bank"]

        if application:
            categories = application.category_ids.filtered(
                lambda category: category.cun_is_provider_category
                and category.parent_id
            )
            documents = application.document_ids.filtered(
                lambda document: document.upload_state == "uploaded"
            )
        else:
            categories = partner.category_id.filtered(
                lambda category: category.cun_is_provider_category
                and category.parent_id
            )
            if "cun_provider_document_ids" in partner._fields:
                documents = partner.cun_provider_document_ids

        if "bank_ids" in partner._fields:
            bank_account = partner.bank_ids[:1]

        city = partner.city or "—"
        if "city_id" in partner._fields and partner.city_id:
            city = partner.city_id.name or city

        profile = {
            "name": partner.name or "—",
            "provider_type": "Empresa" if partner.is_company else "Persona",
            "vat": partner.vat or "—",
            "email": partner.email or "—",
            "phone": partner.phone or "—",
            "economic_sector": (
                partner.cun_economic_sector_id.name
                if partner.cun_economic_sector_id
                else "—"
            ),
            "city": city or "—",
            "address": partner.contact_address or "—",
        }

        category_rows = [
            {
                "name": category.name or "",
                "parent": category.parent_id.name or "",
            }
            for category in categories
        ]

        tax_values = {
            "major_contributor": "—",
            "self_retainer": "—",
            "tax_company_type": "—",
            "vat_regime": "—",
        }
        bank_values = {
            "bank": "—",
            "account_type": "—",
            "account_number": "—",
            "account_name": "—",
        }

        if application:
            tax_values = {
                "major_contributor": self._cun_v154_selection_label(
                    application,
                    "major_contributor",
                    application.major_contributor,
                ),
                "self_retainer": self._cun_v154_selection_label(
                    application,
                    "self_retainer",
                    application.self_retainer,
                ),
                "tax_company_type": self._cun_v154_selection_label(
                    application,
                    "tax_company_type",
                    application.tax_company_type,
                ),
                "vat_regime": self._cun_v154_selection_label(
                    application,
                    "vat_regime",
                    application.vat_regime,
                ),
            }
            bank_values = {
                "bank": application.bank_id.name or "—",
                "account_type": application.bank_account_type or "—",
                "account_number": application.bank_account_number or "—",
                "account_name": application.bank_account_name or "—",
            }
        elif bank_account:
            bank_values.update(
                {
                    "bank": bank_account.bank_id.name or "—",
                    "account_number": bank_account.acc_number or "—",
                }
            )

        document_rows = []
        doc_selection = {}
        DocumentModel = request.env["cun.erp.provider.document"]
        if "document_type" in DocumentModel._fields:
            selection = DocumentModel._fields["document_type"].selection or []
            if callable(selection):
                selection = selection(DocumentModel.env)
            doc_selection = dict(selection)
        for document in documents:
            document_rows.append(
                {
                    "id": document.id,
                    "label": doc_selection.get(
                        document.document_type,
                        document.document_type or "Documento",
                    ),
                    "filename": document.filename or "",
                    "expedition_date": (
                        fields.Date.to_string(document.expedition_date)
                        if document.expedition_date
                        else ""
                    ),
                    "url": "/my/proveedor/documento/%s" % document.id,
                }
            )

        return {
            "application": application,
            "profile": profile,
            "categories": category_rows,
            "tax": tax_values,
            "bank": bank_values,
            "documents": document_rows,
        }

    def _cun_portal_act_domain(self, partner, search_term="", state_filter=""):
        commercial = partner.commercial_partner_id
        domain = [
            ("order_id.partner_id.commercial_partner_id", "=", commercial.id),
            ("order_id.cun_requisition_id", "!=", False),
            ("provider_invited_at", "!=", False),
            ("state", "in", ["pending_provider", "signed", "cancelled"]),
        ]
        search_term = (search_term or "").strip()
        if search_term:
            domain += [
                "|",
                ("order_id.name", "ilike", search_term),
                ("order_id.cun_requisition_id.name", "ilike", search_term),
            ]
        if state_filter in {"pending_provider", "signed", "cancelled"}:
            domain.append(("state", "=", state_filter))
        return domain

    def _cun_v154_act_rows(
        self,
        partner,
        search_term="",
        state_filter="",
        page=1,
    ):
        """Return provider Acts directly, including the valid empty-state case.

        The Actas tab does not depend on a Provider Application. A native Odoo
        supplier with Portal access can therefore open the tab even when no Act
        has ever been generated for that supplier.
        """
        Act = request.env["cun.purchase.order.act"].sudo()
        domain = self._cun_portal_act_domain(
            partner,
            search_term=search_term,
            state_filter=state_filter,
        )
        total = Act.search_count(domain)
        page, pager = self._cun_v154_list_pager(total, page)
        if not total:
            return [], pager, 0

        records = Act.search(
            domain,
            order="provider_invited_at desc, id desc",
            limit=8,
            offset=(page - 1) * 8,
        )

        rows = []
        for act in records:
            order = act.order_id
            rows.append(
                {
                    "id": act.id,
                    "order_name": order.name or "—",
                    "request_name": (
                        order.cun_requisition_id.name
                        if order.cun_requisition_id
                        else "—"
                    ),
                    "state": act.state,
                    "act_type": act.act_type,
                    "act_type_label": dict(act._fields["act_type"].selection).get(
                        act.act_type, act.act_type
                    ),
                    "state_label": dict(act._fields["state"].selection).get(
                        act.state, act.state
                    ),
                    "invited_at": (
                        fields.Datetime.to_string(act.provider_invited_at)
                        if act.provider_invited_at
                        else ""
                    ),
                    "order_url": order.get_portal_url(),
                    "view_url": "/my/purchase/%s/actas/%s/pdf" % (order.id, act.id),
                    "download_url": "/my/purchase/%s/actas/%s/pdf?download=1" % (order.id, act.id),
                    "sign_url": (
                        "/my/purchase/%s/actas/%s/firmar" % (order.id, act.id)
                        if act.state == "pending_provider" and not act.order_cancelled
                        else ""
                    ),
                }
            )
        return rows, pager, total

    def _cun_v154_change_rows(
        self,
        partner,
        search_term="",
        state_filter="",
        page=1,
    ):
        Change = request.env["cun.erp.provider.change.request"].sudo()
        domain = [("partner_id", "=", partner.id)]
        if state_filter in {
            "draft",
            "sent",
            "under_review",
            "approved",
            "rejected",
        }:
            domain.append(("state", "=", state_filter))
        search_term = (search_term or "").strip()
        if search_term:
            domain.append(("name", "ilike", search_term))

        total = Change.search_count(domain)
        page, pager = self._cun_v154_list_pager(total, page)
        records = Change.search(
            domain,
            order="create_date desc, id desc",
            limit=8,
            offset=(page - 1) * 8,
        )

        selection = dict(Change._fields["state"].selection or [])
        type_selection = dict(Change._fields["request_type"].selection or [])
        rows = []
        for change in records:
            request_type_label = type_selection.get(
                change.request_type,
                ", ".join(change._selected_blocks()) or "Histórica",
            )
            rows.append(
                {
                    "id": change.id,
                    "name": change.name or "",
                    "created_at": (
                        fields.Datetime.to_string(change.create_date)
                        if change.create_date
                        else ""
                    ),
                    "request_type": change.request_type or "mixed",
                    "request_type_label": request_type_label,
                    "blocks": ", ".join(change._selected_blocks())
                    or "Sin bloques seleccionados",
                    "state": change.state,
                    "state_label": selection.get(change.state, change.state),
                    "url": (
                        "/my/proveedor?tab=%s&request_mode=1&request_id=%s"
                        % (change.request_type, change.id)
                        if change.request_type in {
                            "categories",
                            "tax",
                            "bank",
                            "documents",
                        }
                        else "/my/proveedor/cambios/%s" % change.id
                    ),
                }
            )
        active = Change.search(
            [
                ("partner_id", "=", partner.id),
                ("state", "in", ["draft", "sent", "under_review"]),
            ],
            order="create_date desc, id desc",
            limit=1,
        )
        return rows, pager, active

    def _cun_v154_list_pager(self, total, page):
        try:
            page = max(1, int(page or 1))
        except (TypeError, ValueError):
            page = 1
        page_count = max(1, (total + 7) // 8) if total else 1
        page = min(page, page_count)
        return page, {
            "page": page,
            "page_count": page_count,
            "pages": self._cun_v154_page_numbers(page, page_count),
            "total": total,
            "has_prev": page > 1,
            "has_next": page < page_count,
            "prev": page - 1,
            "next": page + 1,
        }

    def _cun_v157_change_actions(self, partner):
        Change = request.env["cun.erp.provider.change.request"].sudo()
        active_states = ["draft", "sent", "under_review"]
        application = self._cun_get_approved_provider_application(partner)
        labels = {
            "categories": "Categorías",
            "tax": "Información tributaria",
            "bank": "Información bancaria",
            "documents": "Documentos",
        }
        result = {}

        if not application:
            for request_type, label in labels.items():
                result[request_type] = {
                    "label": label,
                    "active": False,
                    "state": "",
                    "request_name": "",
                    "available": True,
                    "button_label": (
                        "Habilitar y solicitar actualización"
                        if request_type == "documents"
                        else "Habilitar y solicitar cambio"
                    ),
                    "url": "/my/proveedor/cambios/nueva?block=%s&inline=1" % request_type,
                }
            return result

        for request_type, label in labels.items():
            active = Change.search(
                [
                    ("partner_id", "=", partner.id),
                    ("request_type", "=", request_type),
                    ("state", "in", active_states),
                ],
                order="create_date desc, id desc",
                limit=1,
            )
            if active:
                if active.state == "draft":
                    button_label = "Continuar solicitud"
                else:
                    button_label = "Ver solicitud activa"
                url = (
                    "/my/proveedor?tab=%s&request_mode=1&request_id=%s"
                    % (request_type, active.id)
                )
            else:
                button_label = (
                    "Solicitar actualización"
                    if request_type == "documents"
                    else "Solicitar cambio"
                )
                url = (
                    "/my/proveedor/cambios/nueva?block=%s&inline=1"
                    % request_type
                )

            result[request_type] = {
                "label": label,
                "active": bool(active),
                "available": True,
                "state": active.state if active else "",
                "request_name": active.name if active else "",
                "button_label": button_label,
                "url": url,
            }

        return result

    @http.route(
        ["/my/proveedor"],
        type="http",
        auth="user",
        website=True,
        sitemap=False,
    )
    def cun_provider_profile(self, **kwargs):
        partner = request.env.user.partner_id.sudo()
        if not self._cun_is_provider_main_account(partner):
            return request.redirect("/my")

        active_tab = (kwargs.get("tab") or "profile").strip()
        allowed_tabs = {
            "profile",
            "categories",
            "tax",
            "bank",
            "documents",
            "acts",
            "changes",
        }
        if active_tab not in allowed_tabs:
            active_tab = "profile"

        approved_application = self._cun_get_approved_provider_application(partner)
        migration_missing = (
            approved_application._cun_migration_missing_requirements(partner)
            if approved_application and approved_application.cun_origin == "migration"
            else []
        )
        if migration_missing and active_tab == "acts":
            # Keep only the correction workflow available until the historical
            # vendor finishes the update; quotations are blocked by ir.http.
            active_tab = "profile"
        change_actions = self._cun_v157_change_actions(partner)
        migration_tasks = []
        for code, label, section in migration_missing:
            action = change_actions.get(section, {})
            if section == "profile":
                task_url = "/my/account"
                task_action = "Actualizar datos básicos"
                task_state = "missing"
            else:
                task_url = action.get("url") or ("/my/proveedor?tab=%s" % section)
                task_state = action.get("state") or "missing"
                if task_state == "draft":
                    task_action = "Continuar solicitud"
                elif task_state in {"sent", "under_review"}:
                    task_action = "Ver solicitud en revisión"
                    # An existing documents request might not contain this missing
                    # document. Never imply an absent PDF has been submitted.
                    if section == "documents":
                        Change = request.env["cun.erp.provider.change.request"].sudo()
                        candidate = Change.search([
                            ("partner_id", "=", partner.id),
                            ("request_type", "=", "documents"),
                            ("state", "in", ["sent", "under_review"]),
                        ], order="create_date desc, id desc", limit=1)
                        if not candidate or code not in candidate.pending_document_ids.mapped("document_type"):
                            task_action = "Consultar solicitud existente"
                else:
                    task_action = "Completar y enviar a CUN"
            migration_tasks.append({
                "code": code,
                "label": label,
                "section": section,
                "url": task_url,
                "action": task_action,
                "state": task_state,
            })
        values = {
            "page_name": "cun_provider_profile",
            "provider_profile_tab": active_tab,
            "provider_migration_pending": bool(migration_missing),
            "provider_migration_missing": migration_missing,
            "provider_migration_tasks": migration_tasks,
            "provider_has_cun_application": bool(approved_application),
            "provider_status_label": (
                "Pendiente de actualización"
                if migration_missing
                else ("Proveedor CUN aprobado" if approved_application
                      else "Proveedor Odoo activo")
            ),
            "provider_section_error": False,
            "provider_search_term": (kwargs.get("q") or "").strip(),
            "provider_state_filter": (kwargs.get("state") or "").strip(),
            "provider_pager": False,
            "provider_act_rows": [],
            "provider_change_rows": [],
            "provider_active_change_request": False,
            "provider_pending_act_count": 0,
            "provider_change_actions": change_actions,
            "provider_request_mode": False,
            "provider_inline_change_request": False,
            "provider_inline_change_values": {},
            "provider_inline_status": (kwargs.get("status") or "").strip(),
            "provider_inline_message": (kwargs.get("message") or "").strip(),
            "provider_bootstrap_error": (kwargs.get("bootstrap_error") or "").strip(),
        }

        try:
            base = self._cun_v154_basic_profile_values(partner)
            values.update(
                {
                    "provider_profile": base["profile"],
                    "provider_categories": base["categories"],
                    "provider_tax": base["tax"],
                    "provider_bank": base["bank"],
                    "provider_documents": base["documents"],
                }
            )

            if active_tab in {"categories", "tax", "bank", "documents"}:
                inline_requested = (
                    (kwargs.get("request_mode") or "").strip()
                    in {"1", "true", "True", "yes"}
                    or bool(kwargs.get("request_id"))
                )
                if inline_requested:
                    ChangeRequest = request.env[
                        "cun.erp.provider.change.request"
                    ].sudo()
                    change_request = ChangeRequest
                    raw_request_id = kwargs.get("request_id")
                    if raw_request_id:
                        try:
                            candidate = self._cun_get_owned_change_request(
                                int(raw_request_id),
                                partner,
                            )
                        except (TypeError, ValueError):
                            candidate = ChangeRequest
                        if candidate and candidate.request_type == active_tab:
                            change_request = candidate
                    if not change_request:
                        change_request = ChangeRequest.search(
                            [
                                ("partner_id", "=", partner.id),
                                ("request_type", "=", active_tab),
                                ("state", "in", ["draft", "sent", "under_review"]),
                            ],
                            order="create_date desc, id desc",
                            limit=1,
                        )
                    if change_request:
                        values.update(
                            {
                                "provider_request_mode": True,
                                "provider_inline_change_request": change_request,
                                "provider_inline_change_values": self._cun_change_request_form_values(
                                    change_request
                                ),
                            }
                        )

            if active_tab == "acts":
                rows, pager, total = self._cun_v154_act_rows(
                    partner,
                    search_term=values["provider_search_term"],
                    state_filter=values["provider_state_filter"],
                    page=kwargs.get("page") or 1,
                )
                values["provider_act_rows"] = rows
                values["provider_pager"] = pager
                values["provider_pending_act_count"] = (
                    request.env["cun.purchase.order.act"]
                    .sudo()
                    .search_count(
                        self._cun_portal_act_domain(
                            partner, state_filter="pending_provider"
                        )
                    )
                )
            elif active_tab == "changes":
                rows, pager, active = self._cun_v154_change_rows(
                    partner,
                    search_term=values["provider_search_term"],
                    state_filter=values["provider_state_filter"],
                    page=kwargs.get("page") or 1,
                )
                values["provider_change_rows"] = rows
                values["provider_pager"] = pager
                values["provider_active_change_request"] = active
        except Exception:
            # A secondary Portal panel must never take down the whole provider
            # Portal. Keep the page usable and write the real traceback to Odoo.
            _logger.exception(
                "CUN provider portal section failed for partner_id=%s tab=%s",
                partner.id,
                active_tab,
            )
            values["provider_section_error"] = (
                "No fue posible cargar esta sección. "
                "El resto del Perfil de proveedor continúa disponible."
            )
            values.setdefault(
                "provider_profile",
                {
                    "name": partner.name or "—",
                    "provider_type": "Empresa" if partner.is_company else "Persona",
                    "vat": partner.vat or "—",
                    "email": partner.email or "—",
                    "phone": partner.phone or "—",
                    "economic_sector": "—",
                    "city": partner.city or "—",
                    "address": partner.contact_address or "—",
                },
            )
            values.setdefault("provider_categories", [])
            values.setdefault(
                "provider_tax",
                {
                    "major_contributor": "—",
                    "self_retainer": "—",
                    "tax_company_type": "—",
                    "vat_regime": "—",
                },
            )
            values.setdefault(
                "provider_bank",
                {
                    "bank": "—",
                    "account_type": "—",
                    "account_number": "—",
                    "account_name": "—",
                },
            )
            values.setdefault("provider_documents", [])

        return request.render(
            "cun_erp_provider_management.portal_cun_provider_profile_v158",
            values,
        )

    @http.route(
        ["/my/proveedor/documento/<int:document_id>"],
        type="http",
        auth="user",
        website=True,
        sitemap=False,
    )
    def cun_provider_document_view(self, document_id, **kwargs):
        partner = request.env.user.partner_id.sudo()
        if not self._cun_is_provider_main_account(partner):
            return request.redirect("/my")

        document = (
            request.env["cun.erp.provider.document"]
            .sudo()
            .browse(document_id)
            .exists()
        )
        approved_application = self._cun_get_approved_provider_application(partner)
        if (
            not document
            or not approved_application
            or document.application_id != approved_application
            or document.application_id.state != "approved"
        ):
            return request.not_found()

        try:
            return self._cun_portal_s3_pdf_response(
                document.storage_key,
                document.s3_bucket,
                document.filename,
            )
        except UserError as error:
            _logger.warning(
                "No fue posible visualizar documento oficial de proveedor %s: %s",
                document.id,
                error,
            )
            return request.redirect(
                "/my/proveedor?tab=documents&status=error&message=%s"
                % quote_plus(str(error))
            )


    def _cun_get_owned_change_request(self, request_id, partner):
        change_request = (
            request.env["cun.erp.provider.change.request"]
            .sudo()
            .browse(int(request_id))
            .exists()
        )
        if not change_request or change_request.partner_id != partner:
            return request.env["cun.erp.provider.change.request"]
        return change_request

    def _cun_change_request_form_values(self, change_request, **extra):
        application = change_request.application_id
        request_type = change_request.request_type or "mixed"

        parents = request.env["res.partner.category"]
        banks = request.env["res.bank"]

        if request_type in {"categories", "mixed"}:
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

        if request_type in {"bank", "mixed"}:
            banks = (
                request.env["res.bank"]
                .sudo()
                .search(
                    [("cun_is_financial_portal_bank", "=", True), ("active", "=", True)],
                    order="name",
                )
            )

        state_selection = dict(change_request._fields["state"].selection or [])
        type_selection = dict(
            change_request._fields["request_type"].selection or []
        )

        document_labels = {}
        Document = request.env["cun.erp.provider.change.document"]
        if "document_type" in Document._fields:
            selection = Document._fields["document_type"].selection or []
            if callable(selection):
                selection = selection(Document.env)
            document_labels = dict(selection)

        values = {
            "page_name": "cun_provider_change_request",
            "change_request": change_request,
            "provider_application": application,
            "category_parents": parents,
            "banks": banks,
            "status": False,
            "message": False,
            "change_request_type": request_type,
            "change_request_type_label": type_selection.get(
                request_type,
                ", ".join(change_request._selected_blocks()) or "Solicitud histórica",
            ),
            "change_request_state_label": state_selection.get(
                change_request.state,
                change_request.state,
            ),
            "change_document_labels": document_labels,
        }
        values.update(extra)
        return values

    def _cun_v157_change_template(self, change_request):
        templates = {
            "categories": "cun_erp_provider_management.portal_cun_provider_change_categories",
            "tax": "cun_erp_provider_management.portal_cun_provider_change_tax",
            "bank": "cun_erp_provider_management.portal_cun_provider_change_bank",
            "documents": "cun_erp_provider_management.portal_cun_provider_change_documents",
        }
        return templates.get(
            change_request.request_type,
            "cun_erp_provider_management.portal_cun_provider_change_request",
        )

    @http.route(
        ["/my/proveedor/cambios/nueva"],
        type="http",
        auth="user",
        website=True,
        sitemap=False,
    )
    def cun_provider_change_request_new(self, **kwargs):
        partner = request.env.user.partner_id.sudo()
        if not self._cun_is_provider_main_account(partner):
            return request.redirect("/my")

        request_type = (kwargs.get("block") or "").strip().lower()
        allowed_types = {"categories", "tax", "bank", "documents"}
        if request_type not in allowed_types:
            # v157: every new request starts from its own Profile section.
            return request.redirect("/my/proveedor?tab=changes")

        ChangeRequest = request.env["cun.erp.provider.change.request"].sudo()
        active = ChangeRequest.search(
            [
                ("partner_id", "=", partner.id),
                ("request_type", "=", request_type),
                ("state", "in", ["draft", "sent", "under_review"]),
            ],
            order="create_date desc, id desc",
            limit=1,
        )
        if active:
            return request.redirect(
                "/my/proveedor?tab=%s&request_mode=1&request_id=%s"
                % (request_type, active.id)
            )

        application = self._cun_get_approved_provider_application(partner)
        if not application:
            try:
                application = partner._cun_create_management_application(
                    origin="Primera solicitud de cambio desde Portal de Proveedores CUN"
                )
            except UserError as error:
                return request.redirect(
                    "/my/proveedor?tab=%s&bootstrap_error=%s"
                    % (request_type, quote_plus(str(error)))
                )

        values = {
            "partner_id": partner.id,
            "application_id": application.id,
            "requested_by_id": request.env.user.id,
            "request_type": request_type,
        }

        if request_type == "categories":
            values.update(
                {
                    "change_categories": True,
                    "proposed_category_ids": [(6, 0, application.category_ids.ids)],
                }
            )
        elif request_type == "tax":
            values.update(
                {
                    "change_tax": True,
                    "proposed_major_contributor": application.major_contributor,
                    "proposed_self_retainer": application.self_retainer,
                    "proposed_tax_company_type": application.tax_company_type,
                    "proposed_vat_regime": application.vat_regime,
                }
            )
        elif request_type == "bank":
            values.update(
                {
                    "change_bank": True,
                    "proposed_bank_id": application.bank_id.id,
                    "proposed_bank_account_number": application.bank_account_number,
                    "proposed_bank_account_type": application.bank_account_type,
                    "proposed_bank_account_name": application.bank_account_name,
                }
            )
        else:
            values["change_documents"] = True

        change_request = ChangeRequest.create(values)
        return request.redirect(
            "/my/proveedor?tab=%s&request_mode=1&request_id=%s"
            % (request_type, change_request.id)
        )


    def _cun_parse_bool(self, value):
        return value in {"1", "true", "True", "on", True}

    @http.route(
        ["/my/proveedor/cambios/<int:request_id>"],
        type="http",
        auth="user",
        methods=["GET", "POST"],
        csrf=True,
        website=True,
        sitemap=False,
    )
    def cun_provider_change_request_detail(self, request_id, **post):
        partner = request.env.user.partner_id.sudo()
        if not self._cun_is_provider_main_account(partner):
            return request.redirect("/my")

        change_request = self._cun_get_owned_change_request(request_id, partner)
        if not change_request:
            return request.not_found()

        template = self._cun_v157_change_template(change_request)
        values = self._cun_change_request_form_values(change_request)

        if request.httprequest.method == "GET":
            if change_request.request_type in {
                "categories",
                "tax",
                "bank",
                "documents",
            }:
                return request.redirect(
                    "/my/proveedor?tab=%s&request_mode=1&request_id=%s"
                    % (change_request.request_type, change_request.id)
                )
            return request.render(template, values)

        if change_request.state != "draft":
            if change_request.request_type in {
                "categories",
                "tax",
                "bank",
                "documents",
            }:
                return request.redirect(
                    "/my/proveedor?tab=%s&request_mode=1&request_id=%s"
                    % (change_request.request_type, change_request.id)
                )
            return request.redirect(
                "/my/proveedor/cambios/%s" % change_request.id
            )

        action = (post.get("action") or "save").strip()
        request_type = change_request.request_type
        application = change_request.application_id
        vals = {}

        if request_type == "categories":
            category_ids = []
            for raw in request.httprequest.form.getlist("category_ids"):
                try:
                    category_ids.append(int(raw))
                except (TypeError, ValueError):
                    pass
            vals = {
                "request_type": "categories",
                "change_categories": True,
                "proposed_category_ids": [(6, 0, category_ids)],
            }

        elif request_type == "tax":
            vals = {
                "request_type": "tax",
                "change_tax": True,
                "proposed_major_contributor": (
                    post.get("proposed_major_contributor") or False
                ),
                "proposed_self_retainer": (
                    post.get("proposed_self_retainer") or False
                ),
                "proposed_tax_company_type": (
                    post.get("proposed_tax_company_type") or False
                ),
                "proposed_vat_regime": (
                    post.get("proposed_vat_regime") or False
                ),
            }

        elif request_type == "bank":
            try:
                bank_id = int(post.get("proposed_bank_id") or 0)
            except (TypeError, ValueError):
                bank_id = 0

            vals = {
                "request_type": "bank",
                "change_bank": True,
                "proposed_bank_id": bank_id or False,
                "proposed_bank_account_number": (
                    post.get("proposed_bank_account_number") or ""
                ).strip(),
                "proposed_bank_account_type": (
                    post.get("proposed_bank_account_type") or False
                ),
                "proposed_bank_account_name": (
                    post.get("proposed_bank_account_name") or ""
                ).strip(),
            }

        elif request_type == "documents":
            vals = {
                "request_type": "documents",
                "change_documents": True,
            }

        else:
            # Legacy multi-block draft: retain the previous generic behavior.
            category_ids = []
            for raw in request.httprequest.form.getlist("category_ids"):
                try:
                    category_ids.append(int(raw))
                except (TypeError, ValueError):
                    pass

            try:
                bank_id = int(post.get("proposed_bank_id") or 0)
            except (TypeError, ValueError):
                bank_id = 0

            proposed_major_contributor = (
                post.get("proposed_major_contributor") or False
            )
            proposed_self_retainer = (
                post.get("proposed_self_retainer") or False
            )
            proposed_tax_company_type = (
                post.get("proposed_tax_company_type") or False
            )
            proposed_vat_regime = post.get("proposed_vat_regime") or False

            proposed_bank_account_number = (
                post.get("proposed_bank_account_number") or ""
            ).strip()
            proposed_bank_account_type = (
                post.get("proposed_bank_account_type") or False
            )
            proposed_bank_account_name = (
                post.get("proposed_bank_account_name") or ""
            ).strip()

            categories_changed = set(category_ids) != set(
                application.category_ids.ids
            )
            tax_changed = any(
                [
                    proposed_major_contributor
                    != application.major_contributor,
                    proposed_self_retainer != application.self_retainer,
                    proposed_tax_company_type != application.tax_company_type,
                    proposed_vat_regime != application.vat_regime,
                ]
            )
            bank_changed = any(
                [
                    (bank_id or False) != (application.bank_id.id or False),
                    proposed_bank_account_number
                    != (application.bank_account_number or ""),
                    proposed_bank_account_type
                    != (application.bank_account_type or False),
                    proposed_bank_account_name
                    != (application.bank_account_name or ""),
                ]
            )

            vals = {
                "request_type": "mixed",
                "change_categories": (
                    self._cun_parse_bool(post.get("change_categories"))
                    or categories_changed
                ),
                "proposed_category_ids": [(6, 0, category_ids)],
                "change_tax": (
                    self._cun_parse_bool(post.get("change_tax"))
                    or tax_changed
                ),
                "proposed_major_contributor": proposed_major_contributor,
                "proposed_self_retainer": proposed_self_retainer,
                "proposed_tax_company_type": proposed_tax_company_type,
                "proposed_vat_regime": proposed_vat_regime,
                "change_bank": (
                    self._cun_parse_bool(post.get("change_bank"))
                    or bank_changed
                ),
                "proposed_bank_id": bank_id or False,
                "proposed_bank_account_number": proposed_bank_account_number,
                "proposed_bank_account_type": proposed_bank_account_type,
                "proposed_bank_account_name": proposed_bank_account_name,
                "change_documents": (
                    self._cun_parse_bool(post.get("change_documents"))
                    or bool(change_request.pending_document_ids)
                ),
            }

        change_request.write(vals)

        try:
            if action == "submit":
                change_request.action_submit()
                if change_request.request_type in {
                    "categories",
                    "tax",
                    "bank",
                    "documents",
                }:
                    return request.redirect(
                        "/my/proveedor?tab=%s&request_mode=1&request_id=%s&status=sent"
                        % (change_request.request_type, change_request.id)
                    )
                return request.redirect(
                    "/my/proveedor/cambios/%s?sent=1" % change_request.id
                )
        except (ValidationError, UserError) as error:
            if change_request.request_type in {
                "categories",
                "tax",
                "bank",
                "documents",
            }:
                return request.redirect(
                    "/my/proveedor?tab=%s&request_mode=1&request_id=%s&status=error&message=%s"
                    % (
                        change_request.request_type,
                        change_request.id,
                        quote_plus(str(error)),
                    )
                )
            values = self._cun_change_request_form_values(
                change_request,
                status="error",
                message=str(error),
            )
            return request.render(template, values)

        if change_request.request_type in {
            "categories",
            "tax",
            "bank",
            "documents",
        }:
            return request.redirect(
                "/my/proveedor?tab=%s&request_mode=1&request_id=%s&status=saved"
                % (change_request.request_type, change_request.id)
            )
        return request.redirect(
            "/my/proveedor/cambios/%s?saved=1" % change_request.id
        )


    def _cun_portal_s3_pdf_response(self, storage_key, bucket, filename):
        """Serve a provider PDF through authenticated Odoo instead of exposing S3.

        This keeps the portal independent from browser access to presigned URLs and,
        more importantly, turns S3/master-key failures into controlled portal
        messages instead of an unhandled HTTP 500.
        """
        try:
            content = CunS3Service(request.env).download_bytes(
                storage_key,
                bucket=bucket or None,
            )
        except CunS3Error as error:
            raise UserError(
                f"No fue posible leer el PDF almacenado en AWS S3: {error}"
            ) from error

        if not content.startswith(b"%PDF-"):
            raise UserError(
                "El archivo almacenado no corresponde a un PDF válido."
            )

        original_name = os.path.basename((filename or "documento.pdf").strip())
        original_name = original_name.replace("\r", "").replace("\n", "") or "documento.pdf"
        ascii_name = re.sub(r"[^A-Za-z0-9._-]+", "_", original_name).strip("._")
        ascii_name = ascii_name or "documento.pdf"
        disposition = (
            f'inline; filename="{ascii_name}"; '
            f"filename*=UTF-8''{quote(original_name)}"
        )
        disposition = (
            disposition.replace("inline;", "attachment;", 1)
            if str(request.params.get("download", "")).lower() in {"1", "true"}
            else disposition
        )
        return request.make_response(
            content,
            headers=[
                ("Content-Type", "application/pdf"),
                ("Content-Disposition", disposition),
                ("Content-Length", str(len(content))),
                ("Cache-Control", "private, no-store"),
                ("X-Content-Type-Options", "nosniff"),
                ("Content-Security-Policy", "frame-ancestors 'self'"),
            ],
        )

    def _cun_read_change_pdf(self, field_name, label):
        upload = request.httprequest.files.get(field_name)
        if not upload or not upload.filename:
            raise ValidationError(f"Seleccione el PDF para {label}.")

        filename = os.path.basename(upload.filename.strip())
        if not filename.lower().endswith(".pdf"):
            raise ValidationError(f"{label}: solo se aceptan archivos PDF.")

        content = upload.read()
        try:
            validate_pdf_upload(filename, content, label=label)
        except CunPdfValidationError as error:
            raise ValidationError(str(error)) from error

        return {
            "filename": filename,
            "content": content,
            "size": len(content),
        }

    def _cun_upload_change_pdf(self, change_request, document_type, file_info, expedition_date=False):
        object_names = {
            "rut": "rut.pdf",
            "identity": "documento_identidad.pdf",
            "bank_reference": "certificacion_bancaria.pdf",
        }
        try:
            service = CunS3Service(request.env)
            entity_id = service.opaque_entity_id(
                "partner", "res.partner", change_request.partner_id.id
            )
            storage_key = service.build_cun_object_key(
                entity_id=entity_id,
                role="proveedor",
                module_code="cambios_proveedor",
                request_id=change_request.name or f"cambio_{change_request.id}",
                object_name=object_names[document_type],
            )
            payload = service.upload_bytes(
                storage_key,
                file_info["content"],
                content_type="application/pdf",
                metadata={
                    "source": "odoo-provider-change",
                    "change_request": change_request.name,
                    "document_type": document_type,
                },
            )
        except CunS3Error as error:
            raise UserError(
                f"No fue posible cargar el documento en AWS S3: {error}"
            ) from error
        return {
            "document_type": document_type,
            "storage_key": storage_key,
            "s3_custom_name": storage_key,
            "s3_bucket": payload.get("bucket"),
            "filename": file_info["filename"],
            "mime_type": "application/pdf",
            "size": file_info["size"],
            "expedition_date": expedition_date or False,
            "uploaded_at": fields.Datetime.now(),
            "s3_response_data": payload,
            "s3_state": "pending",
            "cleanup_error": False,
        }

    @http.route(
        ["/my/proveedor/cambios/<int:request_id>/documento/subir/<string:document_type>"],
        type="http",
        auth="user",
        methods=["POST"],
        csrf=True,
        website=True,
        sitemap=False,
    )
    def cun_provider_change_document_upload(self, request_id, document_type, **post):
        partner = request.env.user.partner_id.sudo()
        if not self._cun_is_provider_main_account(partner):
            return request.redirect("/my")

        change_request = self._cun_get_owned_change_request(request_id, partner)
        if (
            not change_request
            or change_request.state != "draft"
            or change_request.request_type not in {"documents", "mixed"}
        ):
            return request.not_found()

        mapping = {
            "rut": ("change_rut_file", "RUT actualizado"),
            "identity": ("change_identity_file", "Documento de identidad"),
            "bank_reference": ("change_bank_reference_file", "Referencia bancaria"),
        }
        if document_type not in mapping:
            return request.not_found()

        expedition_date = False
        if document_type == "bank_reference":
            raw_date = (post.get("expedition_date") or "").strip()
            try:
                expedition_date = fields.Date.to_date(raw_date)
            except Exception:
                expedition_date = False
            if not expedition_date:
                return request.redirect(
                    f"/my/proveedor?tab=documents&request_mode=1&request_id={change_request.id}&status=error&message={quote_plus('Fecha de expedición obligatoria')}"
                )
            today = fields.Date.today()
            delta = (today - expedition_date).days
            if delta < 0 or delta > 30:
                return request.redirect(
                    f"/my/proveedor?tab=documents&request_mode=1&request_id={change_request.id}&status=error&message={quote_plus('La referencia bancaria debe tener máximo 30 días')}"
                )

        field_name, label = mapping[document_type]
        try:
            file_info = self._cun_read_change_pdf(field_name, label)
            new_values = self._cun_upload_change_pdf(
                change_request,
                document_type,
                file_info,
                expedition_date=expedition_date,
            )
        except (ValidationError, UserError) as error:
            return request.redirect(
                f"/my/proveedor?tab=documents&request_mode=1&request_id={change_request.id}&status=error&message={quote_plus(str(error))}"
            )

        Pending = request.env["cun.erp.provider.change.document"].sudo()
        uploaded_key = new_values.get("storage_key")
        uploaded_bucket = new_values.get("s3_bucket")
        old_key = False
        old_bucket = False

        try:
            # Keep database failures local to this operation.  Without the
            # savepoint an ORM error after a successful S3 upload leaves the
            # whole HTTP transaction aborted and the portal ends in a 500.
            with request.env.cr.savepoint():
                existing = Pending.search(
                    [
                        ("request_id", "=", change_request.id),
                        ("document_type", "=", document_type),
                    ],
                    limit=1,
                )

                if existing:
                    old_key = existing.storage_key
                    old_bucket = existing.s3_bucket
                    existing.write(new_values)
                else:
                    Pending.create(
                        {
                            **new_values,
                            "request_id": change_request.id,
                        }
                    )

                change_request.write({"change_documents": True})
        except (ValidationError, UserError) as error:
            if uploaded_key:
                try:
                    CunS3Service(request.env).delete(
                        uploaded_key, bucket=uploaded_bucket or None
                    )
                except CunS3Error:
                    _logger.warning(
                        "No fue posible limpiar S3 después de un error de persistencia del documento de cambio %s.",
                        change_request.id,
                    )
            return request.redirect(
                f"/my/proveedor?tab=documents&request_mode=1&request_id={change_request.id}&status=error&message={quote_plus(str(error))}"
            )
        except Exception:
            _logger.exception(
                "Error inesperado guardando documento de cambio del proveedor. request_id=%s type=%s",
                change_request.id,
                document_type,
            )
            if uploaded_key:
                try:
                    CunS3Service(request.env).delete(
                        uploaded_key, bucket=uploaded_bucket or None
                    )
                except CunS3Error:
                    _logger.warning(
                        "No fue posible limpiar S3 después del error inesperado. request_id=%s",
                        change_request.id,
                    )
            return request.redirect(
                f"/my/proveedor?tab=documents&request_mode=1&request_id={change_request.id}&status=error&message={quote_plus('No fue posible guardar el documento. Revise la configuración AWS S3 CUN e intente nuevamente.')}"
            )

        # Delete the replaced object only after the new metadata is safely stored.
        if old_key and old_key != uploaded_key:
            try:
                CunS3Service(request.env).delete(
                    old_key, bucket=old_bucket or None
                )
            except CunS3Error as error:
                _logger.warning(
                    "No fue posible limpiar el documento temporal anterior de S3. request_id=%s key=%s error=%s",
                    change_request.id,
                    old_key,
                    error,
                )

        return request.redirect(
            "/my/proveedor?tab=documents&request_mode=1&request_id=%s&status=saved"
            % change_request.id
        )

    @http.route(
        ["/my/proveedor/cambios/<int:request_id>/documento/<int:document_id>/ver"],
        type="http",
        auth="user",
        website=True,
        sitemap=False,
    )
    def cun_provider_change_document_view(self, request_id, document_id, **kwargs):
        partner = request.env.user.partner_id.sudo()
        if not self._cun_is_provider_main_account(partner):
            return request.redirect("/my")

        change_request = self._cun_get_owned_change_request(request_id, partner)
        document = (
            request.env["cun.erp.provider.change.document"]
            .sudo()
            .browse(document_id)
            .exists()
        )
        if (
            not change_request
            or not document
            or document.request_id != change_request
            or document.s3_state == "deleted"
        ):
            return request.not_found()

        try:
            return self._cun_portal_s3_pdf_response(
                document.storage_key,
                document.s3_bucket,
                document.filename,
            )
        except UserError as error:
            _logger.warning(
                "No fue posible visualizar documento pendiente %s de solicitud %s: %s",
                document.id,
                change_request.id,
                error,
            )
            return request.redirect(
                "/my/proveedor?tab=documents&request_mode=1&request_id=%s&status=error&message=%s"
                % (change_request.id, quote_plus(str(error)))
            )

    @http.route(
        ["/my/proveedor/cambios/<int:request_id>/documento/<int:document_id>/eliminar"],
        type="http",
        auth="user",
        methods=["POST"],
        csrf=True,
        website=True,
        sitemap=False,
    )
    def cun_provider_change_document_delete(self, request_id, document_id, **post):
        partner = request.env.user.partner_id.sudo()
        if not self._cun_is_provider_main_account(partner):
            return request.redirect("/my")

        change_request = self._cun_get_owned_change_request(request_id, partner)
        document = (
            request.env["cun.erp.provider.change.document"]
            .sudo()
            .browse(document_id)
            .exists()
        )
        if (
            not change_request
            or change_request.state != "draft"
            or change_request.request_type not in {"documents", "mixed"}
            or not document
            or document.request_id != change_request
        ):
            return request.not_found()

        document.unlink()
        if not change_request.pending_document_ids:
            change_request.write({"change_documents": False})
        return request.redirect(
            "/my/proveedor?tab=documents&request_mode=1&request_id=%s"
            % change_request.id
        )
