"""Opt-in per-product award. Legacy single-winner path remains untouched."""
from odoo import api, fields, models, _
from markupsafe import Markup, escape
from urllib.parse import quote
import logging
from ..services.url_service import CunUrlService
from .cun_requisition_quotation import _normalized_vat

_logger = logging.getLogger(__name__)
from odoo.exceptions import UserError, ValidationError


class CunMultiAwardRequest(models.Model):
    _inherit = 'approval.request'

    cun_award_mode = fields.Selection([('single', 'Un proveedor para toda la requisición'),
                                       ('product', 'Un proveedor ganador por producto')],
                                      string='Modalidad de adjudicación', default='single', copy=False, tracking=True)

    def _cun_validate_adjudication_payload(self):
        self.ensure_one()
        if self.cun_award_mode != 'product':
            return super()._cun_validate_adjudication_payload()
        if self.request_status != 'approved' or self.cun_procurement_state != 'proposal_evaluation':
            raise UserError(_('La requisición debe estar aprobada y en evaluación de ofertas.'))
        if not self.cun_selection_reason or not self.cun_selection_reason.strip():
            raise ValidationError(_('Indique una justificación general de la adjudicación.'))
        validator = self.cun_adjudication_validator_user_id
        group = self.env.ref('cun_erp_provider_management.group_cun_adjudication_validator', raise_if_not_found=False)
        if not validator or not group or group not in validator.all_group_ids or self.company_id not in validator.company_ids:
            raise ValidationError(_('Seleccione un validador de adjudicación CUN de esta compañía.'))
        if not self.product_line_ids:
            raise ValidationError(_('La requisición no tiene productos.'))
        for line in self.product_line_ids:
            winner = line.cun_awarded_vendor_id
            if not winner or winner.request_id != self:
                raise ValidationError(_('Seleccione un proveedor válido para cada producto: %s') % line.display_name)
            if winner.proposal_state not in ('received','winner') or not winner.proposal_pdf_available:
                raise ValidationError(_('El proveedor %s no tiene una oferta PDF válida.') % winner.display_name)
            if not winner.proposal_submitted_at or not self.cun_quotation_deadline or winner.proposal_submitted_at > self.cun_quotation_deadline:
                raise ValidationError(_('La oferta de %s no fue recibida en plazo.') % winner.display_name)
            if line.cun_awarded_price_unit <= 0:
                raise ValidationError(_('Ingrese el precio adjudicado de %s.') % line.display_name)
        if self.cun_total_approved_budget <= 0 or self.cun_adjudication_total_amount <= 0 or self.cun_adjudication_total_amount > self.cun_total_approved_budget:
            raise ValidationError(_('La adjudicación debe ser positiva y no superar el presupuesto aprobado.'))
        return True

    def action_cun_approve_adjudication(self):
        self.ensure_one()
        if self.cun_award_mode != 'product':
            result = super().action_cun_approve_adjudication()
            if self.cun_procurement_state == 'waiting_provider_registration' and not self._cun_get_linked_purchase_orders().filtered(lambda o: o.state != 'cancel'):
                winner = self.cun_proposed_winner_invitation_id
                if winner:
                    self._cun_prepare_single_candidate_draft(winner)
            return result
        if not self.cun_can_validate_adjudication or self.cun_adjudication_state != 'pending_validation':
            raise UserError(_('Solo el validador asignado puede aprobar una adjudicación pendiente.'))
        self._cun_validate_adjudication_payload()
        winners = self.product_line_ids.mapped('cun_awarded_vendor_id')
        invitations = self.cun_quotation_vendor_ids.sudo()
        (invitations - winners).with_context(cun_invitation_system_write=True).write({'proposal_state':'not_selected'})
        winners.with_context(cun_invitation_system_write=True).write({'proposal_state':'winner'})
        # Each purchase order resolves its own supplier. A pending supplier must
        # not block purchase orders belonging to already approved suppliers.
        self._cun_complete_flow_activities('validate_adjudication', feedback=_('Adjudicación por producto validada.'))
        self._cun_clear_adjudication_activities()
        self.sudo().with_context(cun_skip_procurement_transition=True).write({
            'cun_adjudication_state':'approved',
            'cun_adjudication_validated_at':fields.Datetime.now(),
            'cun_adjudication_validated_by_id':self.env.user.id,
            'cun_procurement_state':'ready_for_rfq',
            'cun_winner_partner_id':False,
        })
        for invitation in invitations:
            try:
                if invitation in winners:
                    if invitation.partner_id and invitation.partner_id.cun_is_operational_supplier:
                        self._cun_send_adjudication_result_email(invitation, selected=True)
                    else:
                        self._cun_send_multi_winner_registration_email(invitation)
                else:
                    self._cun_send_adjudication_result_email(invitation, selected=False)
            except Exception as exc:
                _logger.exception('No se pudo notificar a proveedor CUN %s', invitation.id)
                self.message_post(body=_('Notificación de adjudicación pendiente para %s: %s') % (invitation.name, str(exc)))
        self.message_post(body=_('Adjudicación por producto aprobada. Cada orden se preparará para su proveedor seleccionado.'))
        self._cun_auto_generate_rfq_if_ready()
        return {'type':'ir.actions.client','tag':'reload'}

    def _cun_link_approved_product_winner_partner(self, invitation, partner, application):
        """Release ONLY the draft OC(s) of this registered product winner.

        A multi-award requisition may already be at ``rfq_created``, in
        reception or even invoiced for other suppliers. Onboarding one winner
        must not rewind that global procurement status or touch other OCs.
        """
        self.ensure_one()
        if (
            self.cun_award_mode != 'product'
            or self.request_status != 'approved'
            or self.cun_adjudication_state != 'approved'
            or self.cun_procurement_state in ('cancelled', 'oc_cancelled_reaward')
            or not invitation
            or invitation.request_id != self
            or invitation.proposal_state != 'winner'
            or not any(line.cun_awarded_vendor_id == invitation for line in self.product_line_ids)
        ):
            raise ValidationError(_('El candidato ya no es ganador válido de esta adjudicación por producto.'))
        if (
            not application
            or application.state != 'approved'
            or application.cun_adjudication_request_id != self
            or application.cun_adjudication_invitation_id != invitation
            or application.company_id != self.company_id
        ):
            raise ValidationError(_('El registro aprobado no corresponde a este candidato y requisición.'))
        if (
            not partner
            or not partner.cun_is_operational_supplier
            or (partner.company_id and partner.company_id != self.company_id)
            or not _normalized_vat(invitation.vat)
            or _normalized_vat(partner.vat) != _normalized_vat(invitation.vat)
            or _normalized_vat(application.vat) != _normalized_vat(invitation.vat)
        ):
            raise ValidationError(_('La identificación o aprobación del proveedor no coincide con el candidato ganador.'))

        orders = self._cun_get_linked_purchase_orders().sudo().filtered(
            lambda order: order.state != 'cancel'
            and order.cun_pending_winner_invitation_id == invitation
        )
        # Never change the supplier of a confirmed OC or modify an unrelated
        # vendor's PO. Retrying after a successful sync is harmless.
        invalid = orders.filtered(
            lambda order: order.partner_id != partner
            and order.state not in ('draft', 'sent')
        )
        if invalid:
            raise ValidationError(_('No se puede sustituir el proveedor de una OC confirmada.'))
        pending_orders = orders.filtered(lambda order: order.partner_id != partner)
        if pending_orders:
            pending_orders.sudo().write({'partner_id': partner.id})

        if invitation.partner_id != partner or invitation.provider_type != 'existing':
            invitation.sudo().with_context(cun_invitation_system_write=True).write({
                'provider_type': 'existing',
                'partner_id': partner.id,
                'name': partner.name,
                'vat': partner.vat,
                'email': partner.email,
                'phone': partner.phone or partner.mobile,
            })

        application._cun_complete_provider_review_activities(
            feedback=_('El proveedor ganador por producto fue aprobado y vinculado a su OC.')
        )
        if pending_orders:
            self.message_post(body=Markup(
                '<p><strong>Proveedor ganador registrado y aprobado:</strong> {}. '
                'OC actualizada(s): {}. Las demás órdenes de compra no cambian.</p>'
            ).format(escape(partner.display_name), escape(', '.join(pending_orders.mapped('name')))))
            application.message_post(body=_('Registro vinculado con la(s) OC: %s.') % ', '.join(pending_orders.mapped('name')))

        # If automatic draft-OC creation previously failed, allow the already
        # approved requisition to retry the existing guarded generator.
        if not self._cun_get_linked_purchase_orders().filtered(lambda order: order.state != 'cancel') and self.cun_procurement_state == 'ready_for_rfq':
            self._cun_auto_generate_rfq_if_ready()
        return True

    def _cun_selected_product_email_table(self, invitation):
        """Product-specific detail within the *existing* CUN email layout.

        Never include lines won by other suppliers or duplicate a second
        document after the branded footer.
        """
        self.ensure_one()
        lines = self.product_line_ids.filtered(
            lambda line: line.cun_awarded_vendor_id == invitation
        )
        if not lines:
            return Markup('')
        rows = []
        for line in lines:
            rows.append(Markup(
                '<tr>'
                '<td style="padding:9px 10px;border-bottom:1px solid #e1e8ed;">{}</td>'
                '<td style="padding:9px 10px;border-bottom:1px solid #e1e8ed;text-align:center;">{}</td>'
                '<td style="padding:9px 10px;border-bottom:1px solid #e1e8ed;text-align:right;">{}</td>'
                '</tr>'
            ).format(
                escape(line.product_id.display_name or line.display_name),
                escape('%g' % (line.quantity or 0.0)),
                escape(self._cun_comparator_format_money(line.cun_awarded_price_unit)),
            ))
        return Markup(
            '<div style="margin:20px 0;">'
            '<h3 style="font-size:16px;color:#17659b;margin:0 0 12px;">Productos seleccionados</h3>'
            '<table style="width:100%;border-collapse:collapse;font-size:13px;">'
            '<thead style="background:#edf5f8;color:#263238;">'
            '<tr><th style="text-align:left;padding:9px 10px;">Producto</th>'
            '<th style="text-align:center;padding:9px 10px;">Cantidad</th>'
            '<th style="text-align:right;padding:9px 10px;">Precio unitario</th></tr>'
            '</thead><tbody>{}</tbody></table></div>'
        ).format(Markup('').join(rows))

    def _cun_build_adjudication_result_email_body(self, invitation, selected):
        body = super()._cun_build_adjudication_result_email_body(invitation, selected)
        if not selected or self.cun_award_mode != 'product':
            return body
        detail = self._cun_selected_product_email_table(invitation)
        if not detail:
            return body
        # The original footer must remain at the end of the same email.
        anchor = '<div style="margin-top:20px;padding:14px;background:'
        if anchor not in str(body):
            return body
        return Markup(str(body).replace(anchor, str(detail) + anchor, 1))

    def _cun_prepare_single_candidate_draft(self, winner):
        """Preserve old onboarding but let buyer see the blocked draft OC."""
        self.ensure_one()
        draft_contact = self.env['res.partner'].sudo().create({
            'name':winner.name,
            'vat':winner.vat or False,
            'email':winner.email or False,
            'phone':winner.phone or False,
            'supplier_rank':0,
            'company_id':self.company_id.id,
        })
        now = fields.Datetime.now()
        order = self.env['purchase.order'].sudo().with_context(skip_uom_conversion=True,cun_po_line_system_write=True).create({
            'partner_id':draft_contact.id,
            'company_id':self.company_id.id,
            'currency_id':self._cun_get_cop_currency().id,
            'date_order':now,
            'origin':_('Requisición %s') % self.name,
            'cun_requisition_id':self.id,
            'cun_pending_winner_invitation_id':winner.id,
            'cun_contract_flow_v2':False,
            'cun_is_initial_award_order':True,
            'cun_require_initial_act':False,
            'cun_require_final_act':False,
            'order_line':[(0,0,self._cun_prepare_purchase_order_line_vals(line,now)) for line in self.product_line_ids],
        })
        self.message_post(body=_('OC %s creada en borrador y bloqueada hasta la aprobación del proveedor %s.') % (order.name,winner.name))
        return order

    def _cun_sync_post_purchase_flow(self):
        for request in self:
            orders = request.cun_purchase_order_ids.sudo().filtered(lambda o: o.state != 'cancel')
            if request.cun_award_mode != 'product' and len(orders) <= 1:
                super(CunMultiAwardRequest, request)._cun_sync_post_purchase_flow()
                continue
            if not orders:
                continue
            confirmed = orders.filtered(lambda o: o.state in ('purchase','done'))
            if not confirmed:
                state = 'rfq_created'
            elif len(confirmed) < len(orders):
                state = 'purchase_order'
            else:
                all_lines = confirmed.mapped('order_line').filtered(lambda l: not l.display_type and l.product_id.type == 'consu')
                delivered_all = all((l.qty_received or 0.0) + 1e-6 >= (l.product_qty or 0.0) for l in all_lines)
                delivered_any = any((l.qty_received or 0.0) > 0 for l in all_lines)
                bills = confirmed.mapped('invoice_ids').filtered(lambda b: b.move_type == 'in_invoice' and b.state != 'cancel')
                if not bills:
                    state = 'receipt_completed' if all_lines and delivered_all else ('receipt_partial' if delivered_any else 'purchase_order')
                elif any(b.state == 'draft' for b in bills):
                    state = 'vendor_bill_draft'
                elif all(o.invoice_status == 'invoiced' for o in confirmed) and all(b.state == 'posted' and b.payment_state == 'paid' for b in bills):
                    state = 'paid'
                elif any(b.payment_state in ('paid','partial','in_payment') for b in bills):
                    state = 'payment_partial'
                else:
                    state = 'vendor_bill_posted'
            if request.cun_procurement_state != state:
                request.with_context(cun_skip_procurement_transition=True,cun_rfq_system_write=True).sudo().write({'cun_procurement_state':state})
                request.message_post(body=_('Estado consolidado de %s OC de la requisición actualizado: %s.') % (len(orders), state))
        return True

    def _cun_send_multi_winner_registration_email(self, invitation):
        self.ensure_one()
        if not invitation.email:
            self.message_post(body=_('El candidato ganador %s no tiene correo para registro.') % invitation.name)
            return False
        token = invitation._cun_issue_access_token()
        portal_url = CunUrlService(self.env).portal_url(
            '/proveedores/registro?adjudicacion=%s' % quote(token, safe='')
        )
        # Reuse precisely the same CUN-branded email and the selected product
        # table sent to already-registered suppliers in product-award mode.
        body = self._cun_build_adjudication_result_email_body(invitation, True)
        registration = Markup(
            '<div style="padding:14px;margin:12px 0;background:#eef6fb;'
            'border-left:4px solid #17659b;">'
            '<p style="margin:0 0 12px;">Para continuar con su orden de compra '
            'debe completar el registro y aprobación como proveedor CUN.</p>'
            '<a href="{}" style="display:inline-block;background:#17659b;'
            'color:#fff;text-decoration:none;padding:12px 20px;'
            'border-radius:4px;font-weight:bold;">Iniciar registro de proveedor</a>'
            '</div>'
        ).format(escape(portal_url))
        anchor = '<div style="margin-top:20px;padding:14px;background:'
        body = Markup(str(body).replace(anchor, str(registration) + anchor, 1))
        mail = self.env['mail.mail'].sudo().create({
            'subject': _('Propuesta seleccionada - Registro de proveedor requerido - %s') % self.name,
            'email_from': (
                self.company_id.partner_id.email_formatted
                or self.env.user.email_formatted or self.env.user.email
            ),
            'email_to': invitation.email,
            'body_html': body,
            'auto_delete': False,
        })
        mail.send(raise_exception=False)
        self.message_post(body=_('Enlace seguro de registro emitido al proveedor candidato %s. No se publica el token.') % invitation.name)
        return True

    def _cun_generate_rfq(self, automatic=False):
        self.ensure_one()
        if self.cun_award_mode != 'product':
            # A previously prepared candidate draft is released rather than
            # duplicated when CUN approves the onboarding request.
            old = self._cun_get_linked_purchase_orders().filtered(lambda o: o.state in ('draft','sent') and o.cun_pending_winner_invitation_id)
            approved = self.cun_winner_partner_id
            if len(old) == 1 and approved and approved.cun_is_operational_supplier:
                old.sudo().write({'partner_id':approved.id})
                self.with_context(cun_skip_procurement_transition=True,cun_rfq_system_write=True).sudo().write({'cun_procurement_state':'rfq_created'})
                self.message_post(body=_('OC %s desbloqueada tras la aprobación del proveedor.') % old.name)
                return old
            original = super()._cun_generate_rfq(automatic=automatic)
            if original:
                original.sudo().with_context(cun_act_selection_system_write=True).write({
                    'cun_contract_flow_v2': False,
                    'cun_is_initial_award_order': True,
                    'cun_require_initial_act': False,
                    'cun_require_final_act': False,
                })
            return original
        if not automatic:
            self._cun_check_can_generate_rfq()
        if self.request_status != 'approved' or self.cun_adjudication_state != 'approved' or self.cun_procurement_state != 'ready_for_rfq':
            raise UserError(_('La adjudicación por producto aún no está lista para OC.'))
        existing = self._cun_get_linked_purchase_orders().filtered(lambda p: p.state != 'cancel')
        if existing:
            raise UserError(_('La requisición ya tiene órdenes de compra. No se crearán duplicados.'))
        grouped = {}
        pending_contacts = {}
        if not self.cun_quoting_user_id:
            raise ValidationError(_('Asigne un cotizador CUN antes de generar órdenes.'))
        for line in self.product_line_ids:
            invitation = line.cun_awarded_vendor_id
            # Partners not approved yet are intentionally NOT auto-created.
            partner = invitation.partner_id
            if not partner and invitation.id in pending_contacts:
                partner = pending_contacts[invitation.id]
            if not partner:
                # Draft-only contact: supplier_rank stays zero; it is NOT an
                # operational supplier and can never confirm an OC yet.
                partner = self.env['res.partner'].sudo().create({
                    'name': invitation.name,
                    'vat': invitation.vat or False,
                    'email': invitation.email or False,
                    'phone': invitation.phone or False,
                    'supplier_rank': 0,
                    'company_id': self.company_id.id,
                })
                pending_contacts[invitation.id] = partner
            grouped.setdefault(partner.id, []).append(line)
        purchase = self.env['purchase.order'].sudo()
        currency = self._cun_get_cop_currency()
        now = fields.Datetime.now()
        orders = purchase.browse()
        for partner_id, lines in grouped.items():
            partner = self.env['res.partner'].browse(partner_id)
            planned = fields.Datetime.add(now, days=max([x.cun_awarded_vendor_id.proposal_delivery_days or 0 for x in lines]))
            order = purchase.with_context(skip_uom_conversion=True,cun_po_line_system_write=True).create({
                'partner_id':partner.id,
                'company_id':self.company_id.id,
                'currency_id':currency.id,
                'date_order':now,
                'origin':_('Requisición %s') % self.name,
                'cun_requisition_id':self.id,
                'cun_pending_winner_invitation_id': lines[0].cun_awarded_vendor_id.id,
                'cun_contract_flow_v2':False,
                'cun_is_initial_award_order':True,
                'cun_require_initial_act':False,
                'cun_require_final_act':False,
                'cun_supplier_contract_id': False,
                'user_id':self.cun_quoting_user_id.id,
                'order_line':[(0,0,self._cun_prepare_purchase_order_line_vals(line,planned)) for line in lines],
            })
            orders |= order
        self.with_context(cun_skip_procurement_transition=True,cun_rfq_system_write=True).sudo().write({'cun_procurement_state':'rfq_created'})
        self.message_post(body=_('Se prepararon %s órdenes de compra por proveedor.') % len(orders))
        return orders


