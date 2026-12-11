"""Authenticated, private PDF proxy for CUN service movement receipts."""
from urllib.parse import quote

from werkzeug.wrappers import Response

from odoo import http
from odoo.exceptions import AccessError, UserError
from odoo.http import request

from ..services.s3_service import CunS3Error, CunS3Service


class CunServiceMovementPdfController(http.Controller):

    @http.route("/cun/compras/servicio/<int:movement_id>/pdf", type="http", auth="user",
                methods=["GET"], website=False, sitemap=False)
    def cun_service_movement_pdf(self, movement_id, download=None, **kwargs):
        movement = request.env["cun.purchase.service.movement"].browse(movement_id).exists()
        if not movement:
            return request.not_found()
        try:
            # Internal Purchase ACLs, record rules and company isolation.
            movement.check_access("read")
            if not movement.pdf_storage_key:
                return request.not_found()
            payload = CunS3Service(request.env).download_bytes(
                movement.pdf_storage_key, bucket=movement.pdf_s3_bucket or None)
            if not payload or not payload.startswith(b"%PDF-"):
                raise UserError("PDF inválido")
        except AccessError:
            return request.not_found()
        except (UserError, CunS3Error):
            return Response("La constancia no está disponible.", status=404, content_type="text/plain")
        disposition = "attachment" if str(download).lower() in ("1", "true") else "inline"
        filename = quote("%s.pdf" % movement.name, safe="")
        return Response(payload, status=200, content_type="application/pdf", headers=[
            ("Content-Disposition", "{}; filename*=UTF-8''{}".format(disposition, filename)),
            ("Cache-Control", "private, no-store, max-age=0"),
            ("X-Content-Type-Options", "nosniff"),
            ("Content-Security-Policy", "frame-ancestors 'self'"),
        ])
