from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class AccountTaxCunSupplierQuotation(models.Model):
    _inherit = "account.tax"

    cun_supplier_quotation_enabled = fields.Boolean(
        string="IVA proveedores CUN",
        help=(
            "Si está activo, este impuesto podrá ser usado por propuestas CUN. "
            "Solo se admiten impuestos porcentuales de Compras o de ámbito Ninguno."
        ),
        copy=False,
    )

    @api.constrains(
        "cun_supplier_quotation_enabled",
        "active",
        "amount_type",
        "amount",
        "type_tax_use",
        "company_id",
    )
    def _check_cun_supplier_quotation_enabled(self):
        for tax in self:
            if not tax.cun_supplier_quotation_enabled:
                continue
            if not tax.active:
                raise ValidationError(
                    _("El impuesto debe estar activo para usarse en cotizaciones de proveedores CUN.")
                )
            if tax.amount_type != "percent":
                raise ValidationError(
                    _("Solo los impuestos calculados por porcentaje pueden habilitarse para proveedores CUN.")
                )
            if tax.type_tax_use not in ("purchase", "none"):
                raise ValidationError(
                    _(
                        "El impuesto '%s' debe tener Tipo de impuesto = Compras o Ninguno "
                        "para habilitarse en cotizaciones de proveedores CUN."
                    )
                    % tax.display_name
                )
            if tax.amount < 0 or tax.amount > 100:
                raise ValidationError(
                    _("El porcentaje habilitado para proveedores CUN debe estar entre 0 y 100.")
                )

            duplicate = self.sudo().search(
                [
                    ("id", "!=", tax.id),
                    ("company_id", "=", tax.company_id.id),
                    ("active", "=", True),
                    ("cun_supplier_quotation_enabled", "=", True),
                    ("amount_type", "=", "percent"),
                    ("amount", "=", tax.amount),
                ],
                limit=1,
            )
            if duplicate:
                raise ValidationError(
                    _(
                        "Ya existe otro impuesto de %(amount)s%% habilitado para proveedores CUN: %(tax)s. "
                        "Desactive uno de los dos para evitar opciones duplicadas."
                    )
                    % {"amount": tax.amount, "tax": duplicate.display_name}
                )

    @api.model
    def cun_supplier_quotation_taxes(self, company, include_disabled=False):
        company_id = company.id if hasattr(company, "id") else int(company)
        domain = [
            ("company_id", "=", company_id),
            ("amount_type", "=", "percent"),
            ("type_tax_use", "in", ["purchase", "none"]),
        ]
        if not include_disabled:
            domain += [
                ("active", "=", True),
                ("cun_supplier_quotation_enabled", "=", True),
            ]
        return self.sudo().with_context(active_test=not include_disabled).search(
            domain,
            order="amount, sequence, id",
        )

    @api.model
    def cun_supplier_allowed_percentages(self, company):
        return set(self.cun_supplier_quotation_taxes(company).mapped("amount"))

    @api.model
    def cun_supplier_tax_for_percentage(
        self, company, percentage, include_disabled=False
    ):
        company_id = company.id if hasattr(company, "id") else int(company)
        domain = [
            ("company_id", "=", company_id),
            ("amount_type", "=", "percent"),
            ("type_tax_use", "in", ["purchase", "none"]),
            ("amount", "=", percentage),
        ]
        if not include_disabled:
            domain += [
                ("active", "=", True),
                ("cun_supplier_quotation_enabled", "=", True),
            ]
        return self.sudo().with_context(active_test=not include_disabled).search(
            domain,
            order="cun_supplier_quotation_enabled desc, active desc, sequence, id",
            limit=1,
        )

    @api.model
    def _cun_supplier_percentage_label(self, percentage):
        value = ("%.4f" % float(percentage)).rstrip("0").rstrip(".")
        return value or "0"

    @api.model
    def _cun_supplier_tax_group_label(self, percentage):
        return _("Impuesto del %(percentage)s%%") % {
            "percentage": self._cun_supplier_percentage_label(percentage),
        }

    @api.model
    def _cun_supplier_get_or_create_tax_group(self, company, percentage, template_tax=False):
        """Use one tax group per percentage so Odoo totals keep every label.

        Previous versions copied an existing tax including its tax_group_id.
        Example: a 19% tax copied from a 15% tax was calculated at 19%, but both
        appeared in totals under the same label "Impuesto del 15%".
        """
        company = (
            company
            if getattr(company, "_name", False) == "res.company"
            else self.env["res.company"].browse(int(company))
        )
        label = self._cun_supplier_tax_group_label(percentage)
        TaxGroup = self.env["account.tax.group"].sudo().with_company(company)

        country = company.account_fiscal_country_id or company.country_id
        domain = [
            ("company_id", "=", company.id),
            ("name", "=", label),
        ]
        if country:
            domain.append(("country_id", "in", [country.id, False]))

        group = TaxGroup.search(domain, limit=1)
        if group:
            return group

        source_group = template_tax.tax_group_id if template_tax else False
        values = {
            "name": label,
            "company_id": company.id,
        }
        if country:
            values["country_id"] = country.id

        if source_group:
            # Conserva cuentas de cierre/tributarias de la localización, pero
            # con etiqueta independiente para este porcentaje.
            return source_group.sudo().copy(values)

        return TaxGroup.create(values)

    def cun_supplier_ensure_tax_groups(self):
        """Repair/ensure percentage-specific labels for CUN taxes."""
        for tax in self.sudo():
            if (
                not tax.cun_supplier_quotation_enabled
                or tax.amount_type != "percent"
                or tax.type_tax_use not in ("purchase", "none")
            ):
                continue
            group = self._cun_supplier_get_or_create_tax_group(
                tax.company_id,
                tax.amount,
                template_tax=tax,
            )
            if tax.tax_group_id != group:
                tax.write({"tax_group_id": group.id})
        return self

    @api.model
    def cun_supplier_get_or_create_tax(self, company, percentage):
        """Return an isolated purchase IVA for a submitted CUN proposal."""
        company = (
            company
            if getattr(company, "_name", False) == "res.company"
            else self.env["res.company"].browse(int(company))
        )
        percentage = float(percentage)

        if percentage < 0 or percentage > 100:
            raise ValidationError(
                _("El IVA para cotizaciones CUN debe estar entre 0 y 100.")
            )

        # 1) Reuse a tax already dedicated/enabled for CUN and repair its group.
        existing = self.cun_supplier_tax_for_percentage(
            company,
            percentage,
            include_disabled=False,
        )
        if existing:
            existing.cun_supplier_ensure_tax_groups()
            return existing

        Tax = self.sudo().with_company(company).with_context(active_test=False)

        # 2) Find a compatible standard purchase tax only as TEMPLATE.
        # We do not mutate it because it may be used by other Odoo flows.
        template = Tax.search(
            [
                ("company_id", "=", company.id),
                ("amount_type", "=", "percent"),
                ("type_tax_use", "in", ["purchase", "none"]),
                ("amount", "=", percentage),
            ],
            order="active desc, sequence, id",
            limit=1,
        )

        if not template:
            template = Tax.search(
                [
                    ("company_id", "=", company.id),
                    ("amount_type", "=", "percent"),
                    ("type_tax_use", "=", "purchase"),
                    ("name", "ilike", "IVA"),
                ],
                order="active desc, amount desc, sequence, id",
                limit=1,
            )
        if not template:
            template = Tax.search(
                [
                    ("company_id", "=", company.id),
                    ("amount_type", "=", "percent"),
                    ("type_tax_use", "=", "purchase"),
                ],
                order="active desc, sequence, id",
                limit=1,
            )

        percentage_label = self._cun_supplier_percentage_label(percentage)
        tax_name = _("IVA %(percentage)s%% Proveedores CUN") % {
            "percentage": percentage_label,
        }
        group = self._cun_supplier_get_or_create_tax_group(
            company,
            percentage,
            template_tax=template,
        )

        create_values = {
            "name": tax_name,
            "amount": percentage,
            "amount_type": "percent",
            "type_tax_use": "purchase",
            "company_id": company.id,
            "active": True,
            "cun_supplier_quotation_enabled": True,
            "tax_group_id": group.id,
        }

        if template:
            tax = template.copy(create_values)
        else:
            tax = Tax.create(create_values)

        tax.cun_supplier_ensure_tax_groups()
        return tax

    @api.model
    def cun_supplier_default_percentage(self, company):
        taxes = self.cun_supplier_quotation_taxes(company)
        return taxes[:1].amount if taxes else 0.0
