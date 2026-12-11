"""Recepción documental CUN en sede. No realiza movimientos contables."""
import base64
import binascii
import secrets

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class CunSiteReceipt(models.Model):
    _name = "cun.site.receipt"
    _description = "Acta de recepción de inventario en sede CUN"
    _inherit = ["mail.thread"]
    _order = "id desc"

    name = fields.Char(default="Nuevo", readonly=True, copy=False)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    order_id = fields.Many2one("purchase.order", required=True, ondelete="restrict", check_company=True)
    picking_id = fields.Many2one("stock.picking", string="Transferencia a sede", ondelete="restrict", check_company=True)
    responsible_user_id = fields.Many2one("res.users", string="Responsable de sede", required=True)
    site_location_id = fields.Many2one("stock.location", string="Ubicación de sede", required=True)
    line_ids = fields.One2many("cun.site.receipt.line", "receipt_id", string="Productos")
    state = fields.Selection([("draft", "Pendiente"), ("signed", "Recibida y firmada"), ("cancelled", "Cancelada")], default="draft", tracking=True)
    access_token = fields.Char(default=lambda self: secrets.token_urlsafe(32), copy=False, readonly=True, groups="base.group_system")
    signed_by_user_id = fields.Many2one("res.users", readonly=True, copy=False)
    signed_at = fields.Datetime(readonly=True, copy=False)
    signature_attachment_id = fields.Many2one("ir.attachment", readonly=True, copy=False, ondelete="restrict")
    notes = fields.Text(string="Novedades", readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("name") or vals["name"] == "Nuevo":
                vals["name"] = self.env["ir.sequence"].next_by_code("cun.site.receipt") or "Nuevo"
            if not vals.get("access_token"):
                vals["access_token"] = secrets.token_urlsafe(32)
        return super().create(vals_list)

    def _check_signer(self):
        self.ensure_one()
        if self.env.user != self.responsible_user_id and not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Solo el responsable designado puede firmar esta recepción."))
        if self.state != "draft":
            raise UserError(_("Esta acta ya fue procesada; no puede firmarse de nuevo."))
        if not self.line_ids:
            raise UserError(_("Agregue productos antes de firmar."))
        if self.picking_id and (self.picking_id.state != "done" or self.picking_id.location_dest_id != self.site_location_id):
            raise UserError(_("La transferencia debe estar validada y tener como destino la sede del acta."))

    def action_sign_receipt(self, signature_data, quantities, notes=""):
        self.ensure_one()
        self._check_signer()
        if not isinstance(quantities, dict):
            raise ValidationError(_("Cantidades inválidas."))
        updates = []
        for line in self.line_ids:
            raw = quantities.get(str(line.id))
            if raw is None:
                raise ValidationError(_("Falta la cantidad del producto %s.") % line.product_id.display_name)
            try:
                accepted = float(raw)
            except (ValueError, TypeError):
                raise ValidationError(_("Cantidad inválida para %s.") % line.product_id.display_name)
            if accepted < 0 or accepted > line.quantity_sent:
                raise ValidationError(_("No puede aceptar más unidades que las enviadas: %s.") % line.product_id.display_name)
            if line.product_id.tracking == "serial" and accepted != int(accepted):
                raise ValidationError(_("Los productos con serial requieren cantidades enteras."))
            updates.append((line, accepted))
        if not isinstance(signature_data, str) or not signature_data.startswith("data:image/png;base64,"):
            raise ValidationError(_("Dibuje su firma antes de confirmar."))
        try:
            signature = base64.b64decode(signature_data.split(",", 1)[1], validate=True)
        except (ValueError, binascii.Error):
            raise ValidationError(_("La firma no contiene una imagen válida."))
        if len(signature) < 100 or len(signature) > 500000 or not signature.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValidationError(_("La firma PNG está vacía o excede el tamaño permitido."))
        attachment = self.env["ir.attachment"].create({
            "name": "Firma_%s.png" % self.name,
            "type": "binary", "datas": base64.b64encode(signature),
            "mimetype": "image/png", "res_model": self._name, "res_id": self.id,
        })
        for line, accepted in updates:
            line.with_context(cun_receipt_signing=True).write({"quantity_accepted": accepted})
        self.write({"state": "signed", "signed_by_user_id": self.env.uid,
                    "signed_at": fields.Datetime.now(), "notes": (notes or "")[:3000],
                    "signature_attachment_id": attachment.id})
        self.message_post(body=_("Recepción confirmada por %s. Se registraron cantidades aceptadas y novedades; no se realizaron movimientos contables automáticamente.") % self.env.user.display_name)
        return True

    def write(self, vals):
        if any(rec.state == "signed" for rec in self) and not self.env.context.get("cun_receipt_signing"):
            raise UserError(_("No se puede modificar un acta firmada."))
        return super().write(vals)

    def action_open_sign(self):
        self.ensure_one()
        self._check_signer()
        return {"type": "ir.actions.act_url", "url": "/cun/sedes/recibo/%s" % self.id, "target": "new"}


class CunSiteReceiptLine(models.Model):
    _name = "cun.site.receipt.line"
    _description = "Línea de acta de recepción CUN"
    receipt_id = fields.Many2one("cun.site.receipt", required=True, ondelete="cascade")
    product_id = fields.Many2one("product.product", required=True)
    quantity_sent = fields.Float(required=True, string="Cantidad enviada", digits="Product Unit of Measure")
    quantity_accepted = fields.Float(readonly=True, string="Cantidad aceptada", digits="Product Unit of Measure", copy=False)
    quantity_pending = fields.Float(compute="_compute_pending", string="Pendiente", digits="Product Unit of Measure")
    serials = fields.Text(string="Seriales entregados", help="Registrar seriales individuales para trazabilidad.")

    @api.depends("quantity_sent", "quantity_accepted")
    def _compute_pending(self):
        for line in self:
            line.quantity_pending = max(0, line.quantity_sent - line.quantity_accepted)

    @api.constrains("quantity_sent")
    def _check_sent(self):
        for line in self:
            if line.quantity_sent <= 0:
                raise ValidationError(_("Las cantidades enviadas deben ser positivas."))

    def write(self, vals):
        if any(l.receipt_id.state != "draft" for l in self) and not self.env.context.get("cun_receipt_signing"):
            raise UserError(_("No se pueden modificar líneas de un acta firmada."))
        return super().write(vals)
