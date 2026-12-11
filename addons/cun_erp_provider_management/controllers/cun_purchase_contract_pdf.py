"""Visor seguro de contratos CUN, con origen S3 y legado Odoo."""
from urllib.parse import quote

from werkzeug.wrappers import Response

from odoo import http
from odoo.exceptions import AccessError, UserError
from odoo.http import request


class CunPurchaseContractPdfController(http.Controller):

    @http.route(
        '/cun/compras/contrato/<int:order_id>/pdf',
        type='http', auth='user', methods=['GET'], website=False,
    )
    def cun_purchase_contract_pdf(self, order_id, download=None, **kwargs):
        order = request.env['purchase.order'].browse(order_id).exists()
        if not order:
            return request.not_found()
        try:
            # ACL y reglas de registro de la compañía: nunca hacer sudo aquí.
            order.check_access('read')
            if not order.cun_requisition_id or not order.cun_requisition_contract_required:
                return request.not_found()
            payload = order._cun_get_contract_pdf_bytes()
        except AccessError:
            return request.not_found()
        except UserError:
            # Error controlado para enlace PDF sin mostrar datos técnicos S3.
            return Response('El contrato PDF no está disponible.', status=404, content_type='text/plain')

        filename = order.cun_contract_document_filename or 'Contrato_CUN.pdf'
        filename = filename.replace('\r', '').replace('\n', '')
        disposition = 'attachment' if download in ('1', 'true', 'True') else 'inline'
        return Response(
            payload, status=200, content_type='application/pdf',
            headers=[
                ('Content-Disposition', "%s; filename*=UTF-8''%s" % (disposition, quote(filename, safe=''))),
                ('Cache-Control', 'private, no-store, max-age=0'),
                ('X-Content-Type-Options', 'nosniff'),
                ('Content-Security-Policy', "frame-ancestors 'self'"),
            ],
        )
