"""Garantías de origen exclusivamente para traslados del flujo Activos CUN."""
from odoo import fields, models, _
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    cun_asset_assignment_id = fields.Many2one(
        'cun.asset.assignment', string='Solicitud de activos CUN',
        readonly=True, copy=False, index=True,
    )
    cun_asset_origin_location_id = fields.Many2one(
        'stock.location', string='Origen fijado por Activos CUN',
        readonly=True, copy=False,
    )

    def write(self, vals):
        if (set(vals) & {'cun_asset_assignment_id', 'cun_asset_origin_location_id'}
                and not self.env.su):
            raise UserError(_('La relación con Activos CUN solo puede establecerla el módulo.'))
        if 'location_id' in vals:
            for picking in self:
                if (picking.cun_asset_assignment_id and
                        vals['location_id'] != picking.cun_asset_origin_location_id.id):
                    raise UserError(_(
                        'La ubicación de origen está fijada por la solicitud de activos CUN. '
                        'No puede modificarse desde el traslado. '
                        'Revise el bien y su serie en la solicitud.'
                    ))
        return super().write(vals)


class StockMove(models.Model):
    _inherit = 'stock.move'

    def write(self, vals):
        if 'location_id' in vals:
            for move in self:
                picking = move.picking_id
                if (picking.cun_asset_assignment_id and
                        vals['location_id'] != picking.cun_asset_origin_location_id.id):
                    raise UserError(_(
                        'El movimiento pertenece a Activos CUN y su origen no se puede cambiar.'
                    ))
        return super().write(vals)
