import logging
from psycopg2.extensions import TransactionRollbackError
from dateutil.relativedelta import relativedelta
from odoo import api, fields, models, _, Command
from odoo.tools.mail import email_normalize, email_normalize_all
from markupsafe import Markup
from odoo.exceptions import AccessError, UserError, ValidationError
from .budget_notification import budget_email_address

_logger = logging.getLogger(__name__)
GROUP = 'cun_erp_budget_management.group_budget_'
IDENTITY_FIELDS = {'requester_name', 'document', 'email', 'reviewer_id', 'vice_id', 'area_id'}


class CunBudgetRequest(models.Model):
    _name = 'cun.erp.budget.request'
    _description = 'Solicitud presupuestal CUN'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _check_company_auto = True

    name = fields.Char('Radicado', help='Consecutivo institucional generado al guardar la solicitud.', default='Nuevo', readonly=True, copy=False, index=True)
    authorization = fields.Char('Autorización presupuestal', readonly=True, copy=False, tracking=True, index=True)
    # 'finance' remains a legacy technical value for safe upgrades only.
    state = fields.Selection([('draft','Borrador'),('review','Pendiente de revisión'),('finance','En trámite financiero (histórico)'),('approved','Aprobada'),('rejected','Rechazada')], default='draft', required=True, tracking=True, copy=False)
    kind = fields.Selection([('recat','Recategorización'),('reclass','Reclasificación'),('code','Solicitud de código presupuestal')], string='Tipo de solicitud', help='Las nuevas solicitudes son exclusivamente de código presupuestal. Los otros tipos se conservan como histórico.', default='code', readonly=True, tracking=True)
    request_date = fields.Date('Fecha de solicitud', default=fields.Date.context_today, required=True, readonly=True, copy=False)
    company_id = fields.Many2one('res.company', string='Compañía', required=True, default=lambda s:s.env.company, readonly=True, help='Compañía activa al crear la solicitud. Cambie de compañía desde el selector de Odoo antes de crear otra solicitud.')
    requester_id = fields.Many2one('res.users', string='Solicitante', required=True, default=lambda s:s.env.user, copy=False, tracking=True, help='Por defecto, el usuario conectado. Puede seleccionar otro solicitante interno habilitado en la misma compañía; sus datos se completan automáticamente.')
    requester_name = fields.Char('Nombres completos', readonly=True, help='Nombre del empleado vinculado al solicitante seleccionado.')
    document = fields.Char('Documento', readonly=True, copy=False, help='Número de identificación registrado en la ficha privada del empleado. Si falta, solicite su actualización a Talento Humano.')
    email = fields.Char('Correo electrónico', readonly=True, help='Correo laboral del empleado; si no está registrado, correo del usuario.')
    reviewer_id = fields.Many2one('res.users', string='Jefe directo o vicerrector', domain=[('share','=',False)], readonly=True, tracking=True, help='Dato informativo del organigrama. No determina quién revisa ni recibe los correos presupuestales.')
    reviewer_email = fields.Char('Correo del jefe directo o vicerrector', related='reviewer_id.email')
    vice_id = fields.Many2one('cun.erp.budget.org', string='Vicerrectoría', check_company=True, readonly=True, help='Vicerrectoría superior del área presupuestal correspondiente al departamento del empleado.')
    area_id = fields.Many2one('cun.erp.budget.org', string='Área', check_company=True, readonly=True, help='Área obtenida del organigrama, por equivalencia configurada o coincidencia única de nombres y jerarquía.')
    category_id = fields.Many2one('cun.erp.budget.org', string='Categoría', check_company=True, help='Seleccione una categoría del área. Si el área aún no está configurada, podrá consultar las categorías de su compañía y completar el borrador; para enviarlo debe coincidir con su área.')
    subcategory_id = fields.Many2one('cun.erp.budget.org', string='Subcategoría', check_company=True, help='Seleccione una subcategoría de la categoría elegida.')
    source_id = fields.Many2one('cun.erp.budget.code', string='Código presupuestal', help='Seleccione el código que desea utilizar. Consulte su ficha en Detalle del trámite. El mismo código será revisado y aprobado; no se solicitan ni reservan fondos.', check_company=True, tracking=True, ondelete='restrict')
    approved_code_id = fields.Many2one('cun.erp.budget.code', string='Código confirmado', compute='_compute_approved_code', store=True, readonly=True, help='Código disponible para reutilización después de aprobar el trámite.')
    period_start = fields.Date(compute='_compute_period')
    period_end = fields.Date(compute='_compute_period')
    source_account = fields.Char(related='source_id.account_code')
    source_activity = fields.Char(related='source_id.activity')
    budget_period = fields.Date(related='source_id.period', string='Mes de ejecución')
    budget_region = fields.Char(related='source_id.region', string='Regional')
    budget_site = fields.Char(related='source_id.site', string='Sede')
    budget_locality = fields.Char(related='source_id.locality', string='Localidad')
    budget_type = fields.Char(related='source_id.budget_type', string='Tipo de presupuesto')
    budget_project = fields.Char(related='source_id.project', string='Proyecto')
    budget_concept = fields.Char(related='source_id.concept', string='Concepto')
    budget_detail = fields.Char(related='source_id.detail', string='Detalle')
    budget_currency_id = fields.Many2one(related='source_id.currency_id')
    budget_assigned = fields.Monetary(related='source_id.assigned', currency_field='budget_currency_id', string='Asignado (referencia)')
    budget_available = fields.Monetary(related='source_id.available', currency_field='budget_currency_id', string='Disponible (referencia)', help='Saldo demostrativo, no oficial. Esta solicitud no reserva, descuenta ni transfiere fondos.')
    mode = fields.Selection([('month','Mes'),('account','Cuenta')], string='Recategorizar por')
    target_month = fields.Date('Mes destino vigente')
    concept_type = fields.Char('Tipo de concepto destino')
    target_concept = fields.Char('Concepto destino')
    destination_id = fields.Many2one('cun.erp.budget.code', string='Código destino', check_company=True, ondelete='restrict')
    route_id = fields.Many2one('cun.erp.budget.route', string='Finalidad del código', help='Proceso en el que se utilizará el código; no crea ni vincula documentos de otros módulos.', ondelete='restrict')
    requires_travel = fields.Boolean(related='route_id.requires_travel')
    invoice = fields.Selection([('yes','Sí'),('no','No'),('na','No aplica')], string='¿Es única factura?')
    currency_id = fields.Many2one('res.currency', string='Moneda', required=True, default=lambda s:s.env.ref('base.COP'))
    amount = fields.Monetary('Monto solicitado', tracking=True)
    notes = fields.Text('Observaciones', help='Indique para qué requiere el código presupuestal.')
    can_edit_draft = fields.Boolean(compute='_compute_permissions')
    can_select_requester = fields.Boolean(compute='_compute_permissions')
    requester_group_id = fields.Integer(compute='_compute_requester_group_id')
    can_notify = fields.Boolean(compute='_compute_permissions')
    last_notice_stage = fields.Char(readonly=True, copy=False)
    last_notice_message_ids = fields.Many2many('mail.message', 'cun_budget_notice_message_rel', 'request_id', 'message_id', readonly=True, copy=False)
    notification_summary = fields.Text('Correo de la etapa actual', compute='_compute_notification_summary', help='Estado de los correos registrados en Odoo; enviado no garantiza recepción en el buzón.')
    can_assign_code = fields.Boolean(compute='_compute_permissions')  # Selección por el dueño del borrador
    can_decide = fields.Boolean(compute='_compute_permissions')
    line_ids = fields.One2many('cun.erp.budget.request.line','request_id', string='Imputaciones')
    total_imputed = fields.Monetary('Total imputado', compute='_compute_total')
    goods_ref = fields.Char('CPE-FO02 · Referencia de soporte', help='Referencia documental de demostración. La carga y descarga privada mediante AWS S3 todavía no está implementada.')
    travel_ref = fields.Char('GFC-FO03 · Referencia de soporte', help='Referencia del soporte de gastos de viaje; no se carga un archivo real en esta versión.')
    payroll_ref = fields.Char('Autorización descuento nómina · Referencia', help='Referencia de autorización de descuento de nómina; no se carga un archivo real.')
    review_user_id = fields.Many2one('res.users', string='Revisado por', readonly=True, copy=False, tracking=True, help='Usuario con rol presupuestal que realizó la revisión; no es el jefe del organigrama.')
    decision_note = fields.Text('Motivo del rechazo', readonly=True, copy=False, tracking=True)
    decision_user_id = fields.Many2one('res.users', readonly=True, copy=False)
    decision_date = fields.Datetime(readonly=True, copy=False)
    _unique_rad = models.Constraint('UNIQUE(name)', 'El radicado debe ser único.')
    _unique_auth = models.Constraint('UNIQUE(authorization)', 'La autorización debe ser única.')

    @api.depends('state', 'kind', 'source_id')
    def _compute_approved_code(self):
        for rec in self:
            rec.approved_code_id = rec.source_id if rec.state == 'approved' and rec.kind == 'code' else False

    @api.depends('request_date')
    def _compute_period(self):
        for rec in self:
            start = (rec.request_date or fields.Date.context_today(rec)).replace(day=1)
            rec.period_start = start
            rec.period_end = start + relativedelta(months=2)

    @api.depends('line_ids.amount')
    def _compute_total(self):
        for rec in self:
            rec.total_imputed = sum(rec.line_ids.mapped('amount'))

    @api.model
    def _resolve_budget_area(self, department, company):
        """Prefer explicit mapping, then unique matching names along the HR tree."""
        org = self.env['cun.erp.budget.org']
        areas = org.search([('company_id', '=', company.id), ('level', '=', 'area'), ('active', '=', True),
                            ('parent_id.active', '=', True)])
        ancestors = []
        visited = set()
        while department and department.id not in visited:
            if department.company_id and department.company_id != company:
                break
            visited.add(department.id)
            ancestors.append(department)
            department = department.parent_id
        for dept in ancestors:
            match = areas.filtered(lambda area: area.hr_department_id.id == dept.id)
            if len(match) == 1:
                return match
        for index, dept in enumerate(ancestors):
            parent_names = {(d.name or '').strip().casefold() for d in ancestors[index + 1:]}
            matches = areas.filtered(lambda area: not area.hr_department_id
                                     and (area.name or '').strip().casefold() == (dept.name or '').strip().casefold()
                                     and (area.parent_id.name or '').strip().casefold() in parent_names)
            if len(matches) == 1:
                return matches
            if len(matches) > 1:
                return org.browse()
        return org.browse()

    @api.model
    def _requester_values(self, company, requester=None):
        # Read only the explicitly authorized applicant in the allowed company.
        if company not in self.env.companies:
            raise AccessError(_('La compañía no está habilitada para el usuario.'))
        user = self._check_requester_selection(company, requester or self.env.user)
        employees = self.env['hr.employee'].sudo().with_context({}, allowed_company_ids=[company.id], active_test=True).with_company(company).search([
            ('user_id', '=', user.id), ('company_id', '=', company.id), ('active', '=', True)], limit=2)
        values = dict(requester_name=user.name, document=False, email=user.email,
                      reviewer_id=False, vice_id=False, area_id=False)
        if len(employees) != 1:
            return values
        employee = employees[0]
        department = employee.department_id
        # Prefer the direct manager; then walk the department hierarchy.
        candidates = [employee.parent_id]
        visited = set()
        dept = department
        while dept and dept.id not in visited:
            if dept.company_id and dept.company_id != company:
                break
            visited.add(dept.id)
            candidates.append(dept.manager_id)
            dept = dept.parent_id
        for manager in candidates:
            reviewer = manager.user_id
            if (manager and manager.active and manager.company_id == company and reviewer
                    and reviewer.active and not reviewer.share and reviewer.id != user.id
                    and company in reviewer.company_ids):
                values['reviewer_id'] = reviewer.id
                break
        area = self._resolve_budget_area(department, company)
        values.update(requester_name=employee.name or user.name,
                      document=employee.identification_id or False,
                      email=employee.work_email or user.email,
                      area_id=area.id or False, vice_id=area.parent_id.id or False)
        return values

    @api.model
    def _check_requester_selection(self, company, user):
        if company not in self.env.companies:
            raise AccessError(_('La compañía no está habilitada.'))
        if not self.env.user.has_group(GROUP+'user'):
            raise AccessError(_('Necesita acceso presupuestal para seleccionar un solicitante.'))
        user = user.sudo().exists()
        if not user or user.share or not user.active or company not in user.company_ids or not user.has_group(GROUP+'user'):
            raise ValidationError(_('Seleccione un usuario interno activo con acceso presupuestal en la compañía.'))
        return user

    def _may_edit_draft(self):
        self.ensure_one()
        # A new virtual record has no creator yet. An existing draft is editable
        # by its creator, beneficiary or administrator, subject to record rules.
        return self.state == 'draft' and self.env.user.has_group(GROUP+'user') and (
            not self._origin.id or self.create_uid == self.env.user
            or self.requester_id == self.env.user or self.env.user.has_group(GROUP+'manager'))

    @api.onchange('requester_id')
    def _onchange_requester_id(self):
        # Onchange operates only on the virtual form; no create/write and no sequence.
        if self.requester_id and self.company_id:
            self.update(self._requester_values(self.company_id, self.requester_id))
        else:
            self.update({key: False for key in IDENTITY_FIELDS})
        self.category_id = False
        self.subcategory_id = False

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if IDENTITY_FIELDS.intersection(fields_list):
            identity = self._requester_values(self.env.company)
            values.update({key: value for key, value in identity.items() if key in fields_list})
        if 'company_id' in fields_list:
            values['company_id'] = self.env.company.id
        if 'requester_id' in fields_list:
            values['requester_id'] = self.env.uid
        return values

    @api.onchange('category_id')
    def _onchange_category(self):
        self.subcategory_id = False

    def _compute_requester_group_id(self):
        for rec in self:
            rec.requester_group_id = self.env.ref(GROUP+'user').id

    @api.depends('state', 'kind', 'requester_id', 'reviewer_id', 'create_uid')
    @api.depends_context('uid')
    def _compute_permissions(self):
        for rec in self:
            rec.can_decide = rec._can_decide()
            rec.can_edit_draft = rec._may_edit_draft()
            rec.can_select_requester = rec.can_edit_draft and rec.kind == 'code'
            rec.can_assign_code = bool(rec.kind == 'code' and rec.can_edit_draft)
            rec.can_notify = rec.state in ('review','approved','rejected') and (rec.requester_id == self.env.user or rec.create_uid == self.env.user or (rec.state == 'review' and rec._can_decide()) or self.env.user.has_group(GROUP+'manager'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('state', 'draft') != 'draft' or any(vals.get(k) for k in ('authorization','decision_user_id','decision_date','review_user_id')):
                raise AccessError(_('Las solicitudes se crean en borrador.'))
            requester = self._check_requester_selection(self.env.company, self.env['res.users'].browse(vals.get('requester_id') or self.env.uid))
            if vals.get('kind', 'code') != 'code':
                raise ValidationError(_('Las nuevas solicitudes solo pueden ser de código presupuestal.'))
            if any(vals.get(k) for k in ('mode','target_month','concept_type','target_concept','destination_id','invoice','amount','line_ids')):
                raise ValidationError(_('Esta solicitud no admite montos ni movimientos presupuestales.'))
            # Guard against any automatic/RPC creation containing only defaults.
            if not (vals.get('source_id') or vals.get('route_id') or vals.get('category_id')
                    or (vals.get('notes') or '').strip()):
                raise ValidationError(_('Complete al menos la finalidad, el código, la categoría o las observaciones antes de guardar un borrador.'))
            vals.pop('approved_code_id', None)
            vals['company_id'] = self.env.company.id
            vals.update(self._requester_values(self.env.company, requester))
            # Explicit values also neutralize default_* keys supplied via RPC context.
            vals.update(kind='code', source_id=vals.get('source_id') or False, state='draft', authorization=False,
                        decision_user_id=False, decision_date=False, decision_note=False, review_user_id=False,
                        mode=False, target_month=False, concept_type=False, target_concept=False,
                        destination_id=False, invoice=False, amount=0, line_ids=[],
                        currency_id=self.env.ref('base.COP').id,
                        name=self.env['ir.sequence'].next_by_code('cun.erp.budget.request'),
                        requester_id=requester.id, request_date=fields.Date.context_today(self),
                        last_notice_stage=False, last_notice_message_ids=[Command.clear()])
        records = super().create(vals_list)
        for rec in records:
            if rec.source_id:
                rec._check_eligible_code(rec.source_id)
            rec._check_draft_classification()
        return records

    def write(self, vals):
        self.check_access('write')
        protected = {'state','name','authorization','request_date','decision_user_id','decision_date','review_user_id','company_id','kind','approved_code_id','last_notice_stage','last_notice_message_ids'} | IDENTITY_FIELDS
        if protected.intersection(vals):
            raise AccessError(_('Use las acciones del flujo presupuestal.'))
        legacy = {'mode','target_month','concept_type','target_concept','destination_id','invoice','currency_id','amount','line_ids'}
        if legacy.intersection(vals):
            raise AccessError(_('Los campos monetarios y de movimiento se conservan únicamente como histórico.'))
        business = {'category_id','subcategory_id','route_id','notes','goods_ref','travel_ref','payroll_ref'}
        if business.intersection(vals) and any(r.kind != 'code' or not r._may_edit_draft() for r in self):
            raise AccessError(_('Solo el solicitante puede editar los datos de su borrador de código.'))
        if 'category_id' in vals and 'subcategory_id' not in vals:
            vals = dict(vals, subcategory_id=False)
        if 'source_id' in vals:
            for rec in self:
                if not rec.can_assign_code:
                    raise AccessError(_('Solo el solicitante puede seleccionar o cambiar el código en su borrador.'))
                if vals['source_id']:
                    rec._check_eligible_code(self.env['cun.erp.budget.code'].browse(vals['source_id']))
        if 'decision_note' in vals:
            raise AccessError(_('Registre el motivo mediante la acción Rechazar.'))
        if 'requester_id' in vals:
            if any(not r.can_select_requester for r in self):
                raise AccessError(_('Solo puede cambiar el solicitante en un borrador autorizado.'))
            if not vals['requester_id']:
                raise ValidationError(_('Seleccione un solicitante.'))
            for rec in self:
                requester = self._check_requester_selection(rec.company_id, self.env['res.users'].browse(vals['requester_id']))
                data = dict(vals, **self._requester_values(rec.company_id, requester))
                if requester != rec.requester_id:
                    data.setdefault('category_id', False)
                    data.setdefault('subcategory_id', False)
                super(CunBudgetRequest, rec).write(data)
                rec._check_draft_classification()
            return True
        result = super().write(vals)
        if {'category_id', 'subcategory_id'}.intersection(vals):
            for rec in self:
                rec._check_draft_classification()
        return result

    def _check_draft_classification(self):
        self.ensure_one()
        category, subcategory = self.category_id, self.subcategory_id
        if category and (not category.active or category.level != 'category'
                         or category.company_id != self.company_id
                         or (self.area_id and category.parent_id != self.area_id)):
            raise ValidationError(_('Seleccione una categoría válida de su área y compañía.'))
        if subcategory and (not subcategory.active or subcategory.level != 'subcategory'
                            or subcategory.company_id != self.company_id
                            or not category or subcategory.parent_id != category):
            raise ValidationError(_('Seleccione una subcategoría de la categoría elegida.'))

    def action_convert_to_code(self):
        """Explicitly repurpose legacy drafts, preserving the old data and radicado."""
        for rec in self:
            rec.check_access('write')
            if not rec._may_edit_draft() or rec.kind == 'code':
                raise AccessError(_('Solo puede convertir su propio borrador anterior.'))
            super(CunBudgetRequest, rec).write({'kind': 'code'})
            rec.message_post(body=_('Borrador anterior convertido a solicitud de código. Los datos históricos no se utilizarán en el nuevo flujo. El solicitante debe seleccionar o revisar el código antes de enviarlo.'))
        return True

    def unlink(self):
        # Lock in a stable order so a simultaneous decision cannot be deleted.
        self.check_access('unlink')
        for rec in self.sorted('id'):
            rec._lock_budget_decision()
        self.check_access('unlink')
        manager = self.env.user.has_group(GROUP+'manager')
        for rec in self:
            if rec.state == 'draft' and rec._may_edit_draft():
                continue
            if rec.state == 'review' and manager:
                continue
            raise AccessError(_('Solo puede eliminar borradores autorizados. El Administrador presupuestal también puede eliminar solicitudes pendientes de revisión. Las solicitudes decididas no se pueden eliminar.'))
        # Cancel all old automatic budget notices for the deleted requests,
        # including notices no longer linked to the current stage.
        mails = self.env['mail.mail'].sudo().search([
            ('state', 'in', ('outgoing', 'exception')),
            ('mail_message_id.model', '=', self._name),
            ('mail_message_id.res_id', 'in', self.ids),
            ('mail_message_id.subject', '=like', 'CUN Presupuesto | %'),
        ])
        if mails:
            mails.cancel()
            self.env['mail.notification'].sudo().search([
                ('mail_mail_id', 'in', mails.ids),
                ('notification_status', 'not in', ('sent', 'canceled')),
            ]).write({'notification_status': 'canceled'})
        return super().unlink()

    def _can_decide(self):
        self.ensure_one()
        user = self.env.user
        if (not user.active or user.share or self.company_id not in self.env.companies
                or user.id == self.requester_id.id):
            return False
        return self.state == 'review' and (user.has_group(GROUP+'reviewer') or user.has_group(GROUP+'manager'))

    def _role_recipients(self, role):
        """Eligible decision makers, including a delegate who created the request."""
        self.ensure_one()
        return self.env.ref(GROUP+role).sudo().all_user_ids.filtered(
            lambda u: u.active and not u.share and self.company_id in u.company_ids
            and u.id != self.requester_id.id)

    def _lock_budget_decision(self):
        self.ensure_one()
        self.flush_recordset(['state', 'decision_note'])
        self.env.cr.execute('SELECT id FROM cun_erp_budget_request WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset(['state', 'decision_note', 'can_decide', 'can_edit_draft'])

    def _check_eligible_code(self, code):
        self.ensure_one()
        if code:
            code.check_access('read')
        if not code or not code.exists() or not code.active or code.company_id != self.company_id or not self.period_start <= code.period < self.period_end:
            raise ValidationError(_('Seleccione un código activo del mes actual o siguiente de su compañía.'))

    def _validate_submission(self, require_reviewer_role=True):
        self.ensure_one()
        r = self
        if r.kind != 'code':
            raise ValidationError(_('Convierta el borrador anterior a solicitud de código.'))
        required = [
            (_('Solicitante'), r.requester_id),
            (_('Nombres completos'), (r.requester_name or '').strip()),
            (_('Documento'), (r.document or '').strip()),
            (_('Correo electrónico'), (r.email or '').strip()),
            (_('Vicerrectoría'), r.vice_id), (_('Área'), r.area_id),
            (_('Categoría'), r.category_id), (_('Subcategoría'), r.subcategory_id),
            (_('Finalidad del código'), r.route_id), (_('Código presupuestal solicitado'), r.source_id),
        ]
        missing = [label for label, value in required if not value]
        if missing:
            message = _('Complete los campos obligatorios antes de enviar o aprobar:\n%s', '\n'.join('• ' + label for label in missing))
            if not r.document or not r.vice_id or not r.area_id or not r.email:
                message += _('\n\nLos datos automáticos se completan desde Empleados y la clasificación organizacional. Verifique la ficha y la equivalencia del departamento.')
            raise ValidationError(message)
        if require_reviewer_role and not r._role_recipients('reviewer'):
            raise ValidationError(_('No hay gestores o administradores presupuestales activos habilitados en esta compañía, distintos del solicitante.'))
        orgs = [r.vice_id,r.area_id,r.category_id,r.subcategory_id]
        if any(not o.active or o.company_id != r.company_id for o in orgs) or [o.level for o in orgs] != ['vice','area','category','subcategory'] or any(orgs[i].parent_id != orgs[i-1] for i in range(1,4)):
            raise ValidationError(_('La clasificación organizacional no es válida.'))
        r._check_eligible_code(r.source_id)
        if not r.route_id.active:
            raise ValidationError(_('Seleccione una finalidad activa.'))

    def action_submit(self):
        for rec in self:
            rec.check_access('write')
            rec._lock_budget_decision()
            rec.check_access('write')
            if not rec._may_edit_draft():
                raise AccessError(_('Solo el solicitante, el creador o un administrador puede enviar el borrador.'))
            rec._validate_submission()
            super(CunBudgetRequest,rec.with_context(mail_notrack=True)).write({'state':'review'})
            rec._log_budget_transition(_('Borrador'), _('Pendiente de revisión'))
            rec._safe_notify_budget_stage()
        return True

    def action_approve(self):
        for rec in self:
            rec.check_access('write')
            rec._lock_budget_decision()
            rec.check_access('write')
            if rec.kind != 'code' or rec.state != 'review' or not rec._can_decide():
                raise AccessError(_('Solo un revisor o administrador presupuestal distinto del solicitante puede aprobar una solicitud pendiente.'))
            rec._validate_submission(require_reviewer_role=False)
            vals = {'state':'approved','review_user_id':self.env.uid,'decision_user_id':self.env.uid,'decision_date':fields.Datetime.now(),
                    'authorization':self.env['ir.sequence'].next_by_code('cun.erp.budget.authorization')}
            rec._safe_cancel_pending_stage_mails()
            super(CunBudgetRequest,rec.with_context(mail_notrack=True)).write(vals)
            rec._log_budget_transition(_('Pendiente de revisión'), _('Aprobada'))
            rec._safe_notify_budget_stage()
        return True

    def action_reject(self):
        """Open the native dialog without changing the request or its mail queue."""
        self.ensure_one()
        self.check_access('write')
        if not self._can_decide():
            raise AccessError(_('No tiene permiso para rechazar.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Rechazar solicitud presupuestal'),
            'res_model': 'cun.erp.budget.reject.wizard',
            'view_mode': 'form',
            'views': [(self.env.ref('cun_erp_budget_management.view_budget_reject_wizard_form').id, 'form')],
            'target': 'new',
            'context': dict(self.env.context, default_request_id=self.id, default_reason=self.decision_note or False),
        }

    def _reject_with_reason(self, reason):
        """Apply one atomic decision; recheck access and state after locking."""
        self.ensure_one()
        self.check_access('write')
        self._lock_budget_decision()
        self.check_access('write')
        if not self._can_decide():
            raise AccessError(_('La solicitud ya no está pendiente de revisión o no tiene permiso para rechazarla.'))
        reason = (reason or '').strip()
        if not reason:
            raise UserError(_('Ingrese el motivo del rechazo.'))
        self._safe_cancel_pending_stage_mails()
        super(CunBudgetRequest, self.with_context(mail_notrack=True)).write({
            'state': 'rejected', 'decision_note': reason,
            'review_user_id': self.env.uid, 'decision_user_id': self.env.uid,
            'decision_date': fields.Datetime.now(),
        })
        self._log_budget_transition(_('Pendiente de revisión'), _('Rechazada'))
        self.message_post(
            body=Markup('<p><strong>%s</strong></p><p>%s</p>') % (_('Motivo del rechazo'), reason),
            subtype_xmlid='mail.mt_note', notify_skip_followers=True,
        )
        self._safe_notify_budget_stage()
        return True


    def _stage_recipients(self):
        self.ensure_one()
        users = self.env['res.users'].sudo()
        if self.state == 'review':
            # Gestor first; Administrador as fallback. Choose exactly one live
            # eligible address, never notify a group or the HR hierarchy.
            candidates = self._role_recipients('reviewer').filtered(
                lambda u: budget_email_address(u.email))
            return candidates.sorted(key=lambda u: (u.id == self.create_uid.id, u.has_group(GROUP + 'manager'), u.id))[:1]
        if self.state in ('approved', 'rejected'):
            return self.requester_id.sudo().filtered(lambda u: u.active and not u.share and self.company_id in u.company_ids)
        return users

    def _stage_mails(self):
        self.ensure_one()
        return self.env['mail.mail'].sudo().search([('mail_message_id', 'in', self.last_notice_message_ids.ids)]) if self.last_notice_stage == self.state else self.env['mail.mail'].sudo().browse()

    def _cancel_pending_stage_mails(self):
        """Cancel only unsent/failed tracked notifications of the stage being closed."""
        self.ensure_one()
        mails = self._stage_mails().filtered(lambda m: m.state in ('outgoing', 'exception'))
        if mails:
            mails.cancel()
            self.env['mail.notification'].sudo().search([
                ('mail_mail_id', 'in', mails.ids), ('notification_status', 'not in', ('sent', 'canceled'))
            ]).write({'notification_status': 'canceled'})

    def _migrate_legacy_finance(self):
        """Upgrade only: return unfinished former second-stage requests to the shared queue."""
        for rec in self.filtered(lambda r: r.state == 'finance'):
            previous = rec.review_user_id.name or _('Sin revisor registrado')
            rec._cancel_pending_stage_mails()
            super(CunBudgetRequest, rec.with_context(mail_notify_force_send=False, mail_notrack=True)).write({
                'state': 'review', 'review_user_id': False,
                'last_notice_stage': False, 'last_notice_message_ids': [Command.clear()],
            })
            rec.message_post(body=_('Actualización V11: se elimina la segunda etapa financiera. La solicitud vuelve a Pendiente de revisión sin aprobarse automáticamente. Revisor de la etapa anterior: %s.', previous), subtype_xmlid='mail.mt_note', notify_skip_followers=True)

    def _cancel_obsolete_review_mails(self):
        """Compatibility with V10 migration; no unrelated chatter emails."""
        self.ensure_one()
        if self.state == 'review':
            self._cancel_obsolete_stage_mails()

    def _cancel_obsolete_stage_mails(self):
        self.ensure_one()
        allowed = {budget_email_address((self.email if self.state in ('approved', 'rejected') else u.email) or u.email) for u in self._stage_recipients()[:1]}
        allowed.discard(False)
        allowed.discard('')
        for mail in self._stage_mails().filtered(lambda m: m.state in ('outgoing', 'exception')):
            addresses = set(email_normalize_all(mail.email_to or '')) | {
                email_normalize(e or '') for e in mail.recipient_ids.mapped('email')}
            addresses.update(email_normalize_all(mail.email_cc or ''))
            addresses.discard(False)
            addresses.discard('')
            if addresses and addresses.issubset(allowed):
                continue
            mail.cancel()
            self.env['mail.notification'].sudo().search([
                ('mail_mail_id', '=', mail.id), ('notification_status', 'not in', ('sent', 'canceled'))
            ]).write({'notification_status': 'canceled'})
            self.message_post(body=_('Correo anterior cancelado: %s. El destinatario ya no corresponde a la configuración de esta etapa.', ', '.join(sorted(addresses)) or _('Sin dirección')), subtype_xmlid='mail.mt_note', notify_skip_followers=True)

    @api.depends('state', 'last_notice_stage', 'last_notice_message_ids')
    def _compute_notification_summary(self):
        labels = {'outgoing': 'En cola', 'sent': 'Enviado al servidor de correo', 'exception': 'Falló el envío', 'cancel': 'Cancelado', 'received': 'Recibido'}
        for rec in self:
            mails = rec._stage_mails()
            rec.notification_summary = '\n'.join('%s — %s' % (m.email_to or ', '.join(m.recipient_ids.mapped('email')), labels.get(m.state, m.state)) for m in mails) or _('Sin correo registrado para esta etapa.')

    def _log_budget_transition(self, previous, current):
        self.ensure_one()
        self.message_post(body=_('Estado: %(previous)s → %(current)s. Usuario: %(user)s.', previous=previous, current=current, user=self.env.user.name), subtype_xmlid='mail.mt_note', notify_skip_followers=True)

    def _safe_cancel_pending_stage_mails(self):
        self.ensure_one()
        try:
            with self.env.cr.savepoint():
                self._cancel_pending_stage_mails()
        except TransactionRollbackError:
            raise
        except Exception:
            _logger.exception('No se pudo cancelar correo anterior de solicitud %s', self.id)
            self.message_post(body=_('No se pudo cancelar el correo anterior. Revise la cola de correo de esta solicitud.'), subtype_xmlid='mail.mt_note', notify_skip_followers=True)

    def _safe_notify_budget_stage(self):
        """Never roll back a valid business decision for a mail-only error."""
        self.ensure_one()
        try:
            with self.env.cr.savepoint():
                self._notify_budget_stage()
        except TransactionRollbackError:
            raise
        except Exception:
            _logger.exception('Error al preparar correo presupuestal de solicitud %s', self.id)
            self.message_post(body=_('La operación presupuestal quedó registrada, pero no se pudo preparar el correo. Revise el registro del servidor y utilice Notificar / reintentar correo cuando se corrija el problema.'), subtype_xmlid='mail.mt_note', notify_skip_followers=True)

    def _notify_budget_stage(self):
        self.ensure_one()
        # Serialize explicit recovery/retry on this request; no direct external send before commit.
        self.flush_recordset(['state', 'last_notice_stage'])
        self.env.cr.execute('SELECT id FROM cun_erp_budget_request WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset(['state', 'last_notice_stage', 'last_notice_message_ids'])
        if self.state not in ('review','approved','rejected'):
            return
        recipients = self._stage_recipients()[:1]
        if self.last_notice_stage != self.state:
            super(CunBudgetRequest, self).write({'last_notice_stage': self.state, 'last_notice_message_ids': [Command.clear()]})
        self._cancel_obsolete_stage_mails()
        mails = self._stage_mails()
        if mails.filtered(lambda m: m.state in ('sent', 'received', 'outgoing')):
            self.invalidate_recordset(['notification_summary'])
            return
        messages = self.last_notice_message_ids
        stage = {'review': _('Pendiente de revisión'), 'approved': _('Aprobada'), 'rejected': _('Rechazada')}[self.state]
        base = self.env['ir.config_parameter'].sudo().get_param('web.base.url', '').rstrip('/')
        # Final decisions must link to an action available to ordinary requesters.
        action_xmlid = 'action_budget_new' if self.state in ('approved', 'rejected') else 'action_budget_requests'
        link = '%s/odoo/action-%s/%s' % (base, self.env.ref('cun_erp_budget_management.' + action_xmlid).id, self.id)
        missing = []
        attempted = set()
        for user in recipients:
            address = budget_email_address((self.email if self.state in ('approved','rejected') else user.email) or user.email or '')
            if not address:
                missing.append(user.name)
                continue
            if address in attempted:
                continue
            attempted.add(address)
            existing = mails.filtered(lambda m: email_normalize(m.email_to or '') == address or address in [email_normalize(e) for e in m.recipient_ids.mapped('email')])
            if existing.filtered(lambda m: m.state in ('outgoing','sent','received')):
                continue
            retry = existing.filtered(lambda m: m.state == 'exception')[:1]
            if retry:
                retry.mark_outgoing()
                self.message_post(body=_('Reintento de correo en cola para %s (%s).', user.name, address), subtype_xmlid='mail.mt_note', notify_skip_followers=True)
                continue
            subject = _('CUN Presupuesto | %(name)s | %(stage)s', name=self.name, stage=stage)
            body = Markup('<p><strong>%s</strong></p><p>Destinatario: %s (%s)</p><p>Radicado: %s<br/>Solicitante: %s<br/>Código: %s</p><p><a href="%s">Abrir solicitud en Odoo</a></p>') % (stage, user.name, address, self.name, self.requester_name or self.requester_id.name, self.source_id.display_name or '', link)
            if self.state == 'rejected':
                body += Markup('<p>Motivo: %s</p>') % (self.decision_note or '')
            message = self.with_context(mail_post_autofollow_author_skip=True, mail_notify_force_send=False, mail_post_autofollow=False, mail_create_nosubscribe=True).message_post(body=body, subject=subject, message_type='comment', subtype_xmlid='mail.mt_comment', outgoing_email_to=address, notify_skip_followers=True, force_send=False, mail_auto_delete=False)
            queued = self.env['mail.mail'].sudo().search([('mail_message_id', '=', message.id)])
            if len(queued) != 1:
                raise UserError(_('El aviso no generó exactamente un correo. Se canceló la operación de notificación.'))
            actual = set(email_normalize_all(queued.email_to or '')) | set(email_normalize_all(queued.email_cc or '')) | {email_normalize(e or '') for e in queued.recipient_ids.mapped('email')}
            actual.discard(False)
            actual.discard('')
            if actual != {address}:
                raise UserError(_('El correo contiene destinatarios inesperados. No se enviará.'))
            messages |= message
            # Explicit address uses native email notification, independently of inbox preference.
        super(CunBudgetRequest, self).write({'last_notice_message_ids': [Command.set(messages.ids)]})
        if missing or not recipients:
            if self.state == 'review':
                warning = _('No se generó correo de revisión: no hay un Gestor o Administrador elegible con correo válido en esta compañía, distinto del solicitante. La solicitud sigue disponible en Mis revisiones.')
            else:
                warning = _('No se generó correo de decisión: el solicitante no tiene una dirección válida de envío. La decisión queda registrada en Odoo.')
            self.message_post(body=warning, subtype_xmlid='mail.mt_note', notify_skip_followers=True)
        # Wake the normal mail queue; delivery errors and SMTP acceptance stay on the native chatter envelope.
        outgoing = self._stage_mails().filtered(lambda m: m.state == 'outgoing')
        if outgoing:
            self.env.ref('mail.ir_cron_mail_scheduler_action').sudo()._trigger()
        self.invalidate_recordset(['notification_summary'])

    def action_notify_responsible(self):
        for rec in self:
            rec.check_access('write')
            if not rec.can_notify:
                raise AccessError(_('No puede notificar esta solicitud.'))
            rec._safe_notify_budget_stage()
        return True



class CunBudgetRequestLine(models.Model):
    _name = 'cun.erp.budget.request.line'
    _description = 'Imputación presupuestal CUN'
    _check_company_auto = True
    request_id = fields.Many2one('cun.erp.budget.request', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='request_id.company_id', store=True)
    currency_id = fields.Many2one(related='request_id.currency_id')
    code_id = fields.Many2one('cun.erp.budget.code', string='Código presupuestal', required=True, check_company=True, ondelete='restrict')
    amount = fields.Monetary('Valor imputado', required=True)
    nit = fields.Char('NIT o cédula')
    site = fields.Char('Sede')

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('Las imputaciones anteriores son de solo lectura.'))

    def write(self, vals):
        raise AccessError(_('Las imputaciones anteriores son de solo lectura.'))

    def unlink(self):
        raise AccessError(_('Las imputaciones anteriores son de solo lectura.'))
