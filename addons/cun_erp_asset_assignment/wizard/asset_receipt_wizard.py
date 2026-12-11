"""Recepción por unidad: decisión previa a las firmas, con trazabilidad."""
from odoo import api, fields, models, Command, _
from odoo.exceptions import AccessError, UserError


class CunAssetReceiptWizard(models.TransientModel):
    _name = 'cun.asset.receipt.wizard'
    _description = 'Confirmar bienes recibidos CUN'

    assignment_id = fields.Many2one('cun.asset.assignment', required=True, readonly=True, string='Solicitud')
    item_ids = fields.One2many('cun.asset.receipt.item', 'wizard_id', string='Bienes')
    reason = fields.Text(string='Motivo de no recepción')
    witness = fields.Boolean(string='Confirmo que registro la decisión real del receptor o su no comparecencia')
    requires_witness = fields.Boolean(compute='_compute_requires_witness')

    @api.depends('assignment_id')
    @api.depends_context('uid')
    def _compute_requires_witness(self):
        for wizard in self:
            wizard.requires_witness = bool(wizard.assignment_id and not wizard.assignment_id._receiver_is_current_user())

    @api.model
    def default_get(self, names):
        vals = super().default_get(names)
        rec = self.env['cun.asset.assignment'].browse(vals.get('assignment_id') or self.env.context.get('default_assignment_id')).exists()
        if rec and 'item_ids' in names:
            rec._check_receipt_actor()
            vals['item_ids'] = [Command.create({'assignment_line_id':l.id, 'decision':'pending'}) for l in rec.line_ids]
        return vals

    def action_accept_all(self):
        self.ensure_one()
        self.check_access('write')
        self.assignment_id._check_receipt_actor()
        self.item_ids.write({'decision':'accepted'})
        return {'type':'ir.actions.act_window','res_model':self._name,'res_id':self.id,'view_mode':'form','target':'new'}

    def action_reject_all(self):
        self.ensure_one()
        self.check_access('write')
        self.assignment_id._check_receipt_actor()
        self.item_ids.write({'decision':'rejected'})
        return {'type':'ir.actions.act_window','res_model':self._name,'res_id':self.id,'view_mode':'form','target':'new'}

    def action_confirm(self):
        self.ensure_one()
        self.check_access('write')
        rec = self.assignment_id
        rec._check_receipt_actor()
        if self.requires_witness and not self.witness:
            raise UserError(_('Confirme la decisión real del receptor o que no compareció.'))
        self.item_ids.assignment_line_id.check_access('read')
        decisions = {item.assignment_line_id.id:item.decision for item in self.item_ids}
        if len(decisions) != len(self.item_ids):
            raise UserError(_('No se permiten bienes repetidos.'))
        if 'pending' in decisions.values():
            raise UserError(_('Indique si recibió o rechazó cada bien.'))
        rec.sudo().with_company(rec.company_id)._record_receipt(decisions,self.reason,self.env.user.name,self.env.uid)
        return {'type':'ir.actions.act_window_close'}


class CunAssetReceiptItem(models.TransientModel):
    _name = 'cun.asset.receipt.item'
    _description = 'Decisión de recepción por bien CUN'
    wizard_id = fields.Many2one('cun.asset.receipt.wizard', required=True, ondelete='cascade')
    assignment_line_id = fields.Many2one('cun.asset.assignment.line', required=True, readonly=True)
    product_id = fields.Many2one(related='assignment_line_id.product_id', readonly=True, compute_sudo=False)
    lot_id = fields.Many2one(related='assignment_line_id.lot_id', readonly=True, compute_sudo=False)
    quantity = fields.Float(related='assignment_line_id.quantity', readonly=True, compute_sudo=False)
    decision = fields.Selection([('pending','Por confirmar'),('accepted','Recibido'),('rejected','No recibido'),('damaged','No recibido por daño')], default='pending', required=True, string='Decisión')

    @api.constrains('wizard_id','assignment_line_id')
    def _check_line(self):
        for item in self:
            item.assignment_line_id.check_access('read')
            item.wizard_id.assignment_id.check_access('read')
            if item.assignment_line_id.assignment_id != item.wizard_id.assignment_id:
                raise AccessError(_('El bien no pertenece a esta solicitud.'))
