import os

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from ..services.credential_crypto import CunCredentialCrypto, CunCredentialError
from ..services.document_ai_agent import CunDocumentAIAgent, CunDocumentAIAgentError


class CunDocumentAIConfiguration(models.Model):
    _name = "cun.document.ai.configuration"
    _description = "Agente IA Documental CUN"
    _rec_name = "name"

    name = fields.Char(default="Agente IA Documental CUN", required=True, readonly=True)
    active = fields.Boolean(string="Agente habilitado", default=True)
    provider = fields.Selection(
        [("gemini", "Google Gemini"), ("openai", "OpenAI")],
        string="Proveedor IA",
        default="gemini",
        required=True,
    )
    base_url = fields.Char(
        string="API base URL",
        default="https://generativelanguage.googleapis.com/v1beta",
        required=True,
    )
    model_name = fields.Char(string="Modelo", default="gemini-2.5-flash", required=True)
    timeout_seconds = fields.Integer(string="Timeout (segundos)", default=45, required=True)
    max_input_chars = fields.Integer(string="Máximo texto enviado", default=24000, required=True)
    api_key_encrypted = fields.Text(copy=False, groups="base.group_system")
    api_key_hint = fields.Char(string="API key guardada", readonly=True, copy=False)
    credentials_configured = fields.Boolean(compute="_compute_credentials_status")
    stored_api_key_configured = fields.Boolean(compute="_compute_credentials_status")
    credential_source = fields.Char(string="Origen credencial", compute="_compute_credentials_status")
    last_test_status = fields.Selection(
        [("never", "Sin probar"), ("ok", "Correcto"), ("error", "Error")],
        default="never", readonly=True, copy=False,
    )
    last_test_at = fields.Datetime(readonly=True, copy=False)
    last_test_message = fields.Text(readonly=True, copy=False)

    @api.depends("api_key_encrypted", "provider")
    def _compute_credentials_status(self):
        for record in self:
            source = record._credential_source()
            record.credentials_configured = bool(source)
            record.stored_api_key_configured = bool(record.api_key_encrypted)
            record.credential_source = source or "Sin configurar"

    def _credential_source(self):
        self.ensure_one()
        if self.provider == "gemini":
            for variable in (
                "CUN_PROVIDER_GEMINI_API_KEY",
                "CUN_DOC_GEMINI_API_KEY",
                "GEMINI_API_KEY",
                "GOOGLE_API_KEY",
            ):
                if os.getenv(variable):
                    return variable
        elif self.provider == "openai":
            for variable in ("CUN_PROVIDER_OPENAI_API_KEY", "OPENAI_API_KEY"):
                if os.getenv(variable):
                    return variable
        if self.api_key_encrypted:
            return "Credencial cifrada del módulo"
        return False

    @api.onchange("provider")
    def _onchange_provider_defaults(self):
        for record in self:
            if record.provider == "gemini":
                record.base_url = "https://generativelanguage.googleapis.com/v1beta"
                record.model_name = "gemini-2.5-flash"
            elif record.provider == "openai":
                record.base_url = "https://api.openai.com/v1"
                record.model_name = "gpt-5.4-mini"
            record.last_test_status = "never"
            record.last_test_at = False
            record.last_test_message = False

    def _check_admin(self):
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Solo un Administrador de Odoo puede configurar el Agente IA Documental CUN."))

    def action_configure_api_key(self):
        self.ensure_one()
        self._check_admin()
        return {
            "type": "ir.actions.act_window",
            "name": _("Configurar API key del Agente IA"),
            "res_model": "cun.document.ai.credentials.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_configuration_id": self.id},
        }

    def action_clear_api_key(self):
        self.ensure_one()
        self._check_admin()
        self.write({
            "api_key_encrypted": False,
            "api_key_hint": False,
            "last_test_status": "never",
            "last_test_at": False,
            "last_test_message": "API key cifrada eliminada.",
        })
        source = self._credential_source()
        message = _("La credencial cifrada del módulo fue eliminada.")
        if source:
            message += _(" El agente sigue teniendo una credencial disponible mediante %s.") % source
        return {"type": "ir.actions.client", "tag": "display_notification", "params": {
            "title": _("API key eliminada"), "message": message, "type": "warning", "sticky": False,
        }}

    def action_test_connection(self):
        self.ensure_one()
        self._check_admin()
        try:
            result = CunDocumentAIAgent(self.env, configuration=self).test_connection()
            status = "ok"
            message = _("Agente IA conectado correctamente. Proveedor: %s. Modelo: %s. Response ID: %s.") % (
                result.get("provider_label") or result.get("provider") or "IA",
                result["model"],
                result["response_id"] or "N/D",
            )
            ntype = "success"
        except (CunDocumentAIAgentError, CunCredentialError) as error:
            status = "error"
            message = str(error)
            ntype = "danger"
        self.write({"last_test_status": status, "last_test_at": fields.Datetime.now(), "last_test_message": message})
        return {"type": "ir.actions.client", "tag": "display_notification", "params": {
            "title": _("Prueba Agente IA Documental"), "message": message, "type": ntype, "sticky": status == "error",
        }}

    def unlink(self):
        self._check_admin()
        raise UserError(_("La configuración principal del Agente IA Documental CUN no puede eliminarse."))
