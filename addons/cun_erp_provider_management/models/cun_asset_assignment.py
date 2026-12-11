"""Operational custody of serialized CUN equipment; not accounting depreciation."""
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class CunAssetCustody(models.Model):
    _name = 'cun.asset.custody'
    _description = 'Asignación de activo inventariado CUN'
    _inherit = ['mail.thread']
    _order = 'id desc'

    name = fields.Char(required=True, default='Entrega de equipo')
    serial_id = fields.Many2one('stock.lot', required=True, string='Serial / lote', domain="[('product_id.tracking','=','serial')]")
    product_id = fields.Many2one('product.product', related='serial_id.product_id', store=True)
    site_location_id = fields.Many2one('stock.location', required=True, string='Ubicación de sede')
    employee_id = fields.Many2one('hr.employee', required=True, string='Empleado responsable')
    responsible_user_id = fields.Many2one('res.users', string='Usuario que recibe')
    receipt_id = fields.Many2one('cun.site.receipt', string='Acta de recepción de sede', required=True)
    handover_attachment_id = fields.Many2one('ir.attachment', string='Acta individual de entrega firmada')
    assigned_at = fields.Datetime(readonly=True, copy=False)
    returned_at = fields.Datetime(readonly=True, copy=False)
    state = fields.Selection([('draft','Por entregar'),('assigned','Asignado'),('returned','Devuelto')], default='draft', tracking=True)

    @api.constrains('serial_id','receipt_id')
    def _check_product_receipt(self):
        for rec in self:
            if rec.receipt_id.state != 'signed':
                raise ValidationError(_('La recepción de sede debe estar firmada antes de asignar activos.'))
            if rec.serial_id.product_id not in rec.receipt_id.line_ids.mapped('product_id'):
                raise ValidationError(_('El producto del serial no consta en el acta de sede.'))

    def action_assign(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('La asignación ya se procesó.'))
            if not rec.handover_attachment_id:
                raise UserError(_('Adjunte el acta de entrega firmada por el empleado.'))
            other = self.search_count([('serial_id','=',rec.serial_id.id),('state','=','assigned'),('id','!=',rec.id)])
            if other:
                raise ValidationError(_('Este número de serie ya está asignado a otra persona.'))
            rec.write({'state':'assigned','assigned_at':fields.Datetime.now()})
        return True

    def action_return(self):
        for rec in self:
            if rec.state != 'assigned':
                raise UserError(_('Solo puede devolver un activo asignado.'))
            rec.write({'state':'returned','returned_at':fields.Datetime.now()})
        return True