class CunMultiAwardLine(models.Model):
    _inherit = 'approval.product.line'

    cun_awarded_vendor_id = fields.Many2one(
        'cun.requisition.quotation.vendor', string='Proveedor adjudicado', copy=False,
        domain="[('request_id', '=', approval_request_id), ('proposal_state', 'in', ['received', 'winner'])]",
    )

    @api.onchange('cun_awarded_vendor_id')
    def _cun_onchange_awarded_vendor_id(self):
        """Synchronize award values even for virtual One2many edit records."""
        for line in self:
            vendor = line.cun_awarded_vendor_id
            if not vendor:
                continue
            request = line.approval_request_id
            if request and request.cun_award_mode != 'product':
                continue  # The legacy single-winner mode is unaffected.

            # An editable One2many uses a virtual NewId for the form line.
            # Proposal references target the persisted approval.product.line.
            origin = line._origin
            line_id = origin.id if origin and isinstance(origin.id, int) else False
            if not line_id:
                continue

            vendor._cun_ensure_proposal_lines()
            proposal = vendor.proposal_line_ids.filtered(
                lambda item: item.request_line_id.id == line_id
            )[:1]
            if not proposal:
                # Prevent carrying a different provider's old price/taxes.
                line.update({
                    'cun_awarded_price_unit': 0.0,
                    'cun_awarded_tax_ids': [(5, 0, 0)],
                })
                continue

            persisted_request = request._origin if request and request._origin else request
            if not persisted_request:
                persisted_request = vendor.request_id
            values, _warning = persisted_request._cun_values_from_proposal_line_for_award(proposal)
            line.update(values)


