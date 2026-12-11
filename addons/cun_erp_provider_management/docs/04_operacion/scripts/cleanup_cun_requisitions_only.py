r"""
Limpieza LOCAL de Requisiciones de compras CUN para Odoo 19.

USO:
    Ejecutar mediante odoo-bin shell contra la base de PRUEBAS.

    Desde D:\ODOOENTREPITE19:

    "exec(open(r'server/cun_addons/cun_erp_provider_management/docs/scripts/cleanup_cun_requisitions_only.py', encoding='utf-8').read())" |
      .\Python\python.exe .\server\odoo-bin shell `
      -c .\server\odoo.conf `
      -d entrepite19_pruebas `
      --no-http

IMPORTANTE:
- Solo elimina approval.request pertenecientes a la categoría CUN de Requisición.
- NO elimina res.partner/proveedores.
- NO elimina cun.erp.provider.application.
- NO elimina cun.erp.provider.change.request.
- NO elimina productos.
- NO elimina empleados/usuarios/cotizadores.
- NO elimina códigos ni maestros presupuestales.
- NO elimina configuración AWS S3.
- NO elimina archivos S3 de proveedores.
- No usa SQL directo.
"""

from odoo.exceptions import UserError

CATEGORY_XMLID = (
    "cun_erp_provider_management.approval_category_cun_goods_services"
)

category = env.ref(CATEGORY_XMLID, raise_if_not_found=False)
if not category:
    raise UserError(
        "No se encontró la categoría CUN por XMLID: %s" % CATEGORY_XMLID
    )

ApprovalRequest = env["approval.request"].sudo().with_context(
    active_test=False,
    tracking_disable=True,
    mail_notrack=True,
)

requisitions = ApprovalRequest.search(
    [("category_id", "=", category.id)],
    order="id",
)

print("=" * 90)
print("LIMPIEZA DE REQUISICIONES CUN - SOLO REQUISICIONES")
print("Base:", env.cr.dbname)
print("Categoría:", category.display_name, "ID:", category.id)
print("Encontradas:", len(requisitions))
print("=" * 90)

if not requisitions:
    print("0 requisiciones encontradas.")
    print("0 eliminadas.")
    print("OK")
else:
    print("\nREGISTROS A ELIMINAR:")
    for req in requisitions:
        print(
            "- ID=%s | %s | solicitante=%s | aprobación=%s | compras=%s | cotizador=%s"
            % (
                req.id,
                req.name or "-",
                req.request_owner_id.display_name if req.request_owner_id else "-",
                req.request_status or "-",
                getattr(req, "cun_procurement_display_state", False) or
                getattr(req, "cun_procurement_state", False) or "-",
                req.cun_quoting_user_id.display_name
                if getattr(req, "cun_quoting_user_id", False)
                else "-",
            )
        )

    # Explicitly show what will NOT be deleted.
    print("\nNO SE TOCARÁN:")
    print("- res.partner / proveedores")
    print("- solicitudes de proveedor")
    print("- solicitudes de cambio")
    print("- productos")
    print("- empleados / usuarios / cotizadores")
    print("- códigos y maestros presupuestales")
    print("- configuración AWS S3")
    print("- archivos S3 de proveedores")

    deleted = 0
    failed = []

    for req in requisitions:
        req_label = req.name or ("ID %s" % req.id)
        try:
            # Only request-owned quotation invitation records are explicitly
            # removed before the parent. Their Many2one request_id is cascade,
            # but doing it here makes the scope auditable.
            invitations = env[
                "cun.requisition.quotation.vendor"
            ].sudo().with_context(
                active_test=False,
                tracking_disable=True,
                mail_notrack=True,
            ).search([("request_id", "=", req.id)])

            if invitations:
                print(
                    "  %s: eliminando %s invitación(es) de cotización dependientes."
                    % (req_label, len(invitations))
                )
                invitations.unlink()

            # We do NOT search/unlink res.partner or provider onboarding records.
            # The parent approval.request owns its standard product lines,
            # approver lines, activities and chatter lifecycle through Odoo ORM.
            req.unlink()
            env.cr.commit()
            deleted += 1
            print("  ELIMINADA:", req_label)

        except Exception as exc:
            env.cr.rollback()
            failed.append((req_label, str(exc)))
            print("  ERROR:", req_label, "->", exc)

    print("\n" + "=" * 90)
    print("RESULTADO")
    print("Eliminadas:", deleted)
    print("Errores:", len(failed))

    if failed:
        print("\nNO ELIMINADAS:")
        for label, error in failed:
            print("- %s: %s" % (label, error))

    remaining = ApprovalRequest.search_count(
        [("category_id", "=", category.id)]
    )
    print("Requisiciones CUN restantes:", remaining)

    if remaining == 0 and not failed:
        print("OK - limpieza terminada.")
        print(
            "La siguiente ejecución será idempotente: "
            "0 requisiciones encontradas / 0 eliminadas."
        )
    else:
        print(
            "ATENCIÓN - quedaron requisiciones. "
            "No se forzó ningún borrado fuera del ORM."
        )
