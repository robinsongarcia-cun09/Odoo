-- ================================================================
-- CUN / Odoo 19
-- PRE-FLIGHT MÍNIMO — APROBACIONES -> RFQ
-- SOLO LECTURA
--
-- Ya sabemos:
--   approval_category id=9 = "Crear solicitudes de cotización"
--   approval_type = purchase
--   approval_request id=5 = APPR00003 (approved)
--
-- Solo faltan DOS comprobaciones.
-- ================================================================

-- 1) ¿Quiénes están configurados/aprobaron en la categoría 9 y APPR00003?
SELECT
    'CATEGORY' AS origen,
    aca.sequence,
    aca.required,
    aca.user_id,
    rp.name AS usuario,
    NULL::varchar AS status
FROM approval_category_approver aca
JOIN res_users ru ON ru.id = aca.user_id
JOIN res_partner rp ON rp.id = ru.partner_id
WHERE aca.category_id = 9

UNION ALL

SELECT
    'REQUEST' AS origen,
    aa.sequence,
    aa.required,
    aa.user_id,
    rp.name AS usuario,
    aa.status
FROM approval_approver aa
JOIN res_users ru ON ru.id = aa.user_id
JOIN res_partner rp ON rp.id = ru.partner_id
WHERE aa.request_id = 5

ORDER BY origen, sequence, user_id;

-- 2) ¿Cómo enlazó Odoo las líneas de APPR00003 con proveedor/RFQ?
SELECT
    apl.id AS approval_line_id,
    apl.approval_request_id,
    apl.product_id,
    COALESCE(pt.name->>'es_CO', pt.name->>'en_US', pt.name::text) AS producto,
    apl.description,
    apl.quantity,
    apl.product_uom_id,
    apl.seller_id,
    seller.name AS proveedor_linea,
    apl.purchase_order_line_id,
    pol.order_id AS purchase_order_id,
    po.name AS rfq_oc,
    po.state AS purchase_state,
    po.partner_id AS purchase_partner_id,
    purchase_partner.name AS purchase_partner,
    po.amount_total
FROM approval_product_line apl
LEFT JOIN product_product pp ON pp.id = apl.product_id
LEFT JOIN product_template pt ON pt.id = pp.product_tmpl_id
LEFT JOIN res_partner seller ON seller.id = apl.seller_id
LEFT JOIN purchase_order_line pol ON pol.id = apl.purchase_order_line_id
LEFT JOIN purchase_order po ON po.id = pol.order_id
LEFT JOIN res_partner purchase_partner ON purchase_partner.id = po.partner_id
WHERE apl.approval_request_id = 5
ORDER BY apl.id;
