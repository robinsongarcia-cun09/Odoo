"""Evaluación de proveedores por OC CUN, configurable y separada de adjudicación.

Las plantillas se pueden editar para evaluaciones futuras. Cada evaluación conserva
un snapshot inmutable de sus preguntas/pesos tras la creación.
"""
import logging
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.float_utils import float_compare

_logger = logging.getLogger(__name__)

EVALUATION_EVENTS = [
    ('legacy', 'Según la etapa (configuración original)'),
    ('order_confirmed', 'Al confirmar la Orden de Compra'),
    ('receipt_signed', 'Al firmar un recibido de bien o servicio'),
    ('invoice_created', 'Al crear el borrador de factura de proveedor'),
    ('invoice_posted', 'Al contabilizar una factura de proveedor'),
    ('order_completed', 'Al completar la Orden de Compra'),
    ('manual', 'Activación manual desde la OC'),
]
PHASE_DEFAULT_EVENTS = {'initial': 'order_confirmed', 'requester': 'receipt_signed',
                        'closing': 'invoice_created'}

# Las evaluaciones solo pueden detener una acción CUN concreta en la OC de esa
# requisición. Nunca interceptan acciones globales de Inventario ni Contabilidad.
EVALUATION_BLOCK_STEPS = [
    ('auto', 'Según etapa (recomendado)'),
    ('none', 'No detener etapas; solo registrar evaluación pendiente'),
    ('send_order', 'Antes de enviar esta OC CUN al proveedor'),
    ('create_bill', 'Antes de crear factura desde esta OC CUN'),
]
PHASE_DEFAULT_BLOCK_STEPS = {'initial': 'send_order', 'requester': 'create_bill',
                             'closing': 'none'}

PHASES = [
    ('initial', 'Evaluación Inicial – Compras'),
    ('requester', 'Evaluación Final – Área Solicitante'),
    ('closing', 'Evaluación Final – Compras'),
]


class CunSupplierEvaluationTemplate(models.Model):
    _name = 'cun.supplier.evaluation.template'
    _description = 'Plantilla configurable de evaluación de proveedores CUN'
    _order = 'phase, id'

    name = fields.Char(string='Encuesta CUN', required=True)
    phase = fields.Selection(PHASES, string='Fase', required=True, index=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company,
                                 required=True, ondelete='cascade')
    active = fields.Boolean(default=True)
    trigger_event = fields.Selection(EVALUATION_EVENTS, string='Momento de activación',
                                     default='legacy',
                                     help='Selecciona cuándo queda disponible la evaluación para el evaluador asignado. No envía correos ni actividades.')
    block_step = fields.Selection(
        EVALUATION_BLOCK_STEPS, string='Paso CUN que requiere esta evaluación',
        default='auto', required=True,
        help='Detiene únicamente la acción seleccionada de la OC vinculada a la requisición CUN, '
             'cuando la encuesta ya esté activada y siga pendiente. No bloquea el resto del ERP.')
    default_evaluator_id = fields.Many2one(
        'res.users', string='Evaluador predeterminado',
        domain="[('share', '=', False)]",
        help='Usuario interno a quien se asignará la encuesta de esta etapa, independientemente de quién confirme o firme. Puede sustituirse en la OC.')
    phase_weight = fields.Float(string='Peso consolidado (%)', required=True,
                                digits=(7, 2), default=0.0)
    question_ids = fields.One2many('cun.supplier.evaluation.question', 'template_id',
                                   string='Preguntas')
    description = fields.Text(string='Instrucciones')
    question_weight_total = fields.Float(compute='_compute_weight_total',
                                          string='Suma de pesos de preguntas')

    _sql_constraints = [
        ('cun_eval_template_one_phase_company', 'unique(phase, company_id)',
         'Cada compañía debe tener una única plantilla por fase.'),
    ]

    @api.depends('question_ids.weight', 'question_ids.active')
    def _compute_weight_total(self):
        for template in self:
            template.question_weight_total = sum(template.question_ids.filtered('active').mapped('weight'))

    @api.constrains('phase_weight')
    def _check_phase_weight(self):
        for item in self:
            if not 0 <= item.phase_weight <= 100:
                raise ValidationError(_('El peso consolidado debe estar entre 0 y 100.'))

    def _effective_trigger_event(self):
        self.ensure_one()
        return self.trigger_event if self.trigger_event and self.trigger_event != 'legacy' else PHASE_DEFAULT_EVENTS[self.phase]

    def _effective_block_step(self):
        self.ensure_one()
        return (self.block_step if self.block_step and self.block_step != 'auto'
                else PHASE_DEFAULT_BLOCK_STEPS[self.phase])

    @api.constrains('phase', 'trigger_event', 'block_step')
    def _check_evaluation_moment_before_block(self):
        # No configurar un paso anterior al evento que debe activar la encuesta.
        # Evita bloqueos que nunca podrían cumplirse.
        for template in self:
            event = template._effective_trigger_event()
            step = template._effective_block_step()
            if (step == 'send_order' and event not in ('order_confirmed', 'manual')
                    or step == 'create_bill' and event not in (
                        'order_confirmed', 'receipt_signed', 'manual')):
                raise ValidationError(_(
                    'El paso protegido de la encuesta "%(name)s" ocurre antes que '
                    'su momento de activación. Cambie el momento o seleccione '
                    '"Sin bloqueo" para conservar un flujo posible.') % {'name': template.name})

    def action_validate_weights(self):
        for template in self:
            template._validate_before_snapshot()
        return True

    def write(self, vals):
        if {'phase', 'company_id'} & set(vals):
            historical = self.env['cun.supplier.evaluation'].sudo().search([
                ('template_id', 'in', self.ids)], limit=1)
            if historical:
                raise UserError(_('No se puede cambiar la compañía ni la fase de una plantilla que ya se utilizó.'))
        return super().write(vals)

    def _validate_before_snapshot(self):
        self.ensure_one()
        questions = self.question_ids.filtered('active')
        if not questions:
            raise UserError(_('La plantilla "%s" necesita al menos una pregunta activa.') % self.name)
        total = sum(questions.mapped('weight'))
        if abs(total - 100.0) > 0.01:
            raise UserError(_('Los pesos de las preguntas activas de "%s" suman %.2f%%; deben sumar 100%%.')
                            % (self.name, total))
        return questions.sorted('sequence')


