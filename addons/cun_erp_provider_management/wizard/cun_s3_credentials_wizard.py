from odoo import _, fields, models
from odoo.exceptions import AccessError, UserError

from ..services.credential_crypto import CunCredentialCrypto, CunCredentialError


class CunS3CredentialsWizard(models.TransientModel):
    _name = "cun.s3.credentials.wizard"
    _description = "Configurar credenciales AWS S3 CUN"

    configuration_id = fields.Many2one(
        "cun.s3.configuration",
        string="Configuración",
        required=True,
        readonly=True,
    )
    access_key_id = fields.Char(
        string="AWS Access Key ID",
        required=True,
    )
    secret_access_key = fields.Char(
        string="AWS Secret Access Key",
        required=True,
    )
    session_token = fields.Char(
        string="AWS Session Token",
        help="Opcional. Solo se usa cuando AWS entrega credenciales temporales.",
    )

    def action_save_credentials(self):
        self.ensure_one()

        if not self.env.user.has_group(
            "cun_erp_provider_management.group_cun_s3_admin"
        ):
            raise AccessError(
                _("Solo un Administrador AWS S3 CUN puede configurar credenciales.")
            )

        access_key = (self.access_key_id or "").strip()
        secret_key = (self.secret_access_key or "").strip()
        session_token = (self.session_token or "").strip()

        if not access_key or not secret_key:
            raise UserError(
                _("Access Key ID y Secret Access Key son obligatorias.")
            )

        try:
            # Odoo.sh-compatible: if no environment key exists, create the
            # server-side key in Odoo data_dir before encrypting credentials.
            CunCredentialCrypto.ensure_master_key()
            encrypted_access = CunCredentialCrypto.encrypt(access_key)
            encrypted_secret = CunCredentialCrypto.encrypt(secret_key)
            encrypted_session = (
                CunCredentialCrypto.encrypt(session_token)
                if session_token
                else False
            )
        except CunCredentialError as error:
            raise UserError(str(error)) from error

        self.configuration_id.write(
            {
                "access_key_encrypted": encrypted_access,
                "secret_key_encrypted": encrypted_secret,
                "session_token_encrypted": encrypted_session,
                "access_key_hint": (
                    f"********{access_key[-4:]}"
                    if len(access_key) >= 4
                    else "****"
                ),
                "credentials_updated_at": fields.Datetime.now(),
                "credentials_updated_by_id": self.env.user.id,
                "last_test_status": "never",
                "last_test_at": False,
                "last_test_message": (
                    "Credenciales actualizadas. Ejecute Probar conexión."
                ),
            }
        )

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Credenciales guardadas"),
                "message": _(
                    "Las credenciales AWS fueron cifradas y guardadas. "
                    "Ahora ejecute Probar conexión."
                ),
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
