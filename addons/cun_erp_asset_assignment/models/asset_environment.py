"""Shared custody catalog and review-only detection; never writes stock."""
from uuid import uuid4

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, AccessError, UserError

ADMIN = 'cun_erp_asset_assignment.group_cun_asset_admin'
MANAGER = 'cun_erp_asset_assignment.group_cun_asset_manager'


def normalized(value):
    return ' '.join((value or '').strip().casefold().split())


class EnvironmentType(models.Model):
    _name = 'cun.asset.environment.type'
    _description = 'Tipo de ambiente CUN'
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)


class Environment(models.Model):
    _name = 'cun.asset.environment'
    _description = 'Ambiente compartido CUN'
    _inherit = ['mail.thread']
    _check_company_auto = True
    name = fields.Char(required=True, tracking=True)
    code = fields.Char(required=True, index=True, tracking=True, default=lambda self: "UC-" + uuid4().hex[:16].upper())
    active = fields.Boolean(default=True, tracking=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda s: s.env.company, index=True)
    warehouse_id = fields.Many2one('stock.warehouse', required=True, check_company=True)
    # Preserve the old technical field for compatibility; the selector uses the whole warehouse.
    warehouse_stock_location_id = fields.Many2one('stock.location', related='warehouse_id.lot_stock_id', readonly=True)
    warehouse_view_location_id = fields.Many2one('stock.location', related='warehouse_id.view_location_id', readonly=True)
    location_id = fields.Many2one('stock.location', required=True, check_company=True)
    type_id = fields.Many2one('cun.asset.environment.type', ondelete='restrict')
    floor = fields.Char(string='Piso')
    aliases = fields.Text(string='Alias del inventario (uno por línea)')
    responsible_ids = fields.One2many('cun.asset.environment.responsible', 'environment_id')
    authorized_employee_ids = fields.Many2many('hr.employee', compute='_compute_authorized_employees')
    _unique_code = models.Constraint('unique(company_id, warehouse_id, code)', 'El código del ambiente ya existe en esta sede.')

    @api.depends('name', 'warehouse_id.name', 'location_id.complete_name')
    @api.depends_context('cun_asset_show_warehouse')
    def _compute_display_name(self):
        if not self.env.context.get('cun_asset_show_warehouse'):
            return super()._compute_display_name()
        for rec in self:
            rec.display_name = '%s — %s (%s)' % (rec.name or '', rec.warehouse_id.name or '', rec.location_id.complete_name or '')

    @api.model_create_multi
    def create(self, vals_list):
        # Imports without a code must get a different identifier per row.
        vals_list = [dict(vals) for vals in vals_list]
        for vals in vals_list:
            if not vals.get('code'):
                vals['code'] = 'UC-' + uuid4().hex[:16].upper()
        return super().create(vals_list)

    def _is_valid_warehouse_location(self):
        """Use the warehouse view root, not the stock-only branch."""
        self.ensure_one()
        root = self.warehouse_id.view_location_id
        loc = self.location_id
        return bool(
            root and root.parent_path and loc and loc.usage == 'internal'
            and self.warehouse_id.company_id == self.company_id
            and (not loc.company_id or loc.company_id == self.company_id)
            and (loc.parent_path or '').startswith(root.parent_path)
        )

    @api.onchange('company_id', 'warehouse_id')
    def _onchange_location_warehouse(self):
        for rec in self:
            if rec.warehouse_id and rec.warehouse_id.company_id != rec.company_id:
                rec.warehouse_id = False
            if rec.location_id and not rec._is_valid_warehouse_location():
                rec.location_id = False

    @api.constrains('warehouse_id', 'location_id', 'company_id')
    def _check_location(self):
        for rec in self:
            if not rec._is_valid_warehouse_location():
                raise ValidationError(_('Seleccione una ubicación interna de Inventario perteneciente a la sede y compañía seleccionadas.'))

    @api.depends('responsible_ids.active', 'responsible_ids.employee_id', 'responsible_ids.date_from', 'responsible_ids.date_to')
    def _compute_authorized_employees(self):
        for rec in self:
            rec.authorized_employee_ids = rec._valid_responsibles().employee_id

    def _valid_responsibles(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        return self.sudo().responsible_ids.filtered(lambda r: r.active and r.employee_id.active and
            r.employee_id.company_id == self.company_id and (not r.date_from or r.date_from <= today)
            and (not r.date_to or r.date_to >= today))

    def _authorization(self, employee):
        self.ensure_one()
        rows = self._valid_responsibles().filtered(lambda r: r.employee_id == employee)
        if len(rows) != 1:
            raise ValidationError(_('Seleccione un representante con una autorización vigente e inequívoca para el ambiente.'))
        return rows


class EnvironmentResponsible(models.Model):
    _name = 'cun.asset.environment.responsible'
    _description = 'Representante autorizado de ambiente CUN'
    _check_company_auto = True
    environment_id = fields.Many2one('cun.asset.environment', required=True, ondelete='cascade')
    company_id = fields.Many2one(related='environment_id.company_id', store=True, index=True)
    employee_id = fields.Many2one('hr.employee', required=True, check_company=True, ondelete='restrict')
    role = fields.Char(string='Perfil de autorización', required=True, default='Custodio')
    active = fields.Boolean(default=True)
    date_from = fields.Date()
    date_to = fields.Date()

    @api.constrains('employee_id', 'date_from', 'date_to', 'environment_id')
    def _check_dates(self):
        for rec in self:
            if rec.employee_id.company_id != rec.company_id or (rec.date_from and rec.date_to and rec.date_from > rec.date_to):
                raise ValidationError(_('Revise la compañía y vigencia del representante.'))


class DetectionRule(models.Model):
    _name = 'cun.asset.detection.rule'
    _description = 'Criterio de detección de uso compartido CUN'
    _order = 'priority, id'
    _check_company_auto = True
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda s: s.env.company)
    warehouse_id = fields.Many2one('stock.warehouse', check_company=True)
    environment_id = fields.Many2one('cun.asset.environment', check_company=True, ondelete='restrict')
    product_id = fields.Many2one('product.product', check_company=True)
    category_id = fields.Many2one('product.category')
    alias = fields.Char(string='Coincidencia exacta de ubicación original')
    priority = fields.Integer(default=10)
    date_from = fields.Date()
    date_to = fields.Date()
    outcome = fields.Selection([('propose','Proponer'),('review','Revisión manual'),('exclude','Excluir')], required=True, default='propose')

    @api.constrains('environment_id','warehouse_id','outcome','date_from','date_to')
    def _check_rule(self):
        for rec in self:
            if rec.outcome == 'propose' and not rec.environment_id:
                raise ValidationError(_('Una propuesta requiere ambiente.'))
            if rec.environment_id and rec.warehouse_id and rec.environment_id.warehouse_id != rec.warehouse_id:
                raise ValidationError(_('El ambiente no corresponde a la sede del criterio.'))
            if rec.date_from and rec.date_to and rec.date_from > rec.date_to:
                raise ValidationError(_('La vigencia del criterio es inválida.'))