class CunSupplierEvaluationQuestion(models.Model):
    _name = 'cun.supplier.evaluation.question'
    _description = 'Pregunta configurable de evaluación CUN'
    _order = 'sequence, id'

    template_id = fields.Many2one('cun.supplier.evaluation.template', required=True,
                                  ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    name = fields.Text(string='Pregunta', required=True)
    weight = fields.Float(string='Peso (%)', required=True, digits=(7, 2))
    allow_na = fields.Boolean(string='Admite No aplica')
    auto_check = fields.Selection([('manual', 'Calificación manual'),
                                   ('price', 'Verificar precios OC vs factura')],
                                  default='manual', required=True)
    active = fields.Boolean(default=True)
    help_text = fields.Char(string='Ayuda')

    @api.constrains('weight')
    def _check_weight(self):
        for question in self:
            if not 0 < question.weight <= 100:
                raise ValidationError(_('El peso de cada pregunta debe ser mayor que 0 y no superar 100.'))


class CunSupplierEvaluationAudit(models.Model):
    """Immutable evidence from invalidated survey cycles; never influences scoring."""
    _name = 'cun.supplier.evaluation.audit'
    _description = 'Historial inmutable de ciclos de evaluación CUN anulados'
    _order = 'invalidated_at desc, id desc'

    evaluation_id = fields.Many2one('cun.supplier.evaluation', required=True,
                                    ondelete='restrict', readonly=True)
    order_id = fields.Many2one('purchase.order', related='evaluation_id.order_id',
                               store=True, readonly=True)
    partner_id = fields.Many2one('res.partner', related='evaluation_id.partner_id',
                                 store=True, readonly=True)
    company_id = fields.Many2one('res.company', related='evaluation_id.company_id',
                                 store=True, readonly=True)
    phase = fields.Selection(PHASES, string='Fase', readonly=True)
    previous_state = fields.Selection([
        ('draft', 'Pendiente'), ('submitted', 'Finalizada')], readonly=True,
        string='Estado anterior')
    previous_score = fields.Float(string='Nota anulada /100', readonly=True, digits=(6, 2))
    responsible_id = fields.Many2one('res.users', readonly=True, string='Evaluador')
    submitted_at = fields.Datetime(readonly=True, string='Evaluada el')
    invalidated_at = fields.Datetime(required=True, readonly=True, string='Anulada el')
    reason = fields.Text(readonly=True, string='Motivo de anulación')
    answers_snapshot = fields.Text(readonly=True, string='Respuestas del ciclo anterior')
    notes_snapshot = fields.Text(readonly=True, string='Observaciones anteriores')


class CunSupplierEvaluation(models.Model):
    _name = 'cun.supplier.evaluation'
    _description = 'Encuesta de desempeño del proveedor por OC CUN'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'order_id desc, phase, id'
    _check_company_auto = True

    name = fields.Char(string='Evaluación CUN', required=True, readonly=True, copy=False)
    order_id = fields.Many2one('purchase.order', string='Orden de compra', required=True, index=True, readonly=True,
                               check_company=True, ondelete='restrict')
    company_id = fields.Many2one('res.company', related='order_id.company_id', store=True)
    partner_id = fields.Many2one('res.partner', string='Proveedor', related='order_id.partner_id', store=True,
                                 readonly=True)
    template_id = fields.Many2one('cun.supplier.evaluation.template', readonly=True,
                                  ondelete='restrict', required=True)
    phase = fields.Selection(PHASES, string='Fase', required=True, readonly=True, index=True)
    trigger_event = fields.Selection(EVALUATION_EVENTS, string='Momento configurado', readonly=True)
    blocking_step = fields.Selection(
        EVALUATION_BLOCK_STEPS, string='Paso CUN protegido', readonly=True,
        default='none', copy=False,
        help='Copia del paso de esta requisición que puede bloquearse. '
             'Las evaluaciones históricas no cambian por editar plantillas.')
    triggered_at = fields.Datetime(string='Activada el', readonly=True, copy=False)
    phase_weight = fields.Float(string='Peso consolidado al crear', readonly=True,
                                digits=(7, 2))
    responsible_id = fields.Many2one('res.users', string='Evaluador', required=True,
                                     readonly=True, tracking=True)
    state = fields.Selection([('draft', 'Pendiente'), ('submitted', 'Finalizada'),
                              ('invalidated', 'Anulada por cancelación')],
                             string='Estado', default='draft', tracking=True, required=True)
    line_ids = fields.One2many('cun.supplier.evaluation.line', 'evaluation_id',
                                string='Respuestas', copy=False)
    score = fields.Float(string='Puntaje sobre 100', compute='_compute_score',
                         store=True, digits=(6, 2))
    submitted_at = fields.Datetime(string='Evaluada el', readonly=True, copy=False)
    submitted_by = fields.Many2one('res.users', string='Evaluada por', readonly=True, copy=False)
    cun_invalidated_at = fields.Datetime(string='Anulada el', readonly=True, copy=False)
    cun_invalidation_reason = fields.Text(string='Causa de anulación', readonly=True, copy=False)
    cun_previous_score = fields.Float(string='Última nota anulada /100', digits=(6, 2),
                                      readonly=True, copy=False)
    cun_previous_submitted_at = fields.Datetime(string='Finalización anterior', readonly=True, copy=False)
    cun_reactivation_count = fields.Integer(string='Veces reactivada', readonly=True, copy=False)
    score_display = fields.Char(string='Puntaje final', compute='_compute_score_display')
    notes = fields.Text(string='Observaciones generales')

    @api.depends('state', 'score')
    def _compute_score_display(self):
        for evaluation in self:
            evaluation.score_display = ('%.2f/100' % evaluation.score
                                        if evaluation.state == 'submitted' else '—')
    order_label = fields.Char(related='order_id.name', string='Orden', readonly=True)
    requisition_id = fields.Many2one(
        'approval.request', related='order_id.cun_requisition_id',
        string='Requisición CUN', readonly=True, store=True)

    _sql_constraints = [
        ('cun_eval_unique_po_phase', 'unique(order_id, phase)',
         'Ya existe una evaluación de esta fase para la Orden de compra.'),
    ]

    @api.depends('state', 'line_ids.rating', 'line_ids.not_applicable', 'line_ids.weight')
    def _compute_score(self):
        for evaluation in self:
            # Una evaluación pendiente no tiene puntaje definitivo. Antes la
            # vista podía mostrar 100/100 al guardar respuestas sin finalizar.
            if evaluation.state != 'submitted':
                evaluation.score = 0.0
                continue
            answered = evaluation.line_ids.filtered(
                lambda line: not line.not_applicable and line.rating)
            effective_weight = sum(answered.mapped('weight'))
            evaluation.score = (sum(line.weight * int(line.rating) / 5.0
                                    for line in answered) / effective_weight * 100.0
                                if effective_weight else 0.0)

    def _cun_invalidate_for_missing_event(self, reason):
        """Anula evidencia vigente si desaparece su hito real, sin borrarla.

        La nota anterior, respuestas, fechas y responsables se registran en el
        chatter ANTES de retirar la nota del consolidado. No se afectan otras OC.
        """
        from markupsafe import Markup, escape
        for evaluation in self.sudo().filtered(lambda e: e.state != 'invalidated'):
            previous_score = evaluation.score if evaluation.state == 'submitted' else 0.0
            detail = '; '.join('%s: %s%s' % (
                (line.question or '').replace('\n', ' '),
                line.rating or '-', ' (N/A)' if line.not_applicable else '')
                for line in evaluation.line_ids)
            evaluation.with_context(mail_notify_noemail=True,
                                    mail_auto_subscribe_no_notify=True).message_post(
                body=Markup('<p><strong>Evaluación CUN anulada por cambio del hito:</strong> {}</p>'
                            '<p>Estado anterior: {}. Nota anterior: {:.2f}/100. '
                            'Finalizada: {}. Respuestas: {}. Observaciones: {}</p>').format(
                    escape(reason), escape(dict(evaluation._fields['state'].selection).get(evaluation.state)),
                    previous_score, escape(str(evaluation.submitted_at or '—')),
                    escape(detail), escape(evaluation.notes or '—')),
                subtype_xmlid='mail.mt_note',
            )
            # Every invalidation becomes a real, immutable historic row.
            # The live survey may be reopened later, but this snapshot stays.
            self.env['cun.supplier.evaluation.audit'].sudo().create({
                'evaluation_id': evaluation.id,
                'phase': evaluation.phase,
                'previous_state': evaluation.state,
                'previous_score': previous_score,
                'responsible_id': evaluation.responsible_id.id,
                'submitted_at': evaluation.submitted_at or False,
                'invalidated_at': fields.Datetime.now(),
                'reason': reason,
                'answers_snapshot': detail,
                'notes_snapshot': evaluation.notes or False,
            })
            evaluation.with_context(tracking_disable=True).write({
                'cun_previous_score': previous_score,
                'cun_previous_submitted_at': evaluation.submitted_at or False,
                'cun_invalidated_at': fields.Datetime.now(),
                'cun_invalidation_reason': reason,
                'state': 'invalidated',
            })

    def _cun_reactivate_after_valid_event(self):
        """Recupera la MISMA encuesta al regresar el evento, sin duplicar OC/fase."""
        for evaluation in self.sudo().filtered(lambda e: e.state == 'invalidated'):
            evaluation.line_ids.write({
                'rating': False,
                'not_applicable': False,
                'comparison_evidence': False,
            })
            evaluation.with_context(tracking_disable=True).write({
                'state': 'draft', 'submitted_at': False, 'submitted_by': False,
                'notes': False, 'triggered_at': fields.Datetime.now(),
                'cun_reactivation_count': evaluation.cun_reactivation_count + 1,
            })
            evaluation.with_context(mail_notify_noemail=True,
                                    mail_auto_subscribe_no_notify=True).message_post(
                body=_('El hito de la OC vuelve a ser válido. Encuesta reabierta '
                       'con respuestas limpias para una nueva evaluación; la '
                       'calificación anulada se conserva en el historial.'),
                subtype_xmlid='mail.mt_note',
            )

    def _cun_user_can_answer(self):
        """Evaluador designado o delegado autorizado por la fase de la OC CUN.

        Compras operativa: evaluaciones inicial y de cierre de Compras.
        Gestor integral: todas las fases, pero solo para OC CUN y su compañía.
        La encuesta conserva responsible_id; submitted_by identifica al actor.
        Ningún administrador obtiene el poder delegado solo por ser admin.
        """
        self.ensure_one()
        user = self.env.user
        if user.share or not user.active:
            return False
        if self.responsible_id == user:
            return True
        if (not self.order_id.cun_requisition_id
                or self.order_id.company_id not in user.company_ids):
            return False
        if user.has_group(
            'cun_erp_provider_management.group_cun_integral_flow_manager'
        ):
            return True
        return bool(
            self.phase in ('initial', 'closing')
            and user.has_group(
                'cun_erp_provider_management.group_cun_purchase_operator'
            )
        )

    def _check_evaluator(self):
        if self.env.su:
            return
        for evaluation in self:
            if not evaluation._cun_user_can_answer():
                raise AccessError(_(
                    'Esta evaluación corresponde a un evaluador asignado. '
                    'El Responsable de compras CUN puede responder las fases '
                    'Inicial y Final de Compras; el Gestor integral CUN puede '
                    'responder las tres fases. No se modifica al evaluador asignado.'
                ))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and not self.env.context.get('cun_eval_internal_create'):
            raise AccessError(_('Las encuestas se generan desde la Orden de compra CUN.'))
        return super().create(vals_list)

    def write(self, vals):
        self._check_evaluator()
        protected = {'order_id', 'company_id', 'partner_id', 'phase', 'phase_weight',
                     'template_id', 'responsible_id', 'name', 'submitted_at', 'submitted_by', 'score', 'trigger_event', 'triggered_at'}
        if protected & set(vals) and not self.env.su:
            raise AccessError(_('No se puede cambiar la identidad ni el peso de una evaluación creada.'))
        if 'state' in vals and not self.env.su:
            raise AccessError(_('Utilice Finalizar evaluación para validar las respuestas antes de cerrar.'))
        if any(rec.state == 'submitted' for rec in self) and not self.env.su:
            raise UserError(_('La encuesta finalizada es evidencia histórica y no puede editarse.'))
        return super().write(vals)

    def unlink(self):
        raise UserError(_('Las evaluaciones de proveedores no pueden eliminarse: forman parte del historial de la OC.'))

    @api.constrains('order_id')
    def _check_cun_requisition_scope(self):
        for evaluation in self:
            if not evaluation.order_id.cun_requisition_id:
                raise ValidationError(_(
                    'Solo se evalúan órdenes de compra vinculadas a una requisición CUN.'))

    def _action_evaluation_modal(self, resume_step=None):
        """Abrir encuesta de esta OC; opcionalmente reanudar solo su paso CUN."""
        self.ensure_one()
        self._check_evaluator()
        if self.state != 'draft':
            raise UserError(_('Esta evaluación ya está finalizada.'))
        if (self.phase == 'requester' and self.trigger_event == 'receipt_signed'
                and not self.order_id._cun_has_signed_receipt_for_eval()):
            raise UserError(_('La evaluación del área se habilita al recibir y firmar todos los %(items)s de esta OC.') % {'items': self.order_id._cun_receipt_scope_for_eval()})
        if resume_step and (resume_step not in ('send_order', 'create_bill')
                            or self.blocking_step != resume_step
                            or not self.order_id.cun_requisition_id):
            raise AccessError(_('Esta encuesta no protege el paso solicitado de la OC CUN.'))
        # El transient se crea en servidor con todas las respuestas y claves
        # de línea. Así no se pierden campos readonly de One2many en el cliente.
        wizard = self.env['cun.supplier.evaluation.answer.wizard'].create({
            'evaluation_id': self.id,
            'resume_step': resume_step or 'none',
            'notes': self.notes or False,
            'answer_ids': [(0, 0, {
                'evaluation_line_id': line.id,
                'question': line.question,
                'weight': line.weight,
                'allow_na': line.allow_na,
                'not_applicable': False,
                'rating': line.rating or False,
                'help_text': False if line.allow_na else line.help_text,
            }) for line in self.line_ids.sorted('sequence')],
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Evaluación de proveedor – %s') % self.order_id.name,
            'res_model': 'cun.supplier.evaluation.answer.wizard',
            'view_mode': 'form',
            'res_id': wizard.id,
            # Para acciones dict devueltas por Python al cliente Odoo 19,
            # `views` es el contrato del gestor de acciones. `view_id` por sí
            # solo no basta y hacía fallar action.doAction del modal.
            'views': [(self.env.ref(
                'cun_erp_provider_management.view_cun_supplier_evaluation_answer_wizard').id, 'form')],
            'target': 'new',
            'context': {'create': False, 'form_view_initial_mode': 'edit'},
        }

    def action_open_answer_wizard(self):
        self.ensure_one()
        return self._action_evaluation_modal()

    @api.model
    def get_my_due_evaluation(self, order_id=False, requisition_id=False):
        """Las encuestas autorizadas solo aparecen en la compra CUN consultada.

        No escanea ni interrumpe otras apps, órdenes o requisiciones de Odoo.
        Se utiliza el contexto del navegador; el rol y la fase se validan en servidor.
        """
        if self.env.user.share or not (order_id or requisition_id):
            return False
        user = self.env.user
        is_integral = user.has_group(
            'cun_erp_provider_management.group_cun_integral_flow_manager'
        )
        is_operator = user.has_group(
            'cun_erp_provider_management.group_cun_purchase_operator'
        )
        domain = [('state', '=', 'draft'),
                  ('order_id.cun_requisition_id', '!=', False)]
        if is_integral:
            domain.append(('order_id.company_id', 'in', user.company_ids.ids))
        elif is_operator:
            domain += ['|', ('responsible_id', '=', user.id),
                       '&', ('phase', 'in', ['initial', 'closing']),
                       ('order_id.company_id', 'in', user.company_ids.ids)]
        else:
            domain.append(('responsible_id', '=', user.id))
        if order_id:
            domain.append(('order_id', '=', int(order_id)))
        else:
            domain.append(('order_id.cun_requisition_id', '=', int(requisition_id)))
        # Priorizar la encuesta YA existente. En la OC P00087 la evaluación
        # estaba pendiente, pero la recuperación ejecutaba primero lógica de
        # sincronización adicional que podía fallar antes de abrir el modal.
        # Nunca depender de sincronizaciones para responder lo que ya existe.
        existing = self.search(domain, order='id asc').filtered(
            lambda ev: ev._cun_user_can_answer() and (
                ev.trigger_event != 'receipt_signed'
                or ev.order_id._cun_has_signed_receipt_for_eval()
            ))[:1]
        if existing:
            return existing._action_evaluation_modal()
        # Restaurar activación en la OC actual tras una recarga. La versión
        # anterior dependía solo del write(state) y podía dejar la OC sin
        # encuesta si la transición ocurrió antes de cargar las plantillas.
        orders = self.env['purchase.order'].sudo().browse(
            [int(order_id)] if order_id else []).exists() if order_id else self.env['purchase.order'].sudo().search([
                ('cun_requisition_id', '=', int(requisition_id)),
                ('state', 'in', ('purchase', 'done'))], limit=30)
        for order in orders.filtered(lambda o: o.cun_requisition_id and o.state in ('purchase', 'done')
                                    and o.company_id in self.env.user.company_ids):
            participants = (order.user_id | order.cun_requisition_id.request_owner_id
                            | order.cun_supplier_initial_evaluator_id
                            | order.cun_supplier_area_evaluator_id
                            | order.cun_supplier_closing_evaluator_id
                            | order.cun_requisition_id.cun_quoting_user_id
                            | order.create_uid)
            is_operational_delegate = bool(
                (is_integral or is_operator)
                and order.company_id in user.company_ids
            )
            if self.env.user not in participants and not is_operational_delegate:
                # La plantilla puede asignar a un evaluador distinto de quienes
                # ejecutan la compra. Se valida pertenencia a esta compañía.
                configured = self.env['cun.supplier.evaluation.template'].sudo().search([
                    ('default_evaluator_id', '=', self.env.uid),
                    ('company_id', 'in', [order.company_id.id, self.env.ref('base.main_company').id]),
                    ('active', '=', True)], limit=1)
                if not configured:
                    continue
            for event in ('order_confirmed', 'receipt_signed', 'invoice_created', 'invoice_posted', 'order_completed'):
                if order._cun_eval_event_has_happened(event):
                    order._cun_try_supplier_eval_sync(event)
            order._cun_reconcile_initial_evaluator()
        pending = self.search(domain, order='id asc').filtered(
            lambda ev: ev._cun_user_can_answer() and (
                ev.trigger_event != 'receipt_signed'
                or ev.order_id._cun_has_signed_receipt_for_eval()
            ))[:1]
        return pending._action_evaluation_modal() if pending else False

    @api.model
    def _new_for_order(self, order, template, trigger_event):
        """Crear la instancia y la fotografía de preguntas, bajo permisos internos."""
        if not order.cun_requisition_id:
            raise UserError(_('Las evaluaciones solo aplican a compras desde requisiciones CUN.'))
        existing = self.sudo().search([('order_id', '=', order.id),
                                       ('phase', '=', template.phase)], limit=1)
        if existing:
            return existing
        questions = template._validate_before_snapshot()
        owner_field = {
            'initial': 'cun_supplier_initial_evaluator_id',
            'requester': 'cun_supplier_area_evaluator_id',
            'closing': 'cun_supplier_closing_evaluator_id',
        }[template.phase]
        owner = order[owner_field] or template.default_evaluator_id
        if not owner and template.phase == 'initial':
            owner = order._cun_initial_evaluator_from_flow()
        if not owner and template.phase == 'closing':
            owner = order.user_id or order.cun_requisition_id.cun_quoting_user_id
        if not owner and template.phase == 'requester':
            owner = order.cun_requisition_id.request_owner_id
        # No asignar encuestas al usuario que ejecutó el evento por casualidad.
        # Solo personas vinculadas expresamente a la OC/requisición.
        owner = owner or order.user_id or order.cun_requisition_id.request_owner_id
        if not owner:
            raise UserError(_('Asigne un evaluador participante de esta requisición CUN antes de activar la encuesta.'))
        if owner.share or not owner.active or order.company_id not in owner.company_ids:
            raise UserError(_(
                'El evaluador de %(survey)s debe ser un usuario interno activo '
                'con acceso a la compañía de la OC %(order)s.') % {
                    'survey': template.name, 'order': order.name,
                })
        vals = {
            'order_id': order.id, 'template_id': template.id,
            'phase': template.phase, 'phase_weight': template.phase_weight,
            'trigger_event': trigger_event, 'triggered_at': fields.Datetime.now(),
            'blocking_step': template._effective_block_step(),
            'responsible_id': owner.id,
            'name': '%s – %s' % (order.name, dict(PHASES)[template.phase]),
            'line_ids': [(0, 0, {
                'sequence': q.sequence, 'question_id': q.id,
                'question': q.name, 'weight': q.weight,
                'allow_na': q.allow_na, 'auto_check': q.auto_check,
                'help_text': q.help_text,
            }) for q in questions],
        }
        evaluation = self.sudo().with_context(cun_eval_internal_create=True, tracking_disable=True, mail_create_nolog=True).create(vals)
        # Sin mail.message, correo, suscripciones ni mail.activity automatizados.
        return evaluation

    def _check_order_prices(self):
        """Evidencia de comparación, sin inferir una nota por discrepancias.

        Precios exactos => 5. Si hay diferencia, el comprador decide 1–4
        conforme a la escala, dejando evidencia. Se compara la factura desde
        su creación en borrador, porque ese es el nuevo evento de evaluación.
        La evidencia indica cuando el documento aún no está contabilizado.
        """
        self.ensure_one()
        order = self.order_id.sudo()
        lines = order.order_line.filtered(lambda ln: not ln.display_type)
        invoice_lines = lines.mapped('invoice_lines').filtered(
            lambda ln: ln.move_id.state != 'cancel' and ln.move_id.move_type == 'in_invoice')
        if not invoice_lines:
            return False, _('No existen líneas de factura de proveedor vinculadas a esta OC.')
        reasons = []
        checked = 0
        for inv_line in invoice_lines:
            parent_lines = inv_line.purchase_line_ids if 'purchase_line_ids' in inv_line._fields else (
                inv_line.purchase_line_id if 'purchase_line_id' in inv_line._fields else self.env['purchase.order.line'])
            parent_lines = parent_lines.filtered(lambda ln: ln.order_id == order)
            if not parent_lines:
                continue
            checked += 1
            if inv_line.move_id.currency_id != order.currency_id:
                reasons.append(_('La factura %s tiene otra moneda; debe revisarse la conversión.') % inv_line.move_id.name)
                continue
            if len(parent_lines) != 1:
                reasons.append(_('La factura %s vincula varias líneas de compra; revise manualmente.') % inv_line.move_id.name)
                continue
            po_line = parent_lines[0]
            if (float_compare(inv_line.price_unit, po_line.price_unit, precision_digits=2) != 0
                    or float_compare(inv_line.discount or 0.0, 0.0, precision_digits=2) != 0):
                reasons.append(_('%s: precio de factura %.2f frente a OC %.2f (o descuento distinto).')
                               % (po_line.product_id.display_name, inv_line.price_unit, po_line.price_unit))
        if not checked:
            return False, _('No se identificaron líneas facturadas vinculadas a esta OC.')
        draft = invoice_lines.filtered(lambda ln: ln.move_id.state == 'draft')
        evidence = ('\n'.join(reasons) if reasons else
                    _('Los precios unitarios de la factura coinciden con la OC.'))
        if draft:
            evidence += '\n' + _(
                'Comprobación sobre factura en borrador: sus precios pueden cambiar antes '
                'de contabilizarla. Compras debe revisar cualquier modificación posterior.')
        return not reasons, evidence

    def action_check_prices(self):
        self.ensure_one()
        self._check_evaluator()
        if self.state == 'submitted':
            raise UserError(_('La evaluación ya fue finalizada.'))
        line = self.line_ids.filtered(lambda rec: rec.auto_check == 'price')
        if not line:
            raise UserError(_('Esta evaluación no incluye una pregunta de comparación de precios.'))
        matched, evidence = self._check_order_prices()
        for item in line:
            item.sudo().write({'comparison_evidence': evidence, 'rating': '5' if matched else False})
        return {
            'type': 'ir.actions.act_window', 'res_model': self._name,
            'res_id': self.id, 'view_mode': 'form',
            'target': 'new' if self.env.context.get('cun_eval_popup') else 'current',
            'context': {'cun_eval_popup': True} if self.env.context.get('cun_eval_popup') else {},
        }

    def action_submit(self):
        for evaluation in self:
            evaluation._check_evaluator()
            if evaluation.state != 'draft':
                raise UserError(_('La evaluación ya está finalizada.'))
            if (evaluation.phase == 'requester' and evaluation.trigger_event == 'receipt_signed'
                    and not evaluation.order_id._cun_has_signed_receipt_for_eval()):
                raise UserError(_('Termine de recibir y firmar todos los %(items)s de esta OC antes de finalizar la evaluación del área.') % {'items': evaluation.order_id._cun_receipt_scope_for_eval()})
            if not evaluation.line_ids:
                raise UserError(_('La encuesta no contiene preguntas.'))
            auto_lines = evaluation.line_ids.filtered(lambda ln: ln.auto_check == 'price')
            if auto_lines:
                matched, evidence = evaluation._check_order_prices()
                if evidence.startswith(_('No existen líneas de factura')) or evidence.startswith(_('No se identificaron líneas facturadas')):
                    raise UserError(evidence)
                for auto_line in auto_lines:
                    auto_line.sudo().write({'comparison_evidence': evidence})
                    if matched:
                        auto_line.write({'rating': '5'})
                    elif auto_line.rating == '5':
                        raise UserError(_('Existen discrepancias de precio: revise la calificación y justifique en las observaciones.'))
                if not matched and not evaluation.notes:
                    raise UserError(_('Si existen diferencias entre factura y OC, indique en las observaciones cómo se calificó el incumplimiento.'))
            missing = evaluation.line_ids.filtered(lambda ln: not ln.not_applicable and not ln.rating)
            if missing:
                raise UserError(_('Responda todas las preguntas o marque No aplica cuando esté permitido.'))
            if not evaluation.line_ids.filtered(lambda ln: not ln.not_applicable):
                raise UserError(_('No puede finalizar una encuesta con todas las preguntas en No aplica.'))
            evaluation.sudo().with_context(tracking_disable=True).write({'state': 'submitted', 'submitted_at': fields.Datetime.now(),
                                     'submitted_by': self.env.uid})
            # La auditoría reside en submitted_by/at y respuestas congeladas.
            # No generar correos, mensajes del chatter ni actividades.
        return {'type': 'ir.actions.act_window_close'} if self.env.context.get('cun_eval_popup') else True


class CunSupplierEvaluationLine(models.Model):
    _name = 'cun.supplier.evaluation.line'
    _description = 'Respuesta y peso congelado de evaluación CUN'
    _order = 'sequence, id'

    evaluation_id = fields.Many2one('cun.supplier.evaluation', required=True,
                                    ondelete='cascade', index=True)
    sequence = fields.Integer(readonly=True)
    question_id = fields.Many2one('cun.supplier.evaluation.question', readonly=True,
                                   ondelete='set null')
    question = fields.Text(string='Pregunta', readonly=True)
    weight = fields.Float(string='Peso (%)', readonly=True, digits=(7, 2))
    allow_na = fields.Boolean(string='Admite N/A', readonly=True)
    not_applicable = fields.Boolean(string='No aplica')
    rating = fields.Selection(
        selection=lambda self: self.env['cun.supplier.evaluation.grade'].selection_options(),
        string='Calificación')
    help_text = fields.Char(readonly=True)
    auto_check = fields.Selection([('manual', 'Manual'), ('price', 'Precios OC / factura')], readonly=True)
    comparison_evidence = fields.Text(string='Cruce de precios (evidencia)', readonly=True)

    @api.onchange('not_applicable')
    def _onchange_na(self):
        if self.not_applicable:
            self.rating = False

    @api.constrains('not_applicable', 'allow_na', 'rating')
    def _validate_na(self):
        for line in self:
            if line.not_applicable and not line.allow_na:
                raise ValidationError(_('Esta pregunta no admite la respuesta No aplica.'))
            if line.not_applicable and line.rating:
                raise ValidationError(_('Una respuesta No aplica no puede tener calificación simultáneamente.'))

    def write(self, vals):
        self.mapped('evaluation_id')._check_evaluator()
        if any(line.evaluation_id.state == 'submitted' for line in self) and not self.env.su:
            raise UserError(_('Una respuesta finalizada no puede modificarse.'))
        if {'question', 'weight', 'question_id', 'evaluation_id', 'allow_na', 'auto_check',
            'comparison_evidence'} & set(vals) and not self.env.su:
            raise AccessError(_('No se pueden alterar preguntas ni pesos de una evaluación existente.'))
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and not self.env.context.get('cun_eval_internal_create'):
            raise AccessError(_('Las respuestas las genera la plantilla al iniciar la encuesta.'))
        return super().create(vals_list)

    def unlink(self):
        raise UserError(_('No se pueden quitar preguntas de una encuesta ya creada. Edite la plantilla para futuras evaluaciones.'))


class PurchaseOrderSupplierEvaluation(models.Model):
    _inherit = 'purchase.order'

    cun_supplier_evaluation_ids = fields.One2many('cun.supplier.evaluation', 'order_id',
                                                   string='Evaluaciones del proveedor')
    cun_supplier_eval_return_reset_at = fields.Datetime(
        string='Ciclo CUN reiniciado tras devolución total', readonly=True, copy=False,
        help='Impide utilizar recibidos y facturas anteriores a la devolución total '
             'como evidencia de una evaluación del nuevo ciclo.')
    cun_supplier_eval_pending_count = fields.Integer(
        string='Encuestas pendientes', compute='_compute_cun_supplier_eval_pending_count')
    cun_supplier_my_pending = fields.Boolean(
        string='Tengo una evaluación pendiente de esta OC',
        compute='_compute_cun_supplier_my_pending')

    @api.depends_context('uid')
    @api.depends('cun_supplier_evaluation_ids.state',
                 'cun_supplier_evaluation_ids.responsible_id',
                 'order_line.qty_received', 'cun_service_movement_ids.operation',
                 'cun_service_movement_ids.line_ids.quantity',
                 'cun_service_receipt_ids.state', 'picking_ids.state',
                 'picking_ids.cun_central_receiver_signature')
    def _compute_cun_supplier_my_pending(self):
        for order in self:
            order.cun_supplier_my_pending = bool(
                order.cun_requisition_id and order.cun_supplier_evaluation_ids.filtered(
                    lambda ev: ev.state == 'draft'
                    and ev._cun_user_can_answer()
                    and (ev.trigger_event != 'receipt_signed'
                         or order._cun_has_signed_receipt_for_eval())))


    @api.depends('cun_supplier_evaluation_ids.state',
                 'order_line.qty_received', 'cun_service_movement_ids.operation',
                 'cun_service_movement_ids.line_ids.quantity',
                 'cun_service_receipt_ids.state', 'picking_ids.state',
                 'picking_ids.cun_central_receiver_signature')
    def _compute_cun_supplier_eval_pending_count(self):
        for order in self:
            order.cun_supplier_eval_pending_count = len(
                order.cun_supplier_evaluation_ids.filtered(
                    lambda survey: survey.state == 'draft'
                    and (survey.trigger_event != 'receipt_signed'
                         or order._cun_has_signed_receipt_for_eval())))
    cun_supplier_eval_score = fields.Float(string='Desempeño proveedor /100',
                                           compute='_compute_cun_supplier_eval', store=True,
                                           digits=(6, 2), aggregator='avg')
    cun_supplier_eval_complete = fields.Boolean(
        string='Evaluaciones CUN completas', compute='_compute_cun_supplier_eval', store=True)
    cun_supplier_eval_band_label = fields.Char(
        string='Categoría de desempeño CUN', compute='_compute_cun_supplier_eval_band_label')

    @api.depends('cun_supplier_eval_complete', 'cun_supplier_eval_score')
    def _compute_cun_supplier_eval_band_label(self):
        categories = self.env['cun.supplier.evaluation.band']
        for order in self:
            band = categories.classify(order.cun_supplier_eval_score) if order.cun_supplier_eval_complete else False
            order.cun_supplier_eval_band_label = (band.name if band else 'Sin evaluación completa')
    cun_supplier_eval_status = fields.Selection(
        [('pending', 'Por evaluar'), ('reliable', 'Confiable'),
         ('acceptable', 'Aceptable'), ('improvement', 'Plan de mejora')],
        compute='_compute_cun_supplier_eval', store=True)
    cun_supplier_initial_evaluator_id = fields.Many2one(
        'res.users', string='Evaluador inicial', domain="[('share','=',False)]", copy=False,
        help='Persona asignada a la evaluación inicial; puede ser distinta de quien confirma la OC.')
    cun_supplier_closing_evaluator_id = fields.Many2one(
        'res.users', string='Evaluador de cierre', domain="[('share','=',False)]", copy=False,
        help='Persona asignada a la evaluación final de Compras; puede ser distinta de quien completa la OC.')
    cun_supplier_area_evaluator_id = fields.Many2one('res.users', string='Ejecutor del gasto / evaluador del área',
                                                     help='Usuario que evaluará el recibido. Por defecto se usa el solicitante de la requisición.',
                                                     copy=False)
    cun_supplier_has_requester_evaluation = fields.Boolean(compute='_compute_has_requester_evaluation')
    cun_supplier_eval_activation_error = fields.Text(string='Error de activación de evaluación', readonly=True, copy=False)
    cun_supplier_eval_config_frozen = fields.Boolean(default=False, readonly=True, copy=False)
    cun_supplier_eval_trigger_plan = fields.Json(
        string='Momentos de evaluación de esta OC', readonly=True, copy=False,
        help='Copia de los momentos vigentes al activar el flujo. Cambiar plantillas no altera OC anteriores.')
    cun_supplier_eval_block_plan = fields.Json(
        string='Pasos de evaluación de esta OC', readonly=True, copy=False,
        help='Copia de los pasos sujetos a evaluación. Solo afecta esta OC de la requisición.')
    cun_supplier_eval_required_phases = fields.Char(string='Fases evaluables al confirmar',
                                                     readonly=True, copy=False)
    cun_supplier_eval_period = fields.Char(string='Semestre de evaluación',
                                            compute='_compute_cun_supplier_eval_period', store=True)

    @api.depends('cun_supplier_evaluation_ids.phase')
    def _compute_has_requester_evaluation(self):
        for order in self:
            order.cun_supplier_has_requester_evaluation = bool(order.cun_supplier_evaluation_ids.filtered(
                lambda x: x.phase == 'requester'))

    @api.onchange('cun_requisition_id')
    def _onchange_cun_supplier_eval_request_owner(self):
        if self.cun_requisition_id and not self.cun_supplier_area_evaluator_id:
            self.cun_supplier_area_evaluator_id = self.cun_requisition_id.request_owner_id

    @api.depends('date_order')
    def _compute_cun_supplier_eval_period(self):
        for order in self:
            value = order.date_order
            order.cun_supplier_eval_period = '%s-S%s' % (value.year, 1 if value.month <= 6 else 2) if value else False

    @api.depends('cun_supplier_eval_required_phases', 'cun_supplier_evaluation_ids.state',
                 'cun_supplier_evaluation_ids.score', 'cun_supplier_evaluation_ids.phase_weight')
    def _compute_cun_supplier_eval(self):
        for order in self:
            submitted = order.cun_supplier_evaluation_ids.filtered(lambda x: x.state == 'submitted')
            required = set(filter(None, (order.cun_supplier_eval_required_phases or '').split(',')))
            submitted = submitted.filtered(lambda row: row.phase in required)
            order.cun_supplier_eval_complete = bool(required) and required == set(submitted.mapped('phase'))
            if order.cun_supplier_eval_complete and sum(submitted.mapped('phase_weight')) > 0:
                result = sum(x.score * x.phase_weight for x in submitted) / sum(submitted.mapped('phase_weight'))
                order.cun_supplier_eval_score = result
                order.cun_supplier_eval_status = ('reliable' if result >= 85 else 'acceptable' if result >= 70 else 'improvement')
            else:
                order.cun_supplier_eval_score = 0
                order.cun_supplier_eval_status = 'pending'

    def _cun_initial_evaluator_from_flow(self):
        """Responsable real de Compras en esta requisición, no cualquier administrador.

        En una compra originada en requisición, el gestor de cotización está
        explícitamente asignado. Solo se usa el comprador/creador como respaldo.
        """
        self.ensure_one()
        candidate = (self.cun_requisition_id.cun_quoting_user_id or self.user_id
                     or self.create_uid)
        if (candidate and candidate.active and not candidate.share
                and self.company_id in candidate.company_ids):
            return candidate
        return self.env['res.users']

    def _cun_reconcile_initial_evaluator(self):
        """Reparar encuestas pendientes creadas con la asignación implícita antigua.

        Nunca sustituir un evaluador elegido manualmente (OC/plantilla), ni
        una encuesta finalizada. La corrección solo se aplica a la misma OC.
        """
        Evaluation = self.env['cun.supplier.evaluation'].sudo()
        for order in self.filtered('cun_requisition_id'):
            candidate = order._cun_initial_evaluator_from_flow()
            if not candidate or order.cun_supplier_initial_evaluator_id:
                continue
            pending = Evaluation.search([
                ('order_id', '=', order.id), ('phase', '=', 'initial'),
                ('state', '=', 'draft')], limit=1)
            if not pending or pending.template_id.default_evaluator_id:
                continue
            if pending.responsible_id != candidate:
                pending.with_context(tracking_disable=True).write({
                    'responsible_id': candidate.id,
                })

    def _cun_pending_evaluation_at_step(self, step):
        """Obtener pendiente del paso sin impedir confirmar nativamente la OC.

        Importante: button_confirm de CUN abre el asistente de envío en la
        misma transacción. Lanzar un UserError allí revertiría la confirmación
        y también la creación de la encuesta.
        """
        for order in self.filtered('cun_requisition_id'):
            if not order.cun_supplier_eval_config_frozen:
                order.sudo()._cun_ensure_supplier_evaluations('order_confirmed')
            trigger_plan = order.cun_supplier_eval_trigger_plan or {}
            blocking_plan = order.cun_supplier_eval_block_plan or {}
            for phase, event in trigger_plan.items():
                if (blocking_plan.get(phase) == step
                        and order._cun_eval_event_has_happened(event)):
                    order.sudo()._cun_ensure_supplier_evaluations(event)
            pending = order.sudo().cun_supplier_evaluation_ids.filtered(
                lambda ev: ev.state == 'draft' and ev.triggered_at
                and ev.blocking_step == step and ev.order_id == order
                and (ev.trigger_event != 'receipt_signed'
                     or order._cun_has_signed_receipt_for_eval()))
            if pending:
                return pending[:1]
        return self.env['cun.supplier.evaluation']

    def _cun_require_evaluation_at_step(self, step):
        evaluation = self._cun_pending_evaluation_at_step(step)
        if evaluation:
            raise UserError(_(
                'El paso de esta requisición CUN %(req)s / OC %(order)s '
                'requiere finalizar la encuesta "%(evaluation)s". '
                'Responsable asignado: %(responsible)s. '
                'Abra esta OC con esa persona y responda la evaluación. '
                'Otras requisiciones y operaciones siguen disponibles.') % {
                'req': evaluation.order_id.cun_requisition_id.display_name,
                'order': evaluation.order_id.name,
                'evaluation': evaluation.name,
                'responsible': evaluation.responsible_id.name,
            })

    def action_cun_send_purchase_order(self):
        self.ensure_one()
        evaluation = self._cun_pending_evaluation_at_step('send_order')
        if not evaluation and self.cun_supplier_eval_activation_error:
            raise UserError(_('No se pudo preparar la evaluación obligatoria de esta OC CUN: %s') %
                            self.cun_supplier_eval_activation_error)
        if evaluation:
            # No lanzar una excepción aquí: este método también se invoca
            # durante button_confirm y se perdería la confirmación.
            if evaluation._cun_user_can_answer():
                # Sin temporizadores ni apertura automática por JS: el botón
                # del paso concreto abre el asistente y lo reanuda al terminar.
                return evaluation._action_evaluation_modal(resume_step='send_order')
            return {
                'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {
                    'title': _('Envío de esta OC pendiente de evaluación'),
                    'message': _(
                        '%(order)s no puede enviarse aún. %(person)s debe '
                        'terminar la evaluación asignada a esta compra. '
                        'La OC queda confirmada y las demás compras continúan normalmente.') % {
                            'order': evaluation.order_id.name,
                            'person': evaluation.responsible_id.name,
                        },
                    'type': 'warning', 'sticky': True,
                },
            }
        return super().action_cun_send_purchase_order()

    def action_cun_create_vendor_bill(self):
        self.ensure_one()
        evaluation = self._cun_pending_evaluation_at_step('create_bill')
        if not evaluation and self.cun_supplier_eval_activation_error:
            raise UserError(_('No se pudo preparar la evaluación de esta OC CUN: %s') %
                            self.cun_supplier_eval_activation_error)
        if evaluation:
            if evaluation._cun_user_can_answer():
                return evaluation._action_evaluation_modal(resume_step='create_bill')
            return {
                'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {
                    'title': _('Facturación de esta OC pendiente de evaluación'),
                    'message': _('%(person)s debe finalizar la evaluación de %(order)s antes de crear su factura.') % {
                        'person': evaluation.responsible_id.name,
                        'order': self.name,
                    },
                    'type': 'warning', 'sticky': True,
                },
            }
        return super().action_cun_create_vendor_bill()

    def action_create_invoice(self, attachment_ids=False):
        self._cun_require_evaluation_at_step('create_bill')
        action = super().action_create_invoice(attachment_ids=attachment_ids)
        # Accounting creates the draft before posting. This also covers the
        # native button in the OC, independent of the invoice's state.
        cun_orders = self.filtered('cun_requisition_id')
        cun_orders._cun_try_supplier_eval_sync('invoice_created')
        # La evaluación de cierre se abre al pulsar «Crear factura», con el
        # borrador ya generado para que la comparación de precios sea real.
        # No altera la acción nativa ni las OC ajenas al flujo CUN.
        for order in cun_orders:
            evaluation = order.cun_supplier_evaluation_ids.filtered(
                lambda item: item.phase == 'closing' and item.state == 'draft'
                and item.triggered_at and item.trigger_event == 'invoice_created')[:1]
            if evaluation and evaluation._cun_user_can_answer():
                modal = evaluation._action_evaluation_modal()
                modal['context'] = dict(modal.get('context') or {},
                                        cun_followup_vendor_bill_order_id=order.id)
                return modal
        return action

    def _cun_receipt_scope_for_eval(self):
        """Describe only the item types actually ordered (UI, not accounting)."""
        self.ensure_one()
        lines = self.order_line.filtered(
            lambda line: not line.display_type
            and not getattr(line, 'is_downpayment', False)
            and line.product_id.type in ('consu', 'service')
            and float_compare(line.product_qty, 0.0,
                precision_rounding=line.product_uom_id.rounding or 0.01) > 0)
        has_goods = any(line.product_id.type == 'consu' for line in lines)
        has_services = any(line.product_id.type == 'service' for line in lines)
        if has_goods and has_services:
            return _('bienes y servicios')
        if has_services:
            return _('servicios')
        if has_goods:
            return _('bienes')
        return _('productos')

    def _cun_has_signed_receipt_for_eval(self):
        """Trigger the requester survey only after the full signed delivery.

        Goods are evidenced by signed native Inventory receipts, services by
        signed CUN service movements; neither affects the other ledger.
        """
        self.ensure_one()
        lines = self.order_line.filtered(
            lambda line: not line.display_type
            and not getattr(line, 'is_downpayment', False)
            and line.product_id.type in ('consu', 'service')
            and float_compare(line.product_qty, 0.0,
                precision_rounding=line.product_uom_id.rounding or 0.01) > 0)
        if not lines:
            # An OC without material/service lines never activates this survey.
            return False
        stock_lines = lines.filtered(lambda line: line.product_id.type == 'consu')
        service_lines = lines.filtered(lambda line: line.product_id.type == 'service')

        # Net received quantities include returns. Require EVERY ordered good.
        for line in stock_lines:
            if float_compare(line.qty_received, line.product_qty,
                             precision_rounding=line.product_uom_id.rounding or 0.01) < 0:
                return False
        if stock_lines:
            incoming = self.picking_ids.filtered(
                lambda picking: picking.state == 'done'
                and picking.picking_type_code == 'incoming'
                and picking.location_dest_id.usage != 'supplier'
                and bool(picking.move_ids.purchase_line_id & stock_lines))
            if not incoming or any(not picking.cun_central_receiver_signature
                                   for picking in incoming):
                return False
            if (self.cun_supplier_eval_return_reset_at
                    and not incoming.filtered(lambda picking: picking.date_done
                        and picking.date_done > self.cun_supplier_eval_return_reset_at)):
                return False

        # Signed documentary service quantities, never manufactured stock moves.
        for line in service_lines:
            if float_compare(self._cun_service_accepted_quantity(line), line.product_qty,
                             precision_rounding=line.product_uom_id.rounding or 0.01) < 0:
                return False
        return True

    def _cun_bills_for_eval(self, posted=False):
        self.ensure_one()
        bills = self.order_line.mapped('invoice_lines.move_id').filtered(
            lambda m: m.move_type == 'in_invoice'
            and (m.state == 'posted' if posted else m.state != 'cancel'))
        if self.cun_supplier_eval_return_reset_at:
            # Old bills cannot reactivate the closing score of returned goods.
            # A genuinely new bill is required after the replacement receipt.
            bills = bills.filtered(
                lambda m: m.create_date and m.create_date > self.cun_supplier_eval_return_reset_at)
            if not self._cun_has_signed_receipt_for_eval():
                return self.env['account.move']
        return bills

    def _cun_reset_after_full_supplier_return(self, picking):
        """New delivery cycle only after net return of all stock goods."""
        for order in self.filtered('cun_requisition_id'):
            stock_lines = order.order_line.filtered(
                lambda line: not line.display_type and line.product_id.type == 'consu')
            if not stock_lines:
                continue
            # A mixed OC may still have accepted service quantities. Do not
            # restart the whole order's evaluation cycle in that case.
            service_lines = order.order_line.filtered(
                lambda line: not line.display_type and line.product_id.type != 'consu')
            if any(float_compare(line.qty_received, 0.0,
                       precision_rounding=line.product_uom_id.rounding or 0.01) > 0
                   for line in service_lines):
                continue
            order.order_line.invalidate_recordset(['qty_received'])
            if any(float_compare(line.qty_received, 0.0,
                        precision_rounding=line.product_uom_id.rounding or 0.01) > 0
                   for line in stock_lines):
                # Partial returns keep the accepted quantity and original cycle.
                continue
            reset_at = fields.Datetime.now()
            order.sudo().write({'cun_supplier_eval_return_reset_at': reset_at})
            evaluations = order.sudo().cun_supplier_evaluation_ids.filtered(
                lambda e: e.state != 'invalidated')
            if evaluations:
                evaluations._cun_invalidate_for_missing_event(
                    _('Devolución total %(return_name)s: la OC no conserva '
                      'bienes recibidos. Las encuestas previas pasan al historial '
                      'y deben evaluarse nuevamente en el siguiente ciclo.') % {
                          'return_name': picking.display_name})
            # Initial qualification is once again pending on the confirmed PO.
            # Requester and closing remain invalid until new evidence happens.
            initial = order.sudo().cun_supplier_evaluation_ids.filtered(
                lambda e: e.phase == 'initial' and e.state == 'invalidated'
                and e.trigger_event == 'order_confirmed')
            if initial:
                initial._cun_reactivate_after_valid_event()
            order.message_post(
                body=_('Devolución total %(return_name)s: reiniciado el ciclo '
                       'de evaluación CUN. Los resultados antiguos quedan '
                       'auditados. Utilice «Recibir nuevamente» para procesar '
                       'otro recibido con la OC original.') % {
                           'return_name': picking.display_name},
                subtype_xmlid='mail.mt_note')

    def _cun_eval_event_has_happened(self, event):
        self.ensure_one()
        if event == 'order_confirmed':
            return self.state in ('purchase', 'done')
        if event == 'receipt_signed':
            return self._cun_has_signed_receipt_for_eval()
        if event == 'order_completed':
            return self.state == 'done' and (not self.cun_supplier_eval_return_reset_at
                                             or self._cun_has_signed_receipt_for_eval())
        if event == 'invoice_created':
            return bool(self._cun_bills_for_eval())
        if event == 'invoice_posted':
            return bool(self._cun_bills_for_eval(posted=True))
        return event == 'manual'

    def _cun_invalidate_evaluations_for_changed_invoice(self, events, invoice_name):
        """Una factura cancelada obliga a reexaminar su evaluación vigente.

        Si hay facturas restantes, una encuesta nueva puede activarse contra
        esa evidencia al regresar el evaluador a la OC. Jamás anula otras fases.
        """
        for order in self.filtered('cun_requisition_id'):
            evaluations = order.sudo().cun_supplier_evaluation_ids.filtered(
                lambda row: row.trigger_event in events and row.phase != 'closing'
                and row.state != 'invalidated')
            if evaluations:
                evaluations._cun_invalidate_for_missing_event(
                    _('La factura %(invoice)s asociada a esta OC fue cancelada o eliminada; '
                      'la evaluación deberá rehacerse con la documentación vigente.')
                    % {'invoice': invoice_name})

    def _cun_reconcile_cancelled_eval_events(self, events):
        """Quita del puntaje las encuestas cuyo hito realmente desapareció.

        No anula una encuesta si sigue existiendo otra recepción firmada u
        otra factura válida de la misma OC. No modifica stock ni contabilidad.
        """
        for order in self.filtered('cun_requisition_id'):
            for event in events:
                if order._cun_eval_event_has_happened(event):
                    continue
                evaluations = order.sudo().cun_supplier_evaluation_ids.filtered(
                    lambda ev: ev.trigger_event == event and ev.phase != 'closing'
                    and ev.state != 'invalidated')
                if evaluations:
                    reason = {
                        'receipt_signed': _('La OC ya no tiene un recibido CUN firmado y válido.'),
                        'invoice_created': _('La OC ya no tiene facturas de proveedor vigentes.'),
                        'invoice_posted': _('La OC ya no tiene facturas de proveedor contabilizadas.'),
                    }.get(event, _('El evento que activó esta encuesta dejó de estar vigente.'))
                    evaluations._cun_invalidate_for_missing_event(reason)

    def _cun_ensure_supplier_evaluations(self, trigger_event):
        """Activar solo la encuesta vinculada al evento. Nunca cambia el evento de una OC ya congelada."""
        if trigger_event not in dict(EVALUATION_EVENTS) or trigger_event == 'legacy':
            return
        Eval = self.env['cun.supplier.evaluation'].sudo()
        Template = self.env['cun.supplier.evaluation.template'].sudo().with_context(active_test=False)
        for order in self.filtered(lambda o: o.cun_requisition_id and o.state in ('purchase', 'done')):
            if not order._cun_eval_event_has_happened(trigger_event):
                continue
            templates = Template.search([('company_id', '=', order.company_id.id)])
            if not templates:
                # El XML inicial instala plantillas en base.main_company. Una OC
                # de otra compañía debe poder evaluarse sin exigir un código/rol
                # o crear documentos duplicados por detrás.
                templates = Template.search([('company_id', '=', self.env.ref('base.main_company').id)])
            if not templates:
                raise UserError(_('No hay plantillas de evaluación configuradas para la OC %s.') % order.name)
            if (not order.cun_supplier_eval_config_frozen
                    and not order.cun_supplier_evaluation_ids
                    and not order.cun_supplier_eval_trigger_plan
                    and order.create_date and templates.mapped('create_date')
                    and order.create_date < min(templates.mapped('create_date'))):
                # No imponer encuestas a compras históricas ya enviadas. Una OC
                # CUN que AÚN está pendiente de envío sí es parte del flujo
                # activo y debe recuperar su evaluación inicial, incluso si
                # se confirmó antes de instalar estas plantillas.
                if order.cun_po_sent_at:
                    continue
            if (order.cun_supplier_eval_config_frozen
                    and not order.cun_supplier_eval_required_phases
                    and not order.cun_supplier_evaluation_ids):
                # Recuperación local de OC confirmadas que congelaron un plan
                # vacío antes de que sus plantillas estuvieran disponibles.
                order.sudo().write({'cun_supplier_eval_config_frozen': False})
            if not order.cun_supplier_eval_config_frozen:
                # Primera activación de la OC: congelar configuración para sus tres etapas.
                enabled = templates.filtered('active')
                plan = {t.phase: t._effective_trigger_event() for t in enabled}
                block_plan = {t.phase: t._effective_block_step() for t in enabled}
                order.sudo().write({
                    'cun_supplier_eval_config_frozen': True,
                    'cun_supplier_eval_trigger_plan': plan,
                    'cun_supplier_eval_block_plan': block_plan,
                    'cun_supplier_eval_required_phases': ','.join(plan.keys()),
                })
            plan = order.cun_supplier_eval_trigger_plan or {}
            required = set(filter(None, (order.cun_supplier_eval_required_phases or '').split(',')))
            for template in templates.filtered(lambda t: t.phase in required
                                               and plan.get(t.phase) == trigger_event):
                existing = Eval.search([('order_id', '=', order.id),
                                        ('phase', '=', template.phase)], limit=1)
                if existing and existing.state == 'invalidated':
                    existing._cun_reactivate_after_valid_event()
                elif not existing:
                    Eval._new_for_order(order, template, trigger_event)

    def _cun_try_supplier_eval_sync(self, trigger_event=None):
        if not trigger_event:
            return
        for order in self.filtered('cun_requisition_id'):
            try:
                with self.env.cr.savepoint():
                    order.sudo()._cun_ensure_supplier_evaluations(trigger_event)
                if order.cun_supplier_eval_activation_error:
                    order.sudo().write({'cun_supplier_eval_activation_error': False})
            except Exception as exc:
                _logger.exception('No se pudo activar evaluación CUN %s para OC %s.', trigger_event, order.name)
                order.sudo().write({'cun_supplier_eval_activation_error': str(exc)[:1000]})

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('cun_requisition_id') and not vals.get('cun_supplier_area_evaluator_id'):
                req = self.env['approval.request'].sudo().browse(vals['cun_requisition_id'])
                if req.exists() and req.request_owner_id:
                    vals['cun_supplier_area_evaluator_id'] = req.request_owner_id.id
        orders = super().create(vals_list)
        orders.filtered(lambda o: o.state in ('purchase', 'done'))._cun_try_supplier_eval_sync('order_confirmed')
        orders.filtered(lambda o: o.state == 'done')._cun_try_supplier_eval_sync('order_completed')
        return orders

    def write(self, vals):
        assignment_fields = {
            'cun_supplier_initial_evaluator_id': 'initial',
            'cun_supplier_area_evaluator_id': 'requester',
            'cun_supplier_closing_evaluator_id': 'closing',
        }
        updates = {key: phase for key, phase in assignment_fields.items() if key in vals}
        if updates:
            for order in self:
                for field_name, phase in updates.items():
                    new_id = vals[field_name]
                    assigned = order.sudo().cun_supplier_evaluation_ids.filtered(lambda e: e.phase == phase)
                    if assigned and not new_id:
                        raise UserError(_('No deje sin evaluador una encuesta ya activada.'))
                    if assigned and assigned.state == 'submitted' and assigned.responsible_id.id != new_id:
                        raise UserError(_('No se puede reasignar una encuesta finalizada.'))
                    if new_id:
                        user = self.env['res.users'].sudo().browse(new_id).exists()
                        if (not user or not user.active or user.share
                                or order.company_id not in user.company_ids):
                            raise UserError(_(
                                'Seleccione un evaluador interno activo con acceso '
                                'a la compañía de esta requisición CUN.'))
        result = super().write(vals)
        for order in self:
            for field_name, phase in updates.items():
                assigned = order.sudo().cun_supplier_evaluation_ids.filtered(
                    lambda e: e.phase == phase and e.state == 'draft')
                new_id = vals[field_name]
                if assigned and new_id and assigned.responsible_id.id != new_id:
                    assigned.sudo().with_context(tracking_disable=True).write({'responsible_id': new_id})
        if vals.get('state') == 'purchase':
            self._cun_try_supplier_eval_sync('order_confirmed')
        elif vals.get('state') == 'done':
            self._cun_try_supplier_eval_sync('order_completed')
        return result

    def action_cun_open_my_supplier_evaluation(self):
        self.ensure_one()
        if not self.cun_requisition_id or self.state not in ('purchase', 'done'):
            raise UserError(_('Las evaluaciones corresponden a una OC confirmada de requisición CUN.'))
        # Si ya existe la evaluación del usuario, abrirla directamente.
        # Evitar que una recuperación técnica fallida oculte una encuesta real.
        current = self.cun_supplier_evaluation_ids.filtered(
            lambda ev: ev._cun_user_can_answer() and ev.state == 'draft'
            and (ev.trigger_event != 'receipt_signed'
                 or self._cun_has_signed_receipt_for_eval()))[:1]
        if current:
            return current._action_evaluation_modal()
        if self.cun_requisition_id and self.state in ('purchase', 'done'):
            for event in ('order_confirmed', 'receipt_signed', 'invoice_created', 'invoice_posted', 'order_completed'):
                if self._cun_eval_event_has_happened(event):
                    self._cun_try_supplier_eval_sync(event)
            self._cun_reconcile_initial_evaluator()
        evaluation = self.cun_supplier_evaluation_ids.filtered(
            lambda e: e._cun_user_can_answer() and e.state == 'draft'
            and (e.trigger_event != 'receipt_signed'
                 or self._cun_has_signed_receipt_for_eval()))[:1]
        if not evaluation:
            raise UserError(_('No hay una evaluación CUN activada que pueda responder en esta OC. Revise la fase, el evaluador y el hito correspondiente.'))
        return evaluation._action_evaluation_modal()

    def action_cun_open_supplier_evaluations(self):
        self.ensure_one()
        if not self.cun_requisition_id:
            raise UserError(_('Esta funcionalidad aplica exclusivamente a las órdenes del flujo CUN.'))
        # Activación manual, si el administrador eligió ese momento.
        self.sudo()._cun_ensure_supplier_evaluations('manual')
        return {
            'type': 'ir.actions.act_window', 'name': _('Evaluaciones de proveedor – %s') % self.name,
            'res_model': 'cun.supplier.evaluation', 'view_mode': 'list,form',
            'domain': [('order_id', '=', self.id)],
            'context': {'create': False, 'default_order_id': self.id},
            'target': 'current',
        }


