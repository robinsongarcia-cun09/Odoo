from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class CunMinimumWage(models.Model):
    _name = 'cun.minimum.wage'
    _description = 'Salario mínimo legal mensual vigente CUN'
    _rec_name = 'name'
    _order = 'year desc'
    name = fields.Char(compute='_compute_name')
    year = fields.Integer(required=True)

    @api.depends('year')
    def _compute_name(self):
        for rec in self:
            rec.name = str(rec.year or '')
    amount = fields.Monetary(required=True, currency_field='currency_id')
    contract_threshold_smmlv = fields.Float(
        string='Umbral contrato (SMMLV)', required=True, default=45.0, digits=(12, 2),
        help='Cantidad de salarios mínimos mensuales a partir de la cual se exige contrato y actas. '
             'Se aplica cuando el presupuesto aprobado SUPERA el umbral. '
             'El valor se configura por año y no reemplaza el SMMLV monetario.'
    )
    currency_id = fields.Many2one('res.currency', required=True, default=lambda self: self.env.ref('base.COP'))
    _sql_constraints = [('unique_cun_minimum_wage_year','unique(year)','Solo puede haber un SMMLV por año.')]

    @api.constrains('year','amount','contract_threshold_smmlv')
    def _check_amount(self):
        for rec in self:
            if rec.year < 2000 or rec.amount <= 0 or rec.contract_threshold_smmlv <= 0:
                raise ValidationError(_('Configure un año, un salario mensual y un umbral contractual SMMLV positivos.'))
