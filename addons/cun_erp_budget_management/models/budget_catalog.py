from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class CunBudgetOrg(models.Model):
    _name = 'cun.erp.budget.org'
    _description = 'Clasificación organizacional presupuestal CUN'
    _order = 'level, name'
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    level = fields.Selection([('vice','Vicerrectoría'),('area','Área'),('category','Categoría'),('subcategory','Subcategoría')], required=True)
    parent_id = fields.Many2one('cun.erp.budget.org', ondelete='restrict', check_company=True)
    hr_department_id = fields.Many2one(
        'hr.department', string='Departamento de Odoo', check_company=True,
        ondelete='restrict', help='Equivalencia opcional del área presupuestal con el departamento del organigrama de Empleados.')
    _department_unique = models.Constraint('UNIQUE(company_id, hr_department_id)',
                                           'El departamento ya está vinculado a otra área presupuestal de esta compañía.')
    _check_company_auto = True

    @api.constrains('level', 'hr_department_id')
    def _check_department(self):
        for rec in self:
            if rec.hr_department_id and rec.level != 'area':
                raise ValidationError(_('Vincule departamentos únicamente a clasificaciones de nivel Área.'))

    @api.constrains('level', 'parent_id')
    def _check_parent(self):
        levels = {'vice': False, 'area': 'vice', 'category': 'area', 'subcategory': 'category'}
        for rec in self:
            if (rec.parent_id.level or False) != levels[rec.level]:
                raise ValidationError(_('La clasificación debe respetar la jerarquía organizacional.'))


class CunBudgetRoute(models.Model):
    _name = 'cun.erp.budget.route'
    _description = 'Trámite presupuestal CUN'
    _order = 'name'
    name = fields.Char(required=True)
    code = fields.Char(required=True)
    active = fields.Boolean(default=True)
    requires_travel = fields.Boolean(string='Mostrar soportes de viaje')
    _unique_code = models.Constraint('UNIQUE(code)', 'El identificador del trámite debe ser único.')


class CunBudgetCode(models.Model):
    _name = 'cun.erp.budget.code'
    _description = 'Código presupuestal CUN'
    _rec_name = 'name'
    _order = 'period desc, name'
    _check_company_auto = True

    name = fields.Char('Código presupuestal', required=True, index=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', required=True, default=lambda self: self.env.ref('base.COP'))
    period = fields.Date('Mes de ejecución', required=True)
    account_code = fields.Char('Cuenta contable', required=True)
    activity = fields.Char('Actividad', required=True)
    region = fields.Char('Regional')
    site = fields.Char('Sede')
    locality = fields.Char('Localidad')
    budget_type = fields.Char('Tipo de presupuesto', default='Gastos')
    project = fields.Char('Proyecto')
    concept = fields.Char('Concepto')
    detail = fields.Char('Detalle')
    assigned = fields.Monetary('Asignado (referencia)', default=0, help='Valor de referencia para la propuesta; no corresponde necesariamente al presupuesto oficial.')
    available = fields.Monetary('Disponible (referencia)', default=0, help='Saldo demostrativo; no se reserva ni se descuenta automáticamente.')
    _unique_code_period = models.Constraint('UNIQUE(company_id, name, period)', 'El código ya existe en ese periodo y compañía.')

    @api.depends('name', 'period')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = '%s · %s' % (rec.name or '', rec.period.strftime('%Y-%m') if rec.period else '')

    @api.constrains('period', 'assigned', 'available', 'currency_id')
    def _check_values(self):
        for rec in self:
            if rec.period.day != 1 or rec.assigned < 0 or rec.available < 0 or rec.available > rec.assigned:
                raise ValidationError(_('Registre el primer día del mes y saldos válidos.'))
            if rec.currency_id != self.env.ref('base.COP'):
                raise ValidationError(_('El catálogo de esta propuesta se expresa en COP.'))
