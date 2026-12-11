"""Presentación de devolución y cierre tecnológico, sin alterar estados de stock."""
import hashlib
import uuid
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError
from odoo.addons.cun_erp_provider_management.services import CunS3Error, CunS3Service
from .asset_assignment import _WAREHOUSE

PENDING = ('return_requested', 'return_transfer', 'return_signature')
PROTECTED = {'nonreturn_reason', 'nonreturn_at', 'nonreturn_by', 'clearance_at', 'clearance_by',
             'clearance_employee', 'clearance_key', 'clearance_bucket', 'clearance_sha256'}


class CunAssetReturnClosure(models.Model):
    _inherit = 'cun.asset.assignment'

    nonreturn_reason = fields.Text(string='Novedad de no devolución', readonly=True, copy=False)
    nonreturn_at = fields.Datetime(string='Fecha de novedad', readonly=True, copy=False)
    nonreturn_by = fields.Many2one('res.users', string='Registrado por', readonly=True, copy=False)
    return_flow_stage = fields.Selection([
        ('requested','Devolución solicitada'), ('received','Pendiente de firmas'),
        ('sign_cun','Pendiente firma CUN'), ('sign_employee','Pendiente firma receptor'),
        ('nonreturn','Equipo no devuelto'), ('multiple','Devoluciones en proceso'),
        ('done','Devuelto')],
        string='Estado de devolución', compute='_compute_return_flow')
    return_company_to_sign = fields.Integer(compute='_compute_return_flow')
    return_employee_to_sign = fields.Integer(compute='_compute_return_flow')
    return_nonreturn_count = fields.Integer(compute='_compute_return_flow')
    clearance_at = fields.Datetime(string='Paz y salvo emitido el', readonly=True, copy=False)
    clearance_by = fields.Many2one('res.users', string='Emitido por Tecnología', readonly=True, copy=False)
    clearance_employee = fields.Char(string='Colaborador certificado', readonly=True, copy=False)
    clearance_key = fields.Char(readonly=True, copy=False, groups='cun_erp_asset_assignment.group_cun_asset_manager')
    clearance_bucket = fields.Char(readonly=True, copy=False, groups='cun_erp_asset_assignment.group_cun_asset_manager')
    clearance_sha256 = fields.Char(readonly=True, copy=False, groups='cun_erp_asset_assignment.group_cun_asset_manager')

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and (any(PROTECTED.intersection(v) for v in vals_list) or any('default_'+f in self.env.context for f in PROTECTED)):
            raise AccessError(_('Los datos de cierre se registran mediante las operaciones autorizadas.'))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and PROTECTED.intersection(vals):
            raise AccessError(_('Los datos de cierre se registran mediante las operaciones autorizadas.'))
        return super().write(vals)

    def _return_flow_cases(self):
        self.ensure_one()
        return self.return_child_ids if self.return_child_ids else self if self.state in (*PENDING, 'returned') else self.browse()

    @api.depends('state','return_child_ids.state','return_child_ids.nonreturn_at','nonreturn_at',
                 'return_child_ids.return_company_signed_at','return_child_ids.return_employee_signed_at',
                 'return_company_signed_at','return_employee_signed_at','return_child_ids.can_sign_as_employee','can_sign_as_employee')
    @api.depends_context('uid')
    def _compute_return_flow(self):
        for rec in self:
            cases = rec._return_flow_cases()
            pending = cases.filtered(lambda c: c.state in PENDING)
            rec.return_company_to_sign = len(pending.filtered(lambda c: c.state == 'return_signature' and not c.return_company_signed_at))
            rec.return_employee_to_sign = len(pending.filtered(lambda c: c.state == 'return_signature' and not c.return_employee_signed_at and c.can_sign_as_employee))
            rec.return_nonreturn_count = len(pending.filtered(lambda c: c.state == 'return_requested' and not c.nonreturn_at))
            rec.return_flow_stage = (
                'nonreturn' if pending.filtered(lambda c: c.state == 'return_requested' and c.nonreturn_at)
                else 'multiple' if len(pending) > 1
                else ('sign_employee' if pending.return_company_signed_at else 'sign_cun' if pending.return_employee_signed_at else 'received') if pending and pending.state == 'return_signature'
                else 'requested' if pending
                else 'done' if rec.state == 'returned'
                # Una devolución cerrada es historial, no una fase activa.
                # False restaura la barra del estado técnico (Bajo custodia
                # si aún quedan bienes asignados).
                else False)

    def _one_return_case(self, predicate):
        self.ensure_one()
        self.check_access('read')
        cases = self._return_flow_cases().filtered(predicate)
        if len(cases) != 1:
            raise UserError(_('Seleccione la operación correspondiente en Actas e historial, sección Devoluciones.'))
        cases.check_access('read')
        return cases

    def action_sign_linked_return_company(self):
        return self._one_return_case(lambda c: c.state == 'return_signature' and not c.return_company_signed_at).action_sign_return_company()

    def action_sign_linked_return_employee(self):
        return self._one_return_case(lambda c: c.state == 'return_signature' and not c.return_employee_signed_at and c.can_sign_as_employee).action_sign_return_employee()

    def action_open_nonreturn(self):
        self._require_group(*_WAREHOUSE)
        case = self._one_return_case(lambda c: c.state == 'return_requested' and not c.nonreturn_at)
        case.check_access('write')
        wizard = self.env['cun.asset.nonreturn.wizard'].create({'assignment_id': case.id})
        return {'type':'ir.actions.act_window','name':_('Registrar equipo no devuelto'),
                'res_model':wizard._name,'res_id':wizard.id,'view_mode':'form','target':'new'}

    def _record_nonreturn(self, reason):
        self.ensure_one()
        self._require_group(*_WAREHOUSE)
        self.check_access('write')
        self.env.cr.execute('SELECT id FROM cun_asset_assignment WHERE id = %s FOR UPDATE', (self.id,))
        self.invalidate_recordset(['state','nonreturn_at','return_picking_id'])
        self._require_state('return_requested')
        if self.nonreturn_at or self.return_picking_id:
            raise UserError(_('La operación ya tiene una novedad o un traslado. Revise el historial.'))
        if not (reason or '').strip() or not self.line_ids:
            raise UserError(_('Indique el motivo de no devolución.'))
        self.sudo().write({'nonreturn_reason':reason.strip(),'nonreturn_at':fields.Datetime.now(),'nonreturn_by':self.env.uid})
        details = [('Bienes',self._asset_summary()),('Receptor / solicitante',self.receiver_name),('Motivo',reason.strip()),
                   ('Acción','Remitir a RR. HH. para revisión. No se autoriza paz y salvo ni descuento automático.')]
        self._audit_note('Constancia de bienes no devueltos',details)
        parent = self.return_parent_id or self
        if self.return_parent_id:
            parent._audit_note('Constancia de bienes no devueltos',details)
        if parent.requester_id.active and not parent.requester_id.share:
            parent.activity_schedule('mail.mail_activity_data_todo', user_id=parent.requester_id.id, summary=_('Revisar equipos no devueltos'), note=_('Consulte la constancia de no devolución en el historial de la asignación.'))
        return True

    def _clearance_blockers(self):
        self.ensure_one()
        employee = self.employee_id
        if not employee or self.assignment_type != 'individual' or self.return_parent_id or self.state != 'returned':
            raise UserError(_('El paz y salvo se emite desde una asignación individual totalmente devuelta.'))
        # Consultar toda la compañía, no solo las solicitudes visibles del operador.
        Registry = self.env['cun.asset.registry'].sudo().with_context(active_test=False)
        registry = Registry.search_count([('company_id','=',self.company_id.id),('employee_id','=',employee.id),('custody_state','=','assigned')])
        Assignment = self.sudo().with_context(active_test=False)
        open_cases = Assignment.search_count([('company_id','=',self.company_id.id),('employee_id','=',employee.id),'|',('assignment_type','=','individual'),('legacy_shared_custody','=',True),('state','in',('draft','submitted','approved','preparing','awaiting_signature','assigned',*PENDING))])
        if registry or open_cases:
            raise UserError(_('No se puede emitir el paz y salvo: el colaborador tiene %s registros en custodia y %s expedientes abiertos en esta compañía. Revise sus activos.') % (registry,open_cases))
        # Exigir actas definitivas incluso para devoluciones históricas.
        if not self.return_child_ids and not self.return_s3_key:
            raise UserError(_('No consta un acta definitiva de devolución.'))
        if self.return_child_ids and (not self._received_lines() or any(not l.return_case_id or l.return_case_id.state != 'returned' or not l.return_case_id.return_s3_key for l in self._received_lines())):
            raise UserError(_('Faltan devoluciones formalizadas con acta definitiva.'))

    def action_issue_technology_clearance(self):
        self.ensure_one()
        self._require_group(*_WAREHOUSE)
        self.check_access('write')
        self.env.cr.execute('SELECT id FROM cun_asset_assignment WHERE id = %s FOR UPDATE', (self.id,))
        self.invalidate_recordset(['clearance_at','state'])
        if self.clearance_at:
            return self.action_view_technology_clearance()
        self._clearance_blockers()
        self.sudo().write({'clearance_at':fields.Datetime.now(),'clearance_by':self.env.uid,'clearance_employee':self.employee_id.sudo().name})
        content, _kind = self.env['ir.actions.report'].sudo()._render_qweb_pdf('cun_erp_asset_assignment.action_report_technology_clearance',res_ids=self.ids)
        if not content.startswith(b'%PDF'):
            raise UserError(_('No se generó un PDF válido.'))
        service = CunS3Service(self.sudo().env)
        key = service.build_cun_object_key(entity_id=service.opaque_entity_id('entidad','res.company',self.company_id.id),role='activos',module_code='cun_erp_asset_assignment',request_id=self.name.replace('-','_').lower(),object_name='paz_y_salvo_%s.pdf' % uuid.uuid4().hex[:12])
        try:
            result = service.upload_bytes(key=key,content=content,content_type='application/pdf',metadata={'source':'cun.asset.assignment','phase':'technology_clearance'})
        except CunS3Error as exc:
            raise UserError(_('No fue posible archivar el paz y salvo: %s') % exc) from exc
        self.sudo().write({'clearance_key':result['fileName'],'clearance_bucket':result['bucket'],'clearance_sha256':hashlib.sha256(content).hexdigest()})
        self._audit_note('Paz y salvo de Tecnología emitido',[('Colaborador',self.clearance_employee),('Emitido por',self.env.user.name),('Alcance','Custodias individuales de esta compañía a la fecha de emisión')])
        return self.action_view_technology_clearance()

    def action_view_technology_clearance(self):
        self.ensure_one()
        self._require_group('cun_erp_asset_assignment.group_cun_asset_user')
        self.check_access('read')
        if not self.clearance_at or not self.sudo().clearance_key:
            raise UserError(_('No existe un paz y salvo archivado.'))
        wizard = self.env['cun.asset.document.preview.wizard'].create({
            'assignment_id': self.id, 'phase': 'clearance', 'final_document': True,
        })
        return {
            'type': 'ir.actions.act_window', 'name': _('Paz y salvo de Tecnología'),
            'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form', 'target': 'new',
            'views': [(self.env.ref('cun_erp_asset_assignment.view_cun_asset_document_preview_wizard_form').id, 'form')],
        }

    def _technology_clearance_pdf_bytes(self):
        """Read only the archived document, after checking actual user access."""
        self.ensure_one()
        self._require_group('cun_erp_asset_assignment.group_cun_asset_user')
        self.check_access('read')
        evidence = self.sudo()
        if not evidence.clearance_at or not evidence.clearance_key:
            raise UserError(_('No existe un paz y salvo archivado.'))
        try:
            pdf = CunS3Service(evidence.env).download_bytes(evidence.clearance_key, bucket=evidence.clearance_bucket)
        except CunS3Error as exc:
            raise UserError(_('Documento temporalmente no disponible.')) from exc
        if not isinstance(pdf, bytes) or not pdf.startswith(b'%PDF') or hashlib.sha256(pdf).hexdigest() != evidence.clearance_sha256:
            raise UserError(_('No fue posible verificar el documento.'))
        return pdf
