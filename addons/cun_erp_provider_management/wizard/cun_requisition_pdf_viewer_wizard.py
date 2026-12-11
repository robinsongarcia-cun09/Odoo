from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class CunRequisitionPdfViewerWizard(models.TransientModel):
    _name = "cun.requisition.pdf.viewer.wizard"
    _description = "Visor interno PDF CUN"

    invitation_id = fields.Many2one(
        "cun.requisition.quotation.vendor",
        string="Propuesta",
        readonly=True,
    )
    invitation_pdf_kind = fields.Selection(
        [
            ("official", "PDF oficial CUN"),
            ("source", "PDF original del proveedor"),
        ],
        string="Tipo de PDF",
        default="official",
        readonly=True,
    )
    provider_document_id = fields.Many2one(
        "cun.erp.provider.document",
        string="Documento de proveedor",
        readonly=True,
    )
    change_document_id = fields.Many2one(
        "cun.erp.provider.change.document",
        string="Documento pendiente de actualización",
        readonly=True,
    )
    purchase_act_id = fields.Many2one(
        "cun.purchase.order.act",
        string="Acta de compra",
        readonly=True,
    )
    purchase_order_contract_id = fields.Many2one(
        'purchase.order', string='Contrato de OC', readonly=True,
    )
    service_receipt_id = fields.Many2one(
        "cun.purchase.service.receipt",
        string="Recibido de servicio CUN",
        readonly=True,
    )
    service_movement_id = fields.Many2one(
        "cun.purchase.service.movement", string="Movimiento de servicio CUN", readonly=True,
    )
    document_name = fields.Char(
        string="Documento",
        compute="_compute_viewer",
        readonly=True,
    )
    viewer_html = fields.Html(
        string="Visor PDF",
        compute="_compute_viewer",
        sanitize=False,
        readonly=True,
    )

    def _cun_check_single_source(self):
        self.ensure_one()
        sources = (
            bool(self.invitation_id)
            + bool(self.provider_document_id)
            + bool(self.change_document_id)
            + bool(self.purchase_act_id)
            + bool(self.service_receipt_id)
            + bool(self.service_movement_id)
            + bool(self.purchase_order_contract_id)
        )
        if sources != 1:
            raise UserError(_("El visor PDF CUN requiere exactamente un documento de origen."))

    @api.depends(
        "invitation_id", "invitation_pdf_kind", "provider_document_id", "change_document_id",
        "purchase_act_id", "service_receipt_id", "service_movement_id", "purchase_order_contract_id",
    )
    def _compute_viewer(self):
        for wizard in self:
            if not (
                wizard.invitation_id or wizard.provider_document_id
                or wizard.change_document_id or wizard.purchase_act_id or wizard.service_receipt_id
                or wizard.service_movement_id or wizard.purchase_order_contract_id
            ):
                wizard.document_name = False
                wizard.viewer_html = False
                continue

            wizard._cun_check_single_source()

            if wizard.invitation_id:
                invitation = wizard.invitation_id
                invitation.request_id._cun_check_can_view_adjudication()
                secure_invitation = invitation.sudo()
                provider_name = invitation.name or _("Proveedor")

                if wizard.invitation_pdf_kind == "source":
                    if not invitation.proposal_source_pdf_available:
                        raise UserError(_("El proveedor todavía no ha cargado un PDF original."))
                    filename = (
                        secure_invitation.proposal_source_pdf_filename
                        or _("Propuesta_proveedor.pdf")
                    )
                    url = "/cun/compras/propuesta/%s/pdf-proveedor" % invitation.id
                    document_name = _("PDF original — %s — %s") % (
                        provider_name,
                        filename,
                    )
                else:
                    if not invitation.proposal_pdf_available:
                        raise UserError(_("La propuesta todavía no tiene un PDF oficial almacenado."))
                    filename = secure_invitation.proposal_filename or _("Propuesta_CUN.pdf")
                    url = "/cun/compras/propuesta/%s/pdf" % invitation.id
                    document_name = _("PDF oficial CUN — %s — %s") % (
                        provider_name,
                        filename,
                    )
            elif wizard.provider_document_id:
                document = wizard.provider_document_id
                user = wizard.env.user
                if not (
                    user.has_group(
                        "cun_erp_provider_management.group_cun_erp_provider_approver"
                    )
                    or user.has_group("base.group_system")
                ):
                    raise UserError(
                        _("Solo un Aprobador de proveedores CUN puede consultar este documento.")
                    )

                secure_document = document.sudo()
                if not secure_document.storage_key:
                    raise UserError(_("El documento todavía no tiene un PDF almacenado."))
                filename = secure_document.filename or _("Documento.pdf")
                application_name = (
                    secure_document.application_id.display_name or _("Solicitud de proveedor")
                )
                url = "/cun/proveedores/documento/%s/pdf" % document.id
                document_name = _("%s — %s") % (application_name, filename)
            elif wizard.change_document_id:
                document = wizard.change_document_id
                user = wizard.env.user
                if not (
                    user.has_group("cun_erp_provider_management.group_cun_erp_provider_approver")
                    or user.has_group("base.group_system")
                ):
                    raise UserError(_("Solo un Aprobador CUN puede consultar este PDF."))
                secure_document = document.sudo()
                if not secure_document.storage_key or secure_document.s3_state == "deleted":
                    raise UserError(_("El documento pendiente ya no está disponible."))
                filename = secure_document.filename or _("Documento.pdf")
                document_name = _("Solicitud %s — %s") % (
                    secure_document.request_id.name or _("Cambio"), filename
                )
                url = "/cun/proveedores/cambios/documento/%s/pdf" % document.id
            elif wizard.purchase_order_contract_id:
                order = wizard.purchase_order_contract_id
                order.check_access('read')
                if not order.cun_requisition_contract_required or not order.cun_contract_pdf_available:
                    raise UserError(_('La Orden no tiene contrato PDF disponible.'))
                filename = order.cun_contract_document_filename or _('Contrato_CUN.pdf')
                url = '/cun/compras/contrato/%s/pdf' % order.id
                document_name = _('Contrato CUN — %s — %s') % (order.name, filename)
            elif wizard.service_movement_id:
                movement = wizard.service_movement_id
                movement.check_access("read")
                if not movement.pdf_storage_key:
                    raise UserError(_("El movimiento no tiene un PDF disponible."))
                filename = "%s.pdf" % movement.name
                url = "/cun/compras/servicio/%s/pdf" % movement.id
                document_name = _("Constancia de servicio — %s") % movement.name
            elif wizard.service_receipt_id:
                receipt = wizard.service_receipt_id
                # Enforce normal model ACLs and company record rules before
                # exposing the linked attachment through the authenticated
                # /web/content route. Never use sudo to bypass receipt access.
                receipt.check_access("read")
                if receipt.state != "signed" or not receipt.pdf_attachment_id:
                    raise UserError(_("El PDF firmado aún no está disponible."))
                attachment = receipt.pdf_attachment_id
                if (attachment.res_model != receipt._name
                        or attachment.res_id != receipt.id
                        or attachment.mimetype != "application/pdf"):
                    raise UserError(_("El documento PDF no corresponde al recibido seleccionado."))
                filename = attachment.name or _("Recibido_servicio_CUN.pdf")
                url = "/web/content/%s" % attachment.id
                document_name = _("Recibido firmado — %s — %s") % (
                    receipt.order_id.name or "",
                    filename,
                )
            else:
                act = wizard.purchase_act_id
                act._cun_check_internal_read_access()
                filename = act.document_filename or _("Acta_Inicial.pdf")
                url = "/cun/compras/acta/%s/pdf" % act.id
                document_name = _("%s — %s") % (
                    act._cun_act_label(),
                    act.order_id.name or "",
                )

            wizard.document_name = document_name
            wizard.viewer_html = Markup(
                '<div class="o_cun_pdf_viewer">'
                '<iframe class="o_cun_pdf_viewer_frame" '
                'src="{}" title="{}"></iframe>'
                '<div class="text-muted small mt-2">'
                'Documento disponible para consulta. Puede cerrar el visor y continuar con el flujo.'
                '</div>'
                '</div>'
            ).format(
                escape(url),
                escape(filename),
            )
