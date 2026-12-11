"""Selección de series a devolver y solicitud de cambio de responsable por línea."""
from odoo import api, fields, models, _, Command
from odoo.exceptions import AccessError, UserError

class AssetReturnSelectWizard(models.TransientModel):
    _name = 'cun.asset.return.select.wizard'
    _description = 'Solicitud sobre bienes bajo custodia'

    assignment_id = fields.Many2one('cun.asset.assignment', string='Asignación', required=True, readonly=True)
    item_ids = fields.One2many('cun.asset.return.select.item', 'wizard_id', string='Bienes bajo custodia')
    select_all = fields.Boolean(string='Seleccionar todos', help='Incluye todos los bienes elegibles. Si solo necesita algunos, márquelos individualmente.')

    @api.onchange('select_all')
    def _onchange_select_all(self):
        for item in self.item_ids:
            item.selected = self.select_all

    reason = fields.Selection([('custody_change','Cambio de custodia'), ('equipment_change','Cambio de equipo'), ('employee_exit','Retiro o salida del colaborador'),
        ('damage','Daño o falla'), ('replacement','Reposición de equipo'), ('other','Otro motivo')], required=True, string='Motivo', help='Seleccione la causa de la devolución o el cambio de custodia. RR. HH. puede iniciar la solicitud; Almacén confirma la recepción física.')
    notes = fields.Text(string='Observaciones', help='Describa las novedades o justifique el cambio de custodia. Los bienes no seleccionados conservan su custodia.')
    company_id = fields.Many2one(related='assignment_id.company_id', readonly=True)
    target_type = fields.Selection([('individual','Individual'), ('shared','Uso compartido')], string='Nuevo tipo de asignación', help='Seleccione Individual para otro trabajador o Uso compartido para una ubicación. La nueva custodia se formaliza después de la devolución firmada.')
    target_employee_id = fields.Many2one('hr.employee', string='Nuevo colaborador', help='Trabajador que recibirá los bienes en la nueva asignación individual.')
    target_environment_id = fields.Many2one('cun.asset.environment', string='Nueva ubicación compartida', help='Destino físico del bien, tanto individual como compartido.')
    target_user_id = fields.Many2one('res.users', string='Nuevo responsable de Almacén (opcional)', help='Seleccione un responsable autorizado de la sede de destino si desea indicar quién asumirá la custodia.')
    target_user_ids = fields.Many2many('res.users', compute='_compute_target_users')

    @api.depends('assignment_id', 'target_environment_id', 'target_type', 'reason')
    def _compute_target_users(self):
        for wizard in self:
            wizard.target_user_ids = False
            if wizard.reason == 'custody_change' and wizard.assignment_id and wizard.target_type == 'shared' and wizard.target_environment_id:
                parent = wizard.assignment_id
                parent.check_access('read')
                environment = wizard.target_environment_id
                environment.check_access('read')
                if environment.company_id == parent.company_id:
                    wizard.target_user_ids = parent._notification_users_for_warehouse(environment.warehouse_id) - parent.requester_id.sudo()

    @api.onchange('target_type')
    def _onchange_target_type(self):
        self.target_employee_id = False
        self.target_environment_id = False
        self.target_user_id = False

    @api.onchange('target_environment_id')
    def _onchange_target_environment(self):
        self.target_user_id = False

    def _custody_target_values(self, parent, lines):
        """Destino explícito, nunca interpretado de Observaciones."""
        self.ensure_one()
        if self.reason != 'custody_change':
            return {}
        if self.target_type not in ('individual', 'shared'):
            raise UserError(_('Seleccione el nuevo tipo de asignación.'))
        if any(not line.lot_id or line.product_id.tracking != 'serial' or line.product_id.uom_id.compare(line.quantity, 1.0) != 0 for line in lines):
            raise UserError(_('El cambio requiere bienes identificados por una serie única. Regularice primero los bienes históricos sin serie.'))
        employee, environment, user = self.target_employee_id, self.target_environment_id, self.target_user_id
        if self.target_type == 'individual':
            if not employee or user:
                raise UserError(_('Seleccione el colaborador; el responsable de Almacén corresponde al uso compartido.'))
            if environment:
                environment.check_access('read')
                if not environment.active or environment.company_id != parent.company_id:
                    raise UserError(_('La ubicación debe estar activa y pertenecer a la compañía.'))
                environment._check_location()
            public_employee = self.env['hr.employee.public'].browse(employee.id).exists()
            if not public_employee:
                raise UserError(_('Seleccione un colaborador válido.'))
            public_employee.check_access('read')
            employee = employee.sudo()
            if not employee.active or employee.company_id != parent.company_id:
                raise UserError(_('El colaborador debe estar activo y pertenecer a la compañía.'))
            if parent.assignment_type == 'individual' and parent.employee_id == employee and (not environment or environment == parent.environment_id):
                raise UserError(_('Seleccione un colaborador distinto del actual.'))
            label = _('Individual: %s') % employee.name
            if environment:
                label += _(' — %s (%s)') % (environment.name, environment.warehouse_id.name)
        else:
            if employee or not environment:
                raise UserError(_('Seleccione únicamente la nueva ubicación compartida.'))
            environment.check_access('read')
            if not environment.active or environment.company_id != parent.company_id:
                raise UserError(_('La ubicación debe estar activa y pertenecer a la compañía.'))
            environment._check_location()
            eligible = parent._require_users_for_warehouse(environment.warehouse_id) - parent.requester_id.sudo()
            if not eligible or (user and user.id not in eligible.ids):
                raise UserError(_('Seleccione un responsable habilitado de la sede de destino, distinto del solicitante.'))
            if parent.warehouse_shared and environment == parent.environment_id and (not user or user.id in lines.warehouse_custodian_id.ids):
                raise UserError(_('Para conservar la misma ubicación, seleccione un responsable de Almacén diferente de los custodios actuales.'))
            label = _('Uso compartido: %s — %s') % (environment.name, environment.warehouse_id.name)
            if user:
                label += _(' — Responsable previsto: %s') % user.name
        return {'change_target_type':self.target_type, 'change_target_employee_id':employee.id or False,
                'change_target_environment_id':environment.id or False, 'change_target_user_id':user.id or False,
                'change_target_label':label}


    @api.model
    def default_get(self, field_names):
        vals = super().default_get(field_names)
        parent = self.env['cun.asset.assignment'].browse(vals.get('assignment_id') or self.env.context.get('default_assignment_id')).exists()
        if parent and 'item_ids' in field_names:
            parent._check_return_request_actor()
            vals['item_ids'] = [Command.create({'assignment_line_id': line.id}) for line in parent._received_lines() if not line.return_case_id and not line.requested_custodian_id]
        return vals

    def action_confirm(self):
        self.ensure_one()
        self.check_access('write')
        parent = self.assignment_id
        parent._check_return_request_actor()
        self.env.cr.execute('SELECT id FROM cun_asset_assignment WHERE id = %s FOR UPDATE', (parent.id,))
        parent.invalidate_recordset(['state','line_ids'])
        parent._check_return_request_actor()
        chosen = self.item_ids.filtered('selected')
        lines = chosen.assignment_line_id
        lines.invalidate_recordset(['return_case_id','requested_custodian_id'])
        if not lines or len(chosen) != len(lines):
            raise UserError(_('Seleccione uno o más bienes diferentes.'))
        if any(line.assignment_id != parent or line.receipt_status != 'accepted' or line.return_case_id or line.requested_custodian_id for line in lines):
            raise UserError(_('Hay bienes ajenos, ya seleccionados para devolución o con cambio de responsable pendiente.'))
        if not self.reason or (self.reason in ('other', 'custody_change') and not (self.notes or '').strip()):
            raise UserError(_('Indique el motivo y las observaciones del cambio o devolución.'))
        target = self._custody_target_values(parent, lines)
        notification_users = parent._transfer_notification_users()
        # Se conserva el expediente de entrega completo. Cada devolución tiene
        # su propia evidencia S3, firmas, picking y subconjunto de líneas.
        requester = parent.requester_id
        clean_context = {key: value for key, value in self.env.context.items() if not key.startswith('default_')}
        child = self.env['cun.asset.assignment'].sudo().with_context(clean_context).create({
            'return_parent_id': parent.id, 'requester_id': requester.id,
            'company_id': parent.company_id.id, 'warehouse_id': parent.warehouse_id.id,
            'employee_id': parent.employee_id.id, 'assignment_type': parent.assignment_type,
            'legacy_shared_custody': parent.legacy_shared_custody, 'environment_id': parent.environment_id.id,
            'destination_warehouse_id': parent.destination_warehouse_id.id,
            'environment_snapshot': parent.environment_snapshot,
            'representative_snapshot': requester.name if parent.warehouse_shared else parent.representative_snapshot,
            'location_config_id': parent.location_config_id.id, 'source_location_id': parent.source_location_id.id,
            'custody_location_id': parent.custody_location_id.id, 'delivery_picking_id': parent.delivery_picking_id.id,
            'delivery_no_move': parent.delivery_no_move, 'delivered_at': parent.delivered_at,
            'initial_load': parent.initial_load, 'initial_import_id': parent.initial_import_id.id,
            'portal_contact_email': parent.sudo().portal_contact_email if not parent.warehouse_shared else False,
            'reason': parent.reason, 'return_reason': self.reason, 'return_notes': (self.notes or '') + ('\n\nDestino previsto: ' + target['change_target_label'] if target else ''),
            'state': 'return_requested',
            **target,
        })
        # Bloqueo de las series antes de sustituir la representación activa.
        if lines.lot_id:
            self.env.cr.execute('SELECT id FROM stock_lot WHERE id = ANY(%s) ORDER BY id FOR UPDATE', (lines.lot_id.ids,))
        lines.sudo().write({'return_case_id':child.id})
        self.env['cun.asset.assignment.line'].sudo().with_context(clean_context, cun_asset_internal_return=True).create([
            {'assignment_id':child.id, 'origin_line_id':line.id, 'product_id':line.product_id.id,
             'quantity':line.quantity, 'lot_id':line.lot_id.id, 'patrimonial_code':line.patrimonial_code,
             'registry_id':line.sudo().registry_id.id, 'equipment_id':line.sudo().equipment_id.id,
             'account_asset_id':line.sudo().account_asset_id.id, 'purchase_order_id':line.sudo().purchase_order_id.id,
             'warehouse_custodian_id':line.warehouse_custodian_id.id, 'notes':line.notes}
            for line in lines])
        parent._audit_note('Devolución solicitada por bienes', [('Expediente',child.name),('Solicitante',self.env.user.name),('Bienes',child._asset_summary())])
        child._audit_note('Devolución vinculada a entrega original', [('Entrega',parent.name),('Motivo',child._return_reason_label()),('Solicitante',self.env.user.name),('Destino previsto',target.get('change_target_label') or 'No aplica')])
        child._notify_warehouse('return_requested', notification_users)
        return {'type':'ir.actions.act_window','name':_('Asignación original: %s') % parent.name,
                'res_model':parent._name,'res_id':parent.id,'view_mode':'form','target':'current'}


