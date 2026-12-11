"""Portal-only completion gate for approved historical CUN supplier records.

Protected /my and CUN quotation/act endpoints are checked before invoking
controllers, including POST operations. Never affect internal Odoo users,
unauthenticated registration, backend data, or regular supplier onboarding.
"""
from odoo import models
from odoo.http import request


class CunMigrationPortalGuard(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _dispatch(cls, endpoint):
        path = request.httprequest.path or ""
        protected = (
            path == "/my" or path.startswith("/my/")
            or path.startswith("/proveedores/cotizacion/")
            or path.startswith("/cun/compras/acta/")
            or path.startswith("/cun/compras/orden/")
        )
        allowed = (
            path.startswith("/my/proveedor")
            or path == "/my/account"
            or path == "/my/cun/navigation/context"
        )
        if protected and not allowed and request.session.uid:
            user = request.env.user
            if user and user._is_portal():
                partner = user.partner_id.sudo().commercial_partner_id
                application = request.env["cun.erp.provider.application"].sudo().search(
                    [
                        ("cun_origin", "=", "migration"),
                        ("state", "=", "approved"),
                        "|", ("approved_partner_id", "=", partner.id),
                        ("vat", "=", partner.vat),
                    ], limit=1, order="write_date desc, id desc"
                )
                if application and application._cun_migration_missing_requirements(partner):
                    return request.redirect("/my/proveedor?tab=profile", code=303)
        return super()._dispatch(endpoint)
