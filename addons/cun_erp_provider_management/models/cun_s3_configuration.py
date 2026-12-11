from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from ..services.credential_crypto import CunCredentialCrypto, CunCredentialError
from ..services.s3_service import CunS3Error, CunS3Service


class CunS3Configuration(models.Model):
    _name = "cun.s3.configuration"
    _description = "Almacenamiento AWS S3 CUN"
    _rec_name = "name"

    name = fields.Char(
        string="Configuración",
        default="Almacenamiento AWS S3 CUN",
        readonly=True,
    )
    active = fields.Boolean(default=True)

    auth_mode = fields.Selection(
        [
            ("managed", "Credenciales administradas en Odoo"),
            ("environment", "IAM Role / cadena estándar AWS del servidor"),
        ],
        string="Método de autenticación",
        default="managed",
        required=True,
    )
    bucket = fields.Char(string="Bucket AWS S3")
    region = fields.Char(string="Región AWS", default="us-east-1")
    presigned_expires = fields.Integer(
        string="Duración URL temporal (segundos)",
        default=360,
        help="Se limita entre 60 y 3600 segundos.",
    )

    access_key_encrypted = fields.Text(
        string="Access Key cifrada",
        groups="cun_erp_provider_management.group_cun_s3_admin",
        copy=False,
    )
    secret_key_encrypted = fields.Text(
        string="Secret Key cifrada",
        groups="cun_erp_provider_management.group_cun_s3_admin",
        copy=False,
    )
    session_token_encrypted = fields.Text(
        string="Session Token cifrado",
        groups="cun_erp_provider_management.group_cun_s3_admin",
        copy=False,
    )
    access_key_hint = fields.Char(
        string="Access Key configurada",
        readonly=True,
        copy=False,
    )
    credentials_configured = fields.Boolean(
        string="Credenciales configuradas",
        compute="_compute_security_status",
    )
    master_key_configured = fields.Boolean(
        string="Clave maestra disponible",
        compute="_compute_security_status",
    )
    master_key_message = fields.Char(
        string="Estado clave maestra",
        compute="_compute_security_status",
    )

    credentials_updated_at = fields.Datetime(
        string="Credenciales actualizadas",
        readonly=True,
        copy=False,
    )
    credentials_updated_by_id = fields.Many2one(
        "res.users",
        string="Actualizadas por",
        readonly=True,
        copy=False,
    )

    last_test_at = fields.Datetime(
        string="Última prueba",
        readonly=True,
        copy=False,
    )
    last_test_status = fields.Selection(
        [
            ("never", "Sin probar"),
            ("ok", "Conexión correcta"),
            ("error", "Error"),
        ],
        string="Estado de conexión",
        default="never",
        readonly=True,
        copy=False,
    )
    last_test_message = fields.Text(
        string="Resultado de la última prueba",
        readonly=True,
        copy=False,
    )

    @api.model
    def _ensure_default_name(self):
        records = self.sudo().search([("name", "=", False)])
        if records:
            records.write({"name": "Almacenamiento AWS S3 CUN"})
        return True

    @api.depends(
        "access_key_encrypted",
        "secret_key_encrypted",
        "session_token_encrypted",
    )
    def _compute_security_status(self):
        master_ok, master_message = CunCredentialCrypto.master_key_status()
        for record in self:
            record.credentials_configured = bool(
                record.access_key_encrypted and record.secret_key_encrypted
            )
            record.master_key_configured = master_ok
            record.master_key_message = master_message

    @api.constrains("presigned_expires")
    def _check_presigned_expires(self):
        for record in self:
            if record.presigned_expires and not 60 <= record.presigned_expires <= 3600:
                raise UserError(
                    _("La duración de la URL temporal debe estar entre 60 y 3600 segundos.")
                )

    def _check_s3_admin(self):
        if not self.env.user.has_group(
            "cun_erp_provider_management.group_cun_s3_admin"
        ):
            raise AccessError(
                _("Solo un Administrador AWS S3 CUN puede modificar esta configuración.")
            )

    def get_decrypted_credentials(self):
        self.ensure_one()
        if self.auth_mode != "managed":
            return {
                "access_key": "",
                "secret_key": "",
                "session_token": "",
            }
        if not self.credentials_configured:
            raise CunCredentialError(
                "No existen credenciales AWS administradas configuradas en Odoo."
            )
        return {
            "access_key": CunCredentialCrypto.decrypt(self.access_key_encrypted),
            "secret_key": CunCredentialCrypto.decrypt(self.secret_key_encrypted),
            "session_token": (
                CunCredentialCrypto.decrypt(self.session_token_encrypted)
                if self.session_token_encrypted
                else ""
            ),
        }

    def action_initialize_master_key(self):
        self._ensure_default_name()
        self.ensure_one()
        self._check_s3_admin()
        try:
            source, path = CunCredentialCrypto.ensure_master_key()
        except CunCredentialError as error:
            raise UserError(str(error)) from error

        if source == "environment":
            message = (
                "La clave maestra ya está disponible mediante "
                "CUN_CREDENTIALS_MASTER_KEY en el entorno del proceso Odoo."
            )
        else:
            message = (
                "Clave maestra inicializada en el almacenamiento seguro del servidor. "
                f"Ruta: {path}. No se guardó la clave en PostgreSQL ni en Git."
            )

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Clave maestra disponible"),
                "message": message,
                "type": "success",
                "sticky": False,
            },
        }

    def action_configure_credentials(self):
        self._ensure_default_name()
        self.ensure_one()
        self._check_s3_admin()
        return {
            "type": "ir.actions.act_window",
            "name": _("Configurar credenciales AWS S3"),
            "res_model": "cun.s3.credentials.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                **self.env.context,
                "default_configuration_id": self.id,
            },
        }

    def action_clear_credentials(self):
        self._ensure_default_name()
        self.ensure_one()
        self._check_s3_admin()
        self.write(
            {
                "access_key_encrypted": False,
                "secret_key_encrypted": False,
                "session_token_encrypted": False,
                "access_key_hint": False,
                "credentials_updated_at": fields.Datetime.now(),
                "credentials_updated_by_id": self.env.user.id,
                "last_test_status": "never",
                "last_test_at": False,
                "last_test_message": (
                    "Credenciales administradas eliminadas. "
                    "No se eliminó ningún archivo de S3."
                ),
            }
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Credenciales eliminadas"),
                "message": _(
                    "Las credenciales AWS administradas fueron eliminadas de Odoo."
                ),
                "type": "warning",
                "sticky": False,
            },
        }

    def action_test_connection(self):
        self._ensure_default_name()
        self.ensure_one()
        self._check_s3_admin()

        try:
            result = CunS3Service(self.env, configuration=self).test_connection()
            status = "ok"
            message = (
                "Conexión AWS S3 correcta. "
                f"Bucket: {result['bucket']}. "
                f"Región: {result['region']}. "
                "Escritura, lectura y eliminación verificadas."
            )
            notification_type = "success"
            title = _("Conexión correcta")
        except (CunS3Error, CunCredentialError) as error:
            status = "error"
            message = str(error)
            notification_type = "danger"
            title = _("Error de conexión")

        self.write(
            {
                "last_test_status": status,
                "last_test_at": fields.Datetime.now(),
                "last_test_message": message,
            }
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": title,
                "message": message,
                "type": notification_type,
                "sticky": status == "error",
            },
        }

    def unlink(self):
        self._check_s3_admin()
        raise UserError(
            _("La configuración principal AWS S3 CUN no puede eliminarse.")
        )
