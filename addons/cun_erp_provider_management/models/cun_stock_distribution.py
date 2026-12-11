"""Purchasing-led distribution: standard stock picking followed by site acknowledgement."""
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class CunStockDistribution(models.Model):
    _name = 'cun.stock.distribution'
    _description = 'Distribución de compra CUN desde almacén central'
    _inherit = ['mail.thread']
    _order = 'id desc'

    name = fields.Char(default='Distribución nueva', required=True, copy=False)
    order_id = fields.Many2one('purchase.order', required=True, ondelete='restrict')
    company_id = fields.Many2one('res.company', related='order_id.company_id', store=True)
    source_location_id = fields.Many2one('stock.location', string='Almacén central', required=True)
    site_location_id = fields.Many2one('stock.location', string='Ubicación sede receptora', required=True)
    responsible_user_id = fields.Many2one('res.users', required=True, string='Responsable que firma')
    line_ids = fields.One2many('cun.stock.distribution.line','distribution_id',string='Productos asignados')
    picking_id = fields.Many2one('stock.picking', readonly=True, string='Transferencia interna')
    site_receipt_id = fields.Many2one('cun.site.receipt', readonly=True, string='Acta QR de sede')
    state = fields.Selection([('draft','Planificada'),('transit','Transferencia creada'),('ready','Entregada en sede'),('signed','Acta firmada')], default='draft', tracking=True)

    @api.constrains('source_location_id','site_location_id')
    def _check_locations(self):
        for rec in self:
            if rec.source_location_id == rec.site_location_id or rec.source_location_id.usage != 'internal' or rec.site_location_id.usage != 'internal':
                raise ValidationError(_('Seleccione dos ubicaciones internas diferentes.'))

    def action_create_transfer(self):
        self.ensure_one()
        if self.state != 'draft' or self.picking_id:
            raise UserError(_('Esta distribución ya tiene transferencia.'))
        if self.order_id.state not in ('purchase','done'):
            raise UserError(_('La OC debe estar confirmada antes de distribuir bienes.'))
        if not self.line_ids:
            raise ValidationError(_('Seleccione al menos un producto.'))
        picking_type = self.env['stock.picking.type'].search([
            ('code','=','internal'),('company_id','in',[False,self.company_id.id])
        ],limit=1)
        if not picking_type:
            raise UserError(_('Configure un tipo de operación de transferencia interna en Inventario.'))
        commands = []
        for line in self.line_ids:
            po_lines = self.order_id.order_line.filtered(lambda ol: not ol.display_type and ol.product_id == line.product_id)
            if not po_lines:
                raise ValidationError(_('El producto %s no pertenece a la OC.') % line.product_id.display_name)
            if len(po_lines) != 1:
                raise ValidationError(_('No se puede distribuir automáticamente %s: aparece en varias líneas de la OC.') % line.product_id.display_name)
            if line.product_id.type != 'consu':
                raise ValidationError(_('Los servicios no se transfieren como existencias.'))
            # Do not allow planning more units than the ordered quantity across
            # all active distributions of the same purchase order and product.
            other = self.env['cun.stock.distribution.line'].search([
                ('distribution_id.order_id','=',self.order_id.id),
                ('product_id','=',line.product_id.id),
                ('distribution_id.state','!=','draft'),
                ('distribution_id.id','!=',self.id),
            ])
            allocated = sum(other.mapped('quantity')) + line.quantity
            if allocated > po_lines.product_qty + 0.00001:
                raise ValidationError(_('La distribución de %s excede lo ordenado en las sedes.') % line.product_id.display_name)
            commands.append((0,0,{
                'name':line.product_id.display_name,
                'product_id':line.product_id.id,
                'product_uom_qty':line.quantity,
                'product_uom':po_lines.product_uom_id.id,
                'location_id':self.source_location_id.id,
                'location_dest_id':self.site_location_id.id,
            }))
        picking = self.env['stock.picking'].create({
            'picking_type_id':picking_type.id,
            'company_id':self.company_id.id,
            'origin': self.order_id.name + ' / ' + self.name,
            'location_id':self.source_location_id.id,
            'location_dest_id':self.site_location_id.id,
            'move_ids':commands,
        })
        picking.action_confirm()
        self.write({'picking_id':picking.id,'state':'transit'})
        return {'type':'ir.actions.act_window','res_model':'stock.picking','res_id':picking.id,'view_mode':'form','target':'current'}

    def action_prepare_site_receipt(self):
        self.ensure_one()
        if not self.picking_id or self.picking_id.state != 'done':
            raise UserError(_('Valide primero la transferencia física en Inventario.'))
        if self.site_receipt_id:
            return {'type':'ir.actions.act_window','res_model':'cun.site.receipt','res_id':self.site_receipt_id.id,'view_mode':'form','target':'current'}
        commands=[]
        for line in self.line_ids:
            moves = self.picking_id.move_ids.filtered(lambda move: move.product_id == line.product_id)
            done_qty = sum(moves.mapped('quantity'))
            if done_qty <= 0:
                continue
            commands.append((0,0,{'product_id':line.product_id.id,'quantity_sent':done_qty}))
        if not commands:
            raise UserError(_('No hay cantidades transferidas a sede.'))
        receipt = self.env['cun.site.receipt'].create({
            'order_id':self.order_id.id,
            'company_id':self.company_id.id,
            'picking_id':self.picking_id.id,
            'site_location_id':self.site_location_id.id,
            'responsible_user_id':self.responsible_user_id.id,
            'line_ids': commands,
        })
        self.write({'site_receipt_id':receipt.id,'state':'ready'})
        return {'type':'ir.actions.act_window','res_model':'cun.site.receipt','res_id':receipt.id,'view_mode':'form','target':'current'}

    def action_open_transfer(self):
        self.ensure_one()
        return {'type':'ir.actions.act_window','res_model':'stock.picking','res_id':self.picking_id.id,'view_mode':'form','target':'current'}

    def action_open_receipt(self):
        self.ensure_one()
        return {'type':'ir.actions.act_window','res_model':'cun.site.receipt','res_id':self.site_receipt_id.id,'view_mode':'form','target':'current'}


class CunStockDistributionLine(models.Model):
    _name = 'cun.stock.distribution.line'
    _description = 'Producto destinado a sede CUN'
    distribution_id = fields.Many2one('cun.stock.distribution', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', required=True)
    quantity = fields.Float(required=True, digits='Product Unit of Measure')

    @api.constrains('quantity')
    def _check_quantity(self):
        for line in self:
            if line.quantity <= 0:
                raise ValidationError(_('La cantidad de distribución debe ser mayor que cero.'))