class StockPickingSupplierEvaluation(models.Model):
    _inherit = 'stock.picking'

    def _action_done(self):
        result = super()._action_done()
        receipts = self.filtered(
            lambda p: p.state == 'done' and p.cun_central_receiver_signature)
        orders = receipts.mapped('move_ids.purchase_line_id.order_id').filtered('cun_requisition_id')
        orders._cun_try_supplier_eval_sync('receipt_signed')
        for picking in self.filtered(
                lambda p: p.state == 'done' and p.return_id
                and p.location_dest_id.usage == 'supplier'
                and p.move_ids.filtered(lambda m: m.to_refund)):
            # The return moves keep their native purchase_line_id; the fallback
            # to the original picking covers custom return types as well.
            affected = (picking.move_ids.purchase_line_id.order_id
                        | picking.return_id.move_ids.purchase_line_id.order_id)
            affected.filtered('cun_requisition_id')._cun_reset_after_full_supplier_return(picking)
        return result

    def action_cancel(self):
        # Primero Odoo: solo las recepciones realmente canceladas dejan de ser
        # hito. Una devolución registrada NO equivale a cancelar el recibido.
        orders = self.mapped('move_ids.purchase_line_id.order_id').filtered('cun_requisition_id')
        result = super().action_cancel()
        orders._cun_reconcile_cancelled_eval_events(('receipt_signed',))
        return result


