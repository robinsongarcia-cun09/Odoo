"""v155 - limpieza de la vista heredada obsoleta del Portal proveedor."""


def migrate(cr, version):
    cr.execute(
        """
        SELECT res_id
          FROM ir_model_data
         WHERE module = %s
           AND name = %s
           AND model = 'ir.ui.view'
         LIMIT 1
        """,
        (
            "cun_erp_provider_management",
            "portal_cun_provider_profile_changes",
        ),
    )
    row = cr.fetchone()
    if not row:
        return

    view_id = row[0]

    cr.execute(
        """
        DELETE FROM ir_model_data
         WHERE module = %s
           AND name = %s
           AND model = 'ir.ui.view'
        """,
        (
            "cun_erp_provider_management",
            "portal_cun_provider_profile_changes",
        ),
    )
    cr.execute("DELETE FROM ir_ui_view WHERE id = %s", (view_id,))
