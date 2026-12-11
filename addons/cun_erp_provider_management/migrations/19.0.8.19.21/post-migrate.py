"""v161 - defaults/trazabilidad para Actas seleccionables y comparador."""

def migrate(cr, version):
    # Before v161 every confirmed CUN purchase used Acta Inicial mandatorily.
    cr.execute("""
        UPDATE purchase_order
           SET cun_require_initial_act = TRUE
         WHERE cun_requisition_id IS NOT NULL
           AND COALESCE(cun_require_initial_act, FALSE) = FALSE
    """)
    # Preserve comparator evidence for adjudications already submitted/approved.
    #
    # IMPORTANT:
    # cun_is_cpe_request is a non-stored computed field, therefore there is no
    # approval_request.cun_is_cpe_request SQL column. The persisted equivalent
    # is category_id pointing to the CPE-FO02 approval category.
    cr.execute("""
        SELECT res_id
          FROM ir_model_data
         WHERE module = %s
           AND name = %s
           AND model = 'approval.category'
         LIMIT 1
    """, (
        "cun_erp_provider_management",
        "approval_category_cun_goods_services",
    ))
    category_row = cr.fetchone()
    cpe_category_id = category_row[0] if category_row else None

    if cpe_category_id:
        cr.execute("""
            UPDATE approval_request
               SET cun_comparator_tab_visible = CASE
                   WHEN cun_adjudication_state = 'correction_required' THEN FALSE
                   WHEN cun_adjudication_state IN ('pending_validation', 'approved') THEN TRUE
                   WHEN cun_adjudication_validated_at IS NOT NULL THEN TRUE
                   ELSE COALESCE(cun_comparator_tab_visible, FALSE)
               END
             WHERE category_id = %s
        """, (cpe_category_id,))
    # Historical acts belonging to cancelled POs remain visible as evidence.
    cr.execute("""
        UPDATE cun_purchase_order_act a
           SET order_cancelled = TRUE,
               cancelled_previous_state = CASE
                   WHEN a.state IN ('pending_cun','pending_provider','signed') THEN a.state
                   ELSE a.cancelled_previous_state
               END,
               state = CASE WHEN a.state = 'signed' THEN 'signed' ELSE 'cancelled' END
          FROM purchase_order po
         WHERE a.order_id = po.id
           AND po.state = 'cancel'
    """)
