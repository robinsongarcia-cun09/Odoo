from odoo import _, fields, models
from odoo.exceptions import UserError

from ..services.url_service import CunUrlService


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"


    cun_portal_base_url = fields.Char(
        string="URL Portal Proveedores CUN",
        config_parameter=CunUrlService.PORTAL_PARAM,
        help=(
            "Dominio/base URL usado en enlaces externos para proveedores, "
            "cotizaciones, registro, documentos y firmas. Si se deja vacío, "
            "el módulo usa automáticamente el host actual y, fuera de una "
            "petición HTTP, web.base.url de Odoo."
        ),
    )
    cun_internal_base_url = fields.Char(
        string="URL Interna / Administrativa CUN",
        config_parameter=CunUrlService.INTERNAL_PARAM,
        help=(
            "Dominio/base URL usado en enlaces enviados a compradores, aprobadores "
            "y administradores. Si se deja vacío, se detecta automáticamente el "
            "entorno actual."
        ),
    )
    cun_portal_effective_url = fields.Char(
        string="URL Portal efectiva",
        compute="_compute_cun_domain_urls",
    )
    cun_internal_effective_url = fields.Char(
        string="URL Interna efectiva",
        compute="_compute_cun_domain_urls",
    )
    cun_portal_url_source = fields.Char(
        string="Origen URL Portal",
        compute="_compute_cun_domain_urls",
    )
    cun_internal_url_source = fields.Char(
        string="Origen URL Interna",
        compute="_compute_cun_domain_urls",
    )

    cun_s3_configuration_status = fields.Char(
        string="Estado AWS S3 CUN",
        compute="_compute_cun_s3_status",
        groups="cun_erp_provider_management.group_cun_s3_admin",
    )
    cun_s3_last_test_at = fields.Datetime(
        string="Última prueba AWS S3",
        compute="_compute_cun_s3_status",
        groups="cun_erp_provider_management.group_cun_s3_admin",
    )


    def _compute_cun_domain_urls(self):
        service = CunUrlService(self.env)
        for record in self:
            record.cun_portal_effective_url = service.portal_base_url()
            record.cun_internal_effective_url = service.internal_base_url()
            record.cun_portal_url_source = service.portal_source()
            record.cun_internal_url_source = service.internal_source()

    def set_values(self):
        for record in self:
            try:
                if record.cun_portal_base_url:
                    record.cun_portal_base_url = CunUrlService.normalize_base_url(
                        record.cun_portal_base_url
                    )
                if record.cun_internal_base_url:
                    record.cun_internal_base_url = CunUrlService.normalize_base_url(
                        record.cun_internal_base_url
                    )
            except ValueError as error:
                raise UserError(str(error)) from error
        return super().set_values()

    def action_cun_test_domain_configuration(self):
        self.ensure_one()
        service = CunUrlService(self.env)
        portal = service.portal_base_url() or "No disponible"
        internal = service.internal_base_url() or "No disponible"
        message = (
            "Portal Proveedores: %s (%s)\n"
            "Interna / Administrativa: %s (%s)"
            % (
                portal,
                service.portal_source(),
                internal,
                service.internal_source(),
            )
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Dominios CUN resueltos"),
                "message": message,
                "type": "success",
                "sticky": False,
            },
        }

    def _compute_cun_s3_status(self):
        config = self.env.ref(
            "cun_erp_provider_management.cun_s3_configuration_default",
            raise_if_not_found=False,
        )
        for record in self:
            if not config:
                record.cun_s3_configuration_status = "Configuración no disponible"
                record.cun_s3_last_test_at = False
                continue

            if config.last_test_status == "ok":
                status = "Configurado / conexión validada"
            elif config.last_test_status == "error":
                status = "Configurado / última prueba con error"
            elif config.auth_mode == "managed" and config.credentials_configured:
                status = "Credenciales configuradas / pendiente de prueba"
            else:
                status = "Pendiente de configuración"

            record.cun_s3_configuration_status = status
            record.cun_s3_last_test_at = config.last_test_at

    def action_cun_open_s3_configuration(self):
        if not self.env.user.has_group(
            "cun_erp_provider_management.group_cun_s3_admin"
        ):
            raise UserError(
                _("No tiene el rol Administrador AWS S3 CUN.")
            )

        config = self.env.ref(
            "cun_erp_provider_management.cun_s3_configuration_default",
            raise_if_not_found=False,
        )
        if not config:
            raise UserError(
                _("No existe la configuración principal AWS S3 CUN.")
            )

        return {
            "type": "ir.actions.act_window",
            "name": _("Almacenamiento AWS S3 CUN"),
            "res_model": "cun.s3.configuration",
            "res_id": config.id,
            "view_mode": "form",
            "target": "current",
        }
