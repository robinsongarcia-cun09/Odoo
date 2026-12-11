from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class CunQuotationTaxOption(models.Model):
    _name = "cun.quotation.tax.option"
    _description = "IVA permitido para cotizaciones CUN (legado v146)"
    _order = "sequence, percentage, id"

    name = fields.Char(
        string="Nombre",
        required=True,
        help="Etiqueta visible para Compras. Ejemplo: IVA 19%.",
    )
    percentage = fields.Float(
        string="Porcentaje",
        required=True,
        digits=(16, 4),
        help="Porcentaje que el proveedor puede seleccionar en su propuesta.",
    )
    tax_id = fields.Many2one(
        "account.tax",
        string="Impuesto Odoo asociado",
        check_company=True,
        domain=(
            "[('company_id', '=', company_id), "
            "('type_tax_use', 'in', ['purchase', 'none']), "
            "('amount_type', '=', 'percent')]"
        ),
        help=(
            "Impuesto estándar de Odoo que se llevará a la adjudicación y a la Orden de compra. "
            "Puede dejarse vacío temporalmente; en ese caso CUN intentará localizar un impuesto "
            "de compra con el mismo porcentaje al seleccionar el ganador."
        ),
    )
    company_id = fields.Many2one(
        "res.company",
        string="Compañía",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    sequence = fields.Integer(string="Secuencia", default=10)
    is_default = fields.Boolean(
        string="Predeterminado",
        help="IVA preseleccionado al iniciar una propuesta nueva.",
    )
    active = fields.Boolean(default=True)

    @api.onchange("tax_id")
    def _onchange_tax_id(self):
        for option in self:
            if not option.tax_id:
                continue
            option.percentage = option.tax_id.amount
            if not option.name:
                option.name = option.tax_id.name or _("IVA %s%%") % option.tax_id.amount

    @api.constrains("percentage", "company_id", "active", "is_default", "tax_id")
    def _check_configuration(self):
        for option in self:
            if option.percentage < 0 or option.percentage > 100:
                raise ValidationError(_("El porcentaje de IVA debe estar entre 0 y 100."))

            duplicate = self.search_count(
                [
                    ("id", "!=", option.id),
                    ("company_id", "=", option.company_id.id),
                    ("percentage", "=", option.percentage),
                    ("active", "=", True),
                ]
            )
            if option.active and duplicate:
                raise ValidationError(
                    _("Ya existe un IVA CUN activo con el porcentaje %s%%.")
                    % option.percentage
                )

            if option.active and option.is_default:
                other_default = self.search_count(
                    [
                        ("id", "!=", option.id),
                        ("company_id", "=", option.company_id.id),
                        ("active", "=", True),
                        ("is_default", "=", True),
                    ]
                )
                if other_default:
                    raise ValidationError(
                        _("Solo puede existir un IVA predeterminado activo por compañía.")
                    )

            if option.tax_id:
                tax = option.tax_id
                if tax.company_id != option.company_id:
                    raise ValidationError(_("El impuesto Odoo debe pertenecer a la misma compañía."))
                if tax.type_tax_use not in ("purchase", "none"):
                    raise ValidationError(
                        _("El impuesto Odoo asociado debe tener ámbito Compras o Ninguno.")
                    )
                if tax.amount_type != "percent":
                    raise ValidationError(_("El impuesto Odoo asociado debe ser porcentual."))
                if abs((tax.amount or 0.0) - (option.percentage or 0.0)) > 0.0001:
                    raise ValidationError(
                        _(
                            "El porcentaje configurado (%(configured)s%%) no coincide con "
                            "el impuesto Odoo (%(tax)s%%)."
                        )
                        % {
                            "configured": option.percentage,
                            "tax": tax.amount,
                        }
                    )

    # Compatibilidad con bases que alcanzaron a instalar v146.  El modelo ya no
    # alimenta el Portal ni tiene menú visible; la fuente de verdad es account.tax.
    @api.model
    def cun_active_options(self, company):
        return self.env["account.tax"].cun_supplier_quotation_taxes(company)

    @api.model
    def cun_allowed_percentages(self, company):
        return self.env["account.tax"].cun_supplier_allowed_percentages(company)

    @api.model
    def cun_default_percentage(self, company):
        return self.env["account.tax"].cun_supplier_default_percentage(company)

    @api.model
    def cun_option_for_percentage(self, company, percentage, include_inactive=False):
        return self.env["account.tax"].cun_supplier_tax_for_percentage(
            company, percentage, include_disabled=include_inactive
        )