class ServiceMovementSupplierEvaluation(models.Model):
    _inherit = 'cun.purchase.service.movement'

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        orders = records.filtered(lambda r: r.operation == 'receive' and r.signed_at).mapped('order_id')
        orders._cun_try_supplier_eval_sync('receipt_signed')
        return records


class LegacyServiceReceiptSupplierEvaluation(models.Model):
    _inherit = 'cun.purchase.service.receipt'

    def write(self, vals):
        result = super().write(vals)
        if vals.get('state') == 'signed':
            self.mapped('order_id')._cun_try_supplier_eval_sync('receipt_signed')
        return result


class AccountMoveSupplierEvaluation(models.Model):
    _inherit = 'account.move'

    def _cun_sync_created_supplier_bills(self):
        # No global account.move restrictions or side effects on non-CUN bills.
        bills = self.filtered(lambda m: m.move_type == 'in_invoice' and m.state != 'cancel')
        orders = bills.mapped('invoice_line_ids.purchase_line_id.order_id').filtered('cun_requisition_id')
        orders._cun_try_supplier_eval_sync('invoice_created')

    @api.model_create_multi
    def create(self, vals_list):
        bills = super().create(vals_list)
        bills._cun_sync_created_supplier_bills()
        return bills

    def write(self, vals):
        affected_orders = self.env['purchase.order']
        cancellation = []
        service_orders = self.env['purchase.order']
        if vals.get('state') == 'cancel':
            service_orders = self.mapped('invoice_line_ids').filtered(
                lambda line: line.purchase_line_id.product_id.type == 'service'
            ).mapped('purchase_line_id.order_id').filtered('cun_requisition_id')
        if 'state' in vals or 'invoice_line_ids' in vals or 'move_type' in vals:
            affected_orders = self.mapped('invoice_line_ids.purchase_line_id.order_id').filtered('cun_requisition_id')
        if vals.get('state') == 'cancel':
            for bill in self.filtered(lambda m: m.move_type == 'in_invoice' and m.state != 'cancel'):
                cancellation.append((bill.display_name, bill.state,
                    bill.invoice_line_ids.purchase_line_id.order_id.filtered('cun_requisition_id')))
        result = super().write(vals)
        for invoice_name, previous_state, orders in cancellation:
            orders._cun_refresh_after_invoice_change()
            (orders & service_orders)._cun_mark_reconfirmation_after_bill_loss()
            # Un cambio real de factura invalida únicamente las encuestas que
            # dependen de ella; las encuestas iniciales/recibidos no se alteran.
            events = ('invoice_created', 'invoice_posted') if previous_state == 'posted' else ('invoice_created',)
            orders._cun_invalidate_evaluations_for_changed_invoice(events, invoice_name)
        # La factura puede perder su vínculo al editar líneas antes de cancelarse.
        if affected_orders or 'state' in vals or 'invoice_line_ids' in vals or 'move_type' in vals:
            affected_orders |= self.mapped('invoice_line_ids.purchase_line_id.order_id').filtered('cun_requisition_id')
            affected_orders._cun_reconcile_cancelled_eval_events(('invoice_created', 'invoice_posted'))
        if 'invoice_line_ids' in vals or 'move_type' in vals:
            self._cun_sync_created_supplier_bills()
        return result

    def unlink(self):
        orders = self.mapped('invoice_line_ids.purchase_line_id.order_id').filtered('cun_requisition_id')
        service_orders = self.mapped('invoice_line_ids').filtered(
            lambda line: line.purchase_line_id.product_id.type == 'service'
        ).mapped('purchase_line_id.order_id').filtered('cun_requisition_id')
        names = ', '.join(self.mapped('display_name'))
        result = super().unlink()
        orders._cun_refresh_after_invoice_change()
        service_orders._cun_mark_reconfirmation_after_bill_loss()
        orders._cun_invalidate_evaluations_for_changed_invoice(
            ('invoice_created',), names or _('Borrador eliminado'))
        orders._cun_reconcile_cancelled_eval_events(('invoice_created', 'invoice_posted'))
        return result

    def _post(self, soft=True):
        result = super()._post(soft=soft)
        posted = self.filtered(lambda m: m.state == 'posted' and m.move_type == 'in_invoice')
        # Odoo 19 uses account.move.line.purchase_line_id (Many2one).
        # Keep the hook scoped to posted supplier bills tied to CUN requisitions.
        orders = posted.mapped('invoice_line_ids.purchase_line_id.order_id').filtered('cun_requisition_id')
        orders._cun_try_supplier_eval_sync('invoice_posted')
        return result


