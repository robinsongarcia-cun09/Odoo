"""Configuración institucional de escala (1..5) y rangos de desempeño CUN.

Los valores numéricos de la escala nunca cambian; las descripciones y los rangos
son parametrizables. Las etiquetas NO autorizan bloqueos ni suspensión automática.
"""
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

DEFAULT_GRADES = [
    ('1', 'No cumplió'),
    ('2', 'Cumplió menos de la mitad o con novedades sin corregir'),
    ('3', 'Cumplió con novedades importantes corregidas'),
    ('4', 'Cumplió con novedades menores'),
    ('5', 'Cumplió totalmente'),
]


class CunSupplierEvaluationGrade(models.Model):
    _name = 'cun.supplier.evaluation.grade'
    _description = 'Descripción de la escala CUN de evaluación de proveedores'
    _order = 'value'
    value = fields.Selection([(str(x), str(x)) for x in range(1, 6)], required=True,
                             string='Calificación', readonly=True)
    name = fields.Char(string='Descripción', required=True)
    note = fields.Char(string='Ayuda / criterio')
    _sql_constraints = [
        ('cun_eval_grade_unique', 'unique(value)', 'Solo puede existir una definición por valor de 1 a 5.'),
    ]

    @api.model
    def selection_options(self):
        grades = {g.value: g.name for g in self.sudo().search([])}
        return [(value, '%s – %s' % (value, grades.get(value, description)))
                for value, description in DEFAULT_GRADES]


class CunSupplierEvaluationBand(models.Model):
    _name = 'cun.supplier.evaluation.band'
    _description = 'Categoría parametrizable del desempeño CUN'
    _order = 'minimum_score desc, id'
    name = fields.Char(string='Etiqueta', required=True)
    minimum_score = fields.Float(string='Desde (puntos sobre 100)', required=True,
                                  digits=(6, 2))
    color = fields.Selection([
        ('success', 'Verde'), ('info', 'Azul'), ('warning', 'Ámbar'),
        ('danger', 'Rojo'), ('muted', 'Gris')], default='muted', required=True,
        string='Color visual')
    active = fields.Boolean(default=True)
    description = fields.Char(string='Ayuda para Compras')
    # La paleta entera (0..11) se edita con el widget nativo color_picker.
    # Se conserva el campo `color` para todas las vistas/etiquetas previas.
    palette_color = fields.Integer(string='Paleta de colores', default=0)

    _PALETTE_TO_BADGE = {
        0: 'muted', 1: 'danger', 2: 'warning', 3: 'warning',
        4: 'info', 5: 'muted', 6: 'danger', 7: 'info',
        8: 'info', 9: 'danger', 10: 'success', 11: 'muted',
    }
    _BADGE_TO_PALETTE = {
        'muted': 0, 'danger': 1, 'warning': 2,
        'info': 4, 'success': 10,
    }

    @api.constrains('palette_color')
    def _check_palette_color(self):
        for band in self:
            if not 0 <= band.palette_color <= 11:
                raise ValidationError(_('Seleccione un color válido de la paleta de Odoo.'))

    @api.onchange('palette_color')
    def _onchange_palette_color(self):
        for band in self:
            band.color = self._PALETTE_TO_BADGE.get(band.palette_color, 'muted')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if 'palette_color' in vals:
                vals['color'] = self._PALETTE_TO_BADGE.get(vals['palette_color'], 'muted')
            elif 'color' in vals:
                vals['palette_color'] = self._BADGE_TO_PALETTE.get(vals['color'], 0)
        return super().create(vals_list)

    def write(self, vals):
        if 'palette_color' in vals:
            vals = dict(vals, color=self._PALETTE_TO_BADGE.get(vals['palette_color'], 'muted'))
        elif 'color' in vals:
            vals = dict(vals, palette_color=self._BADGE_TO_PALETTE.get(vals['color'], 0))
        return super().write(vals)

    def init(self):
        # Colores existentes de la v106: poblar paleta sin cambiar categorías.
        # Un cero elegido a propósito queda con color 'muted' y no se reescribe.
        self.env.cr.execute("""
            UPDATE cun_supplier_evaluation_band
               SET palette_color = CASE color
                     WHEN 'success' THEN 10 WHEN 'info' THEN 4
                     WHEN 'warning' THEN 2 WHEN 'danger' THEN 1
                     ELSE 0 END
             WHERE (palette_color IS NULL OR palette_color = 0)
               AND color IS NOT NULL AND color != 'muted'
        """)

    @api.constrains('minimum_score')
    def _check_range(self):
        for band in self:
            if not 0 <= band.minimum_score <= 100:
                raise ValidationError(_('El mínimo debe estar entre 0 y 100 puntos.'))
            others = self.sudo().search([
                ('id', '!=', band.id), ('minimum_score', '=', band.minimum_score)], limit=1)
            if others:
                raise ValidationError(_('Cada categoría debe tener un mínimo distinto.'))

    @api.model
    def classify(self, score):
        """Primera banda cuyo mínimo alcance el resultado, sin alterar el puntaje."""
        bands = self.sudo().search([('active', '=', True)], order='minimum_score desc')
        return next((band for band in bands if score + 0.00001 >= band.minimum_score), self.browse())
