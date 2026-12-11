import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


_CODE_2_RE = re.compile(r"^[A-Z0-9]{2}$")
_PROJECT_RE = re.compile(r"^\d{3}$")
_GROUP_RE = re.compile(r"^\d{4}$")
_REGISTRATION_RE = re.compile(r"^\d{6}$")


def _normalize_two_char_code(value):
    return (value or "").strip().upper()


class CunBudgetVicerrectory(models.Model):
    _name = "cun.erp.budget.vicerrectory"
    _description = "Vicerrectoría presupuestal CUN"
    _order = "code, name"

    name = fields.Char(string="Nombre", required=True)
    code = fields.Char(string="Código", required=True, size=2, index=True)
    hr_department_id = fields.Many2one(
        "hr.department",
        string="Vicerrectoría en organigrama",
        required=True,
        check_company=True,
        domain="[('company_id', '=', company_id)]",
        help=(
            "La nomenclatura presupuestal se asigna a una Vicerrectoría real "
            "del organigrama estándar de Empleados."
        ),
    )
    company_id = fields.Many2one(
        "res.company",
        string="Compañía",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    area_ids = fields.One2many(
        "cun.erp.budget.area",
        "vicerrectory_id",
        string="Áreas presupuestales",
    )
    active = fields.Boolean(default=True)

    _cun_budget_vicerrectory_code_company_uniq = models.Constraint(
        "UNIQUE(code, company_id)",
        "El código de Vicerrectoría debe ser único por compañía.",
    )
    _cun_budget_vicerrectory_department_company_uniq = models.Constraint(
        "UNIQUE(hr_department_id, company_id)",
        "La Vicerrectoría del organigrama ya tiene una configuración presupuestal.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("code"):
                vals["code"] = _normalize_two_char_code(vals["code"])
        return super().create(vals_list)

    def write(self, vals):
        if vals.get("code"):
            vals["code"] = _normalize_two_char_code(vals["code"])
        return super().write(vals)

    @api.onchange("code")
    def _onchange_code_upper(self):
        for record in self:
            if record.code:
                record.code = _normalize_two_char_code(record.code)

    @api.constrains("code")
    def _check_code(self):
        for record in self:
            if not _CODE_2_RE.fullmatch(_normalize_two_char_code(record.code)):
                raise ValidationError(
                    _("El código de Vicerrectoría debe tener exactamente 2 caracteres alfanuméricos.")
                )


class CunBudgetArea(models.Model):
    _name = "cun.erp.budget.area"
    _description = "Área presupuestal CUN"
    _order = "vicerrectory_id, code, name"

    name = fields.Char(string="Nombre", required=True)
    code = fields.Char(string="Código", required=True, size=2, index=True)
    vicerrectory_id = fields.Many2one(
        "cun.erp.budget.vicerrectory",
        string="Vicerrectoría",
        required=True,
        ondelete="restrict",
        check_company=True,
    )
    hr_department_id = fields.Many2one(
        "hr.department",
        string="Área en organigrama",
        required=True,
        check_company=True,
        domain="[('company_id', '=', company_id)]",
        help=(
            "Debe ser un departamento/área ubicado debajo de la Vicerrectoría "
            "seleccionada en el organigrama estándar."
        ),
    )
    company_id = fields.Many2one(
        "res.company",
        string="Compañía",
        related="vicerrectory_id.company_id",
        store=True,
        readonly=True,
        index=True,
    )
    active = fields.Boolean(default=True)

    _cun_budget_area_code_company_uniq = models.Constraint(
        "UNIQUE(code, company_id)",
        "El código de Área debe ser único por compañía.",
    )
    _cun_budget_area_department_company_uniq = models.Constraint(
        "UNIQUE(hr_department_id, company_id)",
        "El Área del organigrama ya tiene una configuración presupuestal.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("code"):
                vals["code"] = _normalize_two_char_code(vals["code"])
        return super().create(vals_list)

    def write(self, vals):
        if vals.get("code"):
            vals["code"] = _normalize_two_char_code(vals["code"])
        return super().write(vals)

    @api.onchange("code")
    def _onchange_code_upper(self):
        for record in self:
            if record.code:
                record.code = _normalize_two_char_code(record.code)

    @api.constrains("code")
    def _check_code(self):
        for record in self:
            if not _CODE_2_RE.fullmatch(_normalize_two_char_code(record.code)):
                raise ValidationError(
                    _("El código de Área debe tener exactamente 2 caracteres alfanuméricos.")
                )

    @api.constrains("vicerrectory_id", "hr_department_id")
    def _check_organizational_hierarchy(self):
        """The area must belong to the selected vicerrectory in hr.department."""
        for record in self:
            if not record.vicerrectory_id or not record.hr_department_id:
                continue

            vice_department = record.vicerrectory_id.hr_department_id
            current = record.hr_department_id
            visited = set()
            belongs = False

            # The Area must be below the Vicerrectoría, never the same node.
            if current == vice_department:
                belongs = False
            else:
                current = current.parent_id
                while current and current.id not in visited:
                    visited.add(current.id)
                    if current == vice_department:
                        belongs = True
                        break
                    current = current.parent_id

            if not belongs:
                raise ValidationError(
                    _(
                        "El Área '%(area)s' no pertenece a la Vicerrectoría "
                        "'%(vice)s' según el organigrama de Empleados."
                    )
                    % {
                        "area": record.hr_department_id.display_name,
                        "vice": vice_department.display_name,
                    }
                )


class CunBudgetProject(models.Model):
    _name = "cun.erp.budget.project"
    _description = "Proyecto presupuestal CUN"
    _order = "code, name"

    name = fields.Char(string="Nombre", required=True)
    code = fields.Char(
        string="Código",
        required=True,
        size=3,
        index=True,
        copy=False,
        help=(
            "La guía CUN define una codificación consecutiva de tres dígitos. "
            "En creación normal Odoo lo asigna automáticamente."
        ),
    )
    company_id = fields.Many2one(
        "res.company",
        string="Compañía",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    active = fields.Boolean(default=True)

    _cun_budget_project_code_company_uniq = models.Constraint(
        "UNIQUE(code, company_id)",
        "El código de Proyecto presupuestal debe ser único por compañía.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        sequence = self.env["ir.sequence"]
        for vals in vals_list:
            # ORM/imports may provide an existing official/historical code.
            # UI creation normally omits it and receives the next sequence.
            if not vals.get("code"):
                vals["code"] = sequence.next_by_code("cun.erp.budget.project")
        return super().create(vals_list)

    @api.constrains("code")
    def _check_code(self):
        for record in self:
            if not _PROJECT_RE.fullmatch((record.code or "").strip()):
                raise ValidationError(
                    _("El código de Proyecto presupuestal debe tener exactamente 3 dígitos.")
                )


class CunBudgetGroup(models.Model):
    _name = "cun.erp.budget.group"
    _description = "Grupo presupuestal CUN"
    _order = "code, name"

    name = fields.Char(string="Nombre", required=True)
    code = fields.Char(
        string="Grupo / prefijo contable",
        required=True,
        size=4,
        index=True,
        help=(
            "La guía CUN indica que el Grupo corresponde a los primeros "
            "cuatro dígitos de la cuenta contable y agrupa actividades relacionadas."
        ),
    )
    company_id = fields.Many2one(
        "res.company",
        string="Compañía",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    active = fields.Boolean(default=True)

    _cun_budget_group_code_company_uniq = models.Constraint(
        "UNIQUE(code, company_id)",
        "El Grupo presupuestal debe ser único por compañía.",
    )

    @api.constrains("code")
    def _check_code(self):
        for record in self:
            if not _GROUP_RE.fullmatch((record.code or "").strip()):
                raise ValidationError(
                    _("El Grupo presupuestal debe tener exactamente 4 dígitos.")
                )


class CunBudgetCode(models.Model):
    _name = "cun.erp.budget.code"
    _description = "Código presupuestal CUN"
    _rec_name = "code"
    _order = "year desc, registration_number desc, code"

    vicerrectory_id = fields.Many2one(
        "cun.erp.budget.vicerrectory",
        string="Vicerrectoría",
        required=True,
        ondelete="restrict",
        check_company=True,
    )
    area_id = fields.Many2one(
        "cun.erp.budget.area",
        string="Área",
        required=True,
        ondelete="restrict",
        check_company=True,
        domain="[('vicerrectory_id', '=', vicerrectory_id)]",
    )
    organizational_block = fields.Char(
        string="Bloque organizacional",
        compute="_compute_organizational_block",
        store=True,
        help="Vicerrectoría + Área se presentan como un único bloque dentro del código.",
    )
    project_id = fields.Many2one(
        "cun.erp.budget.project",
        string="Proyecto",
        required=True,
        ondelete="restrict",
        check_company=True,
        domain="[('company_id', '=', company_id)]",
    )
    group_id = fields.Many2one(
        "cun.erp.budget.group",
        string="Grupo",
        required=True,
        ondelete="restrict",
        check_company=True,
        domain="[('company_id', '=', company_id)]",
    )
    year = fields.Integer(
        string="Año de ejecución / origen",
        required=True,
        default=lambda self: fields.Date.context_today(self).year,
        help=(
            "Año en que se ejecutará el gasto. Para obligaciones originadas en "
            "años anteriores debe conservarse el año de origen de la obligación."
        ),
    )
    registration_number = fields.Char(
        string="Número de registro",
        required=True,
        size=6,
        copy=False,
        readonly=True,
        help=(
            "Consecutivo de seis dígitos asignado automáticamente al generar "
            "un nuevo código. Para migraciones históricas el ORM puede recibir "
            "un número existente."
        ),
    )
    code = fields.Char(
        string="Código presupuestal",
        compute="_compute_code",
        store=True,
        index=True,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Compañía",
        related="vicerrectory_id.company_id",
        store=True,
        readonly=True,
        index=True,
    )
    active = fields.Boolean(default=True)
    notes = fields.Text(string="Notas")

    _cun_budget_code_company_uniq = models.Constraint(
        "UNIQUE(code, company_id)",
        "El Código presupuestal debe ser único por compañía.",
    )
    _cun_budget_registration_company_uniq = models.Constraint(
        "UNIQUE(registration_number, company_id)",
        "El Número de registro presupuestal debe ser único por compañía.",
    )

    @api.depends("vicerrectory_id.code", "area_id.code")
    def _compute_organizational_block(self):
        for record in self:
            if record.vicerrectory_id.code and record.area_id.code:
                record.organizational_block = "%s%s" % (
                    record.vicerrectory_id.code.strip().upper(),
                    record.area_id.code.strip().upper(),
                )
            else:
                record.organizational_block = False

    @api.depends(
        "organizational_block",
        "project_id.code",
        "group_id.code",
        "year",
        "registration_number",
    )
    def _compute_code(self):
        for record in self:
            if not all(
                [
                    record.organizational_block,
                    record.project_id.code,
                    record.group_id.code,
                    record.year,
                    record.registration_number,
                ]
            ):
                record.code = False
                continue

            record.code = "%s-%s-%s-%s-%s" % (
                record.organizational_block,
                record.project_id.code.strip(),
                record.group_id.code.strip(),
                record.year,
                record.registration_number.strip(),
            )

    @api.model_create_multi
    def create(self, vals_list):
        sequence = self.env["ir.sequence"]
        for vals in vals_list:
            registration = (vals.get("registration_number") or "").strip()
            if registration:
                vals["registration_number"] = registration.zfill(6)
            else:
                vals["registration_number"] = sequence.next_by_code(
                    "cun.erp.budget.registration"
                )
        return super().create(vals_list)

    @api.onchange("vicerrectory_id")
    def _onchange_vicerrectory_id(self):
        for record in self:
            if (
                record.area_id
                and record.area_id.vicerrectory_id != record.vicerrectory_id
            ):
                record.area_id = False

    @api.constrains(
        "vicerrectory_id",
        "area_id",
        "project_id",
        "group_id",
        "year",
        "registration_number",
    )
    def _check_structure(self):
        current_year = fields.Date.context_today(self).year
        for record in self:
            if record.area_id.vicerrectory_id != record.vicerrectory_id:
                raise ValidationError(
                    _("El Área seleccionada no pertenece a la Vicerrectoría indicada.")
                )

            # The catalog area itself already validates the HR hierarchy.
            if (
                record.area_id.hr_department_id
                and record.vicerrectory_id.hr_department_id
            ):
                area = record.area_id
                area._check_organizational_hierarchy()

            if not 2000 <= record.year <= current_year + 10:
                raise ValidationError(_("El Año del código presupuestal no es válido."))

            registration = (record.registration_number or "").strip()
            if not _REGISTRATION_RE.fullmatch(registration):
                raise ValidationError(
                    _("El Número de registro debe tener exactamente 6 dígitos.")
                )
