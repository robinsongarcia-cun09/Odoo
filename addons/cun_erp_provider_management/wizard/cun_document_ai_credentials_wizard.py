from odoo import _, fields, models
from odoo.exceptions import AccessError, UserError

from ..services.credential_crypto import CunCredentialCrypto, CunCredentialError


class CunDocumentAICredentialsWizard(models.TransientModel):
    _name = "cun.document.ai.credentials.wizard"
    _description = "Configurar API key Agente IA Documental CUN"

    configuration_id = fields.Many2one("cun.document.ai.configuration", required=True, readonly=True)
    api_key = fields.Char(string="API key del proveedor IA", required=True)

    def action_save(self):
        self.ensure_one()
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Solo un Administrador de Odoo puede configurar esta credencial."))
        api_key = (self.api_key or "").strip()
        if not api_key:
            raise UserError(_("La API key es obligatoria."))
        try:
            CunCredentialCrypto.ensure_master_key()
            encrypted = CunCredentialCrypto.encrypt(api_key)
        except CunCredentialError as error:
            raise UserError(str(error)) from error
        self.configuration_id.write({
            "api_key_encrypted": encrypted,
            "api_key_hint": ("********" + api_key[-4:]) if len(api_key) >= 4 else "****",
            "last_test_status": "never",
            "last_test_at": False,
            "last_test_message": "API key actualizada. Ejecute Probar agente.",
        })
        return {"type": "ir.actions.client", "tag": "display_notification", "params": {
            "title": _("API key guardada"),
            "message": _("La API key fue cifrada. Ejecute Probar agente."),
            "type": "success",
            "sticky": False,
            "next": {"type": "ir.actions.act_window_close"},
        }}
