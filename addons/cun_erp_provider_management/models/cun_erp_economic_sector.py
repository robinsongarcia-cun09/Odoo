from odoo import api, fields, models


class CunErpEconomicSector(models.Model):
    _name = "cun.erp.economic.sector"
    _description = "CUN Economic Sector"
    _order = "code, name"

    external_id = fields.Integer(
        string="ID externo (legado)",
        index=True,
        help=(
            "Identificador usado por integraciones/migraciones del Portal Financiero. "
            "Para sectores creados directamente en Odoo puede dejarse vacío."
        ),
    )
    code = fields.Char(
        string="Código",
        required=True,
        index=True,
        help="Código corto y único del sector, por ejemplo S5.",
    )
    name = fields.Char(string="Nombre", required=True)
    activities_sector = fields.Text(string="Actividades del sector")
    active = fields.Boolean(string="Activo", default=True)

    _code_unique = models.Constraint(
        "UNIQUE(code)",
        "El código del sector económico debe ser único.",
    )
    _external_id_unique = models.Constraint(
        "UNIQUE(external_id)",
        "El ID externo del sector económico debe ser único.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("code"):
                vals["code"] = vals["code"].strip().upper()
        return super().create(vals_list)

    def write(self, vals):
        vals = dict(vals)
        if vals.get("code"):
            vals["code"] = vals["code"].strip().upper()
        return super().write(vals)
