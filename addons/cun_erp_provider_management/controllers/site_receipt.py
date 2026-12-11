from odoo import http
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http import request
from werkzeug.wrappers import Response
from urllib.parse import quote


class CunSiteReceiptController(http.Controller):
    @http.route("/cun/sedes/recibo/<int:receipt_id>", type="http", auth="user", website=True, methods=["GET", "POST"], sitemap=False)
    def site_receipt(self, receipt_id, **post):
        receipt = request.env["cun.site.receipt"].sudo().browse(receipt_id).exists()
        if not receipt:
            return request.not_found()
        # No public token by itself grants authorization. User login + assigned role required.
        try:
            receipt._check_signer()
        except (AccessError, UserError):
            return Response("Sin autorización o el acta ya se encuentra cerrada.", status=403, content_type="text/plain; charset=utf-8")
        error = False
        if request.httprequest.method == "POST":
            try:
                quantities = {str(line.id): post.get("qty_%s" % line.id) for line in receipt.line_ids}
                receipt.action_sign_receipt(post.get("signature_data"), quantities, post.get("notes"))
                return request.render("cun_erp_provider_management.cun_site_receipt_signed", {"receipt": receipt})
            except (AccessError, ValidationError, UserError) as exc:
                error = str(exc)
        url = request.httprequest.url_root.rstrip("/") + "/cun/sedes/recibo/%s" % receipt.id
        qr_src = "/report/barcode/?type=QR&value=" + quote(url, safe="") + "&width=220&height=220"
        return request.render("cun_erp_provider_management.cun_site_receipt_sign_page", {"receipt": receipt, "error": error, "qr_src": qr_src})
