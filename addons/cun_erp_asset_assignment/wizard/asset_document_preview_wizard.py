"""Visor PDF interno para actas provisionales y definitivas de AWS S3."""
import base64

from odoo import api, fields, models, _


class CunAssetDocumentPreviewWizard(models.TransientModel):
    _name = 'cun.asset.document.preview.wizard'
    _description = 'Visualizador interno de actas CUN'

    assignment_id = fields.Many2one(
        'cun.asset.assignment', string='Solicitud', required=True, readonly=True,
    )
    phase = fields.Selection(
        [('delivery', 'Entrega'), ('return', 'Devolución'), ('clearance', 'Paz y salvo de Tecnología')],
        required=True, readonly=True, string='Tipo de documento',
    )
    final_document = fields.Boolean(string='Documento definitivo', readonly=True)
    preview_filename = fields.Char(string='Nombre del documento', compute='_compute_filename', readonly=True)
    preview_url = fields.Char(compute='_compute_preview_url', readonly=True)

    @api.depends('assignment_id', 'phase' , 'final_document')
    def _compute_preview_url(self):
        for wizard in self:
            if wizard.assignment_id and wizard.phase == 'clearance':
                wizard.preview_url = '/cun/activos/paz-y-salvo/%s' % wizard.assignment_id.id
                continue
            wizard.preview_url = ('/cun/activos/acta/%s/%s/%s' % (
                wizard.assignment_id.id, wizard.phase, 'final' if wizard.final_document else 'preview',
            )) if wizard.assignment_id and wizard.phase else False

    preview_pdf = fields.Binary(
        string='Documento PDF', compute='_compute_pdf', readonly=True,
        attachment=False,
    )

    @api.depends('assignment_id', 'phase', 'final_document')
    def _compute_filename(self):
        for wizard in self:
            suffix = 'oficial' if wizard.final_document else 'revision'
            kind = {'delivery': 'entrega', 'return': 'devolucion', 'clearance': 'paz_y_salvo'}.get(wizard.phase, 'documento')
            wizard.preview_filename = '%s_%s_%s.pdf' % (
                wizard.assignment_id.name or 'solicitud', kind, suffix,
            )

    @api.depends('assignment_id', 'phase', 'final_document')
    def _compute_pdf(self):
        for wizard in self:
            wizard.preview_pdf = False
            if wizard.assignment_id and wizard.phase == 'clearance':
                wizard.preview_pdf = base64.b64encode(wizard.assignment_id._technology_clearance_pdf_bytes())
            elif wizard.assignment_id and wizard.phase in ('delivery', 'return'):
                pdf = wizard.assignment_id._acta_pdf_bytes_for_inline_view(
                    wizard.phase, final=wizard.final_document,
                )
                wizard.preview_pdf = base64.b64encode(pdf)
