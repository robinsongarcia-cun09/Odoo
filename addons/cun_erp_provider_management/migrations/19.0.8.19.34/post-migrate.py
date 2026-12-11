# -*- coding: utf-8 -*-
"""Hotfix v174: desactivar menú histórico sin romper instalaciones limpias."""


def migrate(cr, version):
    # Este XMLID existió en versiones anteriores del módulo.
    #
    # No debe declararse como <record> parcial en los XML de datos porque,
    # durante una instalación limpia, Odoo lo interpretaría como CREATE sobre
    # ir.ui.menu y fallaría al no disponer del campo obligatorio name.
    #
    # En una actualización sí puede existir. Lo desactivamos con SQL seguro
    # únicamente si ir_model_data conserva ese XMLID.
    cr.execute(
        """
        UPDATE ir_ui_menu AS menu
           SET active = FALSE
          FROM ir_model_data AS imd
         WHERE imd.module = %s
           AND imd.name = %s
           AND imd.model = 'ir.ui.menu'
           AND imd.res_id = menu.id
        """,
        (
            "cun_erp_provider_management",
            "menu_cun_purchase_requisition_approvals",
        ),
    )
