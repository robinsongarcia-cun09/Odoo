import hashlib
from odoo import http
from odoo.http import request
from odoo.exceptions import AccessError
from odoo.addons.cun_erp_provider_management.services import CunS3Service, CunS3Error


class CunTechnologyClearance(http.Controller):
    @http.route('/cun/activos/paz-y-salvo/<int:assignment_id>', type='http', auth='user', methods=['GET'], sitemap=False)
    def clearance_pdf(self, assignment_id):
        if not request.env.user.has_group('cun_erp_asset_assignment.group_cun_asset_user'):
            return request.not_found()
        rec = request.env['cun.asset.assignment'].browse(assignment_id).exists()
        try:
            if not rec:
                return request.not_found()
            rec.check_access('read')
            evidence = rec.sudo()
            if not evidence.clearance_at or not evidence.clearance_key:
                return request.not_found()
            pdf = CunS3Service(evidence.env).download_bytes(evidence.clearance_key,bucket=evidence.clearance_bucket)
            if not pdf.startswith(b'%PDF') or hashlib.sha256(pdf).hexdigest() != evidence.clearance_sha256:
                return request.make_response('No fue posible verificar el documento.', status=409)
        except AccessError:
            return request.not_found()
        except CunS3Error:
            return request.make_response('Documento temporalmente no disponible.', status=503)
        return request.make_response(pdf,headers=[('Content-Type','application/pdf'),('Content-Disposition','inline; filename="paz_y_salvo_tecnologia.pdf"'),('Cache-Control','no-store'),('X-Content-Type-Options','nosniff')])
