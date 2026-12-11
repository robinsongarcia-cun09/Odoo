"""Clasificación informativa: solo proveedores existentes, OC CUN cerradas evaluadas.

Calcula el promedio del semestre más reciente de esa compañía; no tiene
ningún efecto de bloqueo ni se asigna a candidatos nuevos.
"""
from collections import defaultdict
from odoo import api, fields, models


class ResPartnerCunEvaluationLabel(models.Model):
    _inherit = 'res.partner'

    cun_supplier_eval_label = fields.Char(string='Evaluación CUN',
                                          compute='_compute_cun_supplier_eval_label')
    cun_supplier_eval_detail = fields.Char(string='Detalle de evaluación CUN',
                                           compute='_compute_cun_supplier_eval_label')
    cun_supplier_eval_total = fields.Char(string='Total evaluación CUN',
                                         compute='_compute_cun_supplier_eval_label')
    cun_supplier_eval_oc_count = fields.Integer(string='OC evaluadas CUN',
                                               compute='_compute_cun_supplier_eval_label')
    cun_supplier_eval_period = fields.Char(string='Semestre evaluación CUN',
                                         compute='_compute_cun_supplier_eval_label')
    cun_supplier_evaluation_history_ids = fields.Many2many(
        'cun.supplier.evaluation', string='Historial de evaluaciones CUN',
        compute='_compute_cun_supplier_evaluation_history_ids',
        help='Encuestas de órdenes CUN del proveedor comercial en la compañía activa, '
             'según las autorizaciones del usuario.')
    cun_supplier_eval_color = fields.Selection([
        ('success', 'Verde'), ('info', 'Azul'), ('warning', 'Ámbar'),
        ('danger', 'Rojo'), ('muted', 'Gris')], compute='_compute_cun_supplier_eval_label')

    @api.depends('supplier_rank', 'commercial_partner_id')
    @api.depends_context('company')
    def _compute_cun_supplier_eval_label(self):
        for partner in self:
            partner.cun_supplier_eval_label = False
            partner.cun_supplier_eval_detail = False
            partner.cun_supplier_eval_color = 'muted'
            partner.cun_supplier_eval_total = '—'
            partner.cun_supplier_eval_oc_count = 0
            partner.cun_supplier_eval_period = False
        eligible = self.filtered(lambda p: p.supplier_rank > 0)
        if not eligible:
            return
        commercial_ids = eligible.mapped('commercial_partner_id').ids
        orders = self.env['purchase.order'].sudo().search([
            ('partner_id', 'child_of', commercial_ids),
            ('company_id', '=', self.env.company.id),
            ('cun_requisition_id', '!=', False),
            ('state', 'in', ('purchase', 'done')),
            ('cun_supplier_eval_complete', '=', True),
        ], order='date_order desc, id desc')
        by_partner = defaultdict(list)
        for order in orders:
            by_partner[order.partner_id.commercial_partner_id.id].append(order)
        categories = self.env['cun.supplier.evaluation.band'].sudo().search([
            ('active', '=', True)], order='minimum_score desc')
        for partner in eligible:
            previous = by_partner.get(partner.commercial_partner_id.id, [])
            if not previous:
                partner.cun_supplier_eval_label = 'Sin evaluación CUN'
                continue
            latest_period = previous[0].cun_supplier_eval_period
            recent = [order for order in previous
                      if order.cun_supplier_eval_period == latest_period]
            score = sum(order.cun_supplier_eval_score for order in recent) / len(recent)
            partner.cun_supplier_eval_total = '%.2f/100' % score
            partner.cun_supplier_eval_oc_count = len(recent)
            partner.cun_supplier_eval_period = latest_period
            category = next((band for band in categories
                             if score + 0.00001 >= band.minimum_score), self.env['cun.supplier.evaluation.band'])
            partner.cun_supplier_eval_label = category.name if category else 'Sin clasificación'
            partner.cun_supplier_eval_color = category.color if category else 'muted'
            partner.cun_supplier_eval_detail = '%0.2f/100 · %s · %s OC' % (
                score, latest_period or '-', len(recent))


    @api.depends('commercial_partner_id')
    @api.depends_context('company', 'uid')
    def _compute_cun_supplier_evaluation_history_ids(self):
        for partner in self:
            if not partner.supplier_rank:
                partner.cun_supplier_evaluation_history_ids = False
                continue
            # Buscar con el usuario real preserva ir.rule y grupos existentes.
            # Los totales consolidados usan el mismo conjunto global del
            # comparador pero una encuesta individual necesita permiso de lectura.
            evaluations = self.env['cun.supplier.evaluation'].search([
                ('partner_id', 'child_of', partner.commercial_partner_id.id),
                ('company_id', '=', self.env.company.id),
            ], order='order_id desc, phase, id')
            partner.cun_supplier_evaluation_history_ids = evaluations


    def _cun_supplier_evaluation_domain(self):
        self.ensure_one()
        return [
            ('partner_id', 'child_of', self.commercial_partner_id.id),
            ('company_id', '=', self.env.company.id),
        ]

    def action_cun_open_supplier_evaluation_history(self):
        """Native list search and pager; do not sudo individual evaluations."""
        self.ensure_one()
        if not self.env.user.has_group('purchase.group_purchase_user'):
            from odoo.exceptions import AccessError
            raise AccessError('Se requiere permiso de Compras para ver evaluaciones CUN.')
        return {
            'type': 'ir.actions.act_window',
            'name': 'Historial de evaluaciones CUN — %s' % self.display_name,
            'res_model': 'cun.supplier.evaluation',
            'view_mode': 'list,form',
            'domain': self._cun_supplier_evaluation_domain(),
            'context': {'create': False},
            'target': 'current',
            'limit': 10,
        }

    def action_cun_open_supplier_evaluation_audit(self):
        """Immutable snapshots from returns/cancellations, paged and scoped."""
        self.ensure_one()
        if not self.env.user.has_group('purchase.group_purchase_user'):
            from odoo.exceptions import AccessError
            raise AccessError('Se requiere permiso de Compras para ver evaluaciones CUN.')
        return {
            'type': 'ir.actions.act_window',
            'name': 'Ciclos de evaluación anulados — %s' % self.display_name,
            'res_model': 'cun.supplier.evaluation.audit',
            'view_mode': 'list,form',
            'domain': self._cun_supplier_evaluation_domain(),
            'context': {'create': False},
            'target': 'current',
            'limit': 10,
        }


class CunRequisitionQuotationVendorEvaluationLabel(models.Model):
    _inherit = 'cun.requisition.quotation.vendor'

    cun_supplier_eval_label = fields.Char(string='Clasificación CUN',
                                          compute='_compute_cun_supplier_eval_label')
    cun_supplier_eval_color = fields.Selection([
        ('success', 'Verde'), ('info', 'Azul'), ('warning', 'Ámbar'),
        ('danger', 'Rojo'), ('muted', 'Gris')], compute='_compute_cun_supplier_eval_label')
    cun_supplier_eval_detail = fields.Char(string='Evaluación / período',
                                           compute='_compute_cun_supplier_eval_label')

    @api.depends('partner_id', 'provider_type', 'request_id.company_id')
    def _compute_cun_supplier_eval_label(self):
        for invitation in self:
            partner = (invitation.partner_id.with_company(invitation.company_id)
                       if invitation.provider_type == 'existing' and invitation.company_id else False)
            invitation.cun_supplier_eval_label = partner.cun_supplier_eval_label if partner else False
            invitation.cun_supplier_eval_color = partner.cun_supplier_eval_color if partner else 'muted'
            invitation.cun_supplier_eval_detail = partner.cun_supplier_eval_detail if partner else False
