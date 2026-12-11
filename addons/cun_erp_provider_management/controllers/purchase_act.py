import logging
import re
from urllib.parse import quote

from werkzeug.wrappers import Response

from odoo import _, http
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http import request


_logger = logging.getLogger(__name__)


class CunPurchaseActController(http.Controller):

    @staticmethod
    def _pdf_response(content, filename, download=False):
        safe_filename = (filename or "Acta_CUN.pdf").replace("\r", "").replace("\n", "")
        encoded = quote(safe_filename, safe="")
        disposition = "attachment" if download else "inline"
        return Response(
            content,
            status=200,
            content_type="application/pdf",
            headers=[
                ("Content-Disposition", f"{disposition}; filename*=UTF-8''{encoded}"),
                ("Cache-Control", "private, no-store, max-age=0"),
                ("Pragma", "no-cache"),
                ("X-Content-Type-Options", "nosniff"),
                ("Content-Security-Policy", "frame-ancestors 'self'"),
            ],
        )

    @staticmethod
    def _portal_order(order_id):
        if not request.env.user.has_group("base.group_portal"):
            return request.env["purchase.order"]
        order = request.env["purchase.order"].sudo().browse(order_id).exists()
        if not order or not order.cun_requisition_id:
            return request.env["purchase.order"]
        user_partner = request.env.user.partner_id.sudo().commercial_partner_id
        order_partner = order.partner_id.commercial_partner_id
        if not user_partner or not order_partner or order_partner.id != user_partner.id:
            return request.env["purchase.order"]
        return order

    @staticmethod
    def _portal_act(order, act_id):
        act = request.env["cun.purchase.order.act"].sudo().browse(act_id).exists()
        if not act or not order or act.order_id.id != order.id:
            return request.env["cun.purchase.order.act"]
        return act

    @http.route(
        ["/cun/compras/acta/<int:act_id>/pdf"],
        type="http", auth="user", methods=["GET"], csrf=False, website=False, sitemap=False,
    )
    def cun_internal_purchase_act_pdf(self, act_id, download=False, **kwargs):
        act = request.env["cun.purchase.order.act"].browse(act_id).exists()
        if not act:
            return request.not_found()
        try:
            act._cun_check_internal_read_access()
            content, filename, _mime = act._cun_current_pdf_content()
        except (AccessError, UserError):
            return Response("No fue posible consultar el Acta CUN.", status=403, content_type="text/plain; charset=utf-8")
        return self._pdf_response(content, filename, download=str(download).lower() in ("1", "true", "yes"))

    @http.route(
        ["/cun/compras/acta/<int:act_id>/firmar"],
        type="http", auth="user", methods=["GET", "POST"], website=True, sitemap=False,
    )
    def cun_internal_sign_act(self, act_id, **post):
        act = request.env["cun.purchase.order.act"].browse(act_id).exists()
        if not act:
            return request.not_found()
        order = act.order_id
        if not order.cun_requisition_id or order.state not in ("purchase", "done"):
            return Response("La Orden de compra todavía no está confirmada.", status=409, content_type="text/plain; charset=utf-8")
        try:
            act._cun_check_can_sign_cun()
        except (AccessError, UserError) as exc:
            return Response(str(exc), status=403, content_type="text/plain; charset=utf-8")

        defaults = act._cun_default_internal_signer_values()
        prefilled_document = defaults["document"] or ""
        if not re.fullmatch(r"[0-9]{1,20}", prefilled_document):
            prefilled_document = ""
        values = {
            "order": order,
            "act": act,
            "signer_name": post.get("signer_name") or defaults["name"],
            "signer_document": post.get("signer_document") if request.httprequest.method == "POST" else prefilled_document,
            "signer_position": post.get("signer_position") or defaults["position"],
            "error": False,
        }
        if request.httprequest.method == "POST":
            try:
                act.action_sign_cun_from_form(
                    post.get("signature_data"),
                    post.get("signer_name"),
                    post.get("signer_document"),
                    post.get("signer_position"),
                )
                return request.redirect(f"/odoo/purchase.order/{order.id}")
            except (ValidationError, UserError, AccessError) as exc:
                values["error"] = str(exc)
        return request.render("cun_erp_provider_management.cun_internal_act_signature_page", values)

    @http.route(
        ["/cun/compras/orden/<int:order_id>/acta-inicial/firmar"],
        type="http", auth="user", methods=["GET"], website=True, sitemap=False,
    )
    def cun_internal_sign_initial_act_legacy(self, order_id, **kwargs):
        order = request.env["purchase.order"].browse(order_id).exists()
        if not order or not order.cun_requisition_id:
            return request.not_found()
        act = order._cun_ensure_act("initial", generate_draft=False)
        return request.redirect(f"/cun/compras/acta/{act.id}/firmar")

    @http.route(
        ["/my/purchase/<int:order_id>/actas/<int:act_id>/pdf"],
        type="http", auth="user", methods=["GET"], csrf=False, website=True, sitemap=False,
    )
    def cun_portal_purchase_act_pdf(self, order_id, act_id, download=False, **kwargs):
        order = self._portal_order(order_id)
        if not order:
            return request.not_found()
        act = self._portal_act(order, act_id)
        if not act or not act.provider_invited_at:
            return request.not_found()
        try:
            content, filename, _mime = act._cun_current_pdf_content()
        except UserError:
            return Response("No fue posible recuperar el Acta CUN.", status=502, content_type="text/plain; charset=utf-8")
        return self._pdf_response(content, filename, download=str(download).lower() in ("1", "true", "yes"))

    @http.route(
        ["/my/purchase/<int:order_id>/actas/<int:act_id>/firmar"],
        type="http", auth="user", methods=["GET", "POST"], website=True, sitemap=False,
    )
    def cun_portal_sign_act(self, order_id, act_id, **post):
        order = self._portal_order(order_id)
        if not order:
            return request.not_found()
        act = self._portal_act(order, act_id)
        if not act or not act.provider_invited_at:
            return request.not_found()

        partner = request.env.user.partner_id.sudo()
        # Never assume a company's VAT/NIT identifies the natural person
        # signing its act, even when the NIT happens to contain only digits.
        prefilled_document = ""
        values = {
            "order": order,
            "act": act,
            "signer_name": post.get("signer_name") or partner.name or order.partner_id.name or "",
            "signer_document": post.get("signer_document") if request.httprequest.method == "POST" else prefilled_document,
            "signer_position": post.get("signer_position") or partner.function or "",
            "error": False,
        }
        try:
            act._cun_check_can_sign_provider()
        except (ValidationError, UserError, AccessError) as exc:
            values["error"] = str(exc)

        if request.httprequest.method == "POST" and not values["error"]:
            try:
                act.action_sign_provider_from_form(
                    post.get("signature_data"),
                    post.get("signer_name"),
                    post.get("signer_document"),
                    post.get("signer_position"),
                )
                return request.redirect("/my/proveedor?tab=acts&status=signed")
            except (ValidationError, UserError, AccessError) as exc:
                values["error"] = str(exc)
            except Exception as exc:
                _logger.exception(
                    "Unexpected provider Act signature error. order=%s act=%s",
                    order.id,
                    act.id,
                )
                values["error"] = _(
                    "No fue posible completar la firma por un error interno. "
                    "La operación no continuará silenciosamente; revise el log del servidor "
                    "con el identificador de Orden %(order)s / Acta %(act)s."
                ) % {"order": order.name, "act": act.id}
        return request.render("cun_erp_provider_management.cun_provider_act_signature_page", values)
