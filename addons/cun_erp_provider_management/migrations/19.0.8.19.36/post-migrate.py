# -*- coding: utf-8 -*-
"""v176: limpieza segura de artefactos históricos en upgrades."""


def _deactivate_xmlid(cr, module, name, model, table):
    cr.execute(
        f"""
        UPDATE {table} AS target
           SET active = FALSE
          FROM ir_model_data AS imd
         WHERE imd.module = %s
           AND imd.name = %s
           AND imd.model = %s
           AND imd.res_id = target.id
        """,
        (module, name, model),
    )


def migrate(cr, version):
    module = "cun_erp_provider_management"

    for xmlid in (
        "menu_cun_purchase_sites",
        "menu_cun_quotation_tax_options",
        "menu_cun_purchase_requisition_approvals",
    ):
        _deactivate_xmlid(cr, module, xmlid, "ir.ui.menu", "ir_ui_menu")

    _deactivate_xmlid(
        cr,
        module,
        "portal_my_invoices_payment_cun_v172",
        "ir.ui.view",
        "ir_ui_view",
    )