class AssetReturnSelectItem(models.TransientModel):
    _name = 'cun.asset.return.select.item'
    _description = 'Bien seleccionable para devolución'
    wizard_id = fields.Many2one('cun.asset.return.select.wizard', required=True, ondelete='cascade')
    assignment_line_id = fields.Many2one('cun.asset.assignment.line', required=True, readonly=True)
    selected = fields.Boolean(string='Seleccionar')
    product_id = fields.Many2one(related='assignment_line_id.product_id', readonly=True, compute_sudo=False)
    lot_id = fields.Many2one(related='assignment_line_id.lot_id', readonly=True, compute_sudo=False)
    quantity = fields.Float(related='assignment_line_id.quantity', readonly=True, compute_sudo=False)


    @api.constrains('wizard_id','assignment_line_id')
    def _check_source_line(self):
        for item in self:
            item.assignment_line_id.check_access('read')
            item.wizard_id.assignment_id.check_access('read')
            if item.assignment_line_id.assignment_id != item.wizard_id.assignment_id:
                raise AccessError(_('El bien no pertenece al expediente seleccionado.'))


class AssetCustodianChangeWizard(models.TransientModel):
    _name = 'cun.asset.custodian.change.wizard'
    _description = 'Solicitar cambio de responsable de Almacén'
    line_id = fields.Many2one('cun.asset.assignment.line', required=True, readonly=True)
    allowed_user_ids = fields.Many2many('res.users', compute='_compute_allowed_users')
    new_user_id = fields.Many2one('res.users', string='Nuevo responsable', required=True)
    reason = fields.Text(string='Motivo del cambio', required=True)

    @api.depends('line_id')
    def _compute_allowed_users(self):
        for wizard in self:
            if wizard.line_id:
                wizard.line_id.check_access('read')
                wizard.allowed_user_ids = wizard.line_id.assignment_id._warehouse_notification_users() - wizard.line_id.warehouse_custodian_id
            else:
                wizard.allowed_user_ids = False

    def action_confirm(self):
        self.ensure_one()
        self.check_access('write')
        raise UserError(_('Utilice el botón Solicitud del expediente. El cambio directo sin acta está deshabilitado.'))