class CunPendingWinnerOrder(models.Model):
    _inherit = 'purchase.order'
    cun_pending_winner_invitation_id = fields.Many2one('cun.requisition.quotation.vendor', string='Oferta adjudicada CUN', readonly=True, copy=False)
    cun_pending_supplier_approval = fields.Boolean(compute='_compute_cun_pending_supplier_approval')

    @api.depends('partner_id','partner_id.supplier_rank','cun_pending_winner_invitation_id')
    def _compute_cun_pending_supplier_approval(self):
        for order in self:
            order.cun_pending_supplier_approval = bool(order.cun_pending_winner_invitation_id and not order.partner_id.cun_is_operational_supplier)

    def action_cun_resolve_pending_supplier(self):
        self.ensure_one()
        invitation = self.cun_pending_winner_invitation_id
        if not invitation:
            raise UserError(_('Esta OC no tiene una invitación de proveedor asociada.'))
        import re
        vat = re.sub(r'[^0-9a-zA-Z]', '', invitation.vat or '').upper()
        if not vat:
            raise UserError(_('El candidato ganador no tiene identificación/NIT para verificar.'))
        candidates = self.env['res.partner'].sudo().search([
            ('supplier_rank','>',0),('active','=',True),('company_id','in',[False,self.company_id.id])
        ])
        matches = candidates.filtered(lambda p: re.sub(r'[^0-9a-zA-Z]', '', p.vat or '').upper() == vat)
        if len(matches) != 1:
            raise UserError(_('No hay exactamente un proveedor aprobado CUN con NIT %s. Mantenga la OC en borrador hasta resolverlo.') % invitation.vat)
        self.write({'partner_id':matches.id})
        self.message_post(body=_('OC vinculada al proveedor aprobado %s. Se mantienen los precios adjudicados.') % matches.display_name)
        return {'type':'ir.actions.client','tag':'reload'}