class DetectionCandidate(models.Model):
    _name = 'cun.asset.detection.candidate'
    _description = 'Candidato de uso compartido CUN'
    _inherit = ['mail.thread']
    _check_company_auto = True
    _rec_name = 'source_reference'
    source_reference = fields.Char(required=True, index=True, string='Referencia fila origen')
    company_id = fields.Many2one('res.company', required=True, default=lambda s: s.env.company)
    warehouse_id = fields.Many2one('stock.warehouse', required=True, check_company=True)
    original_location = fields.Char(required=True)
    original_responsible = fields.Char()
    original_serial = fields.Char()
    lot_id = fields.Many2one('stock.lot', check_company=True, ondelete='restrict')
    environment_id = fields.Many2one('cun.asset.environment', check_company=True, tracking=True)
    employee_id = fields.Many2one('hr.employee', check_company=True, string='Representante autorizado')
    rule_id = fields.Many2one('cun.asset.detection.rule', check_company=True, readonly=True, ondelete='restrict')
    state = fields.Selection([('review','Pendiente de revisión'),('proposed','Propuesto'),('excluded','Descartado'),('confirmed','Confirmado')], default='review', required=True, tracking=True)
    reason = fields.Text(readonly=True)
    assignment_id = fields.Many2one('cun.asset.assignment', readonly=True, copy=False, check_company=True, ondelete='restrict')
    reviewed_by = fields.Many2one('res.users', readonly=True, copy=False)
    reviewed_at = fields.Datetime(readonly=True, copy=False)
    _unique_source = models.Constraint('unique(company_id, source_reference)', 'La fila de origen ya está registrada.')

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(set(v) & {'assignment_id','reviewed_by','reviewed_at','rule_id','reason','state'} for v in vals_list):
            raise AccessError(_('Los resultados se establecen desde las acciones de revisión.'))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and (set(vals) & {'assignment_id','reviewed_by','reviewed_at','rule_id','reason','state'} or any(r.state == 'confirmed' for r in self)):
            raise AccessError(_('Utilice las acciones de revisión; las propuestas confirmadas se conservan.'))
        return super().write(vals)

    def _check_manager(self):
        if not self.env.user.has_group(MANAGER):
            raise AccessError(_('Solo gestores de activos.'))
        self.check_access('write')

    def action_detect(self):
        self._check_manager()
        from .asset_assignment import ACTIVE_CUSTODY_STATES
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.state == 'confirmed':
                continue
            lot = rec.lot_id
            result = {'state':'review','rule_id':False,'environment_id':False,'reason':'Serie ausente, no serializada o comprometida.'}
            if lot and (not lot.company_id or lot.company_id == rec.company_id) and lot.product_id.tracking == 'serial' and not self.env['cun.asset.assignment.line'].sudo().search_count([('lot_id','=',lot.id),('assignment_id.state','in',ACTIVE_CUSTODY_STATES),('return_case_id','=',False),('receipt_status','!=','rejected')]) and not self.env['cun.asset.registry'].sudo().with_context(active_test=False).search_count([('lot_id','=',lot.id),('custody_state','=','assigned')]):
                rules = self.env['cun.asset.detection.rule'].sudo().search([('company_id','=',rec.company_id.id),('active','=',True)])
                def matches(r):
                    env = r.environment_id
                    aliases = [normalized(x) for x in ((env.aliases or '').splitlines() if env else [])]
                    if env: aliases.append(normalized(env.name))
                    return (not r.warehouse_id or r.warehouse_id == rec.warehouse_id) and (not env or (env.active and env.warehouse_id == rec.warehouse_id)) and (not r.product_id or r.product_id == lot.product_id) and (not r.category_id or r.category_id == lot.product_id.categ_id) and (not r.date_from or r.date_from <= today) and (not r.date_to or r.date_to >= today) and (normalized(r.alias) == normalized(rec.original_location) if r.alias else (normalized(rec.original_location) in aliases if env else True))
                matched = rules.filtered(matches)
                if matched:
                    exclusions = matched.filtered(lambda r: r.outcome == 'exclude')
                    top = exclusions or matched.filtered(lambda r: r.priority == matched[0].priority)
                    if exclusions:
                        result.update(state='excluded',rule_id=top[0].id,reason='Exclusión vigente.')
                    elif len(top) == 1:
                        r = top[0]
                        result.update(state='proposed' if r.outcome == 'propose' else 'review',rule_id=r.id,environment_id=r.environment_id.id or False,reason=r.name)
                    else: result['reason'] = 'Empate de criterios; revisar manualmente.'
                else: result['reason'] = 'Sin criterio vigente inequívoco.'
            rec.sudo().write(result)

    def action_discard(self):
        self._check_manager()
        for rec in self.filtered(lambda r: r.state != 'confirmed'):
            rec.sudo().write({'state':'excluded','reason':'Descartado por gestor','reviewed_by':self.env.uid,'reviewed_at':fields.Datetime.now()})

    def action_confirm(self):
        self._check_manager(); self.ensure_one()
        self.env.cr.execute('SELECT id FROM cun_asset_detection_candidate WHERE id=%s FOR UPDATE', (self.id,))
        self.invalidate_recordset()
        if self.assignment_id or self.state not in ('review','proposed'):
            raise UserError(_('El candidato no está pendiente.'))
        if not self.lot_id or not self.environment_id or not self.employee_id:
            raise UserError(_('Complete serie, ambiente y representante autorizado.'))
        self.environment_id._authorization(self.employee_id)
        root = self.warehouse_id.lot_stock_id
        quants = self.env['stock.quant'].sudo().search([('lot_id','=',self.lot_id.id),('company_id','=',self.company_id.id),('location_id','child_of',root.id),('quantity','>',0),('owner_id','=',False)])
        quants = quants.filtered(lambda q: q.quantity - q.reserved_quantity >= 1)
        if len(quants) != 1:
            raise UserError(_('La serie no tiene una existencia propia y disponible inequívoca.'))
        assignment = self.env['cun.asset.assignment'].create({'company_id':self.company_id.id,'warehouse_id':self.warehouse_id.id,'source_location_id':quants.location_id.id,'assignment_type':'shared','environment_id':self.environment_id.id,'employee_id':self.employee_id.id,'reason': _('Candidato de inventario %s') % self.source_reference,'line_ids':[(0,0,{'product_id':self.lot_id.product_id.id,'lot_id':self.lot_id.id,'quantity':1})]})
        assignment._check_selected_serials_available()
        self.sudo().write({'state':'confirmed','assignment_id':assignment.id,'reviewed_by':self.env.uid,'reviewed_at':fields.Datetime.now()})
        return {'type':'ir.actions.act_window','res_model':assignment._name,'res_id':assignment.id,'view_mode':'form','target':'current'}
