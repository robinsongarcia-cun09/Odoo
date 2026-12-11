"""Descarga autenticada de los resultados ya simulados de una migración CUN."""

from odoo import http
from odoo.http import request, content_disposition

from ..services.cun_migration_export import build_migration_xlsx


class CunProviderMigrationExportController(http.Controller):
    @http.route(
        "/cun/proveedores/migracion/<int:batch_id>/exportar/<string:group>",
        type="http", auth="user", methods=["GET"], sitemap=False,
    )
    def download_migration_results(self, batch_id, group, **kwargs):
        if not request.env.user.has_group(
            "cun_erp_provider_management.group_cun_erp_provider_approver"
        ):
            return request.not_found()
        if group not in ("importables", "errores", "ubicaciones", "todos"):
            return request.not_found()

        # Sin sudo: la ACL y las reglas de acceso al lote/resultado se respetan.
        batch = request.env["cun.erp.provider.migration.batch"].search(
            [("id", "=", batch_id)], limit=1
        )
        if not batch or batch.state == "draft" or not batch.validated_at:
            return request.not_found()

        domain = [("batch_id", "=", batch.id)]
        if group == "importables":
            domain.append(("result_state", "in", ["valid", "warning", "imported", "updated"]))
        elif group == "errores":
            domain.append(("result_state", "=", "error"))
        elif group == "ubicaciones":
            domain.append(("location_issue", "!=", "ok"))
        lines = request.env["cun.erp.provider.migration.line"].search(
            domain, order="id asc",
        )
        records = []
        for line in lines:
            records.append({
                "external_id": line.external_id,
                "provider_name": line.provider_name,
                "vat": line.vat,
                "email": line.email,
                "source_status": line.source_status,
                "action_hint": line.action_hint,
                "result_state": line.result_state,
                "country_code": line.migration_country_code,
                "state_code": line.migration_state_code,
                "location_issue": line.location_issue,
                "location_note": line.location_note,
                "message": line.message,
                "partner_id": line.partner_id.display_name if line.partner_id else "",
                "application_id": line.application_id.display_name if line.application_id else "",
            })
        data = build_migration_xlsx(batch.name, group, records)
        filename = f"{batch.name}_{group}.xlsx"
        return request.make_response(data, headers=[
            ("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            ("Content-Disposition", content_disposition(filename)),
            ("Cache-Control", "private, no-store"),
            ("X-Content-Type-Options", "nosniff"),
        ])
