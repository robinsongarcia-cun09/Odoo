from urllib.parse import quote

from werkzeug.wrappers import Response

from odoo import http
from odoo.exceptions import UserError
from odoo.http import request


class CunProviderDocumentController(http.Controller):

    @http.route(
        ["/cun/proveedores/documento/<int:document_id>/pdf"],
        type="http",
        auth="user",
        methods=["GET"],
        csrf=False,
        website=False,
        sitemap=False,
    )
    def cun_internal_provider_document_pdf(self, document_id, **kwargs):
        """Serve an onboarding provider PDF inline to authorized internal users.

        The browser receives only this authenticated Odoo route. AWS S3
        bucket/key metadata stays server-side and is resolved under sudo only
        after the user's Provider Approver permission has been verified.
        """
        user = request.env.user
        if not (
            user.has_group(
                "cun_erp_provider_management.group_cun_erp_provider_approver"
            )
            or user.has_group("base.group_system")
        ):
            return Response(
                "No tiene permisos para consultar documentos de proveedores CUN.",
                status=403,
                content_type="text/plain; charset=utf-8",
            )

        document = (
            request.env["cun.erp.provider.document"]
            .sudo()
            .browse(document_id)
            .exists()
        )
        if not document:
            return request.not_found()

        # Keep the business record tied to a real provider application. This
        # prevents using the route as a generic S3 document gateway.
        if not document.application_id:
            return request.not_found()

        try:
            content, filename, _mime_type = document._cun_get_pdf_content()
        except UserError:
            return Response(
                "No fue posible recuperar el PDF del proveedor.",
                status=502,
                content_type="text/plain; charset=utf-8",
            )

        safe_filename = (filename or "documento.pdf").replace("\r", "").replace("\n", "")
        encoded_filename = quote(safe_filename, safe="")
        return Response(
            content,
            status=200,
            content_type="application/pdf",
            headers=[
                ("Content-Disposition", f"inline; filename*=UTF-8''{encoded_filename}"),
                ("Cache-Control", "private, no-store, max-age=0"),
                ("Pragma", "no-cache"),
                ("X-Content-Type-Options", "nosniff"),
                ("Content-Security-Policy", "frame-ancestors 'self'"),
            ],
        )

    @http.route(
        ["/cun/proveedores/cambios/documento/<int:document_id>/pdf"],
        type="http", auth="user", methods=["GET"],
        csrf=False, website=False, sitemap=False,
    )
    def cun_internal_change_document_pdf(self, document_id, **kwargs):
        """Inline S3 PDF for authorized CUN approvers, never a presigned S3 URL."""
        user = request.env.user
        if not (
            user.has_group("cun_erp_provider_management.group_cun_erp_provider_approver")
            or user.has_group("base.group_system")
        ):
            return Response("Acceso no autorizado.", status=403,
                            content_type="text/plain; charset=utf-8")
        document = request.env["cun.erp.provider.change.document"].sudo().browse(document_id).exists()
        if not document or not document.request_id or document.s3_state == "deleted":
            return request.not_found()
        from ..services.s3_service import CunS3Error, CunS3Service
        try:
            content = CunS3Service(request.env).download_bytes(
                document.storage_key, bucket=document.s3_bucket or None,
            )
        except CunS3Error:
            return Response("No fue posible recuperar el PDF desde S3.",
                            status=502, content_type="text/plain; charset=utf-8")
        if not content.startswith(b"%PDF-"):
            return Response("El documento no es un PDF válido.",
                            status=422, content_type="text/plain; charset=utf-8")
        filename = (document.filename or "documento.pdf").replace("\r", "").replace("\n", "")
        return Response(content, status=200, content_type="application/pdf", headers=[
            ("Content-Disposition", "inline; filename*=UTF-8''%s" % quote(filename, safe="")),
            ("Cache-Control", "private, no-store, max-age=0"),
            ("Pragma", "no-cache"),
            ("X-Content-Type-Options", "nosniff"),
            ("Content-Security-Policy", "frame-ancestors 'self'"),
        ])
