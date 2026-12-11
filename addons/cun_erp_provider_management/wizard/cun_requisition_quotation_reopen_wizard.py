from markupsafe import Markup, escape

from odoo import _, fields, models
from odoo.exceptions import UserError, ValidationError


class CunRequisitionQuotationReopenWizard(models.TransientModel):
    _name = "cun.requisition.quotation.reopen.wizard"
    _description = "Reabrir recepción de propuestas CUN"

    request_id = fields.Many2one(
        "approval.request",
        string="Requisición",
        required=True,
        readonly=True,
    )
    reopen_mode = fields.Selection(
        [
            ("quotation", "Reabrir recepción de propuestas"),
            ("after_po_cancel", "Reabrir adjudicación después de OC cancelada"),
        ],
        string="Modo",
        default="quotation",
        required=True,
        readonly=True,
    )
    selected_invitation_ids = fields.Many2many(
        "cun.requisition.quotation.vendor",
        relation="cun_req_reopen_vendor_rel",
        column1="wizard_id",
        column2="vendor_id",
        string="Proveedores a los que se reabrirá la recepción",
        help=(
            "Solo estos proveedores recibirán una nueva invitación y podrán enviar "
            "una nueva versión. Los demás conservarán su propuesta actual y quedarán "
            "cerrados para nuevas cargas durante esta reapertura."
        ),
    )
    new_deadline = fields.Datetime(
        string="Nueva fecha límite",
        required=True,
    )
    reason = fields.Text(
        string="Motivo de reapertura",
        required=True,
    )

    def _check_selection(self, requisition):
        self.ensure_one()
        selected = self.selected_invitation_ids.sudo()
        if not selected:
            raise ValidationError(
                _("Seleccione al menos un proveedor al que desea reabrir la recepción.")
            )
        invalid = selected.filtered(
            lambda invitation: invitation.request_id != requisition
            or invitation.invitation_state == "cancelled"
        )
        if invalid:
            raise ValidationError(
                _("La selección contiene proveedores que no pertenecen a esta Requisición o están cancelados.")
            )
        return selected

    def _check_regular_reopen(self, requisition):
        if not self.env.user.has_group("purchase.group_purchase_manager"):
            raise UserError(_("Solo un Gerente de Compras puede reabrir la recepción."))
        if not requisition.cun_is_cpe_request or requisition.request_status != "approved":
            raise UserError(_("La Requisición debe estar aprobada."))
        if not requisition.cun_quotation_vendor_ids:
            raise UserError(_("La Requisición no tiene proveedores invitados."))
        if requisition.cun_adjudication_state == "pending_validation":
            raise UserError(_("La adjudicación ya fue enviada a validación."))

    def action_confirm(self):
        self.ensure_one()
        requisition = self.request_id.sudo()

        if self.new_deadline <= fields.Datetime.now():
            raise ValidationError(_("La nueva fecha límite debe ser futura."))

        if self.reopen_mode == "after_po_cancel":
            requisition._cun_validate_reopen_after_po_cancel()
        else:
            self._check_regular_reopen(requisition)

        selected = self._check_selection(requisition)
        all_invitations = requisition.cun_quotation_vendor_ids.sudo().filtered(
            lambda invitation: invitation.invitation_state != "cancelled"
        )
        preserved = all_invitations - selected

        # Los no seleccionados conservan intacta su propuesta/PDF, pero su
        # enlace queda en modo consulta: no pueden cargar otra versión durante
        # la nueva ventana de recepción.
        if preserved:
            preserved.with_context(cun_invitation_system_write=True).write(
                {"invitation_state": "closed"}
            )

        selected.with_context(cun_invitation_system_write=True).write(
            {
                "invitation_state": "draft",
                "email_state": "pending",
                "email_error": False,
                "whatsapp_state": "pending",
                "whatsapp_error": False,
            }
        )

        request_values = {
            "cun_quotation_deadline": self.new_deadline,
            "cun_procurement_state": "quotation_sent",
            "cun_adjudication_state": "draft",
            "cun_proposed_winner_invitation_id": False,
            "cun_selection_reason": False,
            "cun_adjudication_validator_user_id": False,
            "cun_adjudication_return_reason": False,
        }
        if self.reopen_mode == "after_po_cancel":
            request_values.update(
                {
                    "cun_winner_partner_id": False,
                    "cun_adjudication_submitted_at": False,
                    "cun_adjudication_submitted_by_id": False,
                    "cun_adjudication_validated_at": False,
                    "cun_adjudication_validated_by_id": False,
                }
            )

        requisition.with_context(
            cun_skip_procurement_transition=True,
            cun_adjudication_system_write=True,
            cun_rfq_system_write=True,
        ).write(request_values)

        requisition.product_line_ids.with_context(
            cun_adjudication_system_write=True,
            cun_rfq_system_write=True,
        ).write(
            {
                "cun_awarded_price_unit": 0.0,
                "cun_awarded_tax_ids": [(5, 0, 0)],
            }
        )

        requisition._cun_complete_flow_activities(
            "prepare_adjudication",
            "correct_adjudication",
            "provider_rejection_review",
            "purchase_reissue",
            feedback=_(
                "Actividad completada automáticamente: recepción selectiva de propuestas reabierta."
            ),
        )
        if requisition.cun_quoting_user_id:
            requisition._cun_schedule_quoting_activity(requisition.cun_quoting_user_id)

        sent = 0
        failed = 0
        for invitation in selected:
            result = invitation._cun_send_invitation_channels()
            if result["email_ok"] or result["whatsapp_ok"]:
                sent += 1
            if result["email_failed"] or result["whatsapp_failed"]:
                failed += 1

        selected_names = ", ".join(selected.mapped("name")) or "—"
        preserved_names = ", ".join(preserved.mapped("name")) or "Ninguno"
        title = (
            "Adjudicación reabierta selectivamente"
            if self.reopen_mode == "after_po_cancel"
            else "Recepción de propuestas reabierta selectivamente"
        )
        requisition.message_post(
            body=Markup(
                "<p><strong>{}</strong></p>"
                "<p><strong>Nueva fecha límite:</strong> {}<br/>"
                "<strong>Motivo:</strong> {}</p>"
                "<p><strong>Proveedores reabiertos:</strong> {}</p>"
                "<p><strong>Propuestas preservadas/cerradas:</strong> {}</p>"
                "<p>Invitaciones procesadas: <strong>{}</strong>; "
                "con algún canal en error: <strong>{}</strong>.</p>"
            ).format(
                escape(title),
                escape(fields.Datetime.to_string(self.new_deadline)),
                escape(self.reason or ""),
                escape(selected_names),
                escape(preserved_names),
                escape(str(sent)),
                escape(str(failed)),
            ),
            subtype_xmlid="mail.mt_note",
        )
        return {"type": "ir.actions.client", "tag": "reload"}