class CunSupplierEvaluationAnswerWizard(models.TransientModel):
    """Una única confirmación atómica; cerrar el modal nunca finaliza."""
    _name = 'cun.supplier.evaluation.answer.wizard'
    _description = 'Responder y finalizar evaluación CUN'

    evaluation_id = fields.Many2one('cun.supplier.evaluation', required=True,
                                    readonly=True, ondelete='cascade')
    order_id = fields.Many2one('purchase.order', related='evaluation_id.order_id', readonly=True)
    phase = fields.Selection(related='evaluation_id.phase', string='Fase', readonly=True)
    partner_id = fields.Many2one('res.partner', related='evaluation_id.partner_id', readonly=True)
    responsible_id = fields.Many2one('res.users', related='evaluation_id.responsible_id', readonly=True)
    answer_ids = fields.One2many('cun.supplier.evaluation.answer.wizard.line',
                                 'wizard_id', string='Preguntas')
    notes = fields.Text(string='Observaciones generales')
    resume_step = fields.Selection([
        ('none', 'Solo finalizar evaluación'),
        ('send_order', 'Continuar envío OC CUN'),
        ('create_bill', 'Continuar factura OC CUN'),
    ], default='none', required=True, readonly=True)

    def action_save_and_finish(self):
        self.ensure_one()
        evaluation = self.evaluation_id.exists()
        if not evaluation:
            raise UserError(_('No existe la evaluación que intenta responder.'))
        evaluation._check_evaluator()
        if evaluation.state != 'draft':
            raise UserError(_('Esta evaluación ya fue finalizada.'))
        answer_map = {row.evaluation_line_id.id: row for row in self.answer_ids}
        expected = set(evaluation.line_ids.ids)
        if set(answer_map) != expected or len(self.answer_ids) != len(expected):
            raise UserError(_('La encuesta cambió durante el diligenciamiento. Vuelva a abrirla.'))
        missing = []
        valid = 0
        for line in evaluation.line_ids:
            answer = answer_map[line.id]
            if not answer.rating:
                missing.append(line.question)
            else:
                valid += 1
        if missing:
            raise UserError(_('Responda todas las preguntas antes de guardar y finalizar:\n%s')
                            % '\n'.join('• %s' % q for q in missing))
        if not valid:
            raise UserError(_('No es posible marcar todas las preguntas como No aplica.'))
        # Si la validación de precios o cualquier otra falla al cerrar, Odoo
        # revierte toda esta transacción: no quedan respuestas a medio cerrar.
        for original in evaluation.line_ids:
            answer = answer_map[original.id]
            vals = {'not_applicable': False, 'rating': answer.rating}
            if (original.not_applicable != vals['not_applicable']
                    or original.rating != vals['rating']):
                original.write(vals)
        evaluation.write({'notes': self.notes or False})
        evaluation.action_submit()
        if (evaluation.phase == 'closing' and self.env.context.get('cun_followup_vendor_bill_order_id')
                == evaluation.order_id.id and self.resume_step == 'none'):
            # El borrador existe antes del modal. Abrirlo solo DESPUÉS de
            # guardar la nota; no se vuelve a crear ni se duplica la factura.
            return evaluation.order_id.action_view_invoice()
        # Reanudar la acción específica de esta OC después de finalizar,
        # sin tocar otros procesos ni enviar correos automáticamente.
        if self.resume_step == 'send_order':
            if evaluation.blocking_step != 'send_order' or not evaluation.order_id.cun_requisition_id:
                raise AccessError(_('La evaluación no corresponde al paso de envío CUN.'))
            # Se retorna el asistente de envío sin ejecutarlo en esta misma
            # transacción. Así un correo faltante o una condición contractual
            # no revierte la evaluación que se acaba de finalizar.
            if self.env.user.has_group('purchase.group_purchase_user'):
                return {
                    'name': _('Enviar Orden de compra CUN'),
                    'type': 'ir.actions.act_window',
                    'res_model': 'cun.purchase.order.send.wizard',
                    'view_mode': 'form',
                    'views': [(self.env.ref(
                        'cun_erp_provider_management.cun_purchase_order_send_wizard_view_form').id, 'form')],
                    'target': 'new',
                    'context': {
                        **self.env.context,
                        'default_order_id': evaluation.order_id.id,
                        'active_id': evaluation.order_id.id,
                        'active_model': 'purchase.order',
                    },
                }
            # Responder no exige rol de Compras. Si el evaluador pertenece a
            # otra área, completa la encuesta sin intentar enviar por él.
            return {'type': 'ir.actions.act_window_close'}
        if self.resume_step == 'create_bill':
            if evaluation.blocking_step != 'create_bill' or not evaluation.order_id.cun_requisition_id:
                raise AccessError(_('La evaluación no corresponde al paso de facturación CUN.'))
            # La creación real de factura se realiza con el botón de la OC,
            # en una llamada separada: evita perder la encuesta si hay otro
            # bloqueo nativo o contractual de facturación.
            return {'type': 'ir.actions.act_window_close'}
        return {'type': 'ir.actions.act_window_close'}


class CunSupplierEvaluationAnswerWizardLine(models.TransientModel):
    _name = 'cun.supplier.evaluation.answer.wizard.line'
    _description = 'Respuesta temporal para evaluación CUN'
    _order = 'id'

    wizard_id = fields.Many2one('cun.supplier.evaluation.answer.wizard',
                                required=True, ondelete='cascade')
    evaluation_line_id = fields.Many2one('cun.supplier.evaluation.line', required=True,
                                        readonly=True)
    question = fields.Text(string='Pregunta', readonly=True)
    weight = fields.Float(string='Peso (%)', readonly=True, digits=(7, 2))
    allow_na = fields.Boolean(string='Admite N/A', readonly=True)
    not_applicable = fields.Boolean(string='No aplica')
    rating = fields.Selection(
        selection=lambda self: self.env['cun.supplier.evaluation.grade'].selection_options(),
        string='Calificación')
    help_text = fields.Char(string='Ayuda', readonly=True)

    @api.onchange('not_applicable')
    def _onchange_na(self):
        if self.not_applicable:
            self.rating = False
