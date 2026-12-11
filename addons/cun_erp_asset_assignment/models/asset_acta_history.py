"""Historial de actas firmado, sin duplicar PDFs ni registrar nuevas tablas de negocio.

La vista SQL compone una fila por acta definitiva de entrega/devolución a
partir de expedientes existentes, incluidos los anteriores a esta versión.
"""
from odoo import fields, models, tools


class CunAssetActaHistory(models.Model):
    _name = 'cun.asset.acta.history'
    _description = 'Acta histórica de entrega o devolución CUN'
    _rec_name = 'assignment_id'
    _auto = False
    _order = 'document_date desc, id desc'

    assignment_id = fields.Many2one('cun.asset.assignment', string='Solicitud', readonly=True)
    company_id = fields.Many2one('res.company', string='Compañía', readonly=True)
    employee_id = fields.Many2one('hr.employee', string='Colaborador que firmó', readonly=True)
    signer_user_id = fields.Many2one('res.users', string='Usuario firmante', readonly=True)
    phase = fields.Selection([('delivery', 'Entrega'), ('return', 'Devolución')],
                             string='Tipo de acta', readonly=True)
    document_date = fields.Datetime(string='Fecha de firma', readonly=True)
    picking_id = fields.Many2one('stock.picking', string='Traslado de Inventario', readonly=True)
    document_key = fields.Char(string='Referencia S3', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE VIEW cun_asset_acta_history AS
                SELECT (a.id * 2 - 1)::integer AS id,
                       a.id AS assignment_id, a.company_id, a.employee_id, a.delivery_employee_signer_id AS signer_user_id,
                       'delivery'::varchar AS phase,
                       COALESCE(a.delivery_employee_signed_at, a.delivered_at) AS document_date,
                       a.delivery_picking_id AS picking_id,
                       a.delivery_s3_key AS document_key
                  FROM cun_asset_assignment a
                 WHERE a.delivery_s3_key IS NOT NULL AND a.delivery_s3_key != ''
                UNION ALL
                SELECT (a.id * 2)::integer AS id,
                       a.id AS assignment_id, a.company_id, a.employee_id, a.return_employee_signer_id AS signer_user_id,
                       'return'::varchar AS phase,
                       COALESCE(a.return_employee_signed_at, a.returned_at) AS document_date,
                       a.return_picking_id AS picking_id,
                       a.return_s3_key AS document_key
                  FROM cun_asset_assignment a
                 WHERE a.return_s3_key IS NOT NULL AND a.return_s3_key != ''
        """)

    def action_view_acta(self):
        self.ensure_one()
        # Llamar a la solicitud con derechos del usuario actual: sus reglas de
        # acceso impiden que el visor S3 exponga documentos de otras personas.
        assignment = self.assignment_id
        assignment.check_access('read')
        if self.phase == 'delivery':
            return assignment.action_open_delivery_acta()
        return assignment.action_open_return_acta()
