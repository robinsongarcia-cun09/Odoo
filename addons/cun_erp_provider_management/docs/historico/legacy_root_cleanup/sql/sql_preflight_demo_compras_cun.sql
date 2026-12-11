-- ================================================================
-- CUN / Odoo 19
-- PRE-FLIGHT DEMO: Requerimiento -> RFQ -> Orden de compra -> Factura -> Pago
-- SOLO CONSULTAS. No insertar purchase.order/account.move directamente por SQL.
-- ================================================================

-- 1. Compañía activa
SELECT id, name
FROM res_company
ORDER BY id;

-- 2. Proveedor CUN aprobado usado en la demo
-- Reemplazar el correo/VAT por el proveedor real de prueba.
SELECT
    rp.id,
    rp.name,
    rp.vat,
    rp.email,
    rp.supplier_rank,
    rp.active
FROM res_partner rp
WHERE lower(rp.email) = lower('proveedor.demo.juridico@example.com')
   OR rp.vat = '900123456-8';

-- 3. Confirmar que existe solicitud CUN aprobada para el mismo proveedor
SELECT
    a.id,
    a.name,
    a.provider_name,
    a.vat,
    a.email,
    a.state
FROM cun_erp_provider_application a
WHERE a.state = 'approved'
  AND (
      a.vat = '900123456-8'
      OR lower(a.email) = lower('proveedor.demo.juridico@example.com')
  )
ORDER BY a.id DESC;

-- 4. Unidades de medida disponibles
SELECT
    u.id,
    u.name,
    u.category_id,
    u.active
FROM uom_uom u
WHERE u.active = TRUE
ORDER BY u.name;

-- 5. Productos comprables disponibles
SELECT
    pp.id AS product_id,
    pt.id AS template_id,
    pt.name,
    pt.purchase_ok,
    pt.active
FROM product_product pp
JOIN product_template pt ON pt.id = pp.product_tmpl_id
WHERE pt.active = TRUE
  AND pt.purchase_ok = TRUE
ORDER BY pt.name
LIMIT 100;

-- 6. Impuestos de compra activos de la compañía
SELECT
    at.id,
    at.name,
    at.amount,
    at.amount_type,
    at.type_tax_use,
    at.company_id,
    at.active
FROM account_tax at
WHERE at.active = TRUE
  AND at.type_tax_use IN ('purchase', 'none')
ORDER BY at.company_id, at.name;

-- 7. Cuentas analíticas / posibles centros de costo
-- Si no devuelve filas, debemos definir cómo mapear "Centro de costo" del CPE-FO02.
SELECT
    aa.id,
    aa.name,
    aa.code,
    aa.active
FROM account_analytic_account aa
WHERE aa.active = TRUE
ORDER BY aa.name;

-- 8. Planes analíticos disponibles
SELECT
    ap.id,
    ap.name
FROM account_analytic_plan ap
ORDER BY ap.id;

-- 9. Diarios de compra para la futura factura de proveedor
SELECT
    aj.id,
    aj.name,
    aj.code,
    aj.type,
    aj.company_id,
    aj.active
FROM account_journal aj
WHERE aj.type = 'purchase'
  AND aj.active = TRUE
ORDER BY aj.company_id, aj.name;

-- 10. Diarios bancarios/caja para el futuro pago
SELECT
    aj.id,
    aj.name,
    aj.code,
    aj.type,
    aj.company_id,
    aj.active
FROM account_journal aj
WHERE aj.type IN ('bank', 'cash')
  AND aj.active = TRUE
ORDER BY aj.company_id, aj.name;

-- 11. Estados estándar de RFQ/PO presentes actualmente
SELECT state, COUNT(*) AS cantidad
FROM purchase_order
GROUP BY state
ORDER BY state;

-- 12. Compras existentes del proveedor de prueba (cuando ya exista la demo)
SELECT
    po.id,
    po.name,
    po.partner_id,
    po.state,
    po.date_order,
    po.amount_untaxed,
    po.amount_tax,
    po.amount_total
FROM purchase_order po
JOIN res_partner rp ON rp.id = po.partner_id
WHERE lower(rp.email) = lower('proveedor.demo.juridico@example.com')
   OR rp.vat = '900123456-8'
ORDER BY po.id DESC;

-- 13. Facturas de proveedor asociadas (después de crear la factura)
SELECT
    am.id,
    am.name,
    am.ref,
    am.partner_id,
    am.move_type,
    am.state,
    am.payment_state,
    am.amount_total,
    am.amount_residual,
    am.invoice_date,
    am.invoice_date_due
FROM account_move am
JOIN res_partner rp ON rp.id = am.partner_id
WHERE am.move_type = 'in_invoice'
  AND (
      lower(rp.email) = lower('proveedor.demo.juridico@example.com')
      OR rp.vat = '900123456-8'
  )
ORDER BY am.id DESC;

-- 14. Pagos del proveedor (después del registro de pago)
SELECT
    ap.id,
    ap.name,
    ap.partner_id,
    ap.amount,
    ap.date,
    ap.state,
    ap.payment_type,
    ap.partner_type,
    ap.journal_id
FROM account_payment ap
JOIN res_partner rp ON rp.id = ap.partner_id
WHERE (
      lower(rp.email) = lower('proveedor.demo.juridico@example.com')
      OR rp.vat = '900123456-8'
)
ORDER BY ap.id DESC;
